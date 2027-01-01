"""Authentication & account service (business logic, HTTP-agnostic).

Responsibilities:
- Sign-up: atomically provision a tenant and its owner user.
- Login: verify credentials with lockout + optional MFA.
- Token issuance and **refresh-token rotation with reuse detection**.
- MFA (TOTP) enrolment, enable, disable and verification with hashed backup codes.
- Password change / reset / invitation acceptance, email verification.
- Security audit events for every credential-related action (audit A-20).

Transactions: the request session commits on success and rolls back on an
error response. Anything that must survive a *failing* request — the failed
login counter, lockout, refresh-reuse revocation, OAuth state consumption —
is committed explicitly before the error is raised (audit A-1, A-23).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pyotp
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.channels import ChannelMessage, get_channels
from app.core.client import refresh_reuse_grace_seconds, refresh_token_days
from app.core.config import settings
from app.core.exceptions import (
    AppError,
    AuthenticationError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
    status,
)
from app.core.revocation import mark_user_revoked
from app.core.storage import Storage
from app.modules.audit.service import record_audit
from app.modules.identity.models import (
    MfaBackupCode,
    PasswordResetToken,
    RefreshToken,
    TokenPurpose,
    User,
)
from app.modules.identity.rbac import DEFAULT_SIGNUP_ROLE, is_judicial, mask_for_profession
from app.modules.identity.repository import (
    MfaBackupCodeRepository,
    PasswordResetTokenRepository,
    RefreshTokenRepository,
    RoleRepository,
    UserRepository,
)
from app.modules.identity.schemas import (
    ChangePasswordRequest,
    LoginRequest,
    MfaEnableResponse,
    MfaEnrollResponse,
    RegisterRequest,
    TokenPair,
)
from app.modules.notifications.models import NotificationChannel
from app.modules.tenancy.models import PlanTier, Tenant, TenantStatus, TenantType
from app.modules.tenancy.repository import TenantRepository

log = structlog.get_logger("app.auth")


async def professional_role_of(session: AsyncSession, user_id: uuid.UUID) -> str | None:
    """The user's profession from their profile (None without one); drives the
    profession mask on their permissions (``rbac.mask_for_profession``)."""
    from app.modules.profile.models import ProfessionalProfile

    return await session.scalar(
        select(ProfessionalProfile.professional_role).where(ProfessionalProfile.user_id == user_id)
    )


def _current_terms_version() -> str:
    """Privacy agent: the Terms/Notice version a new sign-up accepts (single
    import point so the identity module does not depend on privacy config)."""
    from app.modules.privacy.config import privacy_setting

    return str(privacy_setting("CURRENT_TERMS_VERSION"))


_BACKUP_CODE_COUNT = 10


def _as_utc(value: datetime) -> datetime:
    """Normalise to timezone-aware UTC (Postgres returns aware; SQLite naive)."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _app_link(path: str) -> str:
    return f"{settings.PUBLIC_APP_URL.rstrip('/')}{path}"


class MfaRequiredError(AppError):
    status_code = status.HTTP_401_UNAUTHORIZED
    code = "mfa_required"
    message = "Multi-factor authentication code required."


class RefreshTokenReuseError(AuthenticationError):
    code = "refresh_reuse_detected"
    message = "Refresh token reuse detected — all sessions revoked. Please sign in again."


