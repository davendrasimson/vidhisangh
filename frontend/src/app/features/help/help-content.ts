/**
 * User-facing help. Keep steps aligned with the feature controls when changing workflows.
 *
 * Networking only (30 Dec 2026): the entries of retired screens (matters, documents, billing, research, bare
 * acts, Daily, the course, admin pages…) stay in this list but are not shown; `screenTopics` and `libraryTopics`
 * below leave them out, and they return when `NETWORK_ONLY` (core/product/network-only.ts) is turned off.
 * Show topics through HelpService (`pageTopics`, `topics`), never from `HELP_TOPICS` directly.
 */
export interface HelpTopic {
  id: string;
  title: string;
  path: string;
  summary: string;
  steps: string[];
  tip: string;
  permission: string | null;
  featured: boolean;
}
export const HELP_TOPICS: HelpTopic[] = [
  {
    "id": "dashboard",
    "title": "Home",
    "path": "/app/dashboard",
    "summary": "Three tabs: For you (the feed), Network (requests, your connections and colleagues to connect with) and My desk (your practice).",
    "steps": [
      "For you: the feed. Read what colleagues post, and react, comment, repost or share. Start your own post from the box at the top, or from one of the ideas under it.",
      "Network: the My network card counts your Connections, the Requests you received (accept ✓ or ignore ✕) and the ones you Sent; tap a count to open its list. Below it are colleagues in your city, or the newest members, each with a Connect button, All people for the full list, and Invite colleagues.",
      "My desk: your own work. Doors to your matters, diary, documents and messages, today's hearings and your practice overview. It is free.",
      "Your first week on VidhiSangh: a card above the feed with three steps (add your photo and courts, connect with 3 colleagues, say hello to the fraternity). Each step ticks itself off; the card goes when all three are done or you close it.",
      "On a phone, the bar at the bottom has Home, My network, Post, Groups and Messages; Post opens a new post. On a computer the same places are in the menu on the left, with My profile.",
      "Search people at the top opens My network, the list of members."
    ],
    "tip": "Home remembers the tab you used last. If you are not listed in the directory yet, the Network tab offers Let colleagues find me.",
    "permission": null,
    "featured": true
  },
  {
    "id": "posting",
    "title": "Posting",
    "path": "/app/dashboard?compose=new",
    "summary": "Share with the fraternity: an introduction, a question to colleagues, a milestone, news from your bar, or a request for a colleague in another city.",
    "steps": [
      "Start a post: tap Start a post at the top of Home, or Post in the bar at the bottom of a phone. The picture and camera buttons beside the box start a post with a photo. On a computer the box opens an editor with bold, lists, quotes and links.",
      "Not sure what to write? Tap one of the ideas under the box: Introduce yourself (a short introduction is written for you), Ask colleagues, Share a milestone, News from your bar, or Find a colleague elsewhere. The first line is filled in; change it as you like.",
      "Add up to four photos with Photo, or Camera on a phone. Photos are made smaller before they are sent, and the location stored in them by the camera is removed.",
      "Paste a link and its preview is added below the text; the ✕ on the preview removes it. Tag people names colleagues in the post, and it then shows for them under Posts that mention you.",
      "Press Post. A post from Home goes to everyone: every member who is signed in can see it, and nobody outside VidhiSangh. A post written inside a group is seen by that group's members only.",
      "From another app: share a photo, a link or some text and choose VidhiSangh (Android app 1.0.7 or later); it opens as a new post ready to send.",
      "To remove a post of yours, use the bin icon at its top right."
    ],
    "tip": "A short introduction is the easiest first post. Posting needs a confirmed account: open the link in the email we sent you, or choose Use WhatsApp instead in the banner at the top.",
    "permission": null,
    "featured": true
  },
  {
    "id": "matters",
    "title": "Matters and custom forms",
    "path": "/app/matters",
    "summary": "Create and organise cases, hearings and matter records.",
    "steps": [
      "Choose New matter, enter the case details and save.",
      "Use Fetch from eCourts to import available case information when your provider is configured.",
      "To customise forms, open Configure additional matter fields (the sliders icon). Add a section, then add fields and choose where they belong. This requires tenant management permission."
    ],
    "tip": "You can add custom fields and sections to matter forms, including sensitive fields. Ask your administrator if the configuration icon is missing.",
    "permission": "matter:read",
    "featured": true
  },
  {
    "id": "matter-board",
    "title": "Matter board",
    "path": "/app/matters/board",
    "summary": "Every open matter by stage, with its owner, next hearing, next task and what needs attention.",
    "steps": [
      "Open Board from the matters list. Columns are the stages; cards are the matters that are not closed.",
      "Each card shows the owner (lead counsel, else the assignee), the next scheduled hearing or registry date, the earliest-due open task and the limitation date.",
      "Use the chips to see only matters that need attention — a hearing today, limitation within 30 days or passed, an overdue task, no next step, or nothing touched for 30 days. Whole firm / My matters switches the view to your own."
    ],
    "tip": "The board is built from the hearings, tasks and notes you already record — keep a next hearing or an open task on every matter and nothing shows as 'No next step'.",
    "permission": "matter:read",
    "featured": false
  },
  {
    "id": "matter-detail",
    "title": "Matter workspace",
    "path": "/app/matters/:id",
    "summary": "Keep the case record and related work together.",
    "steps": [
      "Open a matter to review its details and available actions.",
      "Use Documents, Drafts and Prepare invoice to continue with the matter’s details already filled in.",
      "Review the matter’s hearings, team and linked work as your access allows."
    ],
    "tip": "The links at the top of a matter carry its client and case details, saving you from entering them again.",
    "permission": "matter:read",
    "featured": false
  },
  {
    "id": "matter-portal",
    "title": "Matter client portal",
    "path": "/app/matters/:id/portal",
    "summary": "Manage the information shared through a matter’s client portal.",
    "steps": [
      "Review the portal settings and client access for this matter.",
      "Choose the information to share before providing a client with their portal link."
    ],
    "tip": "The client portal provides a separate client-facing view of shared case information.",
    "permission": "matter:read",
    "featured": false
  },
  {
    "id": "documents",
    "title": "Documents and e-signatures",
    "path": "/app/documents",
    "summary": "Draft, upload, organise and send documents for signing.",
    "steps": [
      "Create a draft using a built-in format, or upload a file in the document workspace.",
      "For signing, open a file’s actions menu and choose Prepare for e-signature. Complete the recipients and signing setup before sending.",
      "Open E-signatures to track documents sent by you and those awaiting your signature."
    ],
    "tip": "You can collect signatures inside VidhiSangh. You can also upload your firm’s Word templates and edit their fields for reuse.",
    "permission": "document:read",
    "featured": true
  },
  {
    "id": "draft-editor",
    "title": "Document editor",
    "path": "/app/documents/drafts/:id",
    "summary": "Edit and export a draft in the full document editor.",
    "steps": [
      "Open a draft from Documents.",
      "Use the editor toolbar to format the document and review its contents.",
      "Check that your changes are saved before using Word export or Print/PDF."
    ],
    "tip": "Reusable Word templates let your firm preserve existing wording, tables and page setup.",
    "permission": "document:read",
    "featured": false
  },
  {
    "id": "calendar",
    "title": "Calendar and hearings",
    "path": "/app/calendar",
    "summary": "Plan hearings and other practice events.",
    "steps": [
      "Select the date or view you need.",
      "Create or open an event and review its time and related matter before saving."
    ],
    "tip": "Keep hearings connected to their matters so scheduling and case work stay together.",
    "permission": "hearing:read",
    "featured": true
  },
  {
    "id": "crm",
    "title": "CRM and leads",
    "path": "/app/crm",
    "summary": "Track enquiries through your intake pipeline.",
    "steps": [
      "Add an enquiry or open an existing lead.",
      "Update its details and follow-up activity.",
      "Open a lead when you are ready to convert it into a matter."
    ],
    "tip": "A lead can be converted into a matter from its detail page, avoiding a separate case-entry workflow.",
    "permission": "lead:read",
    "featured": true
  },
  {
    "id": "lead-detail",
    "title": "Lead details",
    "path": "/app/crm/:id",
    "summary": "Review an enquiry and move it toward an active matter.",
    "steps": [
      "Review the lead’s contact information and activity.",
      "Use the conversion action when the enquiry becomes a case."
    ],
    "tip": "After conversion, the Matter link takes you directly to the resulting case.",
    "permission": "lead:read",
    "featured": false
  },
  {
    "id": "clients",
    "title": "Clients and KYC",
    "path": "/app/clients",
    "summary": "Maintain individual and business client records.",
    "steps": [
      "Add a client and their contact information.",
      "Open the client record to review consent, tax defaults and KYC.",
      "Send the client a KYC form to confirm their details."
    ],
    "tip": "Clients can confirm their own details through a KYC link. Review their communication consent as well as their contact details.",
    "permission": "client:read",
    "featured": true
  },
  {
    "id": "client-detail",
    "title": "Client record",
    "path": "/app/clients/:id",
    "summary": "Review a client’s information and related work.",
    "steps": [
      "Review contact information, consent and tax defaults.",
      "Use the available KYC and related-record actions for this client."
    ],
    "tip": "GST and TDS defaults belong to the client record and help keep billing consistent.",
    "permission": "client:read",
    "featured": false
  },
  {
    "id": "billing",
    "title": "Billing and invoices",
    "path": "/app/billing",
    "summary": "Manage invoices and practice billing.",
    "steps": [
      "Open Billing and choose the relevant section.",
      "Create or open an invoice and review its client, line items and totals.",
      "Open an invoice to record receipts and review its balance."
    ],
    "tip": "Settings → Billing documents & branding lets authorised users customise firm identity, templates and numbering prefixes.",
    "permission": "invoice:read",
    "featured": true
  },
  {
    "id": "timesheets",
    "title": "My timesheets",
    "path": "/app/billing?section=timesheets",
    "summary": "Record time spent on practice work.",
    "steps": [
      "Open My timesheets from the navigation.",
      "Record time against the relevant work and review your entries."
    ],
    "tip": "Counsel rates are managed separately in Settings and can have effective dates.",
    "permission": "timeentry:read",
    "featured": true
  },
  {
    "id": "invoice-detail",
    "title": "Invoice and receipts",
    "path": "/app/billing/:id",
    "summary": "Review a billing document, balance and receipts.",
    "steps": [
      "Check the invoice details and current balance.",
      "Under Payment & receipt, enter the amount, date, method and reference, then choose Record receipt."
    ],
    "tip": "Invoices include a verification QR code. Receipts retain the payment reference or UTR for reconciliation.",
    "permission": "invoice:read",
    "featured": false
  },
  {
    "id": "payments",
    "title": "Payments",
    "path": "/app/payments",
    "summary": "Review payment activity for your practice.",
    "steps": [
      "Open Payments and review the available payment records.",
      "Check payment status and references against the associated invoice."
    ],
    "tip": "An invoice’s Payment & receipt area also supports recording bank, cash, cheque and online receipts.",
    "permission": "invoice:read",
    "featured": true
  },
  {
    "id": "research",
    "title": "Legal Research",
    "path": "/app/research",
    "summary": "Find judgments and case information.",
    "steps": [
      "Enter a query and refine the available filters.",
      "Open a judgment or case result to review its details and source material."
    ],
    "tip": "Start research from a matter’s Research link to carry over its case context.",
    "permission": "research:use",
    "featured": true
  },
  {
    "id": "cite-check",
    "title": "Cite check",
    "path": "/app/research/cite-check",
    "summary": "Verify every case citation in a draft against the judgment library.",
    "steps": [
      "Paste the text of the draft, or upload the Word (.docx) file — footnotes and tables are read too.",
      "Review each citation: Verified and Matched by name link to the record; Not found, Several possible matches and Cited by other judgments need your own check against the reporter.",
      "Download the CSV to keep with the matter file."
    ],
    "tip": "The check confirms that an authority exists, not that it supports your proposition — read the case before relying on it. SCC and AIR citations are matched by the case name and year, so name the case before the citation.",
    "permission": "research:use",
    "featured": false
  },
  {
    "id": "judgment",
    "title": "Judgment details",
    "path": "/app/research/:id",
    "summary": "Read and review a research result.",
    "steps": [
      "Review the judgment details and available source text.",
      "Check the original source and case context before relying on a result."
    ],
    "tip": "You can start a new search from a matter to include its acts and sections.",
    "permission": "research:use",
    "featured": false
  },
  {
    "id": "case",
    "title": "Case details",
    "path": "/app/research/case/:cnr",
    "summary": "Review information for a case identified by its CNR.",
    "steps": [
      "Review the case details returned by the configured provider.",
      "Check available hearing and case information against the source."
    ],
    "tip": "Fetch from eCourts in Matters can help bring available case information into your practice.",
    "permission": "research:use",
    "featured": false
  },
  {
    "id": "knowledge",
    "title": "Knowledge Library",
    "path": "/app/knowledge",
    "summary": "Build a shared library of practice resources.",
    "steps": [
      "Choose the firm library view and search or filter resources.",
      "Open a resource to read it, or add practice material with the available creation actions."
    ],
    "tip": "Save useful resources and use the saved-only filter to find them again.",
    "permission": "knowledge:read",
    "featured": true
  },
  {
    "id": "bare-acts",
    "title": "Bare Acts",
    "path": "/app/knowledge?view=acts",
    "summary": "Find legislation, guides and exact text.",
    "steps": [
      "Search or filter the acts library.",
      "Choose Read exact text for the reader or Plain-language guide for an overview.",
      "Review the status and version information for the Act."
    ],
    "tip": "Bookmark frequently used Acts and use the Bookmarks filter to return to them.",
    "permission": "knowledge:read",
    "featured": true
  },
  {
    "id": "act-reader",
    "title": "Act reader",
    "path": "/app/knowledge/reader",
    "summary": "Read legislation and inspect its context.",
    "steps": [
      "Open an Act using Read exact text.",
      "Review the available text, source and version information."
    ],
    "tip": "The reader includes a Use in a matter area to connect legislation with case work.",
    "permission": "knowledge:read",
    "featured": false
  },
  {
    "id": "news",
    "title": "Legal News",
    "path": "/app/news",
    "summary": "Browse legal news and open articles.",
    "steps": [
      "Browse the available news and use the page’s filters.",
      "Open an article to read its source."
    ],
    "tip": "Use Legal Research and Bare Acts alongside news when you need the underlying judgment or legislation.",
    "permission": null,
    "featured": true
  },
  {
    "id": "daily",
    "title": "VidhiSangh Daily",
    "path": "/app/daily",
    "summary": "One short brief every morning: a section of the new codes, a Supreme Court judgment, a question, a landmark decided on this date, legal news and who joined near you.",
    "steps": [
      "Open the page from the morning notification, the home screen card, or the menu.",
      "The lead item changes with the day of the week: section on Monday, judgment on Tuesday, question on Wednesday, On this day on Thursday, news on Friday, your fraternity on Saturday.",
      "Tap an option to answer the question; the answer, the explanation and how other members did appear at once. One attempt per question.",
      "Tap Read on the section, judgment or On this day card: the section opens as its own text (with a button to the full Act), a judgment as its summary with a button to the full judgment.",
      "React to any item with the same five reactions as posts: tap React and pick one; pick yours again to remove it, or another to change it. Share sends the item's title, a short extract and a link to its public page (the section or the judgment on vidhisangh.com, which anyone can open without an account) to WhatsApp, LinkedIn, email or any app on your phone.",
      "Use the arrows at the top to read earlier days.",
      "If your profile names your court (the courts you practise in, or your headline), a Your court card shows the cause lists the court has published for today and the next listing day, with links to the court's website, eCourts and the court's group. Supreme Court and Allahabad High Court lists are read from the courts' own index pages; other High Courts link to their site. VidhiSangh opens no list and looks up no case.",
      "To get the morning message on WhatsApp as well, say yes on the Daily page or switch on \"VidhiSangh Daily on WhatsApp\" under Settings → Notifications (a verified mobile number is needed)."
    ],
    "tip": "Members without the app get the brief by email every morning (Settings → Notifications → VidhiSangh Daily by email, with a one-tap stop link in every email). Turn the morning notification off under Settings → Notifications → Push, or the WhatsApp message off under Settings → Notifications, if you would rather open the page yourself.",
    "permission": null,
    "featured": true
  },
  {
    "id": "daily-read",
    "title": "Reading a Daily item",
    "path": "/app/daily/read",
    "summary": "One item of VidhiSangh Daily on its own page: the full text of the section of the day, or the summary of a judgment, with reactions and sharing.",
    "steps": [
      "Open it with Read on a Daily card, or from a link someone shared with you.",
      "A section shows its own text from the bare Act; use the button under it to read it in the full Act.",
      "Tap React to add one of the five reactions; pick yours again to remove it. The card on the Daily page shows the same.",
      "Share opens your phone's share sheet (WhatsApp, LinkedIn, email or any app); Copy link copies the link. Both point to the item's public page, which anyone can read without an account."
    ],
    "tip": "If the page cannot load, tap Try again; an old or broken link shows a button back to today's Daily.",
    "permission": null,
    "featured": false
  },
  {
    "id": "course",
    "title": "New Criminal Laws in 30 Days",
    "path": "/app/course",
    "summary": "A free course on the BNS, BNSS and BSA: one important section a day for 30 days, with three questions each day and a VidhiSangh certificate at the end.",
    "steps": [
      "Open the course from the card on the Daily page and tap Start the course. Day 1 opens at once; one more day opens each day after (India time). Missed days stay open, so you can catch up.",
      "Each day shows what the section says, what changed from the IPC, CrPC or Evidence Act, one line to remember, the Supreme Court judgments on it (or on the section it replaced) and a link to its full text.",
      "Answer the three questions under the lesson. You get one try at each; the right answer and the explanation appear as soon as you answer.",
      "The course page shows your progress, the 30 days, and a leaderboard of the members of your court (from the courts in your profile). Only members listed in the directory to everyone are named there; others show as \"A member\".",
      "Finish all 30 days with at least 54 of the 90 answers right and tap Get my certificate. It carries the name on your account and a certificate number, and has its own page on vidhisangh.com that anyone can open to check it.",
      "Share the certificate to WhatsApp or any app with Share, or add it to your LinkedIn profile with Add to LinkedIn.",
      "Below 54 you can start again from day 1; the new answers count afresh."
    ],
    "tip": "If you have the app, an evening notification reminds you when a day is waiting; without the app, the morning Daily email names your next lesson.",
    "permission": null,
    "featured": false
  },
  {
    "id": "course-day",
    "title": "A day of the course",
    "path": "/app/course/day/:day",
    "summary": "One day of New Criminal Laws in 30 Days: the section, what changed from the old law, the judgments on it, and three questions.",
    "steps": [
      "Read the lesson first: what the section says, what changed, and the line to remember.",
      "Open a judgment to read it in Research, or the full text of the section on vidhisangh.com.",
      "Answer the three questions: one try each, and the right answer with its explanation appears at once.",
      "When all three are answered, go on to the next day if it is open, or back to the course page."
    ],
    "tip": "A day that is not open yet says so; one more day opens each day after you start.",
    "permission": null,
    "featured": false
  },
  {
    "id": "network",
    "title": "The feed",
    "path": "/app/network",
    "summary": "Read what colleagues post, and react, comment, repost, share or save; connect with an author from their post.",
    "steps": [
      "The feed is the For you tab of Home. The Showing line above the posts chooses which ones you see: All posts, Saved posts (the ones you kept) or Posts that mention you. More posts load as you reach the end.",
      "Under each post: Like (one tap; tap again to take it back; hold it on a phone, or rest the mouse on it, for Insightful, Celebrate, Support or Curious), Comment, Repost (the post goes on the feed again under your name, at once or with a few words of your own) and Share (a short extract to WhatsApp or any other app; reading the full post needs sign-in). The icons beside the count show which reactions a post has.",
      "Connect beside an author's name sends them a connection request; it then reads Pending until they answer. The name and the photo open their profile.",
      "Tap a photo to see it full size; see more opens the rest of a long post. A web address in a post opens; a name tagged under a post opens that member's page. You can delete a comment you wrote.",
      "The three dots at the top right of a post open its menu: Save keeps the post under Saved posts, Copy text copies it, Report post sends it to the VidhiSangh Grievance Cell (choose a category and say what is wrong) and Block makes the author's posts and messages disappear for you. On your own post the menu has Delete post.",
      "To write your own, see Posting."
    ],
    "tip": "A quiet feed? Connect with colleagues under My network, and post the first update yourself.",
    "permission": null,
    "featured": true
  },
  {
    "id": "people",
    "title": "My network",
    "path": "/app/people",
    "summary": "Find colleagues, send connection requests and answer the ones you receive.",
    "steps": [
      "Open My network from the menu, from the bar at the bottom on a phone, or from Search people at the top.",
      "Connection requests, when any are waiting, are at the top: Accept or Ignore.",
      "People you may know lists members with their headline and city. Press Connect to send a request; the row shows Sent until they answer, and a tick once you are connected.",
      "Tap a name to open the member's page, with Follow, Message and their posts. On a computer, Follow is also on each row.",
      "Your connections and the requests you sent are listed on Home under the Network tab."
    ],
    "tip": "Add your photo and courts to your profile first: colleagues recognise a face and look for people from their court.",
    "permission": null,
    "featured": true
  },
  {
    "id": "person",
    "title": "A member's page",
    "path": "/app/people/:id",
    "summary": "A colleague's profile and posts, with Connect, Follow, Message and Block.",
    "steps": [
      "The card at the top has the member's name, headline and city, and the buttons: Connect (it reads Request sent until they answer, then Connected), Follow, Message and Block.",
      "Message opens a conversation with the member in Messages.",
      "Below are their Professional profile (role, about, areas of practice, Bar Council), Education & career, Location & contact, and their posts, which you can like, comment on, repost and save as on Home; more load as you reach the end. Each member chooses who sees each part, so some of it may be hidden from you.",
      "Block hides their posts and messages from you and stops them contacting you. Unblock is on the same page, and under Settings → Privacy & data → Blocked members."
    ],
    "tip": "Colleagues see your own page the same way: fill it in under My profile.",
    "permission": null,
    "featured": false
  },
  {
    "id": "groups",
    "title": "Groups",
    "path": "/app/groups",
    "summary": "Communities of the fraternity: the bar of your court, your college, your chamber or your firm.",
    "steps": [
      "Discover lists every group; My groups lists the ones you joined. Each row shows the number of members, whether it is a Community or a Firm page, and Private when joining needs approval.",
      "Press Join on a public group, or Request on a private one (an admin of the group approves it). Groups you are in show Joined.",
      "Invitations to groups appear at the top: Accept or Decline.",
      "Create starts your own group or firm page: a name, a description, the type, and Public (anyone can join) or Private (approval required).",
      "Group admins: open the group, go to Members, press Get invite link and share it on WhatsApp. Anyone who opens it joins at once; new people sign up first."
    ],
    "tip": "A post in a group is seen by its members only. Reset the invite link if it was shared too widely; the old one stops working.",
    "permission": null,
    "featured": true
  },
  {
    "id": "group",
    "title": "A group's page",
    "path": "/app/groups/:id",
    "summary": "Read and post in a group, see its members and invite colleagues.",
    "steps": [
      "Join, or Request to join a private group, to see its feed and members. Once you are in, Share sends the group to colleagues and Leave is on the same row.",
      "Feed: post in the group from the line at the top (the photo and camera buttons add pictures, up to four). Posts look and work as they do on Home: Like (hold it on a phone, or rest the mouse on it, for Insightful, Celebrate, Support or Curious), Comment, Repost and Share, with Connect beside a member you do not know yet. Repost puts the post at the top of this group again under your name, at once or with a few words of your own; it stays in the group and does not go to the home feed. More posts load as you reach the end.",
      "The three dots on a group post: Save keeps it under Saved posts (the Showing line above the posts switches between All posts and Saved posts, for this group), Copy text copies it, Report post sends it to the Grievance Cell and Block hides its author from you. The group's owner and admins can delete any post or comment.",
      "Members: everyone in the group, with the owner and admins marked. Tap a name to open the member's page.",
      "Admins and the owner, under Members: Get invite link gives one link for a whole bar association, college or chamber (Share link, Copy, Reset); Invite from my network invites people one by one; Join requests are approved or ignored.",
      "The owner can make a member an admin or remove a member (the ⋮ next to the name), and delete the group (the ⋮ at the top)."
    ],
    "tip": "What is posted in a group stays in the group: only its members see it.",
    "permission": null,
    "featured": false
  },
  {
    "id": "messages",
    "title": "Messages",
    "path": "/app/messages",
    "summary": "Direct conversations with colleagues.",
    "steps": [
      "Open Messages from the menu, or on a phone from the bar at the bottom or the chat icon at the top.",
      "The pencil icon starts a new conversation: pick a member from the list. Message on a member's page does the same.",
      "Tap a conversation to open it, write in the box and press Enter or the send arrow. On a phone, the back arrow returns to the list.",
      "A number next to a conversation counts its unread messages. A dot on the picture means the member is online, and typing… shows while they write."
    ],
    "tip": "If a member troubles you, block them from their page: their messages disappear for you and they cannot message you again.",
    "permission": null,
    "featured": true
  },
  {
    "id": "marketplace",
    "title": "Marketplace",
    "path": "/app/marketplace",
    "summary": "Browse professional service listings.",
    "steps": [
      "Browse or search listings.",
      "Open a listing to review its details and available actions."
    ],
    "tip": "Use listing details to check the scope of a service before proceeding.",
    "permission": "marketplace:read",
    "featured": true
  },
  {
    "id": "analytics",
    "title": "Analytics",
    "path": "/app/analytics",
    "summary": "Review practice performance and trends.",
    "steps": [
      "Open Analytics and select the available reporting filters.",
      "Review the displayed metrics in the context of the selected period."
    ],
    "tip": "A report’s date range matters: compare equivalent periods when assessing trends.",
    "permission": "analytics:view",
    "featured": true
  },
  {
    "id": "profile",
    "title": "My profile and visiting card",
    "path": "/app/profile",
    "summary": "How colleagues see you: your photo, headline, practice, courts, education and contact.",
    "steps": [
      "Open My profile from the menu or the account menu (your picture, top right). Tap the picture on the page to add or change your photo.",
      "Edit profile opens the form: Professional identity, Practice and enrolment (areas of expertise, courts and forums, working languages), Education and career, Location, Professional contact and Publications. Press Save profile when you are done.",
      "Each part has its own audience: choose who sees it from the list at its top right. Professional contact is hidden unless you choose otherwise.",
      "Under Digital visiting card, choose Show QR for a colleague to scan, or vCard to download your contact card.",
      "Under Invite colleagues, send your own link on WhatsApp or any app; the card counts who joined through it, towards the Founding Member badge.",
      "Under Your court record, find your name as the court spells it and press This is me: the public page of your recorded appearances (vidhisangh.com/advocates/…) then links to your profile. A claim whose name differs from the court's spelling waits for review.",
      "Public profile page: switch it on for a page at vidhisangh.com/in/your-name that anyone can open and search engines can list. It shows only the parts you set to Everyone, never your phone, email or address.",
      "Bar enrolment verification: enter your enrolment number and Bar Council and press Request verification. Your profile shows Verification pending, then Verified.",
      "Your posts, at the end of the page: everything you have posted, the newest first, the ones for connections only included. More load as you reach the end; the three dots on a post delete it."
    ],
    "tip": "Your photo and your courts come first: colleagues recognise a face and look for people from their court.",
    "permission": null,
    "featured": true
  },
  {
    "id": "settings",
    "title": "Settings",
    "path": "/app/settings",
    "summary": "Your account: appearance and language, security, notifications and privacy.",
    "steps": [
      "Open Settings from the menu on the left or from the account menu (your picture, top right).",
      "Open a tile: Appearance, Account Security, Notifications, Privacy & data, or Trust & compliance."
    ],
    "tip": "Privacy & data is where you choose who can find you in the directory.",
    "permission": null,
    "featured": true
  },
  {
    "id": "settings-appearance",
    "title": "Appearance",
    "path": "/app/settings/appearance",
    "summary": "Language, light or dark theme and accent colour, saved on this device.",
    "steps": [
      "Interface language: English or हिन्दी. Most of the app is in English for now.",
      "Theme: Light, Dark, or System to follow your phone or computer.",
      "Accent colour: the colour of buttons, links and highlights across the app."
    ],
    "tip": "The account menu (your picture, top right) switches between the light and dark theme in one tap.",
    "permission": null,
    "featured": false
  },
  {
    "id": "settings-notifications",
    "title": "Notification preferences",
    "path": "/app/settings/notifications",
    "summary": "Choose where notifications reach you: in the app, by email or on your phone.",
    "steps": [
      "Your network by email: a short morning email when there is something new for you (connection requests waiting, new posts from colleagues, people who joined from your city), otherwise only on Mondays. Switch it off here if you do not want it.",
      "Below it, each row is a channel with a switch. In-app (the bell at the top) is always on; Email goes to your account email; Push (mobile app) reaches your phone when the VidhiSangh app is allowed to send notifications.",
      "Switch a channel off and nothing more is sent that way; with Email off, the morning email is paused too.",
      "Recent deliveries lists what was sent, by which channel, and whether it went through."
    ],
    "tip": "The bell at the top lists your notifications, such as a connection request or its acceptance; Mark all read clears the count.",
    "permission": null,
    "featured": false
  },
  {
    "id": "settings-security",
    "title": "Account security",
    "path": "/app/settings/security",
    "summary": "Your password, passkeys and the browsers and devices that are signed in.",
    "steps": [
      "Change password: changing it signs out every browser and device, including this one.",
      "Passkeys: add one to sign in with your fingerprint, face or screen lock instead of a password; remove one you no longer use.",
      "Signed-in browsers and devices: each row is a sign-in. Sign out one, or Sign out all other sessions."
    ],
    "tip": "Lost a phone or used a shared computer? Sign out all other sessions, then change your password.",
    "permission": null,
    "featured": false
  },
  {
    "id": "settings-privacy",
    "title": "Privacy and data",
    "path": "/app/settings/privacy",
    "summary": "Who can find you, your public page, the members you blocked, and your data.",
    "steps": [
      "Directory listing: Listed means colleagues can find you under My network; switch to Hidden to withdraw. While listed, choose who can see you: My connections, Members of my groups, My bar or Everyone.",
      "Judicial officers are not visible to other members unless they choose an audience here (Who may see me).",
      "Public profile page: a separate choice, off unless you turn it on, for a page outside the app that search engines can list.",
      "Blocked members: everyone you blocked, each with Unblock.",
      "Download my data gives a file with everything VidhiSangh holds about you.",
      "Delete my account asks for your password. Your account is anonymised at once and your directory profile is removed; posts and messages you wrote stay, attributed to “Deleted user”."
    ],
    "tip": "The Grievance Officer's name and email are at the bottom of this page, with the privacy notice and the terms.",
    "permission": null,
    "featured": false
  },
  {
    "id": "settings-counsel-rates",
    "title": "Counsel rates",
    "path": "/app/settings/counsel-rates",
    "summary": "Maintain billing rates for counsel.",
    "steps": [
      "Select counsel and add a rate with its effective dates.",
      "Use End today when an existing rate should stop applying."
    ],
    "tip": "Effective dates let you retain historical rates rather than overwrite them.",
    "permission": null,
    "featured": false
  },
  {
    "id": "settings-billing-branding",
    "title": "Billing documents & branding",
    "path": "/app/settings/billing-branding",
    "summary": "Customise your billing documents.",
    "steps": [
      "Choose a document template and enter firm identity.",
      "Review numbering prefixes and save your settings."
    ],
    "tip": "Templates and numbering prefixes are managed together here.",
    "permission": null,
    "featured": false
  },
  {
    "id": "admin-feature-flags",
    "title": "Feature flags",
    "path": "/app/admin/feature-flags",
    "summary": "Manage feature availability.",
    "steps": [
      "Open this settings area with an authorised administrator account.",
      "Review the current configuration before using the available management actions."
    ],
    "tip": "Feature availability can also depend on user permissions.",
    "permission": null,
    "featured": false
  },
  {
    "id": "admin-subscription",
    "title": "Subscription",
    "path": "/app/admin/subscription",
    "summary": "Review the organisation’s plan.",
    "steps": [
      "Open this settings area with an authorised administrator account.",
      "Review the current configuration before using the available management actions."
    ],
    "tip": "Review plan limits when a feature is unavailable.",
    "permission": null,
    "featured": false
  },
  {
    "id": "admin-users",
    "title": "Users and roles",
    "path": "/app/admin/users",
    "summary": "Manage organisation membership and access.",
    "steps": [
      "Open this settings area with an authorised administrator account.",
      "Review the current configuration before using the available management actions."
    ],
    "tip": "A user’s role determines which navigation items and actions are available.",
    "permission": null,
    "featured": false
  },
  {
    "id": "admin-audit",
    "title": "Audit log",
    "path": "/app/admin/audit",
    "summary": "Review recorded organisation activity.",
    "steps": [
      "Open this settings area with an authorised administrator account.",
      "Review the current configuration before using the available management actions."
    ],
    "tip": "Use the available filters to narrow down an event before reviewing its details.",
    "permission": null,
    "featured": false
  },
  {
    "id": "admin-system",
    "title": "System settings",
    "path": "/app/admin/system",
    "summary": "Review organisation system configuration.",
    "steps": [
      "Open this settings area with an authorised administrator account.",
      "Review the current configuration before using the available management actions."
    ],
    "tip": "Provider configuration affects features such as external case lookups.",
    "permission": null,
    "featured": false
  },
  {
    "id": "admin-webhooks",
    "title": "Webhooks",
    "path": "/app/admin/webhooks",
    "summary": "Configure integrations that receive event notifications.",
    "steps": [
      "Open this settings area with an authorised administrator account.",
      "Review the current configuration before using the available management actions."
    ],
    "tip": "Review an integration’s delivery information when investigating a missing event.",
    "permission": null,
    "featured": false
  },
  {
    "id": "admin-api-keys",
    "title": "API keys",
    "path": "/app/admin/api-keys",
    "summary": "Manage credentials for integrations.",
    "steps": [
      "Open this settings area with an authorised administrator account.",
      "Review the current configuration before using the available management actions."
    ],
    "tip": "Give integrations only the access they need and revoke unused keys.",
    "permission": null,
    "featured": false
  },
  {
    "id": "sign",
    "title": "Sign a document",
    "path": "/esign/:token",
    "summary": "Review and sign a document shared with you.",
    "steps": [
      "Review the document and recipient details.",
      "Follow the email verification and consent steps before completing your signature."
    ],
    "tip": "Ask the sender for a new link if this signing invitation has expired.",
    "permission": null,
    "featured": false
  },
  {
    "id": "unsubscribe",
    "title": "Stop invitation emails",
    "path": "/unsubscribe/:token",
    "summary": "Remove your address from VidhiSangh invitation emails.",
    "steps": [
      "Tap Unsubscribe to confirm.",
      "Your address goes on the do-not-email list and is never emailed again."
    ],
    "tip": "Your mail app's own Unsubscribe button works too, without opening this page.",
    "permission": null,
    "featured": false
  },
  {
    "id": "connect-accept",
    "title": "Accept a connection request from an email",
    "path": "/connect/:token",
    "summary": "A member asked to connect with you; one tap accepts, signed in or not.",
    "steps": [
      "The page shows who is asking, their headline and city, and any note they wrote.",
      "Tap Accept: you are connected at once, and they are told. No sign-in is needed, the link is yours alone.",
      "Not interested? Leave it. The request stays in the app under My network, where you can ignore it."
    ],
    "tip": "Each Accept link works once and for 90 days. Turn these emails off under Settings → Notifications → Email.",
    "permission": null,
    "featured": false
  },
  {
    "id": "join-group",
    "title": "Join a group from an invite link",
    "path": "/join/:code",
    "summary": "Join a bar association, college or chamber group someone shared with you.",
    "steps": [
      "Open the invite link: it shows the group and how many members it has.",
      "Signed in: tap Join the group. New to VidhiSangh: sign up first and you are added as soon as you are in."
    ],
    "tip": "If the link says it has expired, ask the group's admin for a new one.",
    "permission": null,
    "featured": false
  },
  {
    "id": "kyc",
    "title": "Client KYC form",
    "path": "/kyc/:token",
    "summary": "Confirm your client details.",
    "steps": [
      "Check your details and communication preferences.",
      "Read the privacy notice and confirmation before submitting."
    ],
    "tip": "You can choose the contact channels you consent to on the form.",
    "permission": null,
    "featured": false
  },
  {
    "id": "portal",
    "title": "Client portal",
    "path": "/portal/:token",
    "summary": "View case information shared by your legal team.",
    "steps": [
      "Review the matter information and shared items.",
      "Contact your legal team if access has expired or an item is missing."
    ],
    "tip": "The portal shows information your legal team has chosen to share.",
    "permission": null,
    "featured": false
  },
  {
    "id": "pay",
    "title": "Pay an invoice",
    "path": "/pay/:token",
    "summary": "Review an invoice shared with you.",
    "steps": [
      "Check the invoice and amount due.",
      "Follow the available payment instructions."
    ],
    "tip": "Keep the payment reference for reconciliation with your legal team.",
    "permission": null,
    "featured": false
  },
  {
    "id": "verify-invoice",
    "title": "Verify an invoice",
    "path": "/verify/invoice/:code",
    "summary": "Check a billing document’s verification record.",
    "steps": [
      "Compare the displayed record with the document you received."
    ],
    "tip": "The invoice QR code opens this verification page.",
    "permission": null,
    "featured": false
  },
  {
    "id": "privacy-notice",
    "title": "Privacy notice",
    "path": "/privacy",
    "summary": "Read how personal data is handled.",
    "steps": [
      "Review the notice and its contact information."
    ],
    "tip": "Your account also has Privacy and data settings for available data choices.",
    "permission": null,
    "featured": false
  },
  {
    "id": "terms",
    "title": "Terms",
    "path": "/terms",
    "summary": "Read the terms for using VidhiSangh.",
    "steps": [
      "Review the terms and associated schedules."
    ],
    "tip": "Use the support desk if you need assistance with your account.",
    "permission": null,
    "featured": false
  },
  {
    "id": "trust",
    "title": "Security and privacy status",
    "path": "/trust",
    "summary": "Review the published security and privacy status.",
    "steps": [
      "Read the status and any stated limitations."
    ],
    "tip": "This page distinguishes available controls from work still in progress.",
    "permission": null,
    "featured": false
  },
  {
    "id": "about",
    "title": "About VidhiSangh",
    "path": "/about",
    "summary": "What VidhiSangh is and who builds it: developed and managed by Simson Softwares Private Limited.",
    "steps": [
      "Read what VidhiSangh offers and who it is for.",
      "Use the contact address on the page for questions, complaints or data requests."
    ],
    "tip": "VidhiSangh does not advertise or solicit work for advocates.",
    "permission": null,
    "featured": false
  },
  {
    "id": "platform-admin",
    "title": "Platform administration",
    "path": "/platform-admin",
    "summary": "Manage authorised platform operations.",
    "steps": [
      "Review the administration area available to your account.",
      "Check the target organisation before taking an action."
    ],
    "tip": "Platform administration is separate from an organisation’s Settings.",
    "permission": null,
    "featured": false
  },
  {
    "id": "app-platform-admin",
    "title": "Platform admin in the app",
    "path": "/app/platform-admin",
    "summary": "For VidhiSangh administrators: registrations and growth, members, firms, content and grievances, inside the app.",
    "steps": [
      "Open Platform admin from the menu (shown only to administrators).",
      "Start on Growth for sign-ups by day, week and month; switch sections with the tabs at the top.",
      "Give a reason when blocking a member or removing content: every action is recorded."
    ],
    "tip": "The same console is also at admin.vidhisangh.com on a computer.",
    "permission": null,
    "featured": false
  },
  {
    "id": "auth-login",
    "title": "Sign in",
    "path": "/auth/login",
    "summary": "Access your VidhiSangh account.",
    "steps": [
      "Follow the instructions on this page.",
      "For an expired email link, return to sign-in and request a new link using the relevant recovery flow."
    ],
    "tip": "Never share your password, one-time codes or recovery links.",
    "permission": null,
    "featured": false
  },
  {
    "id": "auth-register",
    "title": "Create an account",
    "path": "/auth/register",
    "summary": "Access your VidhiSangh account.",
    "steps": [
      "Follow the instructions on this page.",
      "For an expired email link, return to sign-in and request a new link using the relevant recovery flow."
    ],
    "tip": "Never share your password, one-time codes or recovery links.",
    "permission": null,
    "featured": false
  },
  {
    "id": "auth-callback",
    "title": "Complete sign-in",
    "path": "/auth/callback",
    "summary": "Access your VidhiSangh account.",
    "steps": [
      "Follow the instructions on this page.",
      "For an expired email link, return to sign-in and request a new link using the relevant recovery flow."
    ],
    "tip": "Never share your password, one-time codes or recovery links.",
    "permission": null,
    "featured": false
  },
  {
    "id": "auth-forgot",
    "title": "Forgot password",
    "path": "/auth/forgot",
    "summary": "Access your VidhiSangh account.",
    "steps": [
      "Follow the instructions on this page.",
      "For an expired email link, return to sign-in and request a new link using the relevant recovery flow."
    ],
    "tip": "Never share your password, one-time codes or recovery links.",
    "permission": null,
    "featured": false
  },
  {
    "id": "auth-reset",
    "title": "Reset password",
    "path": "/auth/reset/:token",
    "summary": "Access your VidhiSangh account.",
    "steps": [
      "Follow the instructions on this page.",
      "For an expired email link, return to sign-in and request a new link using the relevant recovery flow."
    ],
    "tip": "Never share your password, one-time codes or recovery links.",
    "permission": null,
    "featured": false
  },
  {
    "id": "auth-verify-email",
    "title": "Verify email",
    "path": "/auth/verify-email/:token",
    "summary": "Access your VidhiSangh account.",
    "steps": [
      "Follow the instructions on this page.",
      "For an expired email link, return to sign-in and request a new link using the relevant recovery flow."
    ],
    "tip": "Never share your password, one-time codes or recovery links.",
    "permission": null,
    "featured": false
  },
  {
    "id": "auth-change-password",
    "title": "Change password",
    "path": "/auth/change-password",
    "summary": "Access your VidhiSangh account.",
    "steps": [
      "Follow the instructions on this page.",
      "For an expired email link, return to sign-in and request a new link using the relevant recovery flow."
    ],
    "tip": "Never share your password, one-time codes or recovery links.",
    "permission": null,
    "featured": false
  },
  {
    "id": "help",
    "title": "Help and feature tour",
    "path": "/app/help",
    "summary": "How to use VidhiSangh, the professional network of India's legal fraternity.",
    "steps": [
      "Search the help library or choose a topic below.",
      "Start the feature tour for a short walk through Home, posting, your network, groups, messages and your profile."
    ],
    "tip": "On a computer the Help and light-bulb buttons at the top explain the page you are on; on a phone, open Help from the account menu.",
    "permission": null,
    "featured": false
  }
];

