/**
 * Source text for the public /privacy and /terms pages. Generated from
 * docs/PRIVACY_NOTICE.md and docs/TERMS.md: edit those files, then run
 * `node scripts/sync-legal-text.mjs` from frontend/ (a test fails if they drift).
 * When the substance changes, bump CURRENT_TERMS_VERSION /
 * CURRENT_PRIVACY_NOTICE_VERSION on the backend, and TERMS_EFFECTIVE_DATE to
 * 30 days ahead (members may postpone accepting until then).
 */
export const LEGAL_VERSION = '2026-12-31';

export const PRIVACY_NOTICE_MD = `# VidhiSangh Privacy Notice

**Version 2026-12-31 · Published 31 December 2026**

This notice is given under section 5 of the Digital Personal Data Protection Act, 2023 ("DPDP Act"). It explains what personal data VidhiSangh collects, why, for how long, who else touches it, and how you exercise your rights. It is written in plain English; a Hindi translation is available on request from the Grievance Officer (s.5(3)).

VidhiSangh ("we") is operated by VidhiSangh, India. Contact details for privacy matters are in section 11.

**What changed in this version.** VidhiSangh now puts the professional network first. Legal research, case search, the Bare Acts reader, the knowledge library, Daily, the news page, the course and the marketplace inside the app were retired on 30 December 2026, and the public judgment pages and advocates' pages built from court records have been withdrawn; My desk, matters and the other practice tools stay, free. This notice no longer describes payments, because we take none, and it now explains what we hold about people who are not members (section 10). A version dated 2026-12-30, published for a few hours on 30 December 2026, said the practice tools had been retired; that was a mistake and this version replaces it.

---

## 1. Who we are to you

VidhiSangh is the professional network of India's legal fraternity (a profile, connections, posts, groups and messages) with free practice tools for advocates and law firms (matters, documents, calendar, clients, billing documents). Depending on who you are, we act in one of two capacities:

| You are | We are | What that means |
|---|---|---|
| **A member**: an advocate, judicial officer, law teacher, student or other person with an account | **Data Fiduciary** | We decide why and how your account, profile and network data are processed. This notice is our notice to you. |
| **A client, party, lead or other person whose data a law firm stores in VidhiSangh's practice tools** | **Data Processor** for that firm | The **firm** is the Data Fiduciary. It decides what to collect and why; we process the data on its written instructions (our Terms, Schedule A). The firm must give you its own notice; the version shown on the KYC form is the firm's notice rendered by us. Section 9 below explains what we do as processor. |
| **Not a member**, but invited by e-mail | **Data Fiduciary** | Section 10 explains what we hold, where it came from and how to have it removed. |

## 2. Personal data we collect (members)

| Category | Items | Source |
|---|---|---|
| Account | Name, e-mail, password (stored as an Argon2id hash), mobile number (optional), photo | You, at sign-up or later |
| Sign-up details | Professional role, city, court, and firm or organisation name if you give one | You, at sign-up |
| Organisation | Firm name, its address on VidhiSangh, contact e-mail | You / your administrator |
| Professional profile | Headline, bio, bar enrolment number and council, years of experience, practice areas, courts, languages, education, publications, city, office address, website, LinkedIn, consultation fee | You |
| Network activity | Posts, photos, comments, reactions, bookmarks, connections and connection requests, follows, group memberships, messages you send, endorsements and recommendations you give, members you block, posts you report | You |
| Security | MFA secret (encrypted), backup-code hashes, passkey public keys, session records (device label, IP address, browser user-agent, timestamps), failed-login counters, security audit events | Generated as you use the service |
| Sign-in with Google | E-mail, name and Google's identifier for your account, only if you choose that option | Google |
| Sign-in with a WhatsApp code | Your mobile number and a one-time code, only if you choose that option | You |
| Mobile app | The app's push-notification token, only if you allow notifications | Your phone |
| Notifications | In-app notifications and a delivery log (channel, status; addresses are masked) | Generated |
| Preferences | Theme, accent colour, language, notification choices | You (theme is kept in your browser only) |
| Terms acceptance | Version of the Terms and this Notice you accepted, and when | You |
| Your work in the practice tools | Matters, hearings, tasks, documents, time entries and billing documents you create, with your name on them | You |

We do **not** collect biometric data (a passkey is checked on your own device; we receive only a public key), your location, or your phone's contacts. The app opens your camera or photo library only when you choose a picture to upload.

## 3. Why we process it (purposes) and the lawful basis

| Purpose | Basis under the DPDP Act |
|---|---|
| Creating and securing your account; signing you in; MFA; detecting attacks | Consent given at sign-up (s.6); and legitimate use, because it is necessary to provide what you asked for (s.7(a)) |
| Running the practice tools you or your firm use | Consent / s.7(a) |
| Showing your profile, posts, comments and groups to other members, and delivering your messages | Consent / s.7(a). You choose the audience of each post (everyone on VidhiSangh, or your connections) |
| Listing you in the People directory and suggesting you to members of your court or city, and telling members in your city that a colleague has joined | Consent. **You can narrow the audience or opt out** in Settings → Privacy & data → "Directory listing" at any time. Judicial officers are not shown unless they choose an audience |
| Publishing a **public profile page** at vidhisangh.com/in/your-name, open to anyone and to search engines | Consent, given separately and only if you switch it on in Settings → Privacy & data → "Public profile page". It shows your name, photo, headline and the profile sections you set to "Everyone"; never your contact details. Withdraw by switching it off; the page is removed at once (search engines may take a few days to drop it) |
| Sending news from your network by **e-mail**: connection requests, and a morning digest of new posts from colleagues, requests waiting for you and people from your city who joined | Consent. Switch off in Settings → Notifications, or with the unsubscribe link in the digest |
| Sending reminders from the practice tools: hearings and deadlines by e-mail, and next-day hearings on **WhatsApp** | Consent, per channel, in Settings → Notifications. WhatsApp reminders are sent only if you switch them on |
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
| Deleted documents and drafts (soft-deleted) | 30 days in the recycle state, then the file bytes and records are destroyed |
| Security audit log | Retained for the life of the organisation (legal obligation) |
| Whole organisation after cancellation | Disabled at once; everything erased 30 days later (grace period for the owner to change their mind or export) |
| Client, matter and invoice records held for a firm | As instructed by the firm; by default 8 years after a matter closes (Limitation Act, 1963 and Bar Council record-keeping practice), then erasable |
| Invitation contacts (people who are not members) | See section 10 |

The retention job runs nightly. The current periods are published at \`/api/v1/privacy/notice\`.

## 5. Your rights (s.11–s.14) and how to use them

| Right | How |
|---|---|
| **Access** (s.11): a copy of everything we hold about you | Settings → Privacy & data → *Download my data* (JSON) |
| **Correction and completion** (s.12) | Edit your profile and account directly; ask the Grievance Officer for anything you cannot edit |
| **Erasure** (s.12) | Settings → Privacy & data → *Delete my account* (password required). Your account is anonymised at once and your sessions revoked. If you are the only member of your organisation, the organisation is cancelled with your account and erased after the grace period. If you are its only administrator but have colleagues, transfer that role first or delete the organisation instead. Audit entries naming you are retained under s.17(1)(a) |
| **Withdraw consent** (s.6(4)) | Switch off a notification, narrow or leave the directory, switch off your public profile page, or delete the account. Withdrawal is as easy as giving consent and does not affect processing done before it |
| **Grievance redressal** (s.13) | Write to the Grievance Officer (section 11). We acknowledge within 7 days and respond within 30 days |
| **Nominate** (s.14) | E-mail the Grievance Officer with the nominee's details; we will record them against your account |
| **Complain to the Board** | If you are not satisfied with our response, you may complain to the **Data Protection Board of India** (https://www.dpb.gov.in/) |

You have duties too (s.15): do not impersonate anyone, do not suppress material information when giving data for a legal purpose, and do not raise false or frivolous grievances.

## 6. Where your data is and who else processes it (s.16 transfers)

All production data is hosted on servers in **India (ap-south-1 / Mumbai region)**. We use the following sub-processors; each receives only what its purpose needs:

| Sub-processor | Purpose | Data shared |
|---|---|---|
| SMTP e-mail provider (the operator's configured provider) | E-mail to members (verification, password reset, connection requests, the morning digest, reminders) and, for firms, KYC links to their clients | Name, e-mail address, message text |
| Slack (your firm's own webhook, configured by your administrator) | Firm notifications | Notification text only; goes to your firm's workspace |
| Google | Sign-in with Google, only when you choose it | E-mail, name, Google's account identifier |
| Google Firebase Cloud Messaging | Push notifications to the mobile app, only if you allow them (on iPhones Firebase passes the message to Apple's push service) | Device token, notification text |
| Meta Platforms (WhatsApp Business) | WhatsApp sign-in codes, hearing reminders if you turn them on, and product updates if you agree to them | Mobile number, the code, the list of next-day hearings, or your first name in an update |
| Brevo (Sendinblue SAS) | Invitation e-mails to people not yet on VidhiSangh (section 10) | E-mail address, name, the listing it came from |
| Hosting provider (India) | Servers, database, document storage | All platform data, encrypted at rest |

We take no payments from members, so no payment provider receives your data. Firms may also configure outbound webhooks to their own systems; those are the firm's processors, not ours. We will update this table before adding a sub-processor.

## 7. Children (s.9)

VidhiSangh accounts are for legal professionals and students aged 18 or over. We do not knowingly create accounts for children, we do no behavioural tracking or targeted advertising of anyone, and we run no processing likely to harm a child.

A law firm may need to record a **minor as a client** (for example in a guardianship or custody matter). For that case the platform provides a *minor* flag and guardian fields; the firm must record the parent's or lawful guardian's **verifiable consent** as a consent-ledger entry before a KYC form can be sent to that client. The firm is the Data Fiduciary for that decision.

## 8. Cookies and local storage

We set **no cookies** and use **no analytics or advertising trackers**. Your browser's local storage holds your session tokens, your theme choice and unsent drafts so the app works between page loads; nothing in it is read by anyone else. Clearing site data signs you out.

## 9. What we do as a Data Processor for law firms

When a firm records a client, opposing party, lead or witness in the practice tools:

- The **firm** decides the purpose and lawful basis and must give that person its own notice. The KYC form carries the firm's notice text and the version the person saw is stored with their declaration.
- Client identity data (PAN, GSTIN, TAN, CIN, Udyam, date of birth, father's or spouse's name, phone numbers) is **encrypted at rest**; exact-match search uses keyed blind indexes so plaintext is never searched.
- Consent to be contacted is recorded per channel as an **append-only ledger**; a withdrawal never deletes the original grant, and the platform refuses to send a client-facing message on a channel without a current grant (except messages the engagement itself requires, which are sent on the basis of the contract and marked as such).
- We provide the firm with the tools to honour rights requests: per-client export, correction, erasure (with a legal-hold check against open or recently closed matters), and a register of requests and grievances.
- Firm staff can see only their own firm's data (database row-level security), and our staff do not read client data except to resolve a support request the firm raises, under confidentiality.
- Client and matter data is never shown on the network, and is not used for invitations, suggestions or any purpose of ours.
- The firm can export everything and delete the whole organisation at any time (Settings → Privacy & data). Erasure is completed 30 days after cancellation.

If you have a grievance about a **firm's** handling of your data, contact that firm first; its data-protection contact is shown on its KYC form.

## 10. If you are not a member

We hold a limited amount of data about some people who have no account.

- **Invitations.** We invite legal professionals to join by e-mail, using professional e-mail addresses that the person, a court, a bar body, a legal-services authority or a law faculty has published in a public professional listing. We keep the name, e-mail address, city, court and (if shown) mobile number from the listing, the name of the listing, and whether the invitation was delivered or opened. Every invitation names the listing it came from and carries a one-tap unsubscribe link. Once you unsubscribe, or an address bounces, we keep only an irreversible fingerprint of the address so that it is never written to again. To have your details erased, write to the Grievance Officer.
- **Judgments and advocates' pages (withdrawn).** Until 31 December 2026 we published judgments and, for some courts, a page for each advocate named as counsel in published orders. Those pages have been withdrawn and the court records behind them are no longer part of the Service.
- **Mentions by members.** If a member has posted something about you that you object to, write to the Grievance Officer.

The rights in section 5 apply to you as well; use the Grievance Officer's address in section 11.

## 11. Grievance Officer (s.8(9), s.13)

| | |
|---|---|
| Name | Salil Shaida |
| E-mail | grievance@vidhisangh.com |
| Postal address | Shown with the officer's details on the [/privacy](https://vidhisangh.com/privacy) page |

The live values are shown on the [/privacy](https://vidhisangh.com/privacy) page and on every KYC form, and are returned by \`GET /api/v1/privacy/notice\`.

## 12. Security in brief

Argon2id password hashing, short-lived access tokens with rotating refresh tokens, optional MFA and passkeys, database row-level security that keeps each firm's data apart, field-level encryption for client identity data, TLS in transit, and a security-event audit trail. The current status of our security reviews is on the [/trust](https://vidhisangh.com/trust) page.

## 13. Changes to this notice

We will publish a new version here with a new date, and existing members will be asked to review it on their next sign-in. Material reductions in your rights will never apply retroactively.

## 14. Breach notification

If a personal-data breach affects you, we will notify the Data Protection Board and you as required by s.8(6) and the rules made under it, describing what happened, what data was involved and what we are doing about it.
`;

