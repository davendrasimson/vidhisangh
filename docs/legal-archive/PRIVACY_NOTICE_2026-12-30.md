# VidhiSangh Privacy Notice

**Version 2026-12-30 · Published 30 December 2026**

This notice is given under section 5 of the Digital Personal Data Protection Act, 2023 ("DPDP Act"). It explains what personal data VidhiSangh collects, why, for how long, who else touches it, and how you exercise your rights. It is written in plain English; a Hindi translation is available on request from the Grievance Officer (s.5(3)).

VidhiSangh ("we") is operated by VidhiSangh, India. Contact details for privacy matters are in section 10.

**What changed in this version.** VidhiSangh is now only a professional network. Practice management, billing and legal research inside the app were retired on 30 December 2026. This notice no longer describes the processing of client and matter data for law firms, payments, hearing reminders or firm integrations, because we no longer do any of it. It now also explains what we hold about people who are not members (section 9).

---

## 1. Who we are to you

VidhiSangh is the professional network of India's legal fraternity: a profile, connections, posts, groups and messages.

| You are | We are | What that means |
|---|---|---|
| **A member**: an advocate, judicial officer, law teacher, student or other person with an account | **Data Fiduciary** | We decide why and how your account, profile and network data are processed. This notice is our notice to you. |
| **Not a member**, but invited by e-mail or named on a public legal page | **Data Fiduciary** | Section 9 explains what we hold, where it came from and how to have it removed. |

We no longer act as a Data Processor for law firms. Records left in a workspace from the retired practice features are only stored until they are deleted (section 4).

## 2. Personal data we collect (members)

| Category | Items | Source |
|---|---|---|
| Account | Name, e-mail, password (stored as an Argon2id hash), mobile number (optional), photo | You, at sign-up or later |
| Sign-up details | Professional role, city, court, and firm or organisation name if you give one | You, at sign-up |
| Professional profile | Headline, bio, bar enrolment number and council, years of experience, practice areas, courts, languages, education, publications, city, office address, website, LinkedIn, consultation fee | You |
| Network activity | Posts, photos, comments, reactions, bookmarks, connections and connection requests, follows, group memberships, messages you send, endorsements and recommendations you give, members you block, posts you report | You |
| Security | MFA secret (encrypted), backup-code hashes, passkey public keys, session records (device label, IP address, browser user-agent, timestamps), failed-login counters, security audit events | Generated as you use the service |
| Sign-in with Google | E-mail, name and Google's identifier for your account, only if you choose that option | Google |
| Sign-in with a WhatsApp code | Your mobile number and a one-time code, only if you choose that option | You |
| Mobile app | The app's push-notification token, only if you allow notifications | Your phone |
| Notifications | In-app notifications and a delivery log (channel, status; addresses are masked) | Generated |
| Preferences | Theme, accent colour, language, notification choices | You (theme is kept in your browser only) |
| Terms acceptance | Version of the Terms and this Notice you accepted, and when | You |
| Earlier practice records | Anything saved before 30 December 2026 in the retired practice features, including the sample workspace some accounts were given | You |

We do **not** collect biometric data (a passkey is checked on your own device; we receive only a public key), your location, or your phone's contacts. The app opens your camera or photo library only when you choose a picture to upload.

## 3. Why we process it (purposes) and the lawful basis

