# VidhiSangh Android and iOS apps

The apps are the Angular frontend packaged with **Capacitor 8**. One codebase
serves the website and both apps. The app bundles its own copy of the frontend,
including the bare-act PDFs, so it opens without a network. It talks to the live
API at `https://vidhisangh.com/api/v1`.

| | |
|---|---|
| App ID (both stores) | `com.vidhisangh.app`. Permanent: changing it creates a different app. |
| Display name | VidhiSangh |
| Version | Android `versionCode 1` / `versionName 1.0.0`; iOS `MARKETING_VERSION 1.0.0` / build `1` |
| Android | min SDK 24 (Android 7), target and compile SDK 36 (Android 16) |
| iOS | iOS 15+, iPhone and iPad, Swift Package Manager (no CocoaPods) |
| Native plugins | App (back button), Filesystem + Share (downloads), Splash Screen |

## How the app differs from the website

| Concern | Website | App |
|---|---|---|
| Page origin | `https://vidhisangh.com` | `https://localhost` (Android), `capacitor://localhost` (iOS) |
| API calls | same-origin `fetch` | `CapacitorHttp` patches `fetch`/XHR onto the native HTTP stack |
| Refresh cookie (`vs_refresh`, HttpOnly, SameSite=Strict) | browser cookie jar | OS cookie store via native HTTP. A WebView request from localhost would be cross-site and never carry it |
| Service worker | on | off: assets ship inside the app |
| File downloads | hidden `<a download>` | `core/platform/save-file.ts` writes to the app cache and opens the system share sheet (Open, Save to Files, Drive, WhatsApp, Print) |
| Links for other people (pay, portal, judgment links) | `location.origin` | `publicOrigin()` returns `https://vidhisangh.com` |
| Act PDFs | shown in a frame | handed to the phone's PDF viewer; Android WebView cannot render PDFs |
| Passkeys and SSO buttons | shown | hidden: both are bound to the vidhisangh.com origin (see open items) |
| Android back button | n/a | walks the app's history; exits on the dashboard or login screen |
| vidhisangh.com links (from 1.0.6) | open the page | `/app/…`, `/join/…`, `/auth/verify-email/…`, `/auth/reset/…` open in the app (App Links, `core/platform/app-links.ts`); everything else stays in the browser |
| Store rating (from 1.0.6) | n/a | Play's rating sheet now and then (`core/platform/review-prompt.ts`, native `InAppReviewPlugin.java`) |

Use the canonical host **vidhisangh.com**, never www. The www host only proxies
plain API calls and has no WebSocket route, so real-time updates fail there.

Rules for new frontend code, enforced by `frontend/tests/mobile-app.test.mjs`:

- Save files with `saveBlob()` from `@core/platform/save-file`, never an anchor with `download`.
- Build shareable links with `publicOrigin()` from `@core/platform/platform`, never `location.origin`.
- Use `isNativeApp()` for anything that must behave differently in the app.

## Files

| Path | What it is |
|---|---|
| `frontend/capacitor.config.ts` | App ID, web folder, native HTTP on, bridge logging off, splash, safe-area handling |
| `frontend/src/environments/environment.mobile.ts` | Absolute API and public URLs for the app build |
| `angular.json` → `configurations.mobile` | Swaps in the mobile environment, no service worker, output to `dist-mobile/` so an app build can never be deployed to the website |
| `frontend/src/app/core/platform/` | `platform.ts`, `save-file.ts`, `native-shell.ts` (safe area, back button, splash) |
| `frontend/android/`, `frontend/ios/` | Native projects. Commit them; `npx cap sync` regenerates only the copied web assets and plugin lists |
| `frontend/resources/` | Icon and splash SVG sources plus `generate.sh`, which renders every platform size |

## Build: Android (Linux, macOS or Windows)

Needs JDK 21 with `javac` and the Android SDK (platform 36, build-tools 36).
On the Linux dev box these live in `~/.local/jdk/jdk-21*` and `~/Android/Sdk`.