export const TERMS_MD = `# VidhiSangh Terms of Service

**Version 2026-12-31 · Published 31 December 2026**

These Terms govern your use of VidhiSangh (the "Service"), operated by VidhiSangh, India ("we", "us"). By creating an account you accept these Terms and the [Privacy Notice](/privacy) on behalf of yourself and, if you register a firm or chamber, on behalf of that organisation (the "Firm"). The version you accepted and the time of acceptance are recorded against your account.

**What changed in this version.** VidhiSangh now puts the professional network first. Legal research, case search, the Bare Acts reader, the knowledge library, Daily, the news page, the course and the marketplace inside the app were retired on 30 December 2026, and the public judgment pages and advocates' pages built from court records have been withdrawn. My desk, matters and the other practice tools stay as they were, and they are free: paid plans are no longer offered. The terms about posting, messaging and professional conduct on the network are set out more fully. A version dated 2026-12-30, published for a few hours on 30 December 2026, said the practice tools had been retired; that was a mistake and this version replaces it. If you joined before 31 December 2026, this version applies to you from **30 January 2027**, or from the day you accept it if that is earlier; until then version 2026-09-27 continues to apply, and a copy is available from legal@vidhisangh.com. If you join on or after 31 December 2026, this version applies from the day you join.

## 1. The Service

VidhiSangh is the professional network of India's legal fraternity. Members keep a professional profile, connect with colleagues, post updates and questions, take part in groups and exchange messages.

Members also have free practice tools: My desk, matters and hearings, documents and drafting, a calendar, clients and leads, timesheets and billing documents.

We also publish Bare Acts pages, and pages that link to each court's own cause lists, on the open web. They need no account and are covered by Section 8.

The Service is free. We may improve, add or retire features with reasonable notice.

## 2. Eligibility and accounts

- You must be at least 18 and belong to, or be studying to join, the legal profession: advocates, judicial officers, law-firm and in-house legal staff, law teachers, law students and others who work with the law.
- Give your real name and a true description of your role. Do not hold yourself out as an advocate unless you are enrolled with a State Bar Council, or as a judicial officer unless you are one.
- One person, one account. One e-mail address identifies one account.
- Keep your credentials confidential. Enable multi-factor authentication for accounts that hold client data. You are responsible for activity under your account until you tell us it is compromised.

## 3. Your profile and who can see it

- Members are listed in the People directory so that colleagues can find them. You choose the audience (everyone on VidhiSangh, your connections, members of your groups, members of your State's bar) or withdraw from the directory altogether, in Settings → Privacy & data.
- Judicial officers are not shown to other members unless they choose an audience.
- While you are listed to everyone, members in your city may be told that a colleague has joined, and you may be suggested to members of your court or city.
- A public profile page on the open web (vidhisangh.com/in/your-name) exists only if you switch it on. It shows the parts of your profile you set to "Everyone", never your contact details. You can switch it off at any time.

## 4. What you post, and your client data

- **You own** your posts, comments, photos, messages and profile, and what you and your Firm put into the practice tools. You grant us a licence to host, store, back up and display it only as needed to run the Service for you: network content to the audience you choose, practice data to your Firm alone.
- **Client and matter data is the Firm's.** We are a Data Processor for it (Schedule A). We do not use it to train models, for marketing, or for any purpose of our own. It is never shown on the network.
- **You are responsible** for what you post. Post only what you have the right to share.
- **Do not post client confidences.** Advocate–client privilege, confidentiality duties and court rules remain yours to honour. Do not post privileged material, the personal data of clients or other people without a lawful reason, or anything a court has ordered not to be published. Share client-portal links and KYC forms only with the person they are meant for.
- You can delete your posts and comments. Deleting your account is covered by Section 13.
- We do not use your posts or messages to train models, and we do not sell them or use them for advertising.

## 5. Professional conduct and acceptable use

You will not:

- use the Service to break the law or the Bar Council of India Rules, including the restrictions on advertising and soliciting work (Rule 36);
- post content that is defamatory, harassing, hateful, obscene or in contempt of court, or that infringes anyone's rights;
- impersonate anyone or misstate your enrolment, office or qualifications;
- send bulk or unsolicited promotional messages, or collect members' details for use outside the Service;
- scrape the network or the public pages for bulk redistribution;
- upload malware, attempt to access another member's or another Firm's account or data, or interfere with the Service's security controls.

The Service is a tool; it does not replace your professional judgment. Nothing a member posts is legal advice from us, and a post or message on the Service does not by itself create an advocate–client relationship.

## 6. Connections, messages and groups

- A connection is made only when both members agree. You can remove a connection or block a member at any time; a blocked member cannot connect with you or message you, and you no longer see each other's posts.
- Messages are private to the people in the conversation. We do not read them except to investigate a report, to keep the Service secure, or where the law requires it.
- Groups are run by their administrators, who may admit or remove members and remove posts in the group. Official groups for a court or bar are run by us.

## 7. Reporting and moderation

Any member can report a post from the post itself. Reports go to our Grievance Cell. We may remove content, and warn, suspend or close an account, where these Terms are broken. To complain about content or about a decision of ours, write to the Grievance Officer named in the Privacy Notice.

## 8. The public pages

- The Bare Acts are reproduced from official public sources for reference, and the court pages link to the cause lists each court publishes. They are not legal advice and may contain errors or be out of date; check the official source before you rely on them.
- We no longer publish judgments, case search or pages for advocates built from court records.
- If you believe a page is inaccurate, write to the Grievance Officer.

## 9. E-mails and notifications

We send what the Service needs (verification and password reset) and, unless you switch them off, news from your network (connection requests and a morning digest) and reminders from the practice tools you use (hearings and deadlines). You control these in Settings → Notifications, and the morning digest also carries an unsubscribe link. Hearing reminders and product updates on WhatsApp are sent only if you turn them on.

## 10. Fees

The Service, including the practice tools, is free, and we take no payments from members. Fee notes and invoices a Firm prepares for its own clients are between the Firm and its client. If we introduce paid features, we will show the price before you buy, and nothing will be charged unless you choose to buy.

## 11. Firms, roles and administrators

Every account has a workspace. The person who registers a Firm is its first **administrator**. Administrators add users, assign roles and permissions, and may export or delete the Firm. The Firm is responsible for its users' compliance with these Terms. A Firm must keep at least one active administrator; an administrator who wants to leave must first make another user an administrator or delete the Firm.

## 12. Availability, support and changes

We aim for high availability but do not guarantee uninterrupted service. Support is by e-mail. We may change these Terms; material changes are notified 30 days in advance and you will be asked to accept the new version at sign-in. Continuing to use the Service after that date is acceptance.

If we retire a feature that holds your data, the data stays yours: it remains in the Firm's export (Section 13) until the account or Firm is deleted.

## 13. Leaving, suspension and closure

- **Your account**: you may delete it at any time from Settings → Privacy & data. It is anonymised immediately. Posts and messages you wrote remain, shown as written by "Deleted user", unless you delete them first; see the Privacy Notice for what else is retained and why.
- **The Firm**: an administrator may export everything (a zip of every table) and delete the Firm. Deletion disables every user at once and permanently erases all Firm data 30 days later. During those 30 days the Firm may ask us in writing to reinstate it.
- **By us**: we may suspend or close an account for a material breach of Sections 2, 4 or 5. We will give the Firm 30 days to export its data unless the law or the safety of others prevents it.

## 14. Security

We apply the controls summarised in the Privacy Notice (encryption at rest for client identity data, row-level isolation of each Firm, hashed credentials, encryption in transit, audit trail, retention purges). Report suspected security incidents to security@vidhisangh.com without undue delay.

## 15. Disclaimers and liability

The Service is provided "as is". We do not give legal advice and are not responsible for the outcome of any matter. We do not verify what members post and are not responsible for it, or for any engagement, referral or other dealing between members. To the extent permitted by law, we are not liable for indirect or consequential loss, and our total liability to you for any claim in a year is limited to the amount, if any, you paid us in the preceding twelve months. Nothing limits liability for fraud, death or personal injury, breach of Schedule A caused by our gross negligence, or any liability the law does not allow us to limit.

## 16. Governing law and disputes

These Terms are governed by the laws of India. Courts at New Delhi have exclusive jurisdiction, subject to any mandatory forum for consumer disputes. Data-protection complaints may also be made to the Data Protection Board of India.

## 17. Notices and contact

Legal notices: legal@vidhisangh.com. Privacy and grievances: the Grievance Officer named in the Privacy Notice and at [/privacy](/privacy). Security: security@vidhisangh.com.

---

## Schedule A: Data Processing Terms (Firm as Data Fiduciary, VidhiSangh as Data Processor)

1. **Scope.** This Schedule applies to personal data of clients, parties, leads, witnesses and other persons that the Firm stores in the practice tools ("Firm Data"). The Firm is the Data Fiduciary and VidhiSangh the Data Processor under the DPDP Act, 2023.
2. **Instructions.** We process Firm Data only to provide the Service as configured by the Firm and as documented in these Terms. The Firm's use of a feature (for example sending a KYC form) is its instruction to perform that processing.
3. **The Firm's obligations.** The Firm is responsible for having a lawful basis, for giving notice under s.5 to the persons concerned, for recording consent where consent is the basis (the Service supplies an append-only consent ledger for this), for recording verifiable guardian consent before processing a child's data, and for responding to rights requests. The Service provides export, correction, erasure (with legal-hold safeguards) and a request register to help it do so.
4. **Security (s.8(5)).** We maintain technical and organisational measures including encryption of client identity data at rest, row-level isolation of each Firm, hashed tokens and credentials, TLS, audit logging and scheduled retention purges.
5. **Confidentiality.** Our personnel access Firm Data only to resolve a support request the Firm raises, under written confidentiality obligations, and every such access is logged.
6. **Sub-processors.** Listed in section 6 of the Privacy Notice. We will update the list before engaging a new sub-processor; the Firm may object within 30 days and terminate if we cannot resolve the objection.
7. **Location.** Firm Data is stored and processed in India.
8. **Breach.** We notify the Firm without undue delay, and in any case within 72 hours of confirming a personal-data breach affecting Firm Data, with the information the Firm needs to meet its own s.8(6) duties.
9. **Assistance.** We help the Firm respond to access, correction and erasure requests through the Service's export and erasure functions and, where needed, manual assistance at cost.
10. **Return and deletion.** On cancellation the Firm may export all Firm Data. We erase Firm Data 30 days after cancellation, including document bytes in storage, except what we must keep by law (security audit trail).
11. **Records.** We keep a record of processing categories, sub-processors and security measures and make it available to the Firm on request.
12. **Audit.** Once a year, or after a breach, the Firm may request a written report of our controls; on-site or third-party audits may be agreed at the Firm's cost.
`;