| Purpose | Basis under the DPDP Act |
|---|---|
| Creating and securing your account; signing you in; MFA; detecting attacks | Consent given at sign-up (s.6); and legitimate use, because it is necessary to provide what you asked for (s.7(a)) |
| Showing your profile, posts, comments and groups to other members, and delivering your messages | Consent / s.7(a). You choose the audience of each post (everyone on VidhiSangh, or your connections) |
| Listing you in the People directory and suggesting you to members of your court or city, and telling members in your city that a colleague has joined | Consent. **You can narrow the audience or opt out** in Settings → Privacy & data → "Directory listing" at any time. Judicial officers are not shown unless they choose an audience |
| Publishing a **public profile page** at vidhisangh.com/in/your-name, open to anyone and to search engines | Consent, given separately and only if you switch it on in Settings → Privacy & data → "Public profile page". It shows your name, photo, headline and the profile sections you set to "Everyone"; never your contact details. Withdraw by switching it off; the page is removed at once (search engines may take a few days to drop it) |
| Sending news from your network by **e-mail**: connection requests, and a morning digest of new posts from colleagues, requests waiting for you and people from your city who joined | Consent. Switch off in Settings → Notifications, or with the unsubscribe link in the digest |
| Sending **push notifications** to the mobile app | Consent, given through your phone's notification permission. We store the app's Firebase device token (Google Firebase Cloud Messaging delivers the message); it is deleted when you sign out or Firebase reports it invalid. Switch off in Settings → Notifications or in your phone's settings |
| Sending **product updates on WhatsApp** (new features, about once or twice a month) | Consent, given separately and only if you say yes on the Home screen or switch on Settings → Notifications → "Product updates on WhatsApp". Each yes or no is recorded with the date and this notice's version. Withdraw by switching it off; no further updates are sent |
| Acting on reports about posts, and keeping the network free of abuse | Legitimate use (s.7) and legal obligation |
| Security logging and the audit trail | Legal obligation and legitimate use (s.7). This is why audit entries are kept even after an account is erased |
| Responding to your rights requests and grievances | Legal obligation (s.11–13) |

We do not sell personal data, profile you for advertising, put trackers in the app or in the e-mails we send to members, or use your posts or messages to train models.

## 4. How long we keep it (retention)

| Data | Retention |
|---|---|
| Account and profile | Until you delete your account; then anonymised immediately |
| Posts, comments and messages | Until you delete them. If you delete your account without deleting them, they remain, shown as written by "Deleted user" |
| Photos in posts | A photo uploaded but never posted: 1 day. Photos of a deleted post: 30 days, then destroyed |
| Sessions (refresh tokens) | Deleted 30 days after expiry or revocation; the IP address and user-agent are removed as soon as the session is revoked |
| Sign-in state (Google sign-in, passkey challenges, WhatsApp codes) | Deleted within one day of expiry |
| Used MFA backup codes | Deleted on the next nightly run |
| Push-notification token | Until you sign out of the app or the token stops working |
| In-app notifications | 365 days |
| Notification delivery log | 90 days |
| Security audit log | Retained for the life of the workspace (legal obligation) |
| Earlier practice records | Until you delete them, your account or your workspace. Nothing new is added to them |
| A workspace after its deletion is requested | Disabled at once; everything erased 30 days later (grace period for the owner to change their mind or export) |
| Invitation contacts (people who are not members) | See section 9 |

The retention job runs nightly. The current periods are published at `/api/v1/privacy/notice`.

## 5. Your rights (s.11–s.14) and how to use them

