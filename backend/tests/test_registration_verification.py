"""Production-default contact verification and WhatsApp authentication contracts."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.channels import ChannelRegistry
from app.core.config import settings
from app.modules.identity.models import PhoneOtpChallenge, User
from app.modules.identity.registration_alerts import deliver_verification_next
from app.modules.notifications.models import NotificationChannel

API = "/api/v1/auth"


@pytest.fixture(autouse=True)
def require_verification(monkeypatch):
    monkeypatch.setattr(settings, "REGISTRATION_REQUIRE_VERIFICATION", True)


@pytest.fixture
def whatsapp(monkeypatch):
    sent = []

    async def send(phone, code):
        sent.append((phone, code))

    monkeypatch.setattr("app.modules.identity.phone_otp.send_whatsapp_code", send)
    return sent


@pytest.fixture
def email_provider(monkeypatch):
    class Mail:
        name = "email"
        configured = True
        fail = False

        def __init__(self):
            self.sent = []

        async def send(self, message):
            if self.fail:
                raise OSError("temporary outage")
            self.sent.append(message)

    mail = Mail()
    monkeypatch.setattr(
        "app.modules.identity.registration_alerts.get_channels",
        lambda: ChannelRegistry({NotificationChannel.EMAIL: mail}),
    )
    return mail


def registration(password, **extra):
    return dict(
        full_name="Mobile Advocate",
        practice_type="individual",
        password=password,
        accept_terms=True,
        **extra,
    )


async def code_for(client, whatsapp, phone="+919876543210", purpose="register"):
    response = await client.post(
        f"{API}/whatsapp/request", json={"phone": phone, "purpose": purpose}
    )
    assert response.status_code == 200, response.text
    return response.json()["challenge_id"], whatsapp[-1][1]


async def test_email_signup_requires_single_use_link(
    client, session_factory, strong_password, email_provider
):
    data = registration(strong_password, email="verify-new@example.com")
    result = await client.post(f"{API}/register", json=data)
    assert result.status_code == 201, result.text
    # Soft gate (17 Dec 2026): the member walks in at once and can read, but nothing goes
    # out (post, comment, connect, follow, message, group) until the email link is opened.
    bearer = {"Authorization": f"Bearer {result.json()['access_token']}"}
    login = {"email": data["email"], "password": strong_password}
    assert (await client.post(f"{API}/login", json=login)).status_code == 200
    me = (await client.get(f"{API}/me", headers=bearer)).json()
    assert me["is_email_verified"] is False
    assert (await client.get("/api/v1/network/feed", headers=bearer)).status_code == 200
    blocked = await client.post("/api/v1/network/posts", headers=bearer, json={"content": "Hello all"})
    assert blocked.status_code == 403 and "Confirm your account" in blocked.text
    assert (await client.put(f"/api/v1/network/follow/{me['id']}", headers=bearer)).status_code == 403
    async with session_factory() as session:
        assert await deliver_verification_next(session)
        await session.commit()
    assert len(email_provider.sent) == 1
    # The link lasts 30 days (owner, 2 Nov 2026; was 48 hours) and the email says so.
    assert "This link expires in 30 days." in email_provider.sent[0].body
    async with session_factory() as session:
        pending = await session.scalar(select(User).where(User.email == data["email"]))
        expires = pending.email_verification_expires_at.replace(tzinfo=UTC)
        assert timedelta(days=29, hours=23) < expires - datetime.now(UTC) <= timedelta(days=30)
    token = email_provider.sent[0].link.rsplit("/", 1)[-1]
    response = await client.post(f"{API}/verify-email/{token}")
    assert response.status_code == 200
    assert "set-cookie" not in response.headers  # click validates; it does not silently log in
    # A second open (often an email security scanner got there first) still succeeds.
    again = await client.post(f"{API}/verify-email/{token}")
    assert again.status_code == 200 and "set-cookie" not in again.headers
    assert (await client.post(f"{API}/login", json=login)).status_code == 200
    posted = await client.post("/api/v1/network/posts", headers=bearer, json={"content": "Hello all"})
    assert posted.status_code == 201, posted.text
    assert (await client.post(f"{API}/verify-email/not-a-real-token")).status_code == 404


async def test_verification_delivery_retries_and_resend_invalidates_old_link(
    client,
    session_factory,
    strong_password,
    email_provider,
):
    await client.post(
        f"{API}/register", json=registration(strong_password, email="retry@example.com")
    )
    async with session_factory() as session:
        user = await session.scalar(select(User))
        old = user.email_verification_delivery_token
        email_provider.fail = True
        assert await deliver_verification_next(session)
        await session.commit()
        assert user.email_verification_attempts == 1
        assert user.email_verification_delivery_token == old
        assert not await deliver_verification_next(session)
    response = await client.post(
        f"{API}/resend-verification-public", json={"email": "retry@example.com"}
    )
    assert response.status_code == 202
    assert (await client.post(f"{API}/verify-email/{old}")).status_code == 404
    email_provider.fail = False
    async with session_factory() as session:
        assert await deliver_verification_next(session)
        await session.commit()
        assert not await deliver_verification_next(session)
    assert len(email_provider.sent) == 1


async def test_email_link_expiry(client, session_factory, strong_password):
    await client.post(
        f"{API}/register", json=registration(strong_password, email="expired@example.com")
    )
    async with session_factory() as session:
        user = await session.scalar(select(User))
        token = user.email_verification_delivery_token
        user.email_verification_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await session.commit()
    assert (await client.post(f"{API}/verify-email/{token}")).status_code == 422
    # Signing in still works (soft gate); publishing still waits for a working link.
    signed = await client.post(f"{API}/login", json={"email": "expired@example.com", "password": strong_password})
    assert signed.status_code == 200
    bearer = {"Authorization": f"Bearer {signed.json()['access_token']}"}
    assert (await client.post("/api/v1/network/posts", headers=bearer, json={"content": "x"})).status_code == 403


async def test_mobile_signup_and_passwordless_login(
    client, session_factory, strong_password, whatsapp
):
    challenge, code = await code_for(client, whatsapp, phone="9876543210")
    response = await client.post(
        f"{API}/register",
        json=registration(
            strong_password,
            phone="+91 9876543210",
            phone_challenge_id=challenge,
            phone_code=code,
            add_sample_data=True,
        ),
    )
    assert response.status_code == 201, response.text
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    me = await client.get(f"{API}/me", headers=headers)
    assert me.status_code == 200, me.text
    assert me.json()["email"] is None
    assert me.json()["phone"] == "+919876543210"
    assert me.json()["is_phone_verified"] is True
    for path in ["/api/v1/sample-data", "/api/v1/tenants/users", "/api/v1/rates/cards"]:
        # Both identity projection and sample workspace must accept no email.
        result = await client.get(path, headers=headers)
        assert result.status_code == 200, result.text
    challenge, code = await code_for(client, whatsapp, purpose="login")
    response = await client.post(
        f"{API}/whatsapp/login", json={"challenge_id": challenge, "code": code}
    )
    assert response.status_code == 200, response.text
    assert (
        await client.post(f"{API}/whatsapp/login", json={"challenge_id": challenge, "code": code})
    ).status_code == 401
    async with session_factory() as session:
        rows = (await session.scalars(select(PhoneOtpChallenge))).all()
        assert all(row.code_hash != code and len(row.code_hash) == 64 for row in rows)


async def test_whatsapp_verified_signup_signs_in_without_email_link(
    client, session_factory, strong_password, whatsapp, email_provider
):
    challenge, code = await code_for(client, whatsapp)
    response = await client.post(
        f"{API}/register",
        json=registration(
            strong_password,
            email="both@example.com",
            phone="+919876543210",
            phone_challenge_id=challenge,
            phone_code=code,
        ),
    )
    assert response.status_code == 201, response.text
    assert response.json()["access_token"]
    # Password and WhatsApp sign-in both work before the email link is opened.
    login = await client.post(
        f"{API}/login", json={"email": "both@example.com", "password": strong_password}
    )
    assert login.status_code == 200, login.text
    challenge, code = await code_for(client, whatsapp, purpose="login")
    assert (
        await client.post(f"{API}/whatsapp/login", json={"challenge_id": challenge, "code": code})
    ).status_code == 200
    # The email itself is still unverified until its link is opened.
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.email == "both@example.com"))
        assert user.is_phone_verified and not user.is_email_verified


async def test_contact_required_and_phone_cannot_be_claimed_without_code(client, strong_password):
    for extra in ({}, {"email": "", "phone": ""}, {"phone": "+919876543210"}):
        response = await client.post(f"{API}/register", json=registration(strong_password, **extra))
        assert response.status_code == 422


async def test_wrong_codes_are_bounded_and_persisted(
    client, session_factory, strong_password, whatsapp
):
    challenge, code = await code_for(client, whatsapp)
    wrong = "000000" if code != "000000" else "111111"
    data = registration(
        strong_password, phone="+919876543210", phone_challenge_id=challenge, phone_code=wrong
    )
    for _ in range(5):
        assert (await client.post(f"{API}/register", json=data)).status_code == 401
    data["phone_code"] = code
    assert (await client.post(f"{API}/register", json=data)).status_code == 401
    async with session_factory() as session:
        row = await session.scalar(select(PhoneOtpChallenge))
        assert row.attempts == 5 and row.consumed
        assert await session.scalar(select(User)) is None


async def test_phone_code_binding_resend_and_expiry(
    client, session_factory, strong_password, whatsapp
):
    first, old_code = await code_for(client, whatsapp)
    second, code = await code_for(client, whatsapp)
    data = registration(
        strong_password, phone="+919876543210", phone_challenge_id=first, phone_code=old_code
    )
    assert (await client.post(f"{API}/register", json=data)).status_code == 401
    data.update(phone="+919876543211", phone_challenge_id=second, phone_code=code)
    assert (await client.post(f"{API}/register", json=data)).status_code == 401
    data["phone"] = "+919876543210"
    async with session_factory() as session:
        rows = (await session.scalars(select(PhoneOtpChallenge))).all()
        for row in rows:
            row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await session.commit()
    assert (await client.post(f"{API}/register", json=data)).status_code == 401


async def test_unknown_mobile_on_sign_in_gets_a_code_that_starts_signup(client, whatsapp):
    """Many new users tap "Sign in with WhatsApp"; they get a real code and a sign-up form."""
    known_shape = await client.post(f"{API}/whatsapp/request", json={"phone": "+919876543210", "purpose": "login"})
    assert known_shape.status_code == 200
    assert len(whatsapp) == 1 and whatsapp[0][0] == "+919876543210"
    challenge = known_shape.json()["challenge_id"]
    wrong = await client.post(f"{API}/whatsapp/login", json={"challenge_id": challenge, "code": "000000" if whatsapp[0][1] != "000000" else "111111"})
    assert wrong.status_code == 401
    verified = await client.post(f"{API}/whatsapp/login", json={"challenge_id": challenge, "code": whatsapp[0][1]})
    assert verified.status_code == 200, verified.text
    body = verified.json()
    assert body["signup_required"] is True and body["signup_id"] and len(body["signup_token"]) >= 20
    assert "access_token" not in body and "set-cookie" not in verified.headers


def signup_form(signup, **extra):
    return {"signup_id": signup["signup_id"], "signup_token": signup["signup_token"],
            "full_name": "  Meera   Nair ", "email": "meera@example.com", "accept_terms": True,
            "professional_role": "law_student", "role_visibility": "connections", **extra}


async def start_signup(client, whatsapp, phone="+919812345678"):
    challenge, code = await code_for(client, whatsapp, phone=phone, purpose="login")
    response = await client.post(f"{API}/whatsapp/login", json={"challenge_id": challenge, "code": code})
    assert response.json().get("signup_required") is True, response.text
    return response.json()


async def test_whatsapp_signup_creates_an_individual_account_and_signs_in(client, whatsapp, session_factory):
    from app.modules.profile.models import ProfessionalProfile
    from app.modules.tenancy.models import Tenant

    signup = await start_signup(client, whatsapp)
    for bad in ({"accept_terms": False}, {"professional_role": "astronaut"}, {"role_visibility": "friends"}, {"email": "not-an-email"}):
        assert (await client.post(f"{API}/whatsapp/signup", json=signup_form(signup, **bad))).status_code == 422, bad
    created = await client.post(f"{API}/whatsapp/signup", json=signup_form(signup))
    assert created.status_code == 201, created.text
    headers = {"Authorization": f"Bearer {created.json()['access_token']}"}
    me = (await client.get(f"{API}/me", headers=headers)).json()
    assert me["full_name"] == "Meera Nair" and me["email"] == "meera@example.com"
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.email == "meera@example.com"))
        assert user.phone == "+919812345678" and user.is_phone_verified and user.terms_accepted_at
        tenant = await session.get(Tenant, user.tenant_id)
        assert tenant.type == "individual" and tenant.name == "Meera Nair"
        profile = await session.scalar(select(ProfessionalProfile).where(ProfessionalProfile.user_id == user.id))
        assert profile.professional_role == "law_student" and profile.visibility_settings == {"professional": "connections"}
    # The pass is single-use, and the number now signs in normally.
    assert (await client.post(f"{API}/whatsapp/signup", json=signup_form(signup, email="other@example.com"))).status_code == 401
    challenge, code = await code_for(client, whatsapp, phone="+919812345678", purpose="login")
    login = await client.post(f"{API}/whatsapp/login", json={"challenge_id": challenge, "code": code})
    assert login.status_code == 200 and "access_token" in login.json()


async def test_whatsapp_signup_with_a_taken_email_can_be_corrected(client, whatsapp, strong_password, email_provider):
    await client.post(f"{API}/register", json=registration(strong_password, email="taken@example.com"))
    signup = await start_signup(client, whatsapp, phone="+919811112222")
    taken = await client.post(f"{API}/whatsapp/signup", json=signup_form(signup, email="taken@example.com"))
    assert taken.status_code == 409
    fixed = await client.post(f"{API}/whatsapp/signup", json=signup_form(signup, email="fresh@example.com"))
    assert fixed.status_code == 201, fixed.text


async def test_whatsapp_signup_without_email(client, whatsapp, session_factory):
    """The short sign-up: number, code, name and role. Email can be added later."""
    from app.modules.profile.models import ProfessionalProfile

    signup = await start_signup(client, whatsapp, phone="+919833334444")
    created = await client.post(f"{API}/whatsapp/signup", json=signup_form(signup, email="  ", professional_role="advocate"))
    assert created.status_code == 201, created.text
    me = (await client.get(f"{API}/me", headers={"Authorization": f"Bearer {created.json()['access_token']}"})).json()
    assert me["email"] is None and me["full_name"] == "Meera Nair"
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.phone == "+919833334444"))
        assert user.is_phone_verified and user.email is None
        profile = await session.scalar(select(ProfessionalProfile).where(ProfessionalProfile.user_id == user.id))
        assert profile.professional_role == "advocate"


async def test_email_signup_records_the_job_profile(client, strong_password, session_factory):
    from app.modules.profile.models import ProfessionalProfile

    bad = await client.post(f"{API}/register", json=registration(strong_password, email="role@example.com", professional_role="astronaut"))
    assert bad.status_code == 422
    ok = await client.post(f"{API}/register", json=registration(
        strong_password, email="role@example.com", professional_role="law_student", role_visibility="connections"))
    assert ok.status_code == 201, ok.text
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.email == "role@example.com"))
        profile = await session.scalar(select(ProfessionalProfile).where(ProfessionalProfile.user_id == user.id))
        assert profile.professional_role == "law_student"
        assert profile.visibility_settings == {"professional": "connections"}


async def test_whatsapp_outage_creates_no_challenge(client, session_factory, monkeypatch):
    from app.core.exceptions import ServiceUnavailableError

    async def unavailable(phone, code):
        raise ServiceUnavailableError("unavailable")

    monkeypatch.setattr("app.modules.identity.phone_otp.send_whatsapp_code", unavailable)
    response = await client.post(
        f"{API}/whatsapp/request", json={"phone": "+919876543210", "purpose": "register"}
    )
    assert response.status_code == 503
    async with session_factory() as session:
        assert await session.scalar(select(PhoneOtpChallenge)) is None


async def test_whatsapp_login_preserves_mfa(client, session_factory, strong_password, whatsapp):
    import pyotp

    challenge, code = await code_for(client, whatsapp)
    registered = await client.post(
        f"{API}/register",
        json=registration(
            strong_password,
            phone="+919876543210",
            phone_challenge_id=challenge,
            phone_code=code,
        ),
    )
    assert registered.status_code == 201
    secret = pyotp.random_base32()
    async with session_factory() as session:
        user = await session.scalar(select(User))
        user.mfa_enabled = True
        user.mfa_secret = secret
        await session.commit()
    challenge, code = await code_for(client, whatsapp, purpose="login")
    body = {"challenge_id": challenge, "code": code}
    response = await client.post(f"{API}/whatsapp/login", json=body)
    assert response.status_code == 401
    assert response.json()["title"] == "mfa_required"
    body["mfa_code"] = pyotp.TOTP(secret).now()
    assert (await client.post(f"{API}/whatsapp/login", json=body)).status_code == 200


async def test_whatsapp_disabled_user_cannot_use_previously_sent_code(
    client,
    session_factory,
    strong_password,
    whatsapp,
):
    challenge, code = await code_for(client, whatsapp)
    await client.post(
        f"{API}/register",
        json=registration(
            strong_password,
            phone="+919876543210",
            phone_challenge_id=challenge,
            phone_code=code,
        ),
    )
    challenge, code = await code_for(client, whatsapp, purpose="login")
    async with session_factory() as session:
        user = await session.scalar(select(User))
        user.is_active = False
        await session.commit()
    assert (
        await client.post(f"{API}/whatsapp/login", json={"challenge_id": challenge, "code": code})
    ).status_code == 401


async def test_whatsapp_phone_throttle_is_normalized_and_fails_closed(
    client, whatsapp, monkeypatch
):
    monkeypatch.setattr(settings, "RATE_LIMITING_ENABLED", True)
    first = await client.post(
        f"{API}/whatsapp/request", json={"phone": "9876543210", "purpose": "register"}
    )
    assert first.status_code == 200
    second = await client.post(
        f"{API}/whatsapp/request", json={"phone": "+91 9876543210", "purpose": "register"}
    )
    assert second.status_code == 429
    assert len(whatsapp) == 1

    def unavailable():
        raise OSError("cache unavailable")

    monkeypatch.setattr("app.core.ratelimit.get_redis", unavailable)
    third = await client.post(
        f"{API}/whatsapp/request", json={"phone": "+919876543211", "purpose": "register"}
    )
    assert third.status_code == 503
    assert len(whatsapp) == 1


async def test_invited_member_who_keeps_the_invited_address_is_verified_at_once(
    client, session_factory, strong_password, email_provider
):
    """The invitation went to this address and its link was followed: no second link to click.
    Another address typed into the prefilled form still gets the usual verification email."""
    from app.modules.outreach.models import OutreachContact, OutreachStatus

    async with session_factory() as session:
        session.add(OutreachContact(email="asha@alld.example.net", name="Asha", source="test list", city="Prayagraj",
                                    court="Allahabad High Court", status=OutreachStatus.SENT, token="invite-asha",
                                    sent_at=datetime.now(UTC)))
        session.add(OutreachContact(email="bharat@alld.example.net", name="Bharat", source="test list",
                                    status=OutreachStatus.SENT, token="invite-bharat", sent_at=datetime.now(UTC)))
        await session.commit()

    r = await client.post(f"{API}/register", json=registration(
        strong_password, email="asha@alld.example.net", invite_token="invite-asha", professional_role="advocate"))
    assert r.status_code == 201, r.text
    bearer = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert (await client.get(f"{API}/me", headers=bearer)).json()["is_email_verified"] is True
    assert (await client.post("/api/v1/network/posts", headers=bearer, json={"content": "Namaste"})).status_code == 201
    async with session_factory() as session:
        assert not await deliver_verification_next(session)  # nothing queued for Asha
    assert email_provider.sent == []

    r = await client.post(f"{API}/register", json=registration(
        strong_password, email="bharat.personal@example.net", invite_token="invite-bharat"))
    assert r.status_code == 201, r.text
    bearer = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert (await client.get(f"{API}/me", headers=bearer)).json()["is_email_verified"] is False
    async with session_factory() as session:
        assert await deliver_verification_next(session)
        await session.commit()
    assert [m.to_email for m in email_provider.sent] == ["bharat.personal@example.net"]
    assert email_provider.sent[0].html and "Verify my email" in email_provider.sent[0].html


async def test_unconfirmed_members_get_two_finish_setting_up_reminders(
    client, session_factory, strong_password, email_provider, monkeypatch
):
    from app.modules.identity import registration_alerts
    from app.modules.identity.registration_alerts import deliver_reminder_next

    for who in ("one", "two"):
        assert (await client.post(f"{API}/register", json=registration(strong_password, email=f"{who}@example.net"))).status_code == 201
    async with session_factory() as session:  # the sign-up emails go out
        while await deliver_verification_next(session):
            pass
        await session.commit()
    assert len(email_provider.sent) == 2
    assert all(m.subject == "Verify your VidhiSangh email address" for m in email_provider.sent)

    async with session_factory() as session:
        assert not await deliver_reminder_next(session)  # too soon: a day must pass
        for u in (await session.scalars(select(User))).all():
            u.created_at = datetime.now(UTC) - timedelta(hours=25)
        await session.commit()
    async with session_factory() as session:
        assert await deliver_reminder_next(session)
        assert not await deliver_reminder_next(session)  # paced: one every few minutes
        await session.commit()
    monkeypatch.setattr(registration_alerts, "REMINDER_PACE", timedelta(0))
    async with session_factory() as session:
        assert await deliver_reminder_next(session)
        assert not await deliver_reminder_next(session)  # both reminded once; the second is 3 days in
        await session.commit()
    async with session_factory() as session:
        while await deliver_verification_next(session):
            pass
        await session.commit()
    reminders = email_provider.sent[2:]
    assert sorted(m.to_email for m in reminders) == ["one@example.net", "two@example.net"]
    assert all(m.subject == "Finish setting up your VidhiSangh account" for m in reminders)
    assert "Sign in: " in reminders[0].body and "This link expires in 30 days." in reminders[0].body
    # The old link was replaced by the reminder's fresh one.
    token = reminders[0].link.rsplit("/", 1)[-1]
    assert (await client.post(f"{API}/verify-email/{token}")).status_code == 200

    async with session_factory() as session:
        for u in (await session.scalars(select(User))).all():
            u.created_at = datetime.now(UTC) - timedelta(hours=80)
            u.email_verification_reminded_at = datetime.now(UTC) - timedelta(hours=50)
        await session.commit()
    async with session_factory() as session:
        assert await deliver_reminder_next(session)  # only the still-unconfirmed member
        assert not await deliver_reminder_next(session)
        await session.commit()
    async with session_factory() as session:
        while await deliver_verification_next(session):
            pass
        await session.commit()
        second = await session.scalar(select(User).where(User.email_verification_reminders == 2))
        assert second is not None and not second.is_email_verified
    assert len(email_provider.sent) == 5
    async with session_factory() as session:
        for u in (await session.scalars(select(User))).all():
            u.email_verification_reminded_at = datetime.now(UTC) - timedelta(days=30)
        await session.commit()
    async with session_factory() as session:
        assert not await deliver_reminder_next(session)  # the last one waits until 10 days after sign-up
        for u in (await session.scalars(select(User))).all():
            u.created_at = datetime.now(UTC) - timedelta(days=11)
        await session.commit()
    async with session_factory() as session:
        assert await deliver_reminder_next(session)
        assert not await deliver_reminder_next(session)
        await session.commit()
    async with session_factory() as session:
        while await deliver_verification_next(session):
            pass
        await session.commit()
    last = email_provider.sent[-1]
    assert len(email_provider.sent) == 6
    assert last.subject == "Your VidhiSangh account is waiting for you"
    assert "Use WhatsApp instead" in last.body and "This is the last reminder" in last.body
    async with session_factory() as session:
        for u in (await session.scalars(select(User))).all():
            u.email_verification_reminded_at = datetime.now(UTC) - timedelta(days=30)
        await session.commit()
    async with session_factory() as session:
        assert not await deliver_reminder_next(session)  # never a fourth


async def test_last_reminder_skips_accounts_older_than_60_days(client, session_factory, strong_password, monkeypatch):
    from app.modules.identity import registration_alerts
    from app.modules.identity.registration_alerts import deliver_reminder_next

    monkeypatch.setattr(registration_alerts, "REMINDER_PACE", timedelta(0))
    assert (await client.post(f"{API}/register", json=registration(strong_password, email="old@example.net"))).status_code == 201
    async with session_factory() as session:
        u = await session.scalar(select(User).where(User.email == "old@example.net"))
        u.created_at = datetime.now(UTC) - timedelta(days=61)
        u.email_verification_reminders = 2
        u.email_verification_reminded_at = datetime.now(UTC) - timedelta(days=58)
        await session.commit()
    async with session_factory() as session:
        assert not await deliver_reminder_next(session)


async def test_publishing_gate_points_to_whatsapp(client, session_factory, strong_password):
    r = await client.post(f"{API}/register", json=registration(strong_password, email="gate@example.net"))
    token = r.json()["access_token"]
    resp = await client.post("/api/v1/network/posts", json={"content": "Hello"}, headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403
    assert "Use WhatsApp instead" in resp.text
