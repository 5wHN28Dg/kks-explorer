# T0 checklist: the law's interface duties, per place (draft)

**Status: DRAFT for the owner to read.** Rows marked Met were checked against the code on 2026-11-29; the owner's answers can change them. The rulebook's T0 (Block) says the law's interface duties (privacy notices,
consent, children's protections, store rules, platform and API terms) are met for each place the product is
offered, checked against the profile's checklist of duties per place, which the owner keeps. On #442 (item 5) the
owner answered "You write it" (the user, 2026-11-22, in the session through the question tool), and on 2026-11-29
approved the owner-check list ("I apporve on everything in walkdown-owner-checks.md", `~/kks-work/INBOX.md`, 10:35),
which asked for this draft. It is an engineer's checklist, not legal advice; each **Owner** line is a question only
the owner can answer, and until this file is accepted (the owner's words quoted in the PR that removes "DRAFT"),
T0 questions stay owner-check items and block their change's merge, as the profiles say.

How to use it: a change that touches one of the surfaces named in a row is checked against that row. A reviewer
marks T0 **Pass** only where the row's "Met by" holds; a question the rows don't answer is an owner-check item, never
a reviewer's Pass (T0 is never Not checked). Where a row depends on the law of the owner's or the users' country,
the country is the owner's to state (it is not written in this public file: the gitignored `CLAUDE.local.md`).

Products: **Walkdown** (web, GNOME, Windows, Android, the server) and **Walkdown Plant** (Windows, Linux, Android).
Places: GitHub releases, the plant's own server, Walkdown's relay, Plant's relay. No app store (the user,
2026-10-03), so no store's rules apply; if a store is ever added, it gets its own section first.

## 1. Every place

| # | Duty | Source | Met by (today) | Status |
|---|---|---|---|---|
| 1.1 | The licence of the code is stated, and every build offers its exact source | AGPL-3.0 (`LICENSE`), sections 4–6 and 13 | each app's About names the version, the commit and a link to that source, and lists the third-party parts with their licences and notices (the web's About in `common.js`, which carries the AGPL section 13 offer for the server; Android `ui/About.kt`, Windows `about.nim`, GNOME, all from `data/about.json`; Plant `app/about.gd` from `apps/plant3d/about.json`) | Met; a new bundled part needs its row in `data/about.json` |
| 1.2 | Third-party licences and notices ship with the binaries that carry the parts | each part's licence (MuPDF AGPL, libjxl BSD-3, zxing-cpp Apache-2.0, GnuTLS LGPL, fonts OFL, Godot MIT, Plant's assets) | About's parts list; `policy.yml`'s licence allowlist (`license-allowlist.txt`) | Met for what the allowlist sees; `apps/plant3d/about.json` lists each Plant asset's licence; **Owner:** confirm that list is complete |
| 1.3 | Encryption export rules | US EAR 742.15(b) as amended in 2021 (publicly available encryption source code using standard cryptography needs no notification); the owner's own country's rules | standard algorithms only (Walkdown: TLS, ECDSA P-256, ECDH, AES-256-GCM, HKDF, Argon2id; Plant: RSA, AES-128-CBC with HMAC-SHA-256, HKDF, partly built in GDScript); the source is public | Met as far as this repository knows; **Owner:** confirm nothing in your country restricts publishing or using it |
| 1.4 | Third parties' documents are not republished beyond what their terms allow | copyright; makers' confidentiality and export-control notes | maker documents and plant data never enter tracked files, releases or the wiki (CLAUDE.md); the courses' plant lines are the one accepted exception (the user, 2026-10-16) | **Owner:** the plant courses are rebuilt from makers' manuals and training material; the 2026-10-16 exception covers the plant's name and lines, not the makers' copyright: confirm the makers' terms allow it. The plant server is in 3.4 |
| 1.5 | Trademarks and names are not misused | trademark law | product names are our own; maker names appear only as references | Met |

## 2. GitHub releases (APK, MSIX, Flatpak bundle, Plant's builds)