| Right | How |
|---|---|
| **Access** (s.11): a copy of everything we hold about you | Settings → Privacy & data → *Download my data* (JSON) |
| **Correction and completion** (s.12) | Edit your profile and account directly; ask the Grievance Officer for anything you cannot edit |
| **Erasure** (s.12) | Settings → Privacy & data → *Delete my account* (password required). Your account is anonymised at once and your sessions revoked. If you are the only person in your workspace, the workspace is deleted with your account and erased after the grace period. If you are its only administrator but have colleagues in it, transfer that role first or delete the workspace instead. Audit entries naming you are retained under s.17(1)(a) |
| **Withdraw consent** (s.6(4)) | Switch off a notification, narrow or leave the directory, switch off your public profile page, or delete the account. Withdrawal is as easy as giving consent and does not affect processing done before it |
| **Grievance redressal** (s.13) | Write to the Grievance Officer (section 10). We acknowledge within 7 days and respond within 30 days |
| **Nominate** (s.14) | E-mail the Grievance Officer with the nominee's details; we will record them against your account |
| **Complain to the Board** | If you are not satisfied with our response, you may complain to the **Data Protection Board of India** (https://www.dpb.gov.in/) |

You have duties too (s.15): do not impersonate anyone, do not suppress material information when giving data for a legal purpose, and do not raise false or frivolous grievances.

## 6. Where your data is and who else processes it (s.16 transfers)

All production data is hosted on servers in **India (ap-south-1 / Mumbai region)**. We use the following sub-processors; each receives only what its purpose needs:

| Sub-processor | Purpose | Data shared |
|---|---|---|
| SMTP e-mail provider (the operator's configured provider) | E-mail to members: verification, password reset, connection requests, the morning digest | Name, e-mail address, message text |
| Google | Sign-in with Google, only when you choose it | E-mail, name, Google's account identifier |
| Google Firebase Cloud Messaging | Push notifications to the mobile app, only if you allow them (on iPhones Firebase passes the message to Apple's push service) | Device token, notification text |
| Meta Platforms (WhatsApp Business) | WhatsApp sign-in codes, and product updates if you agree to them | Mobile number, the code, or your first name in an update |
| Brevo (Sendinblue SAS) | Invitation e-mails to people not yet on VidhiSangh (section 9) | E-mail address, name, the listing it came from |
| Hosting provider (India) | Servers, database and file storage | All platform data, encrypted at rest |

We take no payments, so no payment provider receives your data. We will update this table before adding a sub-processor.

## 7. Children (s.9)

VidhiSangh accounts are for legal professionals and students aged 18 or over. We do not knowingly create accounts for children, we do no behavioural tracking or targeted advertising of anyone, and we run no processing likely to harm a child.

## 8. Cookies and local storage

We set **no cookies** and use **no analytics or advertising trackers**. Your browser's local storage holds your session tokens, your theme choice and unsent drafts so the app works between page loads; nothing in it is read by anyone else. Clearing site data signs you out.

## 9. If you are not a member

We hold a limited amount of data about some people who have no account.

- **Invitations.** We invite legal professionals to join by e-mail, using professional e-mail addresses that the person, a court, a bar body, a legal-services authority or a law faculty has published in a public professional listing. We keep the name, e-mail address, city, court and (if shown) mobile number from the listing, the name of the listing, and whether the invitation was delivered or opened. Every invitation names the listing it came from and carries a one-tap unsubscribe link. Once you unsubscribe, or an address bounces, we keep only an irreversible fingerprint of the address so that it is never written to again. To have your details erased, write to the Grievance Officer.
- **Advocates' pages.** For some courts we publish a page for each advocate named as counsel in that court's published orders and judgments: the name as recorded, how many such orders name it, and the latest of them. The page carries no fees, outcomes, ratings or reviews. The advocate can claim the page by joining, or remove it with the "Remove this page" form on the page itself.
- **Judgments.** The judgments we publish are public court records and name parties, counsel and judges as the court published them. If you believe a record should be corrected or redacted under a court order, write to the Grievance Officer.
- **Mentions by members.** If a member has posted something about you that you object to, write to the Grievance Officer.

The rights in section 5 apply to you as well; use the Grievance Officer's address in section 10.

## 10. Grievance Officer (s.8(9), s.13)

| | |
|---|---|
| Name | Salil Shaida |
| E-mail | grievance@vidhisangh.com |
| Postal address | Shown with the officer's details on the [/privacy](https://vidhisangh.com/privacy) page |

The live values are shown on the [/privacy](https://vidhisangh.com/privacy) page and are returned by `GET /api/v1/privacy/notice`.

## 11. Security in brief

Argon2id password hashing, short-lived access tokens with rotating refresh tokens, optional MFA and passkeys, database row-level security that keeps each workspace's data apart, TLS in transit, and a security-event audit trail. The current status of our security reviews is on the [/trust](https://vidhisangh.com/trust) page.

## 12. Changes to this notice

We will publish a new version here with a new date, and existing members will be asked to review it on their next sign-in. Material reductions in your rights will never apply retroactively.

## 13. Breach notification

If a personal-data breach affects you, we will notify the Data Protection Board and you as required by s.8(6) and the rules made under it, describing what happened, what data was involved and what we are doing about it.
