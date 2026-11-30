# Walkdown (formerly KKS Explorer): project context for Claude Code

Built by an I&C maintenance engineer at a combined-cycle power plant. Goal: given only a KKS code (e.g. `11LAB70AA500`),
find the equipment on the P&IDs and see everything known about it: decoded meaning, location, photos, notes, and the
operation-manual procedures that use it. Also: pick a procedure and see its steps with the equipment highlighted.

**Project kind:** every other project (do the work), not a passion project. The workflow, the stop rules and the
safeguards are in the global instructions and are not repeated here: this file holds only what is specific to Walkdown,
and where it differs from them it says so.

**Public repository.** No plant name, plant data or plant-specific notes in tracked files. One accepted exception (the user, 2026-10-16): the three plant courses (`fnd`, `hrsg`, `ppt` in
`data/courses/`) keep the plant's name and plant-specific lines, and ship in the public apps; nothing else may. Those live in the manager's
plant-data working copy (gitignored) and `CLAUDE.local.md` (gitignored: the plant, reader accuracy per sheet, findings on
the drawings). The deployed relay's URL never goes in tracked files or the wiki. NEVER commit plant data, `plant.db`,
`photos/`, `backups/`, `config.json` or `root.key`.

**Names and IDs.**
- **Platform IDs:**
  - Android `io.github.walkdown` (the code namespace stays `kks.explorer.v2`);
  - Flatpak `io.github._5wHN28Dg.walkdown`;
  - MSIX `Walkdown` (exe `Walkdown.exe`, alias `walkdown.exe`);
  - release APK `walkdown.apk`.
- **Unchanged on purpose:** every protocol string (`kks-…` signature domains, relay rooms, `_kks._tcp`, ALPN,
  vectors), the deployed relay, and the GitHub repository name.

**Where documentation goes (the user, 2026-10-03).**
- Guides, how-tos, operations, history and research go in the **wiki**
  (https://github.com/5wHN28Dg/kks-explorer/wiki; clone https://github.com/5wHN28Dg/kks-explorer.wiki.git).
- The repository keeps only what code and tests point at: the specs (`docs/PROTOCOL-v2.md`, `PATHSTORE.md`,
  `COURSES.md`, `GLYPHLIB.md`), `docs/decisions/`, `docs/m6/` (requirements, capability matrix, measurements) and each
  component's build README; also the UI and UX policy, profiles and audits (`docs/UI-UX-POLICY.md`,
  `docs/ux-profile/`, `docs/ui-audit/`), which reviewers read.
- The wiki is public too.

## Engineering decisions in this project