```
cd frontend
export JAVA_HOME=~/.local/jdk/jdk-21.0.12.1+1 ANDROID_HOME=~/Android/Sdk
npm run build:mobile                          # ng build -c production,mobile && cap sync
cd android && ./gradlew assembleDebug         # app/build/outputs/apk/debug/app-debug.apk
```

Release builds are signed with the **upload key**, kept outside git:

```
export VIDHISANGH_KEYSTORE_PROPERTIES=~/.vidhisangh-signing/android/keystore.properties
cd frontend/android && ./gradlew bundleRelease assembleRelease
# app/build/outputs/bundle/release/app-release.aab   -> upload to Google Play
# app/build/outputs/apk/release/app-release.apk      -> direct install / testers
```

Upload to Play without the console (20 Dec 2026): the service account key is at
`~/.config/vidhisangh/play_service_account.json` (0600, owner's laptop only).

```
PLAY_KEY=~/.config/vidhisangh/play_service_account.json backend/.venv-linux/bin/python frontend/scripts/play_upload.py check
PLAY_KEY=… backend/.venv-linux/bin/python frontend/scripts/play_upload.py upload app-release.aab production "<notes>" 1.0.7
```

`upload` adds the bundle, replaces the track's release with it (`status: completed`, full rollout) and
commits, which sends it to Google's review. After it, publish live updates for the new versionCode.

The properties file holds `storeFile`, `storePassword`, `keyAlias`, `keyPassword`.
Without it, release builds come out unsigned and debug builds are unaffected.
Upload key certificate SHA-256 (Play app signing key `2E:16:…:43:99` is in `public/.well-known/assetlinks.json` too, added 22 Oct 2026):
`BD:85:F0:FA:35:6D:22:94:24:FD:06:C2:A0:3B:23:58:12:86:28:93:3E:53:D9:A8:F8:37:3C:6A:44:ED:00:4F`.
**Back up the keystore and its properties file off this laptop.** With Play App
Signing turned on, Google holds the real app signing key and a lost upload key can
be reset through Play support. Without it, a lost key means no further updates.

## Build: iOS (macOS with Xcode only)

iOS apps can only be compiled and signed on a Mac. Everything that can be prepared
without one was prepared on 18 November 2026; what is left is listed in order below.

**Already in the project** (`frontend/ios/App/`):

- `App/Info.plist`: display name, `ITSAppUsesNonExemptEncryption = false` (standard
  HTTPS only), camera and photo-library usage texts (iOS offers "Take Photo" in every
  file picker and the app crashes without them), `arm64` device capability.
- `App/App.entitlements` (referenced by `CODE_SIGN_ENTITLEMENTS`): push notifications
  (`aps-environment`) and Universal Links (`applinks:vidhisangh.com`). Xcode's automatic
  signing adds both capabilities to the App ID from this file.
- `App/PrivacyInfo.xcprivacy` (in the Resources build phase): no tracking, the data types
  the app handles, and the required-reason APIs (UserDefaults, file timestamps). The
  plugins carry their own manifests.
- `App/AppDelegate.swift`: APNs → Firebase Cloud Messaging token hand-off, guarded with
  `#if canImport(FirebaseMessaging)` so the project builds before the Firebase package
  exists; without Firebase the APNs token is still delivered to the plugin (the server
  cannot push to it, nothing breaks). Universal Links are handled by `SceneDelegate`.
- `public/.well-known/apple-app-site-association`: the same four path prefixes as
  Android (`app-links.ts`; `npm test` keeps the three in step), served by nginx as JSON.
  Team ID `UGGU8KL6CU` (registered 20 Nov 2026).
- Version `MARKETING_VERSION 1.0.6` (matches Android 1.0.6), build `1`; icon (1024 px
  single-size) and splash in `Assets.xcassets`; Swift Package Manager, no CocoaPods;
  the server's FCM message carries an `apns` block (default sound).

**On the Mac, in this order:**

1. Apple Developer Program (USD 99 a year) → App Store Connect → register the bundle
   ID `com.vidhisangh.app` and create the app. Done 20–21 Nov 2026: Team ID `UGGU8KL6CU`,
   App ID `com.vidhisangh.app` (Push Notifications, Associated Domains), App Store Connect
   app "VidhiSangh Legal Network", SKU `vidhisangh-ios`, Apple ID `6837590731`.
2. The Universal Links file `https://vidhisangh.com/.well-known/apple-app-site-association`
   already names `UGGU8KL6CU.com.vidhisangh.app` (deployed 20 Nov 2026); Apple's CDN reads
   it at install time. On the App ID, Push Notifications and Associated Domains are ticked.
3. Firebase console → project `vidhisangh-2c038` → Add app → iOS, bundle ID
   `com.vidhisangh.app` → download `GoogleService-Info.plist` into
   `frontend/ios/App/App/` and add it to the App target in Xcode (do not commit it).
   Then Project settings → Cloud Messaging → upload an **APNs authentication key**
   (.p8, created under Certificates, Identifiers & Profiles → Keys, "Apple Push
   Notifications service") with its Key ID and Team ID. Without this step the server's
   FCM pushes to iPhones fail.
4. `cd frontend && npm ci && npm run build:mobile && npx cap open ios`. Swift packages
   resolve on first open, including **FirebaseMessaging** (the `firebase-ios-sdk` package is
   already in the project; a "Copy Firebase config" build phase bundles
   `GoogleService-Info.plist` when the file is present and only warns when it is not).
5. App target → Signing & Capabilities → Team. Xcode registers the App ID with Push
   Notifications and Associated Domains from `App.entitlements`.
6. Run on a real iPhone (push and Universal Links do not work in the simulator): sign in,
   allow notifications, check the device appears in `push_devices` with platform `ios`,
   send yourself a test from the app (a connection request from another account), tap a
   `https://vidhisangh.com/app/daily` link in Notes and see it open the app.
7. Product → Archive → Distribute App → App Store Connect. Fill the privacy labels
   (Product → Archive → Generate Privacy Report lists them), screenshots (6.9" and 6.5"
   iPhone, 13" iPad), the demo reviewer account and the account-deletion path.
8. After the store build is live: `npm run publish:app-update -- --platform ios` publishes
   screens to iOS build `1`; bump `CURRENT_PROJECT_VERSION` on every store upload.

**How it was actually done (21 Nov 2026, no Mac at all).** The owner's machine holds a
private folder `~/.config/vidhisangh-ios/` (mode 700, never in the repo) with the Codemagic
API token, the App Store Connect API key (`AuthKey_<KeyID>.p8`, `key_id`, `issuer_id`), the
distribution certificate's private key and, once Firebase has the iOS app,
`GoogleService-Info.plist`. `start_ios_build.sh` there starts the `ios-testflight` workflow
through Codemagic's REST API and passes those secrets as per-build variables, so nothing is
stored in Codemagic and no team plan is needed. `asc.py builds|caps|profiles` queries App
Store Connect with the same key. Two things bit on the way: the `ios_signing` block only
fetches signing files already uploaded to Codemagic (replaced by
`app-store-connect fetch-signing-files --create`), and the App ID had been registered
without Associated Domains, so the generated profile lacked the entitlement and the
archive failed; the capability was enabled through the API (`bundleIdCapabilities`) and the
stale profile deleted so the next build regenerated it.

**Status (21 Nov 2026).** Build 1 of 1.0.6 is on TestFlight (internal group "VidhiSangh team")
and version 1.0.6 was **submitted for App Store review** the same day (resubmitted on build 2, which carries the Firebase config for push), with the listing filled
through the API (text, screenshots from `docs/store/app-store/`, categories, age rating, free
pricing worldwide, review contact and the demo account). Two Apple compliance questionnaires
(security, AI-generated content) and the App Privacy labels can only be answered in the web
interface and were done by the owner. The Firebase iOS app exists and its plist is in the owner's private folder; the APNs key
(`S387Z4YSD5`) must be uploaded under Firebase → Cloud Messaging for delivery to work.

**App Review, 22 Nov 2026.** Version 1.0.6 (build 2) was rejected; the reason is only in the
Resolution Center. Pre-emptively, the app no longer shows plan prices or a plan purchase
(App Store guideline 3.1.1): in the native app the Subscription screen shows the current plan
and usage only and the Settings tile is hidden (`isNativeApp()`); the website is unchanged.
Build 3 carries this, is attached to 1.0.6 and awaits resubmission once the rejection text is
known. TestFlight: internal group (team) and external group "VidhiSangh testers"
(ds@…, sushma@…); external builds need Apple's Beta App Review, one build per train at a time.

**Rejection reason (received 22 Nov): Guideline 2.1 Information Needed.** Apple asked for a
screen recording from a physical device (launch, sign-up, sign-in, account deletion, user content
with reporting and blocking, any paid content) plus written answers on purpose, setup, external
services, regional differences and regulation. The answers are in the App Review notes (set through
the API); member blocking and group-post reporting were built the same day (build 4). The recording
is made by the owner on the iPhone from TestFlight build 4 and attached with
`appStoreReviewAttachments` through the API before resubmission.

**iPhone status bar (24 Nov 2026).** The first TestFlight recordings showed the top bar under the
clock and battery: `index.html` lacked `viewport-fit=cover` and nothing applied
`env(safe-area-inset-top)`. Fixed in the shell top bar (`.vs-topbar` height and padding), the
sign-in layout (`.auth__panel`) and the messages height. Screens reach installed builds through
the live update (`publish-app-update --platform ios`); build 5 bundles them for App Review.

**Account deletion for solo members (27 Nov 2026).** The recording's deletion step hit "You are
the only active administrator of this organisation" — every sign-up is a one-person organisation,
so the last-admin guard blocked every solo advocate (and the reviewer's throwaway account).
`UserPrivacyService.erase` now cancels the organisation along with the account when the deleting
person is its only active member (tenant `cancelled`, `erase_after` = grace period, audit
`tenant.cancelled`); the guard stays for an only-admin who has colleagues. Backend change, so it
reaches every installed build at once. The demo account `play-review@…` is never deleted: it is
the one Apple signs in with.

**✅ Approved 30 Nov 2026 — 1.0.6 (build 5) is on the App Store:**
https://apps.apple.com/in/app/vidhisangh-legal-network/id6837590731 (release type "after
approval", so it went live on its own). The landing page and the Tell-a-friend message carry the
link next to the Play Store one. Next iOS release: bump `CURRENT_PROJECT_VERSION` (and
`MARKETING_VERSION` for a new train), run `start_ios_build.sh`, attach the build to a new version
in App Store Connect, submit; web-only changes keep going out by `publish-app-update --platform ios`.

**iPhone push, live since 30 Nov 2026.** Until then a direct FCM send to a registered iOS device
answered `401 THIRD_PARTY_AUTH_ERROR: Invalid APNs credential`, even after the APNs key
`AuthKey_S387Z4YSD5.p8` was uploaded in the Firebase console (Project settings → Cloud Messaging →
Apple app configuration → APNs Authentication Key; no API). The key was the problem: a JWT signed
with it (`iss` = Team ID, `kid` = Key ID, ES256) sent to `api.push.apple.com` with a dummy device
token got `403 BadEnvironmentKeyInToken`, while `api.sandbox.push.apple.com` got `400 BadDeviceToken`
(authenticated, token rejected as expected). Apple's newer APNs keys carry an environment, and that
one was **Sandbox only**; App Store and TestFlight builds use production APNs. A new key
`WK8ATFBUKF` created with **Environment: Sandbox & Production** (in the key folder) answers
`BadDeviceToken` on both hosts; uploaded in Firebase in place of the old one, FCM returned 200 for
both registered iOS devices. To check again: the curl probe above with the key, then a transient
unit with the `fcm_key` credential
(`sudo systemd-run --wait --pipe --collect --uid=ubuntu -p WorkingDirectory=/opt/vidhisangh/backend -p
EnvironmentFile=/opt/vidhisangh/backend/.env -p Environment=PYTHONPATH=/opt/vidhisangh/backend -p
LoadCredentialEncrypted=fcm_key:/etc/credstore.encrypted/vidhisangh.fcm_key …`; `%d` is not expanded
on transient units, read `$CREDENTIALS_DIRECTORY/fcm_key`) posting one message to a `push_devices`
token with `platform='ios'`. The daily brief's push counts are the ongoing check.

**Resubmission state (27 Nov 2026).** The owner's 5-minute iPhone recording (sign-up attempt,
sign-in, post, people, research, matter, settings, account deletion) is attached to version 1.0.6
as an App Review attachment (`~/.config/vidhisangh-ios/asc_attach.py <version-id> <file>`:
reserve → chunked upload → commit with MD5; state COMPLETE). It does not show Block or Report,
which Apple named, so the owner recorded a second clip (Report a post with reason and
confirmation; member page → Block → confirm → Unblock). **Only one attachment is allowed per
version**, so the two clips were joined with ffmpeg (concat demuxer, re-encoded 30 fps) into one
7:33 video, the first attachment deleted and the joined file uploaded; the review notes end with
the timings of each step. **Resubmitted 27 Nov 2026 (WAITING_FOR_REVIEW)** with build 5. The
API sequence that worked: PATCH the rejected `reviewSubmissionItem` with `resolved: true`
(state → READY_FOR_REVIEW), then PATCH the `reviewSubmission` with `submitted: true`. Trying
`submitted` first gives "Version is not ready to be submitted yet"; creating a second
`reviewSubmission` is refused (the version already belongs to the first) and the empty one
cannot be deleted or cancelled. The sign-out call after deletion
used to toast "No active session matched the request" (400 from `/auth/logout`); it is now
silent (`SILENT_ERRORS` context) and shipped by live update.

**Without a Mac: Codemagic.** `codemagic.yaml` at the repo root builds, signs and uploads
to TestFlight on Codemagic's hosted Macs (free tier: 500 minutes a month; a build is about
15). Steps 4 to 7 above become: in Codemagic, connect the repo, add the App Store Connect
API key as the integration "VidhiSangh", add the base64 of `GoogleService-Info.plist` as
the secret variable `GOOGLE_SERVICE_INFO_PLIST` in the group `firebase`, and start the
`ios-testflight` workflow. Signing certificates and the provisioning profile are created
through the API key. TestFlight then installs on an iPhone for the device test in step 6;
App Store Connect still needs the listing, screenshots, privacy labels and the demo
account before submission for review.

## iOS 1.0.7 (build 6): Share to VidhiSangh — 21 December 2026
- **Share Extension** target `ShareExtension` (`ios/App/ShareExtension/`, bundle `com.vidhisangh.app.share`, product
  `ShareExtension.appex`, embedded by the app's "Embed Foundation Extensions" phase). It appears as *VidhiSangh* in any
  app's share sheet for text, one link and up to four photos, writes `ShareInbox/item.json` + `img-N.jpg` (JPEG, ≤2048 px)
  into the App Group `group.com.vidhisangh.app`, then opens `vidhisangh://share` (the app's new URL scheme; `app-links.ts`
  ignores non-https links). If the app cannot be opened it says "Saved. Open VidhiSangh to finish your post."
- **App side**: `App/ShareInboxPlugin.swift` (jsName `ShareInbox`, the same `take()` / `shareReceived` contract as
  Android's `ShareInboxPlugin.java`), registered by `VidhiSanghBridgeViewController` (SceneDelegate and Main.storyboard use
  it). `share-inbox.ts` needed no change: the post sheet opens with the text and photos.
- **Apple setup**: App Group `group.com.vidhisangh.app` (owner, 21 Dec); App IDs `com.vidhisangh.app` and
  `com.vidhisangh.app.share` both have App Groups (enabled through the API) with the group assigned in the developer portal
  (Apple's API cannot assign it). Codemagic fetches an App Store profile for each bundle ID.
- **Both targets carry the same version** (`MARKETING_VERSION` 1.0.7, `CURRENT_PROJECT_VERSION` 6); `tests/mobile-app.test.mjs`
  checks it. After this build, live updates go to iOS build 6 by default: publish with `--platform ios --also 5=1.0.6 --also 4=1.0.6`.

## Icons and splash screens

Edit the SVGs in `frontend/resources/` and run `frontend/resources/generate.sh`.
It needs `google-chrome` and ImageMagick. It writes the iOS 1024 px icon and
splash, Android legacy, round and adaptive icon layers for every density (the
foreground also serves as the Android 13+ themed icon), and Android splash images.

## Live screen updates (since 1.0.3, 14 October 2026)

Screen, text and style changes reach installed apps without a store update.
The app ships its screens built in; on each launch it reads
`https://vidhisangh.com/app-updates/latest`, downloads only the files that
changed (hash-checked, identical files copied from the built-in screens) and
switches when the user next leaves and reopens the app. Code:
`src/app/core/platform/live-update.ts` with the `@capgo/capacitor-updater`
plugin in manual mode. No Capgo cloud service is used: update checks, stats and
channel calls are switched off in `capacitor.config.ts` (a test enforces this).

To publish (from `frontend/`, after the website deploy so both match):

```
npm run publish:app-update                    # Android
npm run publish:app-update -- --platform ios  # iOS
npm run publish:app-update -- --dry-run       # build and count files only
```

- A release targets exactly one native build (Android `versionCode`, iOS
  `CURRENT_PROJECT_VERSION`) read from the project, so screens never run on
  native code they were not built with. After a store update, publish again for
  the new build.
- **While a store update is rolling out or in review, phones on the previous
  build get nothing new** unless you also publish to it:
  `npm run publish:app-update -- --also 5=1.0.4` (repeatable). Safe only when
  every plugin added since that build is optional in the JS (push.ts,
  review-prompt.ts check for it). Missed on 21–22 Oct 2026: the owner's phone,
  still on 1.0.4 (build 5), received none of six updates published for build 6.
  Which builds are still checking: `grep app-updates/latest` in the nginx log
  (the user agent shows the phone, not the build; the download pattern does).
- A store update discards downloaded screens (`resetWhenUpdate`).
- **A fresh download has status `pending`**, not `success` (that comes only after
  it has started once). From 20 to 22 Oct 2026 the app only switched to `success`
  bundles, so every phone on 1.0.5, and 1.0.4 after its 21 Oct update, downloaded
  updates and never used them; only a store update (1.0.6) could fix it. Verified
  on the emulator 22 Oct: launch 1 downloads (`pending`), launch 2 switches
  (`success`). `usableBundle()` + a unit test guard it.
- **Account menu → Update app** (1.0.6+): checks now, downloads, and switches at
  once; the menu also shows "App 1.0.6 · screens dd/mm/yyyy hh:mm".
- If new screens fail to start, `notifyAppReady()` is never called and the
  plugin returns to the previous screens; that version is never retried. A
  failed download is retried on the next launch.
- Still needs a store update: a new or upgraded Capacitor plugin, permissions,
  icons, splash, or anything in `android/` or `ios/`.
- Server: `/opt/vidhisangh/frontend/dist/vidhisangh/browser/app-updates/`
  (`latest` plus `files/<sha256>`; content-addressed, never deleted by the dist
  rsync). Files must be world-readable for nginx; the script sets 755/644.
- To withdraw a release, delete its entry from `latest` (the app then keeps the
  screens it has; the next published release replaces them).
- The plugin pulls in WorkManager (permissions WAKE_LOCK, ACCESS_NETWORK_STATE,
  RECEIVE_BOOT_COMPLETED, FOREGROUND_SERVICE; no foreground-service type, so no
  Play declaration). R8 removed WorkManager's database constructor and the app
  crashed on start; `proguard-rules.pro` keeps it.
- Verified 14/10/2026 on the emulator with a throwaway build 999: delta download
  of 6 changed files in ~3 s, switched after Home → reopen, kept after a cold
  start; the test release was then removed from `latest`.

## Verification done (4 October 2026)

On an Android 16 emulator, against production, with a throwaway organisation
that was deleted afterwards:

- Debug build: sign-in through the real login form, session restored after the app was killed and relaunched, no tokens in `localStorage`, no service worker, clients, matters, documents, research and calendar screens, back button, real-time WebSocket connected, zero console or CSP errors.
- A PDF uploaded from inside the app (native multipart) and downloaded with the app's Download button came back byte-identical (MD5 match). Downloads and the act-reader PDF open the system share sheet.
- Signed release APK: sign-in by typing, session survives a restart, only the `INTERNET` permission, no credentials in the device log.
- Not verified: the iOS build. It needs a Mac.

## Before publishing

Google Play (one-time USD 25 developer account):
1. Create the app as `com.vidhisangh.app`, opt in to Play App Signing, upload `app-release.aab` to Internal testing first.
0. Step-by-step Play Console guide with ready-to-paste answers: [store/google-play/PUBLISHING.md](store/google-play/PUBLISHING.md).
2. Store listing: screenshots, feature graphic, icon and draft text are ready in [store/google-play/](store/google-play/README.md); privacy policy URL `https://vidhisangh.com/privacy`.
3. Data safety form: account data (name, email, phone), client and matter records the user enters, uploaded documents. All encrypted in transit; users can request deletion.
4. Account deletion: Play requires an in-app path and a web URL. The privacy settings page covers data export and rights requests; confirm a self-service "delete my account" request is reachable from it before submitting.
5. Reviewer access: give a demo login in the Play Console ("App access"). Use a dedicated reviewer account, not a real firm's data.

Apple App Store (USD 99 per year Apple Developer Program):
1. Register the bundle ID `com.vidhisangh.app` and create the app in App Store Connect.
2. Same privacy URL, privacy labels, demo account and account-deletion rule (guideline 5.1.1(v)).
3. Guideline 4.2 rejects apps that are "just a website". This app ships its own interface, offline bare acts and native file sharing; adding push notifications and biometric unlock (open items) further strengthens the case.

## App Links and the rating sheet (1.0.6)

- The manifest claims `https://vidhisangh.com` with the four path prefixes in
  `app-links.ts` (a unit test keeps the two in step). Android verifies them
  against `https://vidhisangh.com/.well-known/assetlinks.json`
  (`frontend/public/.well-known/`), which must list the SHA-256 of **every key
  that signs installed apps**: the upload key (listed) and Play's app signing key
  (Play Console → App integrity; add it). Unverified, links simply open in the
  browser. Check on a phone with `adb shell pm get-app-links com.vidhisangh.app`.
- Emulator test without verification: `adb shell pm set-app-links-user-selection
  --user 0 --package com.vidhisangh.app true vidhisangh.com`, then
  `adb shell am start -a android.intent.action.VIEW -d https://vidhisangh.com/join/CODE`.
- The rating plugin is app-local (not an npm package: the community plugin's
  Gradle file is rejected by AGP 9). Live screen updates reach older builds, so
  the JS checks `Capacitor.isPluginAvailable('InAppReview')` first.

## Open items

Recorded in [FUTURE_DELIVERABLES.md](FUTURE_DELIVERABLES.md) under Mobile.
