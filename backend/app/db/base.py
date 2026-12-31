"""Model registry — imports every ORM model so Alembic autogenerate and
``Base.metadata`` see the complete schema. Import this module (not individual
model modules) wherever the full metadata is required.
"""

from __future__ import annotations

# ruff: noqa: F401  (re-exports for metadata discovery)
from app.db.base_class import Base
from app.modules.apikeys.models import ApiKey
from app.modules.audit.models import AuditEvent
from app.modules.billing.models import Invoice, InvoiceLineItem
from app.modules.calendar.models import CalendarEvent
from app.modules.crm.models import Lead, LeadActivity
from app.modules.documents.models import (
    Document,
    DocumentFolder,
    DocumentVersion,
)
from app.modules.drafting.models import Draft, DraftTemplate, DraftVersion
from app.modules.clients.models import Client, ClientKycRequest
from app.modules.featureflags.models import FeatureFlag
from app.modules.groups.models import (
    Group,
    GroupMembership,
    GroupPost,
    GroupPostBookmark,
    GroupPostComment,
    GroupPostLike,
)
from app.modules.identity.models import (
    MfaBackupCode,
    OAuthIdentity,
    OAuthState,
    PasswordResetToken,
    Permission,
    PhoneOtpChallenge,
    RefreshToken,
    RegistrationAlert,
    Role,
    TrustedDevice,
    User,
    WebAuthnChallenge,
    WebAuthnCredential,
    role_permissions,
    user_roles,
)
from app.modules.knowledge.models import KnowledgeItem
from app.modules.marketplace.models import Listing, ListingResponse
from app.modules.matters.models import (
    Hearing,
    Matter,
    MatterAdvocate,
    MatterAuthority,
    MatterFeeArrangement,
    MatterFeeEvent,
    MatterFeeMilestone,
    MatterNote,
    MatterParty,
    MatterTask,
    MatterTeamMember,
    MatterCustomSection,
    MatterCustomField,
    MatterCustomValue,
)
from app.modules.rates.models import CounselRate
from app.modules.messaging.models import (
    Conversation,
    ConversationParticipant,
    Message,
)
from app.modules.network.models import (
    Comment,
    Connection,
    Follow,
    NetworkIdentity,
    OfficialPost,
    Post,
    PostBookmark,
    PostImage,
    PostMention,
    PostReaction,
    UserBlock,
)
from app.modules.funnel.models import FunnelDaily
from app.modules.news.models import NewsItem
from app.modules.outreach.models import OutreachContact, OutreachFollowUp, OutreachSettings, OutreachSuppression
from app.modules.referrals.models import Referral, ReferralCode
from app.modules.notifications.models import (
    BoardDigestSend,
    HearingReminderSend,
    MemberAnnouncementSend,
    WhatsAppCampaignSend,
    WhatsAppUpdatesConsent,
    Notification,
    NotificationDelivery,
    NotificationPreference,
    PushDevice,
)
from app.modules.payments.models import Payment
from app.modules.privacy.models import ClientConsentEvent, PrivacyRequest
from app.modules.portal.models import (
    PortalAccess,
    PortalApproval,
    PortalDocument,
    PortalUpdate,
)
from app.modules.brief.models import DailyBriefEmail, DailyBriefEmailPreference, DailyBriefSend, DailyItemReaction, DailyQuizAnswer
from app.modules.course.models import CourseAnswer, CourseEnrolment, CourseReminderSend
from app.modules.courts.models import CourtCauseList
from app.modules.research.daily_models import DailyOrder, DailyOrderEmail, DailyOrderSubscription
from app.modules.research.models import CaseCitation, Judgment, JudgmentAlias
from app.modules.support.models import PlatformAdminAction, SupportTicket, SupportTicketMessage
from app.modules.counsel.models import CounselPage, CounselRequest
from app.modules.signing.models import SignatureEnvelope, SignatureEvent, SignatureStep
from app.modules.profile.models import (
    BarVerificationRequest,
    Endorsement,
    ProfessionalProfile,
    Recommendation,
)
from app.modules.tenancy.models import Tenant
from app.modules.webhooks.models import WebhookDelivery, WebhookEndpoint

__all__ = [
    "Base",
    "Referral",
    "ReferralCode",
    "Tenant",
    "User",
    "Role",
    "Permission",
    "PhoneOtpChallenge",
    "RefreshToken",
    "RegistrationAlert",
    "MfaBackupCode",
    "TrustedDevice",
    "OAuthState",
    "OAuthIdentity",
    "PasswordResetToken",
    "WebAuthnCredential",
    "WebAuthnChallenge",
    "ProfessionalProfile",
    "Endorsement",
    "Recommendation",
    "BarVerificationRequest",
    "NetworkIdentity",
    "OfficialPost",
    "FunnelDaily",
    "Connection",
    "Follow",
    "OutreachContact",
    "UserBlock",
    "OutreachFollowUp",
    "OutreachSettings",
    "OutreachSuppression",
    "Post",
    "PostImage",
    "PostReaction",
    "Comment",
    "PostBookmark",
    "PostMention",
    "Group",
    "GroupMembership",
    "GroupPost",
    "GroupPostLike",
    "GroupPostBookmark",
    "GroupPostComment",
    "Conversation",
    "ConversationParticipant",
    "Message",
    "Notification",
    "NotificationPreference",
    "NotificationDelivery",
    "HearingReminderSend",
    "BoardDigestSend",
    "MemberAnnouncementSend",
    "WhatsAppCampaignSend",
    "WhatsAppUpdatesConsent",
    "PushDevice",
    "Matter",
    "MatterAdvocate",
    "MatterAuthority",
    "MatterParty",
    "Hearing",
    "MatterTask",
    "MatterNote",
    "MatterTeamMember",
    "MatterFeeArrangement",
    "MatterFeeMilestone",
    "MatterFeeEvent",
    "MatterCustomSection",
    "MatterCustomField",
    "MatterCustomValue",
    "CounselRate",
    "DocumentFolder",
    "Document",
    "DocumentVersion",
    "Draft",
    "DraftTemplate",
    "DraftVersion",
    "Client",
    "ClientKycRequest",
    "ClientConsentEvent",
    "PrivacyRequest",
    "PortalAccess",
    "PortalUpdate",
    "PortalApproval",
    "PortalDocument",
    "CalendarEvent",
    "Judgment",
    "CaseCitation",
    "JudgmentAlias",
    "NewsItem",
    "Payment",
    "Lead",
    "LeadActivity",
    "Invoice",
    "InvoiceLineItem",
    "KnowledgeItem",
    "Listing",
    "ListingResponse",
    "FeatureFlag",
    "AuditEvent",
    "WebhookEndpoint",
    "WebhookDelivery",
    "ApiKey",
    "SupportTicket",
    "SupportTicketMessage",
    "CounselPage",
    "CounselRequest",
    "PlatformAdminAction",
    "SignatureEnvelope",
    "SignatureStep",
    "SignatureEvent",
    "role_permissions",
    "user_roles",
    "CourseAnswer",
    "CourseEnrolment",
    "CourseReminderSend",
]
