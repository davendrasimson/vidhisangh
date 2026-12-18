/** API contracts mirrored from the backend identity module. */

export interface TokenPair {
  access_token: string;
  /** Null once the API stops echoing it: the refresh token lives in an HttpOnly cookie. */
  refresh_token: string | null;
  token_type: 'bearer';
  expires_in: number;
  /** True when this session may only call /auth/change-password (temporary password). */
  password_must_change?: boolean;
  /** True when this sign-in created the account (sign-up with Google). */
  new_account?: boolean;
}

export interface RegisterRequest {
  organisation_name?: string;
  practice_type?: 'individual' | 'firm';
  full_name: string;
  email?: string | null;
  phone?: string | null;
  phone_challenge_id?: string | null;
  phone_code?: string | null;
  password: string;
  accept_terms: boolean;
  add_sample_data?: boolean;
  device_id?: string | null;
  referral_code?: string | null;
  professional_role?: string | null;
  role_visibility?: RoleVisibility;
  city?: string | null;
  court?: string | null;
  /** From an invitation email's join link (?invite=); attributes the join to that invitation. */
  invite_token?: string | null;
  /** From a public counsel page's "Claim this page" (?claim=): links the page to the new member. */
  claim_page_id?: string | null;
}

export interface LoginRequest {
  email: string;
  password: string;
  tenant_slug?: string | null;
  mfa_code?: string | null;
  device_label?: string | null;
  device_id?: string | null;
}

export interface Role {
  id: string;
  code: string;
  name: string;
  is_system: boolean;
}

export interface RegistrationPending {
  verification_required: true;
  detail: string;
}

export interface PhoneOtpResponse {
  challenge_id: string;
  expires_in: number;
  detail: string;
}

export interface User {
  id: string;
  tenant_id: string;
  email: string | null;
  phone?: string | null;
  is_phone_verified?: boolean;
  full_name: string;
  display_name: string | null;
  avatar_url: string | null;
  is_active: boolean;
  is_email_verified: boolean;
  is_superuser: boolean;
  mfa_enabled: boolean;
  password_must_change?: boolean;
  terms_version: string | null;
  terms_accepted_at: string | null;
  last_login_at: string | null;
  roles: Role[];
}

export interface Tenant {
  id: string;
  name: string;
  slug: string;
  type: string;
  status: string;
  plan: string;
  region: string;
  created_at: string;
}

export interface SsoProvider {
  name: string;
  display_name: string;
}

export interface AuthSession {
  id: string;
  device_label: string | null;
  ip_address: string | null;
  user_agent: string | null;
  created_at: string;
  expires_at: string;
  is_current: boolean;
}

export interface OAuthAuthorize {
  authorize_url: string;
  state: string;
}

/** RFC-9457-style problem document returned by the API on errors. */
export interface ApiProblem {
  type: string;
  title: string;
  status: number;
  detail: string;
  instance?: string;
  request_id?: string;
  errors?: unknown;
}

/** POST /auth/whatsapp/login for a number with no account: finish with whatsappSignup. */
export interface WhatsAppSignupRequired {
  signup_required: true;
  signup_id: string;
  signup_token: string;
  expires_in: number;
}

export type RoleVisibility = 'everyone' | 'connections' | 'none';

export interface WhatsAppSignupRequest {
  signup_id: string;
  signup_token: string;
  full_name: string;
  email: string | null;
  accept_terms: true;
  professional_role: string;
  role_visibility: RoleVisibility;
}