class AuthService:
    """Coordinates identity repositories within a single unit of work."""

    def __init__(self, session) -> None:  # noqa: ANN001 - AsyncSession
        self.session = session
        self.users = UserRepository(session)
        self.roles = RoleRepository(session)
        self.tokens = RefreshTokenRepository(session)
        self.backup_codes = MfaBackupCodeRepository(session)
        self.reset_tokens = PasswordResetTokenRepository(session)
        self.tenants = TenantRepository(session)

    # ─── Audit helper ───────────────────────────────────────────────
    def _audit(
        self,
        user: User,
        action: str,
        summary: str,
        *,
        meta: dict | None = None,
        actor_id: uuid.UUID | None = None,
    ) -> None:
        record_audit(
            self.session,
            tenant_id=user.tenant_id,
            actor_id=actor_id or user.id,
            actor_label=user.email,
            action=action,
            summary=summary,
            entity_type="user",
            entity_id=str(user.id),
            meta=meta,
        )

    async def _revoke_access_tokens(self, user: User) -> None:
        """Invalidate every outstanding *access* token immediately (see revocation.py)."""
        user.token_epoch = (user.token_epoch or 0) + 1
        await mark_user_revoked(user.id, user.token_epoch)

    # ─── Registration ───────────────────────────────────────────────
    async def register(
        self, data: RegisterRequest, *, ip: str | None = None, user_agent: str | None = None,
        sample_storage: Storage | None = None, verified_phone: str | None = None,
        verified_email: bool = False,
    ) -> tuple[User, TokenPair | None]:
        """`verified_phone`: a number already proven by a WhatsApp sign-up pass
        (the caller consumed it), used instead of `data.phone` + its code.
        `verified_email`: the email was vouched for by an SSO provider (Google),
        so no verification link is sent."""
        # Emails are unique platform-wide, so check before creating the tenant —
        # otherwise a rejected signup would leave an empty organisation behind.
        if data.email and await self.users.email_taken_anywhere(data.email):
            raise ConflictError(
                "An account with this email already exists. Sign in instead, or "
                "use a different address for this organisation."
            )

        phone = verified_phone or data.phone
        if phone:
            from app.modules.identity.phone_otp import consume_code, phone_user
            if await phone_user(self.session, phone):
                raise ConflictError("This mobile number already has an account. Sign in instead.")
            if not verified_phone:
                await consume_code(self.session, data.phone_challenge_id, data.phone_code,
                                   purpose="register", phone=data.phone)
        assert data.organisation_name is not None
        slug = await self.tenants.generate_unique_slug(data.organisation_name)
        tenant = Tenant(
            name=data.organisation_name,
            slug=slug,
            type=TenantType.SMALL_FIRM if data.practice_type == "firm" else TenantType.INDIVIDUAL,
            status=TenantStatus.TRIAL,
            plan=PlanTier.FREE,
            primary_contact_email=data.email.lower() if data.email else None,
        )
        self.tenants.add(tenant)
        await self.tenants.flush()  # assign tenant.id

        user = User(
            tenant_id=tenant.id,
            email=data.email.lower() if data.email else None,
            phone=phone,
            is_phone_verified=bool(phone),
            verification_required=settings.REGISTRATION_REQUIRE_VERIFICATION,
            roles=[],
            full_name=data.full_name,
            hashed_password=await security.hash_password_async(data.password),
            is_active=True,
            is_email_verified=verified_email,
            # ── privacy agent: persist the terms acceptance (DPDP s.6) ──
            terms_version=str(_current_terms_version()),
            terms_accepted_at=datetime.now(UTC),
            # ── end privacy block ──
        )
        owner_role = await self.roles.get_system_role(DEFAULT_SIGNUP_ROLE)
        if owner_role is not None:
            user.roles.append(owner_role)
        self.users.add(user)
        await self.users.flush()

        # Publish a directory identity so the user is discoverable in the
        # (cross-tenant) professional network from day one.
        from app.modules.network.models import Audience, NetworkIdentity

        # Listed by default (owner, 1 Nov 2026); a judicial officer stays hidden until they choose an audience.
        judicial = is_judicial(data.professional_role)
        self.session.add(
            NetworkIdentity(
                user_id=user.id,
                tenant_id=tenant.id,
                display_name=user.full_name,
                avatar_url=user.avatar_url,
                city=(data.city or "").strip()[:120] or None,
                is_judicial=judicial,
                discoverable=not judicial,
                audience=Audience.NONE if judicial else Audience.EVERYONE,
            )
        )
        city = (data.city or "").strip()[:120] or None
        court = (data.court or "").strip()[:200] or None
        if data.professional_role or city or court:
            from app.modules.profile.models import ProfessionalProfile

            self.session.add(ProfessionalProfile(
                tenant_id=tenant.id, user_id=user.id, professional_role=data.professional_role,
                visibility_settings={"professional": data.role_visibility},
                city=city, courts=[court] if court else [],
                headline=(f"Advocate, {court}" if court and data.professional_role == "advocate" else None),
            ))
        await self.session.flush()

        if data.referral_code:
            from app.modules.referrals.service import ReferralService

            await ReferralService(self.session).record_signup(data.referral_code, user.id)

        if data.add_sample_data:
            from app.modules.sampledata.service import SampleDataService

            if sample_storage is None:
                raise RuntimeError("Storage is required when sample data is requested.")
            await SampleDataService(self.session, tenant.id, user.id, sample_storage).create()

        contact = None
        if user.email or data.invite_token:
            from app.modules.outreach.service import mark_joined, mark_joined_by_token

            contact = await mark_joined(self.session, user.email, user.id)
            if contact is None:
                contact = await mark_joined_by_token(self.session, data.invite_token, user.id)
            if contact is not None and (contact.city or contact.court):
                # Invited from a public court list: start the profile with the city and court it named, so
                # the home screen can show colleagues at once. The member can change both.
                from app.modules.profile.models import ProfessionalProfile

                profile = await self.session.scalar(select(ProfessionalProfile).where(ProfessionalProfile.user_id == user.id))
                if profile is None:
                    profile = ProfessionalProfile(tenant_id=tenant.id, user_id=user.id, professional_role=data.professional_role or "advocate")
                    self.session.add(profile)
                if contact.city and not profile.city:
                    profile.city = contact.city[:120]
                if contact.court and not profile.headline:
                    profile.headline = f"Advocate, {contact.court}"[:200]
                await self.session.flush()

            # The join came through the invitation we emailed to this very address and the member
            # kept it: the address is proven, no second link to click (17 Dec 2026: 17 invited
            # members had stopped at that wall).
            if (contact is not None and data.invite_token and contact.token == data.invite_token
                    and user.email and contact.email == user.email and not user.is_email_verified):
                user.is_email_verified = True
                self._audit(user, "auth.email_verified", "Email address verified by the invitation link")

        if data.claim_page_id:
            # "Claim this page" on a public counsel page. Approved at once when the names match or the invitation's
            # roll name matched this page; otherwise the owner reviews. A bad id must never fail the sign-up.
            from app.modules.counsel.service import CounselService

            try:
                page = await CounselService(self.session).page(data.claim_page_id)
                if page is not None and page.visible:
                    via_invite = contact is not None and contact.counsel_page_id == page.id
                    req = await CounselService(self.session).claim(page, user, via_invite=via_invite)
                    self._audit(user, "counsel.page_claimed", f"Claimed counsel page {page.name}, {page.court} ({req.status})")
            except Exception as exc:  # noqa: BLE001
                log.warning("counsel_claim_at_signup_failed", error=type(exc).__name__)

        log.info("tenant_registered", tenant_id=str(tenant.id), user_id=str(user.id))
        self._audit(user, "auth.registered", f"Registered organisation {tenant.name}", meta={"ip": ip})
        if user.email and not user.is_email_verified:
            await self.send_email_verification(user)
        # The member walks straight in (soft gate, 17 Dec 2026). Until the email link is opened
        # (or a WhatsApp code given) they can read but not publish: see `require_verified_contact`.
        pair = await self._issue_token_pair(
            user, ip=ip, user_agent=user_agent, label="signup", device_id=data.device_id
        )
        from app.modules.identity.registration_alerts import queue_registration_alert

        queue_registration_alert(self.session, user, data.add_sample_data)
        return user, pair

    async def accept_current_terms(self, user: User) -> User:
        """Record an explicit acceptance of the currently published legal terms."""
        previous = user.terms_version
        user.terms_version = _current_terms_version()
        user.terms_accepted_at = datetime.now(UTC)
        self._audit(
            user,
            "privacy.terms_accepted",
            f"Accepted Terms and Privacy Notice version {user.terms_version}",
            meta={"previous_version": previous, "accepted_version": user.terms_version},
        )
        await self.session.flush()
        return user

    # ─── Email verification ─────────────────────────────────────────
    async def send_email_verification(self, user: User) -> str:
        """Queue a fresh verification link atomically with the account.

        Lookup uses a hash; the retry queue keeps an encrypted copy of the raw
        token only until SMTP accepts the email or the link expires.
        """
        raw = security.generate_url_safe_token(32)
        user.email_verification_token_hash = security.hash_link_token(raw)
        user.email_verification_expires_at = datetime.now(UTC) + timedelta(
            hours=settings.EMAIL_VERIFICATION_EXPIRE_HOURS
        )
        user.email_verification_delivery_token = raw
        user.email_verification_attempts = 0
        user.email_verification_next_attempt_at = datetime.now(UTC)
        return raw

    async def verify_email(self, raw_token: str) -> User:
        user = await self.users.get_by_verification_hash(security.hash_link_token(raw_token))
        if user is not None and user.is_email_verified:
            # Opened again, or a mail scanner (Microsoft Defender, Titan) opened
            # it before the person did: the address is verified, say so.
            return user
        if user is None or user.email_verification_expires_at is None:
            raise NotFoundError(
                "This link has already been used or is not valid. "
                "If you have confirmed your email, simply sign in."
            )
        if _as_utc(user.email_verification_expires_at) < datetime.now(UTC):
            raise ValidationError("This verification link has expired. Sign in and request a new one.")
        user.is_email_verified = True
        user.email_verification_delivery_token = None
        user.email_verification_next_attempt_at = None
        # The hash stays so a second open of the same link still answers
        # "verified"; a new link (resend) replaces it.
        user.email_verification_expires_at = None
        self._audit(user, "auth.email_verified", "Email address verified")
        return user

    async def _send_email(
        self, *, to_email: str | None, to_name: str | None, subject: str, body: str, link: str
    ) -> None:
        if not to_email:
            return
        provider = get_channels().provider_for(NotificationChannel.EMAIL)
        if provider is None:
            return
        try:
            await provider.send(
                ChannelMessage(to_email=to_email, to_name=to_name, subject=subject, body=body, link=link)
            )
        except Exception as exc:  # noqa: BLE001 - never fail auth on mail trouble
            log.warning("auth_email_failed", subject=subject, error=str(exc))

    # ─── Login ──────────────────────────────────────────────────────
    async def login(
        self, data: LoginRequest, *, ip: str | None = None, user_agent: str | None = None
    ) -> TokenPair:
        user = await self._resolve_login_user(data)
        self._assert_not_locked(user)

        if not user.hashed_password or not await security.verify_password_async(
            data.password, user.hashed_password
        ):
            await self._register_failed_login(user, reason="password", ip=ip)
            raise AuthenticationError("Invalid email or password.")

        if not user.is_active:
            raise PermissionDeniedError("This account is disabled.")

        if user.mfa_enabled:
            if not data.mfa_code:
                raise MfaRequiredError()
            if not await self._verify_mfa(user, data.mfa_code):
                await self._register_failed_login(user, reason="mfa", ip=ip)
                raise AuthenticationError("Invalid MFA code.")

        # Success — reset counters, rotate password hash if params changed.
        user.failed_login_count = 0
        user.locked_until = None
        user.last_login_at = datetime.now(UTC)
        if user.hashed_password and security.password_needs_rehash(user.hashed_password):
            user.hashed_password = await security.hash_password_async(data.password)

        replaced_sessions = 0
        if data.device_id:
            replaced_sessions = await self.tokens.revoke_for_device(user.id, data.device_id)

        self._audit(
            user, "auth.login", "Signed in",
            meta={
                "ip": ip,
                "mfa": user.mfa_enabled,
                "device": data.device_label,
                "replaced_same_browser_sessions": replaced_sessions,
            },
        )
        return await self._issue_token_pair(
            user,
            ip=ip,
            user_agent=user_agent,
            label=data.device_label or "login",
            device_id=data.device_id,
        )

    async def issue_tokens_for_user(
        self,
        user: User,
        *,
        ip: str | None = None,
        user_agent: str | None = None,
        label: str | None = None,
        device_id: str | None = None,
    ) -> TokenPair:
        """Issue a token pair for an already-authenticated user (e.g. via SSO)."""
        return await self._issue_token_pair(
            user, ip=ip, user_agent=user_agent, label=label, device_id=device_id
        )

    async def _resolve_login_user(self, data: LoginRequest) -> User:
        if data.tenant_slug:
            tenant = await self.tenants.get_by_slug(data.tenant_slug)
            if tenant is None:
                raise AuthenticationError("Invalid email or password.")
            user = await self.users.get_by_email(tenant.id, data.email)
        else:
            # An email maps to exactly one account (users_email_global_unique),
            # so no tenant hint is needed to sign in.
            candidates = await self.users.find_by_email_global(data.email)
            user = candidates[0] if candidates else None
        if user is None:
            # Uniform error + dummy verification keeps timing side-channels closed.
            await security.verify_password_async(data.password, security.dummy_password_hash())
            raise AuthenticationError("Invalid email or password.")
        return user

    def _assert_not_locked(self, user: User) -> None:
        if user.locked_until and _as_utc(user.locked_until) > datetime.now(UTC):
            raise PermissionDeniedError(
                "Account temporarily locked due to failed login attempts."
            )

    async def _register_failed_login(self, user: User, *, reason: str, ip: str | None) -> None:
        """Count a failure and **commit** it: the 401 that follows rolls the
        request back, which used to discard the counter (audit A-1)."""
        user.failed_login_count = (user.failed_login_count or 0) + 1
        self._audit(
            user, "auth.login_failed", f"Failed sign-in ({reason})",
            meta={"ip": ip, "reason": reason, "attempt": user.failed_login_count},
        )
        if user.failed_login_count >= settings.LOGIN_MAX_FAILED_ATTEMPTS:
            user.locked_until = datetime.now(UTC) + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
            log.warning("account_locked", user_id=str(user.id))
            self._audit(
                user, "auth.lockout",
                f"Account locked for {settings.LOGIN_LOCKOUT_MINUTES} minutes after "
                f"{user.failed_login_count} failed attempts",
                meta={"ip": ip, "until": user.locked_until.isoformat()},
            )
        await self.session.commit()

    # ─── Token issuance & rotation ──────────────────────────────────
    async def _issue_token_pair(
        self,
        user: User,
        *,
        ip: str | None,
        user_agent: str | None,
        label: str | None,
        device_id: str | None = None,
        replaces: RefreshToken | None = None,
    ) -> TokenPair:
        # An unconfirmed contact no longer blocks sign-in (17 Dec 2026): publishing is what
        # waits for the email link or the WhatsApp code (`deps.require_verified_contact`).
        tenant = await self.tenants.get_by_id(user.tenant_id)
        if tenant is None or tenant.status in (TenantStatus.SUSPENDED, TenantStatus.CANCELLED):
            raise PermissionDeniedError(
                "This organisation is suspended. Contact VidhiSangh support."
            )
        # "Last active" (20 Dec 2026): sign-up and session refreshes count too. Before, a member who
        # joined with a WhatsApp code and kept using the app showed "Never": 25 of 28 such members did.
        now = datetime.now(UTC)
        if user.last_login_at is None or _as_utc(user.last_login_at) < now - timedelta(hours=1):
            user.last_login_at = now
        raw_refresh = security.generate_refresh_token()
        refresh_row = RefreshToken(
            tenant_id=user.tenant_id,
            user_id=user.id,
            token_hash=security.hash_refresh_token(raw_refresh),
            expires_at=datetime.now(UTC)
            + timedelta(days=refresh_token_days()),
            device_label=label,
            device_id=device_id,
            ip_address=ip,
            user_agent=(user_agent or "")[:400] or None,
        )
        self.tokens.add(refresh_row)
        await self.session.flush()  # assign refresh_row.id so the access token can name its session
        if replaces is not None:
            replaces.replaced_by_id = refresh_row.id

        extra = {
            "superuser": user.is_superuser,
            "email": user.email or "",
            "rtid": str(refresh_row.id),  # the session (refresh-token) this access token belongs to
            "ep": user.token_epoch or 0,
        }
        if user.password_must_change:
            extra["pmc"] = True
        profession = await professional_role_of(self.session, user.id)
        if is_judicial(profession):
            extra["jud"] = True  # the app shows the judicial officer's view
        access = security.create_access_token(
            subject=str(user.id),
            tenant_id=str(user.tenant_id),
            scopes=sorted(mask_for_profession(user.permission_codes, profession)),
            extra=extra,
        )
        return TokenPair(
            access_token=access,
            refresh_token=raw_refresh,  # the router moves it into the cookie
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            password_must_change=bool(user.password_must_change),
        )

    async def refresh(
        self,
        raw_refresh: str,
        *,
        ip: str | None = None,
        user_agent: str | None = None,
        device_id: str | None = None,
    ) -> TokenPair:
        token_hash = security.hash_refresh_token(raw_refresh)
        stored = await self.tokens.get_active_by_hash(token_hash)
        if stored is None:
            raise AuthenticationError("Invalid refresh token.")

        # Reuse detection: a revoked-but-presented token means it was stolen —
        # unless it was rotated moments ago. The access token is held only in
        # memory, so every hard refresh and every new tab presents the stored
        # refresh token; two tabs booting together, or a reload that lands
        # mid-rotation, present the same one twice. That is a race, not a
        # theft: within the grace window — and only from the same user agent
        # (audit A-23) — chain a fresh pair on and move on. Beyond it (or an
        # explicitly revoked token), revoke the whole family.
        now = datetime.now(UTC)
        if stored.replaced_by_id is not None:
            elapsed = (now - _as_utc(stored.revoked_at)).total_seconds() if stored.revoked_at else 1e9
            same_agent = ((user_agent or "")[:400] or None) == stored.user_agent
            if elapsed > refresh_reuse_grace_seconds() or not same_agent:
                await self.tokens.revoke_all_for_user(stored.user_id)
                victim = await self.users.get_by_id_global(stored.user_id)
                if victim is not None:
                    await self._revoke_access_tokens(victim)
                    self._audit(
                        victim, "auth.refresh_reuse",
                        "Refresh token reuse detected — every session revoked",
                        meta={"ip": ip, "same_user_agent": same_agent, "elapsed_s": int(min(elapsed, 1e9))},
                    )
                # Commit before raising: the error response rolls the request's
                # transaction back, which silently undid the revocation — the
                # "stolen" family stayed valid. (Found by asserting it.)
                await self.session.commit()
                log.warning("refresh_reuse", user_id=str(stored.user_id))
                raise RefreshTokenReuseError()
            log.info("refresh_race", user_id=str(stored.user_id))
        elif stored.revoked_at is not None:
            # Signed out (logout, revoke-others, password change): the device
            # will naturally present this token on its next boot. Plain 401 —
            # not a reason to sign out every other device.
            raise AuthenticationError("Refresh token revoked.")

        if _as_utc(stored.expires_at) <= datetime.now(UTC):
            raise AuthenticationError("Refresh token expired.")

        user = await self.users.get_by_id_global(stored.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("Account is no longer active.")

        effective_device_id = stored.device_id or device_id
        if stored.device_id is None and device_id and stored.user_agent:
            retired = await self.tokens.revoke_legacy_for_agent(
                stored.user_id, stored.user_agent, keep_id=stored.id
            )
            if retired:
                self._audit(
                    user,
                    "auth.sessions_consolidated",
                    "Consolidated legacy sessions for this browser",
                    meta={"sessions": retired},
                )

        stored.revoked_at = datetime.now(UTC)
        # The rotated token keeps ip/user_agent: the reuse-grace check compares
        # them (A-23). The nightly retention purge clears them after 30 days.
        return await self._issue_token_pair(
            user,
            ip=ip,
            user_agent=user_agent,
            label=stored.device_label,
            device_id=effective_device_id,
            replaces=stored,
        )

    async def logout(
        self,
        user_id: uuid.UUID,
        *,
        raw_refresh: str | None,
        all_devices: bool,
        session_id: uuid.UUID | None = None,
    ) -> int:
        """Revoke the presented refresh token (or, absent one, the session the
        access token names via ``rtid``), or every session. Returns how many
        sessions were revoked — 0 means nothing matched."""
        user = await self.users.get_by_id_global(user_id)
        if all_devices:
            revoked = await self.tokens.revoke_all_for_user(user_id)
            if user is not None:
                await self._revoke_access_tokens(user)
                self._audit(user, "auth.logout", "Signed out of all devices", meta={"sessions": revoked})
            return revoked
        stored: RefreshToken | None = None
        if raw_refresh:
            stored = await self.tokens.get_active_by_hash(security.hash_refresh_token(raw_refresh))
        elif session_id is not None:
            stored = await self.tokens.get_for_user(user_id, session_id)
        if stored is None or stored.user_id != user_id or stored.revoked_at is not None:
            return 0
        stored.revoked_at = datetime.now(UTC)
        stored.ip_address = None  # P-14: no login-location history after revocation
        stored.user_agent = None
        if user is not None:
            self._audit(user, "auth.logout", "Signed out", meta={"session_id": str(stored.id)})
        return 1

    # ─── Session / device management ────────────────────────────────
    async def list_sessions(self, user_id: uuid.UUID) -> list[RefreshToken]:
        return await self.tokens.list_active_for_user(user_id)

    async def revoke_session(self, user_id: uuid.UUID, session_id: uuid.UUID) -> None:
        token = await self.tokens.get_for_user(user_id, session_id)
        if token is None:
            raise NotFoundError("Session not found.")
        if token.revoked_at is None:
            token.revoked_at = datetime.now(UTC)
            token.ip_address = None  # P-14: no login-location history after revocation
            token.user_agent = None
            user = await self.users.get_by_id_global(user_id)
            if user is not None:
                self._audit(
                    user, "auth.session_revoked", "Revoked a signed-in device",
                    meta={"session_id": str(session_id), "device": token.device_label},
                )

    async def revoke_other_sessions(
        self, user_id: uuid.UUID, keep_id: uuid.UUID | None
    ) -> int:
        count = await self.tokens.revoke_others_for_user(user_id, keep_id)
        user = await self.users.get_by_id_global(user_id)
        if user is not None and count:
            self._audit(user, "auth.sessions_revoked_others", "Signed out of other devices", meta={"sessions": count})
        return count

    # ─── MFA (TOTP) ─────────────────────────────────────────────────
    async def mfa_enroll(self, user: User) -> MfaEnrollResponse:
        """Start (or restart) enrolment. The new secret stays *pending* until
        ``mfa_enable`` proves the authenticator works, so an enabled account is
        never left with a secret the user has not set up. Any previous backup
        codes are discarded now (audit A-18)."""
        secret = pyotp.random_base32()
        user.mfa_pending_secret = secret  # encrypted at rest via EncryptedString
        await self.backup_codes.delete_all_for_user(user.id)
        uri = pyotp.TOTP(secret).provisioning_uri(
            name=user.email or user.phone or str(user.id), issuer_name=settings.MFA_ISSUER
        )
        self._audit(user, "auth.mfa_enrolled", "Started MFA enrolment")
        return MfaEnrollResponse(secret=secret, otpauth_uri=uri)

    async def mfa_enable(self, user: User, code: str) -> MfaEnableResponse:
        secret = user.mfa_pending_secret
        if not secret:
            raise ConflictError("Start MFA enrolment before enabling it.")
        if not pyotp.TOTP(secret).verify(code.strip(), valid_window=1):
            raise AuthenticationError("Invalid MFA code.")
        user.mfa_secret = secret
        user.mfa_pending_secret = None
        user.mfa_enabled = True

        await self.backup_codes.delete_all_for_user(user.id)
        raw_codes = [security.generate_numeric_otp(8) for _ in range(_BACKUP_CODE_COUNT)]
        for raw in raw_codes:
            self.backup_codes.add(
                MfaBackupCode(
                    tenant_id=user.tenant_id,
                    user_id=user.id,
                    code_hash=security.hash_backup_code(raw),
                )
            )
        log.info("mfa_enabled", user_id=str(user.id))
        self._audit(user, "auth.mfa_enabled", "Enabled MFA (TOTP)")
        return MfaEnableResponse(mfa_enabled=True, backup_codes=raw_codes)

    async def mfa_disable(self, user: User, *, password: str, code: str) -> None:
        """Both factors are required to turn the second one off (audit A-18)."""
        if not user.hashed_password or not await security.verify_password_async(password, user.hashed_password):
            raise AuthenticationError("Current password is incorrect.")
        if not user.mfa_enabled:
            raise ConflictError("MFA is not enabled.")
        if not await self._verify_mfa(user, code):
            raise AuthenticationError("Invalid MFA code.")
        user.mfa_enabled = False
        user.mfa_secret = None
        user.mfa_pending_secret = None
        await self.backup_codes.delete_all_for_user(user.id)
        self._audit(user, "auth.mfa_disabled", "Disabled MFA")

    async def _verify_mfa(self, user: User, code: str) -> bool:
        code = code.strip().replace(" ", "")
        if user.mfa_secret and pyotp.TOTP(user.mfa_secret).verify(code, valid_window=1):
            return True
        # Fall back to single-use backup codes.
        target = security.hash_backup_code(code)
        for backup in await self.backup_codes.list_unused_for_user(user.id):
            if security.constant_time_compare(backup.code_hash, target):
                backup.used_at = datetime.now(UTC)
                return True
        return False

    # ─── Password change ────────────────────────────────────────────
    async def change_password(self, user: User, data: ChangePasswordRequest) -> None:
        if not user.hashed_password or not await security.verify_password_async(
            data.current_password, user.hashed_password
        ):
            raise AuthenticationError("Current password is incorrect.")
        if await security.verify_password_async(data.new_password, user.hashed_password):
            raise ValidationError("The new password must differ from the current one.")
        user.hashed_password = await security.hash_password_async(data.new_password)
        user.password_must_change = False
        # Force re-auth everywhere after a credential change.
        await self.tokens.revoke_all_for_user(user.id)
        await self.reset_tokens.invalidate_for_user(user.id)
        await self._revoke_access_tokens(user)
        log.info("password_changed", user_id=str(user.id))
        self._audit(user, "auth.password_changed", "Changed password (all sessions signed out)")

    # ─── Password reset / invitation (audit A-24) ───────────────────
    async def issue_password_token(
        self, user: User, *, purpose: TokenPurpose, created_by: uuid.UUID | None = None
    ) -> str:
        """Create a single-use token; returns the raw value (the DB stores the hash)."""
        await self.reset_tokens.invalidate_for_user(user.id)
        raw = security.generate_url_safe_token(32)
        lifetime = (
            timedelta(days=settings.INVITE_TOKEN_EXPIRE_DAYS)
            if purpose == TokenPurpose.INVITE
            else timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES)
        )
        self.reset_tokens.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=security.hash_link_token(raw),
                purpose=purpose,
                expires_at=datetime.now(UTC) + lifetime,
                created_by=created_by,
            )
        )
        await self.session.flush()
        return raw

    @staticmethod
    def password_token_url(raw: str, *, purpose: TokenPurpose) -> str:
        suffix = "?invite=1" if purpose == TokenPurpose.INVITE else ""
        return _app_link(f"/auth/reset/{raw}{suffix}")

    async def request_password_reset(self, email: str, *, ip: str | None = None) -> None:
        """Always succeeds from the caller's point of view (no account enumeration)."""
        candidates = await self.users.find_by_email_global(email)
        user = candidates[0] if candidates else None
        if user is None or not user.is_active:
            log.info("password_reset_requested_unknown")
            return
        raw = await self.issue_password_token(user, purpose=TokenPurpose.RESET)
        self._audit(user, "auth.password_reset_requested", "Requested a password reset", meta={"ip": ip})
        await self._send_email(
            to_email=user.email,
            to_name=user.full_name,
            subject="Reset your VidhiSangh password",
            body=(
                f"Hello {user.full_name},\n\nSomeone asked to reset the password for this "
                f"account. If that was you, open the link below within "
                f"{settings.PASSWORD_RESET_EXPIRE_MINUTES} minutes. If not, ignore this email — "
                f"your password has not changed.\n"
            ),
            link=self.password_token_url(raw, purpose=TokenPurpose.RESET),
        )

    async def reset_password(self, raw_token: str, new_password: str, *, ip: str | None = None) -> User:
        row = await self.reset_tokens.get_by_hash(security.hash_link_token(raw_token))
        if row is None or row.used_at is not None:
            raise NotFoundError("This link is invalid or has already been used.")
        if _as_utc(row.expires_at) < datetime.now(UTC):
            raise ValidationError("This link has expired. Please request a new one.")
        user = await self.users.get_by_id_global(row.user_id)
        if user is None or not user.is_active:
            raise NotFoundError("This link is invalid or has already been used.")
        row.used_at = datetime.now(UTC)
        user.hashed_password = await security.hash_password_async(new_password)
        user.password_must_change = False
        user.failed_login_count = 0
        user.locked_until = None
        if row.purpose == TokenPurpose.INVITE:
            # The link reached the mailbox the admin invited, which verifies it.
            user.is_email_verified = True
        await self.tokens.revoke_all_for_user(user.id)
        await self.reset_tokens.invalidate_for_user(user.id)
        await self._revoke_access_tokens(user)
        if row.purpose == TokenPurpose.INVITE:
            self._audit(user, "auth.invite_accepted", "Accepted invitation and set a password", meta={"ip": ip})
        else:
            self._audit(
                user, "auth.password_reset",
                "Password reset via emailed link (all sessions signed out)", meta={"ip": ip},
            )
        return user