/** Minimal Markdown → HTML for our own trusted documents (headings, paragraphs,
 *  bullet lists, pipe tables, bold, code, links, horizontal rules). Output is
 *  bound through Angular's sanitizer; the source is a compile-time constant. */
const plain = (s: string) => s.replace(/[*`]/g, '').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1').trim();

/** The id of a "## " section heading. */
export function legalSlug(heading: string): string {
  return 'section-' + plain(heading).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
}

/** The document's sections, for the "On this page" list. */
export function legalToc(md: string): { id: string; text: string }[] {
  return md.split(/\r?\n/).filter((l) => /^##\s+/.test(l))
    .map((l) => l.replace(/^##\s+/, '')).map((t) => ({ id: legalSlug(t), text: plain(t) }));
}

export function renderMarkdown(md: string): string {
  const escapeHtml = (s: string) =>
    s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const inline = (s: string) =>
    escapeHtml(s)
      .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
      .replace(/\*([^*]+)\*/g, '<em>$1</em>')
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_m, text, href) => {
        const safe = /^(https?:\/\/|\/|mailto:)/.test(href) ? href.replace(/\.md$/, '') : '#';
        const target = safe.startsWith('http') ? ' target="_blank" rel="noopener noreferrer"' : '';
        return `<a href="${safe}"${target}>${text}</a>`;
      });
  const lines = md.replace(/\r\n/g, '\n').split('\n');
  const out: string[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    if (/^---+$/.test(line.trim())) { out.push('<hr />'); i++; continue; }
    const h = /^(#{1,4})\s+(.*)$/.exec(line);
    if (h) {
      // Sections (##) get an id for the page's "On this page" list.
      const id = h[1].length === 2 ? ` id="${legalSlug(h[2])}"` : '';
      out.push(`<h${h[1].length}${id}>${inline(h[2])}</h${h[1].length}>`); i++; continue;
    }
    if (line.trim().startsWith('|')) {
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        const cells = lines[i].trim().slice(1, -1).split('|').map((c) => c.trim());
        if (!cells.every((c) => /^:?-{2,}:?$/.test(c))) rows.push(cells);
        i++;
      }
      const [head, ...body] = rows;
      out.push('<table><thead><tr>' + head.map((c) => `<th>${inline(c)}</th>`).join('') + '</tr></thead><tbody>'
        // data-label: on phones each row becomes a card that names its columns.
        + body.map((r) => '<tr>' + r.map((c, col) => `<td data-label="${escapeHtml(plain(head[col] ?? ''))}">${inline(c)}</td>`).join('') + '</tr>').join('') + '</tbody></table>');
      continue;
    }
    if (/^\s*[-*]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) { items.push(lines[i].replace(/^\s*[-*]\s+/, '')); i++; }
      out.push('<ul>' + items.map((t) => `<li>${inline(t)}</li>`).join('') + '</ul>');
      continue;
    }
    if (/^\s*\d+\.\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) { items.push(lines[i].replace(/^\s*\d+\.\s+/, '')); i++; }
      out.push('<ol>' + items.map((t) => `<li>${inline(t)}</li>`).join('') + '</ol>');
      continue;
    }
    const para: string[] = [];
    while (i < lines.length && lines[i].trim() && !/^(#|\||---|\s*[-*]\s|\s*\d+\.\s)/.test(lines[i])) { para.push(lines[i].trim()); i++; }
    out.push(`<p>${inline(para.join(' '))}</p>`);
  }
  return out.join('\n');
}