| # | Duty | Source | Met by (today) | Status |
|---|---|---|---|---|
| 2.1 | GitHub's terms and acceptable use (no malware, size limits, no export-controlled content to sanctioned places) | GitHub Terms of Service and Acceptable Use Policies | signed releases, their manifests (`tools/release.py`); assets under GitHub's per-file limit | Met; **Owner:** GitHub's trade controls can restrict accounts in some countries: confirm yours isn't one |
| 2.2 | The download page says what the app is, its size, its permissions and supported devices before install (also T12) | consumer-information law where it applies; T12 | release notes and the README's install pointers | **Gap (check at the next release):** each release page should list size, the Android permissions (camera, local network, installing updates) and supported versions |
| 2.3 | Install steps don't ask users to weaken security (also T6) | T6; Windows' and Android's own rules | the MSIX certificate goes to `LocalMachine\TrustedPeople` (T6's own example); on Android the app asks once to install its own verified updates (`REQUEST_INSTALL_PACKAGES`, decision 0044) | Met; the install and removal steps on the wiki are checked at each release (T12) |
| 2.4 | A privacy statement for what the installed apps send, to whom | data-protection law where users are; T4 | — | **Gap:** no privacy statement yet. Draft content below (5.1) |
| 2.5 | The app's own update check is disclosed | T4 | Android asks GitHub's API for the latest release (`sync/Updates.kt`): GitHub sees the phone's IP address | **Gap:** say so in the privacy statement (5.1) and in About |

## 3. The plant's own server (the web app and the sync API)

The server is run by the owner for the plant's colleagues; it holds accounts, devices, photos, notes, the plant's
drawings and the log of changes.