What the evidence-first-engineering skill needs to know here:
- Native: the Android app (`android/app2`), the desktop apps, any iOS work, and the server.
- Web: index.html, admin.html, learning.html, common.js, sw.js, course-bridge.js, the courses, vendor/. The pages are
  served by the server to browsers and ship no engine. They must also work in Safari, since that is the iOS path
  (https://github.com/5wHN28Dg/kks-explorer/wiki/iOS-research).
- The capability matrix is a file here: `docs/m6/CAPABILITIES.md`. Keep it current (this line is the request the
  skill waits for before writing one).
- Decision records too: a new platform, stack or dependency choice gets a one-page record in `docs/decisions/` (next
  number after the last; question, findings per target with sources, choice, when to revisit), written before the
  code. The skill otherwise writes none unless asked; this line asks.

## CI and what differs from the global workflow

- **The Android e2e is not on CI** (the user, 2026-10-09; details below): it runs on this laptop's emulator before
  merging any change to `android/`, `core/` or the JNI.
- **Merging main into a PR branch** only when it conflicts or main changed code the PR builds on: every push restarts
  CI, and branch protection doesn't require an up-to-date branch.

**CI** (`.github/workflows/`):
- `policy.yml`: the secrets scan (gitleaks), dependency vulnerabilities and licenses (osv-scanner,
  `license-allowlist.txt`, `osv-scanner.toml`) and static analysis (Semgrep with HTML/URL-sink rules), pinned to a commit
  of github.com/5wHN28Dg/policy (keep that repository public). They read the README's `Tier:`/`Type:` lines. A PR that
  changes `.gitleaks.toml` needs a `Secrets config change: <reason>` line in its description. main requires these three
  checks.
- `tests.yml`: the test suites on x86-64, one job each: `core`, `platform-linux`, `importer`, `linux-build` (server and
  importer for the jobs below), `server-http`, `python`, `web` (Chromium, WebKit, Firefox), `gnome-e2e` (headless),
  `windows-build` and `windows-test` (windows-2022), `plant-relay` (Walkdown Plant's relay in workerd). Not
  required by main yet; the full Windows UIA e2e and real phones stay manual.
- **No Android e2e on CI (the user, 2026-10-09):** GitHub's emulator took ~40 min, ~21 min split over three, which is
  no faster than the laptop's emulator. So before merging any change to `android/`, `core/` or the JNI, run the
  Android e2e here (`test_app2.py`, `test_direct.py`; `test_update.py` when the update path changes), and say so in the
  PR. `android.yml` still builds the APK on CI.
- `tests.yml` also has `web-size`: the web client's download size (app shell, on-demand vendor files, course content)
  against `web-size.json`. Any change needs `python3 tools/web_size.py --update` in the same PR, and the PR says why
  growth is worth it.
- `android.yml` and `arm64.yml` build the apps (actions pinned by SHA).
- `plant3d-nightly.yml` (nightly and by hand): every Walkdown Plant vector in one Godot process against the
  reference, unsharded, as `plant3d.yml`'s `engine-vectors` did before its shards (`KKS_SIM_DEADLINE` raises its
  limit there only).
- A change that touches only prose (`*.md` other than `relay/README.md`, `relay-plant/README.md` and
  `vendor/fonts/README.md`, which tests read, and `docs/`) runs `policy.yml` alone: the three build and test workflows skip it.
  `docs/plant3d/FIRST-TRAIN.md` is read by tests too (`tests/test_plant3d.py`), so a change to it runs `tests.yml`.

## UI and UX

For any change a user can see, hear or touch, follow the user's `global/UI-UX-POLICY.md` (version 4.14; where to read it and its hash:
`docs/UI-UX-POLICY.md` section 1; its section 0.2 says how it fits the global workflow's steps): its evidence is part of step 2, its blockers (section 9) are part of step 5's "merge when CI is
green", and in step 6, don't deploy a tier-2 or tier-3 UI change that is still waiting for my check (its section 8.5),
unless it is merged switched off; report it as waiting instead. A parent agent that delegates UI work to a subagent runs
this policy's evidence and passes on the result itself.

- **Where this comes from:** the lines above are the policy's Appendix G, with the path and "the steps" adjusted to
  this file. The user approved adopting it, replacing the earlier UI audit rule, in `~/kks-work/INBOX.md` on
  2026-11-19 (marked read at 06:21): "I have a new UI/UX policy, adopt it instead
  of the current one, it is tailor made of my projects". The PR that added these lines quotes it too.
- **What is project-specific:** `docs/UI-UX-POLICY.md` (the project's `WD-` rules on top, the user's carried-over
  decisions, which files count as UI, the map from the old rule IDs and audit issues), the profiles
  `docs/ux-profile/walkdown.md` and `docs/ux-profile/plant.md`, and the review brief
  `docs/ux-profile/review-brief.md` (pasted word for word into each reviewer's prompt until a prompt script exists;
  the PR records its version). "UI" includes any text a user reads, such as the core's error messages and the
  server's command output.
- The UI review passes are the two review passes of the global workflow, with the policy, the profile, the brief and
  the evidence added; reviewers use synthetic data only (rule Z1) and post their tables on the PR.

## The system

- **Core** (`core/`, Nim, sans I/O): protocol v2 (`docs/PROTOCOL-v2.md`), the log and replay, the §15 sync session
  (`sync.nim`), the node, the local API (`api.nim`), invites, plant data, courses, diagnostics, reliable UDP
  (`rudp.nim`).
  - Crypto goes through a provider interface: GnuTLS on Linux, CNG on Windows, the JCA through JNI on Android.
  - The strict JSON reader rejects duplicate keys, trailing commas, leading zeros, control characters, unpaired
    surrogates, BOM and trailing bytes.
- **Linux platform and server** (`platform/linux/src/kksl/`):
  - the SQLite store with sealed rows (`dbstore`), TLS with peer-ID pinning (`tls`), sync over TCP (`net`), the relay
    client and direct UDP (`internet`, `ws`, `udp`), Argon2id (`argon2`), mDNS through Avahi (`mdns`);
  - the HTTP server (`httpserver.nim`, a modified copy of Nim's asynchttpserver with limits);
  - `kks_server` itself, which serves the web pages and API on 127.0.0.1 only. Remote browsers come through an HTTPS
    proxy or tunnel, with `public_url` (https) and optionally `trusted_proxy`.
- **Windows platform** (`platform/windows/src/kksw/`): Schannel TLS, CNG keys, DPAPI, DnsService; `net.nim` is shared
  with Linux.
- **Importer** (`importer/`, Nim + MuPDF 1.28.5 from pinned source): `kks-import` reads the tags from vector P&IDs
  and writes the `.kkp` path store, the JPEG XL overview pyramid and sheets.json/tags.json.
  - `--keep-tags` re-makes a sheet's drawing files without touching its tags.
  - The glyph library is `importer/fontlib.kgl`.
- **Apps:**
  - GNOME: GTK 4 + libadwaita through hand-written bindings (`apps/gnome`);
  - Windows: Win32 + Direct2D (`apps/windows`);
  - Android: Compose over `libkks.so` built from the Nim core (`android/app2`, `android/nim`);
  - shared desktop code: `apps/common`;
  - web client: index.html, admin.html, learning.html, course.html, common.js, sw.js, tiles.js. Views are built as
    elements (`K.h`), never markup.
- **Relay:** a Cloudflare Worker (`relay/`); `relay/twin.py` is the test twin. Walkdown Plant's multiplayer relay is
  a separate Worker (`relay-plant/`, its twin `relay-plant/twin.py`), deployed only on the Workers Free plan by
  `relay-plant/deploy.py`; its URL, like Walkdown's relay's, never goes in tracked files.
- **Courses:** a JSON content model with declarative figures (`docs/COURSES.md`, `data/courses/`), rendered natively
  on each platform and on the web.
- **Photos and QR:** JPEG XL everywhere (libjxl, and our own WebAssembly build in `vendor/kks/`); zxing-cpp for QR.

## Live deployment

Since 2026-10-10 the server runs on a rented virtual server, not on this laptop. Its address, domain and SSH key are
in `CLAUDE.local.md` ("Deployment"), never in tracked files.

- **Server:** a system service (`kks-server.service`, an unprivileged user) from that user's `~/kks-server` (build in
  `app/current`, the previous one in `app/previous`), behind Caddy for HTTPS. It is built on the server itself.
  - Installed by `KKS_SERVER_UNIT=system deploy/install-server-user.sh` as that user, then
    `deploy/install-server-system.sh USER` as root (a machine without a TPM can't load the sealed key in a user
    service). Updating: pull, the first of the two again, `systemctl restart kks-server`, then check it is healthy.
  - The store's key is sealed with systemd-creds in `/etc/credstore.encrypted/`.
- **This laptop is the cold spare:** its own `kks-server` user service is stopped and disabled, and must stay so while
  the other runs (they are the same device identity). A copy of the database and plant data is pulled daily into
  `~/kks-server/cold/`; its `README.txt` says how to fail over.
- **CLI, on the server:** `KKS_CONFIG=~/kks-server/config.json ~/kks-server/app/current/kks-server <cmd>` as the
  service's user. The commands `publish-data`, `set-plant-name`, `set-signup-code`, `reset-password`, `reset-manager`,
  `web-sign-in`, `sign-out` and `submit-file` reach the running server through its 0600 control socket. Other commands need the sealed credential (wiki: Server).
  The service has its own `/tmp`: a folder or file handed to the running server (`publish-data`, `submit-file`) must
  be under `~/kks-server/state`, with an absolute path.
- **Plant data working copy:** `~/kks-server/state/plant-data` on the server.
  - **New drawing:** back it up first, then `kks-import PDF "Name" id --data-dir … --glyphs
    ~/kks-server/app/current/fontlib.kgl`, check orientation and tags by eye (copy the result here to look at it),
    then `publish-data`.
  - Backups are in `~/kks-server/state/backups/`.
- **The plant root key** is inside the server. Encrypted backups and their passphrases are in
  `~/.config/kks-explorer/signing/`: `walkdown-root.{kksroot,passphrase}` and, since 2026-10-09,
  `walkdown-root-20261009.{kksroot,passphrase}`. The server's own backups (`kks-server backup`) are encrypted with a
  key from the newest export's passphrase (decision 0051; `kks-server open-backup`).
- **Keys and releases:** keys are in `~/.config/kks-explorer/signing/` (wiki: Releasing).
  - `tools/release.py` publishes a GitHub release with `release.json` + `release.json.p256` (ECDSA P-256 over
    `"kks-release-v2\n"` + manifest); the app pins that key (`sync/Updates.kt`).
  - Android releases are arm64-v8a only. Windows: a self-signed MSIX (`CN=Walkdown`), no Microsoft Store.
    Linux: Flatpak.
- **Diagnostics reports** are sealed to the manager's report key: read them on the manager's phone (Manage →
  Diagnostics, Copy all); the server can't.
- **The relay** (redeployed 2026-10-10) admits only devices holding the plant's room key (decision 0050): apps
  before 0.10.0 can't use it.
- **The service is capped** at `MemoryMax=3G` with a restart on failure; the importer's own limit
  (`import_memory_mb`, 2560) stays below it. Both units carry the cap (`tests/test_server_unit.py`).
- The repository's history before the M5b rewrite (with plant data) is kept privately in
  `~/kks-explorer-history-before-M5b.bundle`.

## Build and test

- **Where to work:** `/tmp` is wiped when the laptop restarts. Put worktrees under `~/kks-work/` and build outputs
  under `~/kks-work/build/`. Commit and push as soon as a change passes its tests.
- **Nim:** `~/.nimble/bin/nim` (choosenim; put it on PATH).
  - Core: `cd core && nim test`.
  - Platform and server: `cd platform/linux && nim test`; the server is `nim c -d:release -o:OUT/kks_server
    kks_server.nim`. `test_internet` uses the relay twin (needs `.venv`).
  - Windows tests: `nim wintests` cross-builds them (`KKS_WIN_OUT`).
  - Importer: `cd importer && nim test` (MuPDF from `fetch_mupdf.sh`). Tests that need an importer can use
    `~/kks-server/app/current/kks-import`.
- **Python** (tests and tools only, `.venv` from `requirements-dev.txt`): `.venv/bin/python -m unittest discover -s
  tests`; `ref/` is the independent reference used to make the vectors.
- **Server and web end to end:** `platform/linux/e2e/test_server_http.py SERVER` (`KKS_IMPORT` for the drawings
  test). Web e2e: every `platform/linux/e2e/test_web_*.py`, `test_admin_web`, `test_course_web`, plus `tests/web/`.
  All run in Chromium, WebKit and Firefox (Playwright; `KKS_SERVER`, and `KKS_IMPORTER` where a sheet is imported).
  The server serves a fixed list of web files: rebuild it after adding one.
- **Ports and server starts in the e2e suites** (web, GNOME, Windows, Android) come from `tests/e2e_server.py` (#155):
  `start_server` picks the ports, waits until the server itself listens on them, and starts it again on other ports
  when one was taken in between; `free_ports(n)` for n ports that must differ. No suite picks ports its own way
  (`tests/test_e2e_server.py` checks).
- **GNOME:**
  - build: apps/gnome/README;
  - e2e: run headless only, never on the user's desktop: `apps/gnome/e2e/headless.sh /usr/bin/python3
    apps/gnome/e2e/test_gnome.py APP SERVER IMPORTER` (system Python, for AT-SPI). APP must be a file named
    `kks_explorer` (or the Flatpak): the wipe check finds the restarted app by that name, and a build copied to
    another name fails test_flow with "the removed device did not wipe itself";
  - pinch regression: `e2e/viewer_pinch.nim`, also under headless.sh;
  - after changing anything that starts sessions, compositors or D-Bus, check the desktop is untouched before and
    after:
    - `findmnt /run/user/$UID/doc` (same mount ID);
    - `ls /run/user/$UID`;
    - `~/.local/share/keyrings`, `~/.local/share/flatpak/db`, `~/.config/dconf/user`;
    - a Flatpak app's sandbox starting.
- **Windows:** apps/windows/README.
  - Cross-built with llvm-mingw for x86_64 and ARM64 (decisions 0047, 0053).
  - VMs `kks-win10` and `kks-win11` under virsh, reached with `ssh -i ~/.ssh/kks_vm kks@IP` (PowerShell); find the
    address with `virsh domifaddr`.
  - Start a VM only through `tools/e2e_devices.py vm NAME -- CMD` (it takes that VM's lock, holds its memory in
    memjob's ledger, waits for SSH, runs CMD with `KKS_VM` and `KKS_VM_IP`, then shuts the VM down). One run per VM;
    the two VMs can run at once when memjob admits both.
  - e2e: `tools/e2e_devices.py vm kks-win11 -- sh -c 'python3 apps/windows/e2e/test_windows.py "$KKS_VM_IP" APP
    UIADRIVE SERVER IMPORTER'`.
  - Relay tests in the VM: ws:// is refused except to loopback (#56), so run the twin here and tunnel it: `ssh -i ~/.ssh/kks_vm -R PORT:127.0.0.1:PORT kks@VM` and set `KKS_RELAY_URL=ws://127.0.0.1:PORT` in the VM.
- **Android:** android/app2/README.
  - The Gradle wrapper is in `android/`: `./gradlew :app2:assembleDebug`. Check the APK's timestamp after building;
    a failure hidden by `-q | grep` once left the tests running a stale APK.
  - Rebuild `libkks.so` (`sh android/nim/build.sh`) after any core change, and commit it.
  - A memory-capped build: `-PkksNativeJobs=3` (at most 3 native compile/link jobs; a clean build then fits in
    6 GiB) and `--no-daemon --max-workers=2`. Without it Ninja runs one job per core and was OOM-killed at 6 GiB.
  - Emulator: AVD Pixel_9_Pro_XL, `JAVA_HOME=/usr/lib/jvm/temurin-25-jdk-amd64`. Start it only through
    `tools/e2e_devices.py emulator -- CMD`: a fresh emulator on a console port of its own (a lock per port),
    `-read-only` (any number of instances of the one AVD), through memjob at 8 GiB with guest rendering; CMD runs with
    `ANDROID_SERIAL=emulator-<port>`, then the emulator is shut down. For example:

    ```
    KKS_E2E_PART=1 tools/e2e_devices.py emulator -- .venv/bin/python android/app2/e2e/test_app2.py APK SERVER IMPORTER
    ```

    Never start the emulator by hand, and never with `systemd-run` of your own: memjob's admission can't see it.
    The default host GPU path crashed every few minutes on this Iris Xe; swiftshader was too slow (System UI ANR).
    Its memory grows by 0.2 to 0.25 GiB for every minute of tests, from 3.7 GiB, and at the 8 GiB cap it is killed.
    So test_app2 runs in four parts, each on a fresh emulator: `KKS_E2E_PART=1`, `2`, `3`
    and `4` (part 4 since #365, when part 2 reached 7.86 GiB with two more tests; the lists are `PARTS` in the file, which refuses to run if a test is in none); test_direct on a fresh
    one too. Measured 2026-10-15 (after #190 moved test_courses from part 1 to part 2, which also holds test_about): about 11,
    16 and 16 minutes, ending at 6.8, 6.2 and 6.4 GiB (part 3 holds test_course_figures, 5.5 minutes; a part that
    ends above 7 GiB gives a test to another; part 1 had reached 7.8 GiB). test_app_links (#211) is in part 3, which
    then ended at 6.91 GiB; in part 1 or 2 it had taken them to 7.25 and 7.03 GiB. Two halves of
    15 minutes had ended between 6.4 and 7.7 GiB: too close. On 2026-11-18 part 3 ended at 7.90 GiB on one run and
    6.82 on the next (the memory after booting differs by ~0.8 GiB), so test_description_and_credit and
    test_app_links moved to part 2 (which had ended at 5.79). With test_photo_marks (#401, 2.5 minutes) at its end part
    2 then ended at 7.08 GiB, part 3 without it at 6.25: test_photo_marks is in part 3. The emulator
    does not slow down on the way (#150: reading the screen took 2.0 s at 3.7 GiB and at 7.5 GiB).
  - Every test_app2 test starts its own server and clears the app (#150), so any order and any split is a valid
    run: the parts can run side by side, each on its own emulator, as far as memjob admits them. "The Android e2e
    passed" means every test did, in however many parts. With `KKS_E2E_DIAG=folder` each test's time and the
    emulator's memory go to `diag.log` there, and a failed wait for something on screen (`find`,
    `tap`, `scroll_to`) saves a screenshot and the screens read before it; its message lists what was on screen.
  - The e2e tests (`test_app2`, `test_direct`, `test_update`) uninstall and reinstall `io.github.walkdown`. Run them
    only with `ANDROID_SERIAL=emulator-…` (they refuse any other serial unless `KKS_REAL_PHONE` names the same one):
    the user's Honor holds their real account; never install or clear anything on it.
  - adb: all runs share the one adb server (port 5037). Never `adb kill-server` and never restart it: that drops every
    other run's emulators and phones. Always the SDK's adb (`~/Android/Sdk/platform-tools/adb`): another version
    restarts the server. `tools/e2e_devices.py` starts it, when it isn't running, in a scope of its own.
  - A physical phone (the Note 9): `tools/e2e_devices.py phone SERIAL -- CMD` (a lock per phone; CMD gets
    `ANDROID_SERIAL`).
  - `test_update` needs a second APK built with `-PkksVersion=9.9.9`. Its arguments are `APK NEWER_APK SERVER` (not
    test_app2's order), and it prints the app under test and whether it is debuggable: check that line. Before
    2026-10-09 it ignored them and installed the debug build's output path, which can hold the 9.9.9 build.
  - Without arguments the tests use `/tmp/kkslinux/kks_server` and `/tmp/walkdown-9.9.9.apk`. /tmp is emptied at
    every reboot: pass the paths, or link both again first.
  - The rehearsal build is not debuggable: the steps that read the app's files with `run-as` (test_dark,
    test_photo_queue, test_flow's wipe check) show as skipped subtests there.
  - After the emulator has hung and been restarted, the first runs can fail (test_update did 3 times in a row on a
    build that then passed 5 of 5). Re-run before blaming the change.
- **Memory** (on top of the global go-wide rules): this laptop has 37 GB, and an OOM has taken the user's GNOME session
  down several times.
  - Emulators and VMs: go-wide decides how many run at once, not a lock (the owner, 2026-11-30: "do as per go-wide
    says fully ... if go-wide allows for only 2 then 2 if it allows for more then more"). Each starts through
    `tools/e2e_devices.py`, which runs it through memjob sized for its maximum (an emulator 8 GiB; a VM its memory +
    1 GiB) and waits up to an hour for it (`KKS_DEVICE_MEMJOB_WAIT`, default 3600 s). There is no count limit and
    no `vm.lock` any more; the locks left are one per emulator port, per VM (`vm-NAME.lock`) and per phone
    (`device-SERIAL.lock`), in `~/kks-work/build/`.
  - A VM runs in libvirt's own cgroup (`qemu:///system`), outside memjob: `tools/e2e_devices.py` holds its memory with
    an ordinary placeholder memjob (never `--long`, as go-wide says for anything that grows) for as long as the VM
    runs, and turns the VM off if the placeholder is stopped; the watcher can't see the VM itself. Once the guest has
    written its memory it also counts in the free memory, so a VM is counted up to twice: safe, but fewer other jobs
    fit beside it.
  - Stop a run with Ctrl+C or SIGTERM (it then shuts its device down, also while it still waits for memory), never
    SIGKILL: that leaves the emulator or VM running. Run it from an agent session (go-wide's watcher may stop a
    memjob that belongs to no session).
  - Never `MemoryHigh` on anything: throttling counts as pressure on the whole session, and systemd-oomd then kills
    the desktop. `MemoryMax` only.
  - Parallel agents need a `TMPDIR` each: the `nim test` tasks build into fixed folders under it.
- **Leftover processes:** `pkill -f` patterns match your own shell's command line. Kill by PID, or anchor the pattern
  (`^/home/...`). e2e scripts can leave `kks_server` or relay twins behind after a failure: check with `pgrep -af`.

## How extraction works (and why)

P&IDs are AutoCAD plots: no text objects, no layers, every character is loose vector strokes (SHX fonts), many glyphs
split into several paths, box edges are zero-height paths. The importer (`importer/src/kksi/`: mupdf, reader, fontlib,
extract, textlines):
1. Normalize orientation: try 0/90/180/270, keep the one with the most horizontal text lines. The score can't reliably
   tell upright from upside-down, so check new sheets visually.
2. Detect tag containers: render at 200 dpi; contour holes are box or bubble halves; pair stacked cells. Size window
   H 4–24 pt, W 15–110 pt.
3. Read each half at 600 dpi: trim border blobs with the contour mask, split characters by column projection, classify
   each glyph by kNN against the glyph library, then family rules (C/G, B/8, 0/D/Q).
4. KKS grammar:
   - `DDLLLDD` over `LLDDD[L]` = equipment;
   - ISA letters over `DDLLLDDLLDDD[suffix]` = instrument;
   - I→1 / O→0 only in digit slots;
   - confidence = the lowest character confidence.
5. A second pass reads open-ended instrument bubbles from long vector text lines.

Lessons (don't repeat):
- General OCR (Tesseract) on this condensed SHX font produced confident wrong KKS after grammar coercion. Removed.
- Per-glyph geometric rules tuned on one font break another. Prefer adding labeled samples to the library over new
  rules. Re-check the LP sheet after any reader change.
- Test reader changes with a harness that pins the OLD behaviour in the script itself. Importing the edited module as
  "old" silently compares new with new. Compare every tag cell old vs new on all sheets and look at every changed crop.
- Checking a new sheet by eye works well with contact sheets of exact tag crops labelled with the reading; zoom into
  the PDF for small vertical bubbles and for characters that touch a box edge.

## Lessons by area

- **Nim:**
  - identifiers ignore case after the first letter (`jbool` clashed with `jBool`);
  - closures in loops share variables (use `closureScope`); all closures made in one proc share one environment,
    which lives as long as any of them;
  - an array literal is built in place (`a = [x, a[0]]` reads the overwritten `a[0]`);
  - `gnutls_free` is a macro: call it as `(gnutls_free)(p)`;
  - GnuTLS can't import a bare P-256 scalar (PrivateKey = scalar + point).
- **Async I/O:**
  - `withTimeout` leaves its timer in the dispatcher until it expires: never one per read. Use one deadline per
    connection (`httpserver.nim` Alarm).
  - asyncnet's `send(string)` has no closed check: a write after close goes to whatever socket now has that descriptor
    number.
  - On Windows an async `connect` binds the socket itself, so binding a source address first fails.
- **GTK (GNOME app):**
  - A signal's trampoline must match its signature: `on` takes none, `onPtr` one object, and a gboolean return needs a
    returning trampoline (`onCloseRequest`). A gesture's `begin` passes the event sequence, NULL for a touchpad pinch;
    the wrong trampoline crashed on pinch.
  - Never let a Nim exception unwind through GLib (the trampolines catch and log).
  - Dialogs built during an AT-SPI action have no accessibility contents: build from idle.
  - A button's handler runs from an idle callback, and a timer can rebuild its panel first: `onClick` drops the
    handler of a button that has left the window (#160). Other deferred work on a widget: `idleFor`, or `hold` and
    `shown` for a dialog's answer or the banner's button.
  - A closure kept in one field that clears that field while it runs frees itself (a local copy is only borrowed):
    the banner's action is kept in a second field while it runs.
  - No reload rebuilds the tag panel under an open form (#163). A button of the panel that sends and then calls
    `rebuildPanel` first refuses while another form is open (`busy`, `panelEditing`); anything outside the panel
    calls `reloadPanel`, which under a form brings only the live parts up to date (`panelLive`: photos, link
    mode's button, the line saying what changed underneath). A new form calls `openForm`.
  - A button that sends something and closes its dialog is made with `once = true` (a second press before the
    first one's handler ran sent twice).
  - `timeout` is for repeating timers (it keeps going after an error); something done once, later, is `after`.
  - `ui.clear` gives the keyboard focus up before it empties a container (`leaveFocus`; do the same before
    `gtk_list_box_remove_all`): GTK otherwise moves the focus at the next frame and logs a failed
    `gtk_widget_is_ancestor` assertion when it lands on a selectable label.
  - Link mode ends with its banner: another mode that takes or replaces the banner calls `stopLinking` first.
  - The tag panel and the Manage pages are rebuilt only when what they show changed (`panelKey`, `refreshLive`), not
    after every sync round: GTK sends "clicked" 250 ms after a keyboard or accessibility activation, and not at all
    if the button has gone by then (#147: the e2e's presses came in step with the rounds, five lost in a row).
  - The viewer draws vector tiles at every zoom (the overview is a placeholder); zoomed out, the thinnest line is half a
    device pixel. Tiles are drawn on worker threads at the exact zoom in device pixels and placed on whole device
    pixels; while the zoom changes the tiles at hand are scaled, and the new zoom's are drawn once it settles.
  - GTK 4.22 draws a scaled texture (`append_scaled_texture`) through a picture as large as its rectangle in the
    node's own units: under the window's scale 2 a texture stretched to a logical-size rectangle is sampled at half
    the screen's resolution (every renderer). Draw textures under `gtk_snapshot_scale(1/scale)` with rectangles in
    device pixels (the viewer's `inDevicePixels`). Never a window-sized Cairo node per frame: it is rasterised on the
    CPU at device size every frame (it made panning 3x slower at scale 2). `e2e/viewer_sharp.nim` checks both.
- **TLS and sync:**
  - GnuTLS says "again" after a TLS 1.3 session ticket while records wait (keep reading).
  - Send a TLS handshake step's output before waiting (TLS 1.2 hung on Windows 10).
  - A responder accepts only small frames until the other side is trusted, and ends a stranger after 60 s.
  - Listeners are dual-stack (mDNS hands out IPv6).
- **Direct connections and the relay:**
  - A carrier NAT that maps per destination can't be punched, so phones on mobile data use the pipe.
  - A direct sync that stalls falls back to the pipe at once, and that device keeps the pipe for an hour.
- **Android:**
  - NimMain runs on the core thread.
  - The canvas refuses bitmaps over 100 MB, so overview levels are drawn in pieces of at most 2048 px.
  - Decode pictures on IO and keep figure frames off the main thread.
  - On MagicOS (Honor) background sync every 15 min is not reliable within Android's rules. The app shows a notice
    with a button to the system settings instead (no foreground service, no FCM).
  - `adb install -r` of an older version fails quietly: the tests uninstall first and assert the install.
  - `pm clear` leaves an app stopped: broadcasts need `-f 32`.
  - `logcat -s TAG:I TAG:W` hides info lines.
- **Web:** a `sync()` inside the frame loop scheduled a second rAF each frame (8 fps). The service worker reads only
  its own caches and deletes any other.
- **Importer:**
  - The Python reference depends on OpenBLAS's thread count (gate against `OPENBLAS_NUM_THREADS=1`).
  - cv2 labels follow 2×2 blocks, and its float32 GaussianBlur uses FMA.
  - Embedded JPEGs decode differently in Pillow and MuPDF: the importer follows MuPDF.
  - A rotated sheet's `.kkp` must follow `kkp.sheetExtra` = −(rot + page /Rotate).
  - The overview is rendered with the annotations baked in; tags are read without them.

## Backlog (rough priority; all post-1.0, see docs/ROADMAP-1.0.md)

1. When users have marked missed tags (the log's `tag_add` entries), find why the reader missed them and fix the cause
   in the importer.
2. Verify a random sample of auto tags per new sheet; build per-sheet verified references like LP.
3. Valve type from symbols: done for the HRSG sheets, which carry their legend (importer/README "Valve types"), on
   every app. Left: safety/angle valves, and the sheets without a legend (need their legend document).
4. Extract instrument descriptions from the FW/LP junction-box panels (English text next to each instrument).
5. Suggest procedure→equipment links (system code + description matching), the user confirms.
6. Attach PDF markup annotations to nearby tags instead of sheet-level notes.
7. Calibration UI in the app for new fonts (label unknown glyph clusters instead of doing it by hand).