/** `isRetired` of core/product/network-only.ts. Passed in, not imported: this file stays free of Angular so
 *  tests/help-content.test.mjs can load it in plain Node. */
export type RetiredCheck = (path: string | undefined) => boolean;

/** Public pages opened from a link that a feature inside the app sends out, and the feature each belongs to. */
const LINK_PAGE_FEATURE: Readonly<Record<string, string>> = {
  sign: 'documents', kyc: 'clients', portal: 'matters', pay: 'billing', 'verify-invoice': 'billing',
};

/** The help centre and the tour open with these, in this order. */
const NETWORK_FIRST: readonly string[] = ['dashboard', 'posting', 'network', 'people', 'groups', 'messages', 'profile'];

/** The route under /app that a topic explains, without its query ("matters/:id", "billing"); undefined for a public page. */
function appRoute(topic: HelpTopic): string | undefined {
  return topic.path.startsWith('/app/') ? topic.path.slice('/app/'.length).split('?')[0] : undefined;
}

/** Topics whose screen still exists: what the Help and light-bulb buttons of a page may show. */
export function screenTopics(retired: RetiredCheck): HelpTopic[] {
  return HELP_TOPICS.filter(topic => !retired(appRoute(topic)));
}

/**
 * Topics listed in the help centre, its search and the feature tour: the screens that exist, less the public
 * link pages of a retired feature (signing, KYC, client portal, invoice). Such a page still opens for someone
 * holding an old link and still explains itself there, but the library does not offer it.
 */