| # | Duty | Source | Met by (today) | Status |
|---|---|---|---|---|
| 3.1 | A privacy notice: who runs it, what is kept (account name, password hash, devices, photos, notes, the change log, web sign-in sessions), why, who sees it, how long, how to leave | data-protection law of the owner's and the users' country; T4 | — | **Gap:** none shown. Draft content below (5.2), to be shown on the sign-in page and in About; **Owner:** whose name goes on it (you, or the plant as employer) |
| 3.2 | Cookies and other storage on the device | ePrivacy-style rules where they apply: storage strictly needed for the service the user asked for needs no consent | one session cookie (`kks_session`), HttpOnly, SameSite=Strict, Secure over https; the web app's own storage (localStorage, the service worker's caches, the offline plant data) for the app itself; no analytics, no third-party cookies | Met (no banner needed for a strictly necessary cookie); the notice (3.1) names it |
| 3.3 | Leaving and erasure (also T2) | data-protection law's erasure and access rights where they apply | the manager removes a person or device in the app; the change log is append-only and replicated, so past entries stay on every device | **Owner:** decide what "remove my data" means for a replicated log (e.g. photos and notes removed, entries kept as history), and say it in the notice |
| 3.4 | Plant documents served only to people allowed to see them | the employer's rules; makers' document terms and their confidentiality or export-control notes | sign-in with a plant code plus the manager's approval; devices join only by the manager's invite | Met technically; **Owner:** confirm the employer allows the drawings and makers' documents on a rented server and on personal phones, and which makers' notes forbid it |
| 3.5 | The hosting provider's terms, including any data-processing terms it offers | the host's terms (a host subject to the GDPR owes an Art. 28 contract; a controller outside the EU isn't brought under the GDPR by that alone, GDPR Art. 3 and EDPB Guidelines 3/2018) | (private: `CLAUDE.local.md`, "Deployment") | **Owner:** confirm the host's data-processing agreement is accepted (most hosts include it in their terms) |
| 3.6 | Certificates and the domain | Let's Encrypt Subscriber Agreement; the registrar's terms (true contact data) | Caddy accepts Let's Encrypt's agreement on the owner's behalf | Met; **Owner:** keep the registrar's contact data current |
| 3.7 | Photos may show people | data-protection law; the employer's photography rules | — | **Owner:** state the rule (e.g. "photos of equipment, not of people") in the notice and the photo screen's help |
| 3.8 | Diagnostics reports | T4 | while the manager has reports switched on, every device (and the server) seals a report to the manager's report key automatically, at most one per device every 6 hours (`core/src/kks/diagnostics.nim`); events kept while reports were off go in the first one; the server can't read them | **Gap:** users aren't told; the notices (5.1, 5.2) must say so, and switching reports on should say it to everyone |

## 4. The relays (Walkdown's relay; Plant's relay)

Both are Cloudflare Workers on the owner's account (their URLs never in tracked files).

| # | Duty | Source | Met by (today) | Status |
|---|---|---|---|---|
| 4.1 | Cloudflare's terms and the Workers Free plan's limits (no use against its acceptable use; Plant's relay on the Free plan only) | Cloudflare's Self-Serve Subscription Agreement and Website and Online Services Terms | `relay-plant/deploy.py` deploys only to the Free plan | Met |
| 4.2 | What the relay sees is disclosed | T4 | Walkdown's relay carries the devices' own TLS sync, end to end, and admits only devices holding the plant's room key (`relay/README.md`, decision 0050); Plant's relay carries packets encrypted under keys from the invite code (voice too, once it ships: 4.3), and keeps one row per room (`relay-plant/README.md`); Cloudflare sees IP addresses and traffic volume. For direct connections, devices ask public STUN servers (Cloudflare's and Google's, `platform/linux/src/kksl/udp.nim`, Android `Direct.kt`) for their public address, and the relay passes each device's public address to the plant's other devices | **Gap:** say all of this in the privacy statements (5.1, 5.2) |
| 4.3 | Plant's sessions: contact only with people invited (T9's "no contact with strangers" for any product) | T9; the profile says Plant is not aimed at children | a session is joined only with the host's invite code or link | Met. Push-to-talk voice is designed (end to end encrypted, never stored) but not shipped: the microphone permission and a row for it come with it |
| 4.5 | The employer's approval before plant devices talk over the internet | the employer's IT and security rules (`relay/README.md` asks for written approval, as for remote access) | — | **Owner:** confirm the written approval exists for the relay and the internet-facing server |
| 4.4 | Children | children's data-protection rules (for example COPPA, GDPR Art. 8) | Walkdown is a workplace tool; Plant's profile says adults, not aimed at children (T9 N/A) | Met while that holds; a change that aims either at children reopens this row |

## 5. Draft notices (content to place; wording is tier 0–1 UI work in its own PR)

### 5.1 The apps (About, and the release pages)

What the app sends and to whom: your plant's server, and other devices of your plant, directly on the local
network or through the plant's relay (end to end encrypted; the relay's host, Cloudflare, sees addresses and
amounts, not content); on Android, a check with GitHub for a new version (GitHub sees your address). Nothing else:
public STUN servers (Cloudflare's and Google's) to learn your public address for direct connections, which the
relay passes to your plant's other devices; diagnostics reports while the manager has them switched on (sealed, at
most every 6 hours). No analytics, no advertising. Walkdown Plant: nothing leaves the device unless you open a
session (then the relay, as above, carries it to the people you invited) or you choose to report a problem
(then you see the report first, and it is posted only if you press GitHub's button).

### 5.2 The plant server (sign-in page and About)

Who runs this server and who to ask; what it keeps (your account name and a hash of your password, your devices,
your photos, notes and other changes, a session cookie while you are signed in, and diagnostics reports while the
manager has them on, which only the manager can read); who sees it (everyone of the plant
sees the plant's data and changes; the manager sees accounts and devices); how long (as long as the plant uses it;
backups for the time the owner states); how to leave (ask the manager; what removal deletes and what stays in the
history, as decided in 3.3).

## 6. Keeping it current

The owner keeps this list (the rulebook's 9.8: on its schedule, not a merge gate). An agent adds a row when a change
adds a place, a third party, a permission or a new kind of data, and marks it **Owner** until answered.