export function libraryTopics(retired: RetiredCheck): HelpTopic[] {
  const shown = screenTopics(retired).filter(topic => !retired(LINK_PAGE_FEATURE[topic.id]));
  // The network leads (owner, 30 Dec 2026); the practice tools follow in the order of the menu.
  const lead = (topic: HelpTopic) => { const at = NETWORK_FIRST.indexOf(topic.id); return at < 0 ? NETWORK_FIRST.length : at; };
  return shown.map((topic, at) => ({ topic, at })).sort((a, b) => lead(a.topic) - lead(b.topic) || a.at - b.at).map(x => x.topic);
}

/** Match complete route segments; specific detail routes win over parameter routes.
 * Only known view selectors are read. IDs, signing tokens and unrelated queries
 * never enter a help URL, storage or analytics. Pass `screenTopics(isRetired)` as
 * `topics` so that a retired screen resolves to the general help topic.
 */
export function topicForUrl(url: string, topics: readonly HelpTopic[] = HELP_TOPICS): HelpTopic {
  const general = HELP_TOPICS.find(t => t.id === 'help')!;
  const parsed = new URL(url, 'https://help.local');
  const path = parsed.pathname.replace(/\/$/, '');
  if (path === '/help') return general;
  const matches = topics.filter(topic => {
    const candidate = new URL(topic.path, 'https://help.local');
    const expected = candidate.pathname.split('/');
    const actual = path.split('/');
    let queryMatches = true;
    candidate.searchParams.forEach((value, key) => {
      if (parsed.searchParams.get(key) !== value) queryMatches = false;
    });
    return expected.length === actual.length && expected.every((part, i) => part.startsWith(':') || part === actual[i]) &&
      queryMatches;
  });
  matches.sort((a, b) => specificity(b.path) - specificity(a.path));
  return matches[0] ?? general;
}
function specificity(path: string): number {
  const url = new URL(path, 'https://help.local');
  return url.pathname.split('/').filter(part => part && !part.startsWith(':')).length * 10 + (url.search ? 1 : 0);
}
