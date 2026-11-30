# M6 capability matrix (2026-09-30)

For each requirement in REQUIREMENTS.md: what each target platform provides through its supported stack
(the platform engineering guideline (CLAUDE.md, "Engineering guidelines"), "What counts as platform-provided"), what is optional, and what is
missing.

**Targets:**
- Windows 10/11;
- Linux = GNOME, as on Ubuntu 26.04 LTS (GNOME 50);
- Android 10+ (API 29);
- Safari 17+, the iOS path. Desktop browsers (Blink, Gecko) are noted where the web platform is a candidate.

**Markers:**
- ✅ provided;
- 🟡 optional component, partial, or version-gated;
- ❌ missing.

**Evidence:**
- **[V]** verified on the target (this Ubuntu 26.04 laptop);
- **[D]** read in vendor docs or registries this session (sources at the end);
- **[K]** long-standing vendor API, source linked but not re-read this session.

## 1. UI and accessibility (R1–R13, N2, N7)

| Need | Windows | GNOME | Android | Safari |
|---|---|---|---|---|
| UI toolkit | ✅ Win32 (stable C ABI); WinUI 3 / Windows App SDK (Microsoft's current path) [K] | ✅ GTK 4.22 + libadwaita 1.9 [V] | ✅ Jetpack Compose (Google's current model) + framework Views [K] | ✅ HTML/CSS/DOM |
| Accessibility API | ✅ UI Automation [K] | ✅ AT-SPI (GTK 4 accessibility) [K] | ✅ TalkBack / accessibility framework [K] | ✅ native elements + ARIA → VoiceOver [K] |
| Right-to-left and mixed text (Arabic in notes) | ✅ DirectWrite / Uniscribe [K] | ✅ Pango [K] | ✅ framework text stack [K] | ✅ Unicode bidi in CSS/HTML [K] |
| Embedded web engine the app can use | ✅ WebView2: part of Windows 11, installed on eligible Windows 10 devices [D] | ✅ WebKitGTK 6.0 (2.52) [V] | ✅ Android System WebView [K] | — (the page *is* the browser) |
| Copy text to the clipboard (a KKS code, 2026-11-15) | ✅ `OpenClipboard`/`SetClipboardData(CF_UNICODETEXT)` [K]; read back in the VM by the UIA driver's `clipboard` step | ✅ `gdk_clipboard_set_text` [K]; pasted back into the search field over AT-SPI [V, 2026-11-15, headless] | ✅ `ClipboardManager` (Compose); Android 13+ shows its own confirmation [D]; pasted back into the search field [V, 2026-11-15, emulator] | ✅ `navigator.clipboard.writeText` in a secure context; on plain http only `document.execCommand('copy')` inside the click, which Safari still allows [D]; both paths in Playwright's WebKit [V, 2026-11-15] |
| A question before a destructive action, with named buttons and the safe choice as the default; Undo where the server can reverse it (#365, 2026-11-18) | ✅ task dialog (`TaskDialogIndirect`, Common Controls v6) with the caller's button names, Cancel the default [V, 2026-11-18, VM]; in the app's dark colours (switch `win-dark-ui`, #377) its own dialog with the same buttons and keys and the action in the destructive colour, since the task dialog stays light [V, 2026-11-22, both VMs]; no Undo toast yet, so Unlink asks; Clear removed's count and Undo and the Refuse question: #416 | ✅ `AdwAlertDialog` (destructive appearance, default and close response Cancel); `AdwToast` with a button for Undo [V, 2026-11-18, headless]; photo editor's discard question and Refuse question: #415 | ✅ `AlertDialog` with the error colour; `Snackbar` with an action for Undo [V, 2026-11-18, emulator]; Clear removed's count and Undo: #417 | ✅ `<dialog>` with `showModal()` (inert page, Escape = cancel) [D]; Undo bar with `role=status` [V, 2026-11-18, three engines]; photo editor's discard question, Clear removed's count and Undo, Refuse question: #414 |
| The system's dark app mode for the app's own controls, followed while the app runs; a contrast theme wins (#377, 2026-11-22) | 🟡 the title bar: `DWMWA_USE_IMMERSIVE_DARK_MODE` (documented from Windows 11 22000, also Windows 10 22H2) [D][V]; no dark common controls: the app's own colours through `WM_CTLCOLOR*`, `NM_CUSTOMDRAW`, `WM_NCPAINT` [D]; scroll bars and menus only through undocumented theme names and uxtheme ordinals (decision 0078) [V, 2026-11-22, both VMs]; behind the switch `win-dark-ui` | ✅ libadwaita's style manager [K] | ✅ the DayNight theme / Compose `isSystemInDarkTheme` [K] | ✅ `prefers-color-scheme`, `forced-colors` [K] |
| A filter on the sheet list: part of a name, or a three-letter system code of the sheet's tags; case, accents and Arabic letter forms alike (core `views.sheetsView`; behind the switch `sheet-search` until the owner's check, 2026-11-29) | ✅ an edit above the list box; the count a UIA live region (`kks_live_region`) [V, 2026-11-29, VM] | ✅ `GtkSearchEntry`, rows hidden and sorted in place (`gtk_list_box_set_sort_func`), the count announced (`gtk_accessible_announce`) [V, 2026-11-29, headless] | ✅ `OutlinedTextField` in the drawer, the count a polite live region [V, 2026-11-29, emulator] | ✅ a Sheets drawer (`systems.js` `KSys.sheetsView`, checked against the core's vectors), the count `role=status` [V, 2026-11-29, three engines] |
| The system's text size followed, nothing cut off, while the app runs (#377, 2026-11-22) | 🟡 Settings' Text size (100–225 %) is UISettings.TextScaleFactor for WinRT apps; "Win32 support is limited to menus, icons, and toolbars" [D]; the app reads `TextScaleFactor` and the system's message font and sizes its own fonts and layout from them, behind the switch `win-text-size` [V, 2026-11-22, Windows 10 VM, set in Settings] | ✅ GTK follows the text scaling factor (Large Text) [K] | ✅ `sp` units follow the font scale [K] | ✅ the browser's zoom and text size [K] |
| The place and typed text kept when the app is stopped or its screen made again; Back and Escape close the top layer and ask before typed text goes (#366, 2026-11-18) | 🟡 not yet: Escape for the panel, the panel's edits on close, WM_CLOSE: #431 | 🟡 the panel asks already; the mark, photo-editor and multi-tag dialogs, Account: #430 | ✅ `rememberSaveable` (Compose saved state) for the place, the panel, the forms and the photo editor (its picture sealed in the cache, decision 0049); Back asks "Discard your edits?" [V, 2026-11-18, emulator, `am kill`] | 🟡 not yet: Escape on panels, Close and leaving the page with typed text, the open tag in the URL: #429 |

## 2. Drawings and images (R1, R9)

| Need | Windows | GNOME | Android | Safari |
|---|---|---|---|---|
| Render the original vector PDF, any region at any scale (sharp tiles) | ✅ Windows.Data.Pdf (`SourceRect` + `DestinationWidth`, Windows 10 1507+) [D] | ✅ Poppler-GLib → Cairo [V installed] | ✅ `PdfRenderer.Page.render(bitmap, clip, matrix, …)`, API 21+ [D] | ❌ no PDF API (a library or pre-converted SVG is needed) |
| Draw vector paths / SVG | ✅ Direct2D (incl. SVG documents) [K] | ✅ Cairo, librsvg 2.61 [V] | ✅ Canvas/Path [K] | ✅ SVG, Canvas |
| **Performance of the above on 40k–140k-path sheets** | **unmeasured** | **unmeasured** | **unmeasured** | **measured today** (merged SVG, CLAUDE.md) |
| JPEG XL decode | 🟡 WIC codec, but only Windows 11 24H2+, optional Store install; none on Windows 10 [D] | ✅ glycin JXL loader (default in GTK 4.20+) [V]; libjxl 0.11 [V] | ❌ no version [D] | 🟡 Safari 17+ partial (still images work); desktop: Chrome 155+/Firefox 158+ yes, **Edge no** [D] |
| JPEG XL encode | 🟡 the same WIC codec (24H2+) [D] | ✅ libjxl 0.11 installed [V] (a distribution package; not a GNOME runtime guarantee) | ❌ [D] | ❌ (no canvas encoder) |

## 3. Camera and QR (R9, R13)

| Need | Windows | GNOME | Android | Safari |
|---|---|---|---|---|
| Take a photo | ✅ CameraCaptureUI / MediaCapture [K] | ✅ Camera portal → PipeWire [D]; PipeWire 1.6 [V] | ✅ camera intent / CameraX [K] | ✅ `getUserMedia`, `<input capture>` [D] |
| The maker's photo processing (HDR, night) for an app's own camera | ❌ none for apps [K] | ❌ none (the portal hands over raw frames) [K] | 🟡 CameraX Extensions: only where the maker ships the vendor library (Google's list: recent Honor and Samsung; not the Honor 600 or the Note 9, to be checked on the phone); Camera2 Extensions on API 31+ (0075) [D] | ❌ none (`<input capture>` hands over the camera app's file) [K] |
| Decode a QR code from the camera | 🟡 built-in camera barcode scanner with QR (Windows 10 1803+, WinRT point-of-service API; needs a package capability, so **probably requires MSIX packaging**, unverified) [D] | ❌ not in the GNOME platform; zxing-cpp 2.3 happens to be installed here [V] (a distribution library, not GNOME) | ❌ framework none; ML Kit through Play services is optional [D] | ❌ `BarcodeDetector` only behind a preference [D] |
| Draw a QR code | ❌ | ❌ | ❌ | ❌ |

## 4. Storage and security (R11, R14, N1, N1a, N5)

| Need | Windows | GNOME | Android | Safari |
|---|---|---|---|---|
| Local database | ✅ SQLite "included with Windows" [D] | ✅ SQLite 3.46 [V] | ✅ framework SQLite [K] | ✅ IndexedDB; OPFS (15.2+) [D] |
| Ed25519 | ❌ not in CNG [D] | ✅ Nettle/GnuTLS [V installed] | 🟡 API 33+; missing on 29–32 [D] | ✅ WebCrypto, 17+ (all engines now) [D] |
| X25519 | ✅ CNG `BCRYPT_ECC_CURVE_25519` [D] | ✅ Nettle/GnuTLS [V installed] | 🟡 `XDH` API 33+ [D] | ✅ WebCrypto, 17+ [D] |
| ChaCha20-Poly1305 / AES-GCM | ✅ both in CNG (ChaCha from Windows 10) [D] | ✅ Nettle/GnuTLS [V installed] | ✅ ChaCha API 28+, AES-GCM [D] | 🟡 AES-GCM only; no ChaCha in WebCrypto [D] |
| Password hashing (scrypt/Argon2) | ❌ (PBKDF2 only in CNG) [K] | 🟡 Nettle: PBKDF2; scrypt via OpenSSL 3.5 [V installed] | 🟡 PBKDF2 [K] | 🟡 PBKDF2 [K] |
| Secure key storage | ✅ DPAPI (per user) [D]; CNG key storage with TPM [K] | ✅ Secret Service: libsecret + GNOME Keyring [V]; Secret portal = a per-app secret for sandboxed apps [D] | ✅ Android Keystore, per app, hardware-backed where available [K] | 🟡 non-extractable WebCrypto keys in IndexedDB [K] |
| ECDH with a key the platform key store holds (a device receiving its person's course-progress secret, decision 0062) | ✅ CNG `NCryptSecretAgreement` [K] | ✅ (our keys are sealed by the storage key, not held by libsecret) [K] | 🟡 Keystore `PURPOSE_AGREE_KEY` from API 31; missing on 29–30, so a separate box key in the sealed store [K] | 🟡 WebCrypto ECDH, but the server sends the page's code, so a browser can't keep a key from the server [K] |
| Disk encryption guaranteed | ❌ BitLocker device encryption only on qualifying hardware [D] | ❌ LUKS optional at install [K] | ✅ file-based encryption required on devices launching with Android 10+ [D] | ✅ iOS data protection [K] |

## 5. Network and sync (R15–R20)

| Need | Windows | GNOME | Android | Safari |
|---|---|---|---|---|
| TCP/UDP sockets, listening | ✅ Winsock [K] (first-run firewall prompt) | ✅ [V] | ✅ [K] | ❌ no listening, no raw sockets |
| Connections the web platform offers | — | — | — | ✅ WebSocket; WebRTC data channels (11+); WebTransport (26.4+) [D] |
| HTTP server (browser access, R19) | ✅ HTTP Server API (http.sys) [D] | ✅ libsoup 3.6 server [V installed] | 🟡 none in the framework [K] | ❌ |
| WebSocket client | ✅ WinHTTP WebSocket [K] | ✅ libsoup [V installed] | ❌ framework none (OkHttp is a library) [K] | ✅ |
| Device discovery (DNS-SD) | ✅ `DnsServiceRegister`/`Browse`, Windows 10+ [D] | ✅ Avahi 0.8 over D-Bus [V] | ✅ NsdManager [K] | ❌ |
| Background work | ✅ Task Scheduler, startup apps, tray [K] | ✅ Background portal (run in background, autostart) [D]; systemd user units [K] | ✅ WorkManager [K] | ❌ Background Sync / Periodic Sync: Blink only, not Safari or Firefox [D] |
| Notifications | ✅ app notifications (Windows App SDK) [K] | ✅ GNotification / notification portal [K] | ✅ [K] | 🟡 16.4+ only for Home Screen web apps [D] |
| Storage kept, not evicted | ✅ | ✅ | ✅ | 🟡 `persist()` 15.2+; Home Screen web apps are exempt from the 7-day eviction [D] |
| The whole plant kept for offline use (the web client's "Download for offline", 2026-10-10) | — (the app holds the data) | — | — | ✅ Service Worker + Cache API 11.1+, IndexedDB; storage quota per origin up to 60% of the disk from 17.0, the same for a Home Screen web app; `estimate()` 17.0+. In a Safari tab the data is deleted after 7 days of Safari use without a visit; a Home Screen web app has its own counter and its own storage (sign in and download inside it). What the pages also use: module workers 15+, `<dialog>` and Web Locks 15.4+, OffscreenCanvas 2D, DecompressionStream and WebAssembly SIMD 16.4+ (each with a fallback), JPEG XL shown natively 17+ [D] |

## 6. Plant data tooling (R21, R22)

| Need | Windows | GNOME | Android | Safari |
|---|---|---|---|---|
| PDF → vector geometry, SVG export (importer) | ❌ (Windows.Data.Pdf only rasterizes) [D] | ✅ Poppler + Cairo SVG surface [V installed] | n/a (manager's machine) | n/a |
| Contour detection, glyph classification | ❌ none in any platform | ❌ | n/a | n/a |

## 7. Distribution, updates, languages (R23, R24, N6)

| Need | Windows | GNOME | Android | Safari |
|---|---|---|---|---|
| Per-user install, no admin | ✅ MSIX with App Installer [D], **but needs a trusted signing certificate** (self-signed = import on every machine) [D]; or a plain per-user folder | ✅ Flatpak (per-user) [V installed 1.16]; or a plain folder | ✅ APK install (the person allows unknown sources) [K] | ✅ nothing to install |
| Platform update mechanism | ✅ App Installer auto-update outside the Store [D] | ✅ Flatpak remotes [K] | 🟡 PackageInstaller (our code, user confirms) [K] | ✅ automatic |
| Links from other apps into Walkdown (custom URI scheme, 0058) | ✅ MSIX `uap3:Protocol` with `Parameters="%1"`: the URI on the command line, a new process per link [D]; the new process hands the link to the running window (`WM_COPYDATA`, a named mutex tells it one is starting) and ends; a cold start and a running app both open it, from the plain exe and through the installed MSIX's protocol activation [V, 2026-10-16, Windows 11 VM] | ✅ `.desktop` `x-scheme-handler/walkdown` with `%u` (the Flatpak exports it); `G_APPLICATION_HANDLES_OPEN` gives the URI as a GDummyFile's text, forwarded to the running instance over D-Bus [D]; a cold start and a running app open it [V, 2026-10-16, headless] | ✅ VIEW/BROWSABLE intent filter on a windowless activity that queues the link and brings Walkdown's task forward as it is (`AppTask.moveToFront`; `CLEAR_TOP` or `singleTask` would finish the camera above it) [D]; a cold start, a running app and one under the camera, one MainActivity [V, 2026-10-16, emulator] | 🟡 `registerProtocolHandler` takes only `web+…` schemes and Safari has none [D]: not used |
| Code signing | 🟡 SmartScreen reputation needs a paid or managed certificate [K] | 🟡 Flatpak repo GPG key (ours) [K] | ✅ our own APK key [K] | ✅ HTTPS |
| Languages the vendor supports | C/C++ (Win32, WinUI), C# (.NET; not preinstalled beyond .NET Framework 4.8) [K]; Rust through Microsoft's `windows-rs` (active) [D] | "C++, JavaScript, Python, Rust and Vala", C the default [D]; gtk4-rs active [D]; GJS 1.88 installed [V] | Kotlin/Java; C/C++ through the NDK (no UI) [K] | JavaScript / WebAssembly |

## 8. Walkdown Plant, the 3D plant (wiki: 3D-plant R7–R10; decisions 0041, 0054)

Added 2026-10-15. Targets: Android 10+ (the Note 9 minimum), Linux (GNOME), Windows 10/11. The browser and iPhone are
not required now (R8). No platform has a 3D scene engine: rendering, LOD, physics for walking and spatial audio come
from Godot 4 (0041), so the rows below say what the platform gives underneath and what Godot 4.7 builds on it.

| Need | Windows | GNOME | Android |
|---|---|---|---|
| 3D graphics API | ✅ Direct3D 12, Vulkan through the GPU driver [D] | ✅ Vulkan (Mesa) [K] | ✅ Vulkan 1.0+ (Mali-G72: Vulkan 1.1), OpenGL ES 3.2 [D] |
| Engine renderer on it | ✅ Forward+, D3D12 default since Godot 4.6, Vulkan fallback [D]; 🟡 a 2013 laptop GPU (Intel HD 4400, driver 10.18.15.4248, Windows 10) offers neither: Godot falls back to the Compatibility renderer through ANGLE on Direct3D 11, and Plant's lean+vis tier walked at 80–86 ms a frame median (about 12 fps; 720p without shadow and fog 55 ms), 0 % of frames at 30 fps; about 1 GB private memory of the laptop's 4 GB [V, 2026-11-18, apps/windows/README.md]. **Minimum (decision 0076):** a driver with Vulkan 1.0 or Direct3D 12 (feature level 12_0), Godot's Forward+ minimum, e.g. Intel HD Graphics 510 (Skylake) [D]; **smooth play** (the speed class, #455): roughly Iris Xe in a window of about 1600 × 900 (measured on Linux only: GNOME column) or a GPU at least as fast, e.g. Godot's recommended GTX 1050 / RX 460 (or 560) [D] (an estimate); no Windows device at the speed class measured [—]; between the two it runs, slowly (unmeasured); below it Plant runs on Compatibility, untuned, with a message at start (on since the owner's OK of 2026-11-23, #455) | ✅ Forward+, Vulkan; X11 default, Wayland opt-in [D]; the same minimum and speed class: Iris Xe in a 1600 × 900 window [V, 2026-11-19 for #445: full tier, release build, 10-minute walk, p95 18.3 ms at 60 Hz, 100.0 % at ≥ 30 fps, none over 100 ms, GPU p95 10.9 ms] (Vulkan 1.0; Mesa also gives Vulkan to some older Intel chips) and the same message below it (0076); a software-only Vulkan (lavapipe) is not caught | ✅ Mobile renderer; the export's minimum SDK is 29 with Vulkan [D], measured on the Note 9 [V, 0041]; unchanged by 0076 |
| GPU texture compression | ✅ BC1–BC7 [D] | ✅ BC1–BC7 [D] | ✅ ETC2 with every OpenGL ES 3.0 device; 🟡 ASTC on > 80 % of devices (Mali-G72 has it) [D] |
| Shaders compiled before the first frame | 🟡 the shader baker bakes D3D12 only from a Windows editor, Vulkan from Linux; our releases are built on Linux, so D3D12 compiles at load (0054); not in headless exports [D] | ✅ baker, Vulkan [D] | ✅ baker, Vulkan, from a Linux editor [D] |
| Baked lighting (lightmaps) | ✅ LightmapGI in Forward+ [D]; on an Adreno (Snapdragon) the bake is read bilinear, as a precaution after the Adreno 722's fault (not measured) [0057] | ✅ the same; baked here only in Godot's editor on a GPU (no script API) [S, V 0057] | ✅ LightmapGI in the Mobile renderer [D], measured on the Note 9 [V 0057]; 🟡 its default bicubic filter is drawn as blocks on the Adreno 722 (Honor 600), so phones and Adreno GPUs read the bake bilinear [V 0057] |
| Glossy reflections (a tiled floor) | 🟡 ReflectionProbe in Forward+ [D]; not used (measured on GNOME) | 🟡 ReflectionProbe [D]; not used: two box-projected probes captured once cost the laptop's Iris Xe +14 to +19 ms GPU p95 and 560 MB of video memory [V 0057] | 🟡 probes in the Mobile renderer [D]; not used (a phone's start would draw each hall six times more); the tiles' sheen is drawn in the shader instead [V 0057] |
| HDR textures (lightmap, sky) | ✅ BC6H [D] | ✅ BC6H [D] | 🟡 no ASTC HDR on the Mali-G72: Godot converts to half floats at load; kept as RGBE9995 instead [V 0057] |
| Touch | 🟡 touch screens only [D] | 🟡 touch on Wayland since Godot 4.7 [D] | ✅ multi-touch; on-screen joystick `VirtualJoystick` (4.7) [D] |
| Gamepad | ✅ SDL3 joypad driver (4.5) [D] | ✅ SDL3 [D] | ✅ Android's own input [D] |
| Keyboard and mouse | ✅ [K] | ✅ [K] | 🟡 with a keyboard or mouse attached [K] |
| Spatial audio, mixing | ✅ engine: AudioStreamPlayer3D, buses, Ogg Vorbis [D]; WASAPI underneath [K] | ✅ same; PulseAudio/PipeWire underneath [K] | ✅ same; output latency setting ignored on Android [D] |
| Audio synthesis at run time | 🟡 AudioStreamGenerator, meant for C# or native code [D] | 🟡 same | 🟡 same (we make loops at build time instead, 0054) |
| App-private storage (settings, progress) | ✅ `user://` in the package's folder [D] | ✅ `user://` in the sandbox [D] | ✅ `user://` in app-private storage [D] |
| Link into the app (custom URI scheme) | ✅ MSIX `uap3:Protocol` with `Parameters="-- "%1""` (the URI on the command line after Godot's end of options), Windows 10 1607+ [D]; the test-signed MSIX installed in the Windows 11 VM and opened through the shell: the app starts with `-- "walkdown-plant://…"` [V, 2026-10-19, apps/plant3d/msix/test_msix_vm.py] | ✅ `.desktop` `x-scheme-handler/walkdown-plant`, `Exec=… %u`; the exported app reads the URI from its command line [V, 2026-10-16] | ✅ intent filter on an activity alias, added by an export plugin in a Gradle export; the Intent read through Godot's own AndroidRuntime plugin (`getActivity().getIntent()`, which GodotActivity replaces on `onNewIntent`), no plugin of ours (0056) [S]; a cold start and a running app both open the link on the Note 9 [V, 2026-10-16] |
| Open a link out (to Walkdown) | ✅ `OS.shell_open` → ShellExecute [D] | ✅ OpenURI portal [D] | ✅ VIEW Intent [D]; Walkdown takes `walkdown://kks/…` and `…/course/…` on these three (0058) |
| Thermal state (measurement rule) | — | — | ✅ `PowerManager.getCurrentThermalStatus()`, API 29+ [D]; read with adb during measurements (0041) |
| Install size | ✅ no limit (MSIX, ours); our budget about 300 MB per package (the user, 2026-10-23) | ✅ no limit (Flatpak bundle); our budget about 300 MB | ✅ sideloaded APK: no limit; Google Play's limits don't apply (we don't publish there) [D]; our budget 250 MB (the user, 2026-11-01; 150 MB before), `tools/plant_release.py` refuses more |
| Extra content at run time | ✅ `.pck` resource packs [D] | ✅ same | ✅ same |
| Behaviour model bit for bit with the reference (apps/plant3d/sim) | ✅ every vector run in the Windows 11 VM (Godot 4.7.2's Windows build, its CRT's `exp`): 237 passed, every value's digests and the state digest of every 50th step (32,217) equal to Linux's [V, 2026-10-26, tools/plant3d/vectors_windows.sh] | ✅ every value at every step of every vector equal to ref/plant3d.py's, glibc `exp` on both sides [V, 2026-10-16] | ✅ the same on the Note 9 (Android 10, bionic `exp`): every vector's digests equal the laptop's [V, 2026-10-16]; a step takes 1.4 ms there |
| Skinned characters (format 2 people, 0064) | ✅ engine: skinning in a compute shader in the RD renderers (`renderer_rd/shaders/skeleton.glsl`) [S]; "skinning … can be very expensive on some platforms … reduce the animation rate for distant … meshes" [D optimizing_3d_performance] | ✅ same | ✅ same, Mobile renderer [S]; the Note 9 holds 12 skinned people within the frame rules: 99.40 % of frames at ≥ 30 fps, +0.3 ms GPU median, cool starts [V, 2026-10-25, decision 0064] |
| Animation blending and rate | ✅ AnimationTree (state machines, blend spaces); `AnimationMixer.callback_mode_process` MANUAL: the app calls `advance(delta)` at its own rate [D] | ✅ same | ✅ same |
| Retargeting animations between rigs | ✅ import-time BoneMap to `SkeletonProfileHumanoid` (T-pose reference, rest fixer) [D retargeting_3d_skeletons]; our sources not tried yet [—] | ✅ same | ✅ same |
| Many animated copies of one mesh | 🟡 MultiMesh has no skinning; per-instance animation only by vertex shader [D]; we use posed static meshes per MultiMesh (0064) | 🟡 same | 🟡 same |
| Impostors (far characters) | ❌ none built in; the one Godot impostor addon found targets Godot 3 and is unmaintained [K, 0064 findings] | ❌ | ❌ |
| Crowd avoidance | 🟡 NavigationAgent3D RVO avoidance, "in its own space … no information from navigation meshes" [D]; not used: people follow baked way polylines (0064) | 🟡 same | 🟡 same |
| Loading an interior while walking | ✅ `ResourceLoader.load_threaded_request` [D] | ✅ same | ✅ same |
| Behaviour (NPC) logic | ❌ no built-in AI; addons LimboAI (MIT, C++ module or GDExtension) and Beehave (MIT, GDScript) [K]; ours instead, bit for bit with the reference (0062) | ❌ | ❌ |
| Multiplayer: sockets (2026-10-26, 0068) | ✅ engine: `PacketPeerUDP` (broadcast), `UDPServer`, `WebSocketPeer` with wss through mbedTLS [S 4.7]; MSIX `internetClient`, `privateNetworkClientServer`: installing the package adds an inbound Allow rule for it (Domain and Private profiles), and the app bound on every interface got no firewall prompt in the Windows 11 VM on a Private network; it joined a laptop's LAN session there [V, 2026-10-27, MP2: apps/plant3d/net/tests/vm_session.py] | ✅ same; Flatpak `--share=network` (static) [D]; LAN sessions on the laptop: the harness's players over the loopback and the host of the device sessions [V, 2026-10-27] | ✅ same; `INTERNET`, granted at install (can't be limited to a session: the app's behaviour, tested: `tests/test_net_no_network.gd`) [D]; the `WifiManager.MulticastLock` through `JavaClassWrapper` and the AndroidRuntime plugin (`CHANGE_WIFI_MULTICAST_STATE`): the Note 9 found the laptop's session by the broadcast LAN query on the Wi-Fi [V, 2026-10-27, MP2]; Android 17's `ACCESS_LOCAL_NETWORK` binds target SDK 37, Godot 4.7's template targets 36 [D, S] |
| Multiplayer: end-to-end crypto from GDScript (0068) | 🟡 `AESContext` ECB/CBC only, `HMACContext` SHA-256, `Crypto` random bytes, RSA, EC keys only loaded from PEM; no ECDH, no Ed25519, no AEAD [S 4.7]: RFC 7518's AES-128-CBC-HMAC-SHA-256 and RFC 5869's HKDF built from them (their RFC vectors pass: `tests/test_net_crypto.gd`), per-player keys sent encrypted to an RSA-2048 key (`generate_rsa`, `encrypt`); a session with the laptop in the VM [V, 2026-10-27] | 🟡 same; the RFC vectors and every harness session [V, 2026-10-27] | 🟡 same; sessions with the laptop on the Note 9: its RSA-2048 key made in 307 ms (a worker thread), its private-key decryption about 12 ms (moved to a worker thread) [V, 2026-10-27] |
| Multiplayer: QR invite | ❌ no QR class in Godot [S 4.7]: our own GDScript encoder (`net/qr.gd`) draws it, its matrices equal the Python package qrcode 8.2's and zxing-cpp reads it [V, 2026-10-27]; desktops type the code or open the link | ❌ same | ✅ the phone's camera app opens `walkdown-plant://join/…`, which the app takes (0056): no camera permission in the plant app; the link's join through the app's link path tested with an Intent on the Note 9 [V, 2026-10-27]; a camera app reading the QR code not tried yet (it needs a person to point the phone) |
| Multiplayer: the online relay (`relay-plant/`, MP4) | ✅ the same Worker for every platform: Durable Object rooms, hibernating WebSockets, the §9.1 limits; tested against its twin and in workerd (the pinned wrangler's `wrangler dev`) [V 2026-10-26]; 🟡 the rate limiting binding on the Workers Free plan not confirmed by Cloudflare's page (the Worker runs without it); not deployed until the account's plan can be confirmed as Free (`deploy.py` needs a Billing Read token) | ✅ same | ✅ same |
| Microphone capture (voice, 0069) | ✅ `AudioServer.get_input_frames` (experimental) or `AudioStreamMicrophone` + `AudioEffectCapture`, `audio/driver/enable_input` [S 4.7]; WASAPI, Windows' privacy setting can give silence; MSIX `microphone` [D] | ✅ same; PulseAudio (PipeWire), Flatpak `--socket=pulseaudio` [D] | ✅ same; `RECORD_AUDIO` asked by Godot's OpenSL ES driver when input starts; recorded with the default preset, so no platform echo canceller or noise suppressor [S 4.7 audio_driver_opensl.cpp] |
| Opus voice codec (0069) | ❌ not in Godot 4.7 (no libopus in `thirdparty/`) [S]: our GDExtension `wdp_voice` over libopus 1.5.2 (BSD-3) and SpeexDSP's resampler (BSD-3), cross-built with llvm-mingw (x64, ARM64): built reproducibly, imports only KERNEL32 and the UCRT; not yet run on Windows [—, 2026-10-26] | ❌ same: `wdp_voice` built in the Flatpak's SDK (needs its glibc, 2.43); loaded by the Flathub BaseApp's godot-runner in `org.freedesktop.Platform//26.08` and by the Linux export, round trip and loss checks pass [V, 2026-10-26, apps/plant3d/tests/test_voice.gd] | ❌ same: `wdp_voice` with the NDK, arm64-v8a, 0.82 MB stored in the APK; on the Note 9 encode 0.20 ms and decode 0.13 ms per 20 ms frame [V, 2026-10-26, voice/demo] |
| Weather: fog, rain and blown sand (realism, 0073) | ✅ engine: depth fog in every renderer (volumetric fog Forward+ only, not used, 0057); GPUParticles3D in Forward+ and Mobile; global shader parameters set from script without a new shader variant [D]; built in WX3 (REALISM.md §5.5): fog to the model's visibility, one particle emitter, wet and dusty surfaces as global parameters [M] | ✅ same [D] | ✅ same, Mobile renderer [D]; measured on the Note 9 (WX3, REALISM.md §5.5): +1 surface and +1 specialization pipeline in the start's hidden frame, a sandstorm's GPU median +1.0 ms over clear weather (two cool runs each), no frame over 100 ms [M] |
| Documents in the app: generated P&IDs and manuals (realism, 0073) | ❌ no PDF renderer in Godot [D]: our own drawing format (`walkdown-plant-drawing`, made at build time by `tools/plant3d/pid.py`) drawn as `draw_multiline` lists and one triangle array per canvas item, recorded once per level of detail; manuals in our own `walkdown-plant-manual` (COURSES.md's blocks) drawn as Controls (RichTextLabel BBCode, GridContainer tables), their figures drawn at build time by our own software renderer (no rendering device under `--headless`) and decoded with `Image.load_webp_from_buffer` [D] | ❌ same; the laptop's drawings walk (Iris Xe, Forward+): median frame 4.1 ms, a level made in at most 6.1 ms [V, 2026-11-02, DC1]; the manual reader: a page built in 21–65 ms, its figures decoded [V, 2026-11-08, DC2] | ❌ same; the Note 9 (Mali-G72, Mobile): median frame 16.7 ms, p95 19.2 ms, longest 39.6 ms while panning and zooming every sheet, a level made in at most 20.8 ms [V, 2026-11-02, DC1] |
| Text-to-speech (realism, 0073) | ✅ `DisplayServer.tts_speak` over SAPI [D]; not used (discussions are text) | ✅ the same over speech-dispatcher, if installed [D]; not used | ✅ the same over Android's TextToSpeech [D]; not used |
| A walk's speed on the screen's clock (the frame rules judge normal play only, the user 2026-10-27) | — the frame rules are measured on the Note 9 | — same | ✅ `android.os.SystemClock.uptimeMillis` is CLOCK_MONOTONIC [D], the clock of SurfaceFlinger's present times (`dumpsys SurfaceFlinger --latency`) [S]; read through `JavaClassWrapper` (`app/walk_frames.gd`) at each change of speed, so `sf_frames.py --speeds` leaves fast-forward's frames out [—, not yet read on a device] |
| See-through, cut and capped surfaces (the Workshop mode, 0072) | ✅ engine: `ALPHA` sends a material to the transparent pipeline; `discard` in a fragment shader (it defeats the depth prepass for that shader); render modes `cull_front`, `cull_disabled`, `blend_mix`, `blend_add`, `depth_draw_never` [D spatial_shader, shading_language]; cut faces capped by drawing closed shells' back faces (the kit's meshes are 64–94 % closed today: the Workshop's components are closed by the generators) [V, 2026-11-01]; built in K3 (ws_lit, ws_cap, ws_flow; the transmitter cut away and sectioned, laptop and Note 9) [V, 2026-11-03]; 🟡 stencil modes exist in 4.7, marked experimental [D] | ✅ same | ✅ same, Mobile renderer [D]; the extra pipelines counted on the Note 9 in K3: the machine's first frame compiles 14 surface and 10 specialization pipelines with an empty cache (first entry 4.8 s, ≤ 5.0 s), none after it [V, 2026-11-03] |
| Per-instance shader values (heat and pressure colours per component) | ✅ `instance uniform`: at most 16 a shader, scalars and vectors only, no textures or arrays [D shading_language] | ✅ same | ✅ same [D]; not yet run on the Note 9 [—] |
| A second 3D world beside the held plant (the Workshop) | ✅ engine: a `SubViewport` with `own_world_3d` (its own world, environment and physics space) shown full screen, the main viewport's 3D off (`disable_3d`); setting the main viewport's `world_3d` instead would move every 3D node under it into the new world [D class_viewport, class_world3d]; not yet built [—] | ✅ same | ✅ same; its cost with the plant held measured on the Note 9 in K1 [—] |

Sources (Godot 4.7): https://docs.godotengine.org/en/stable/about/system_requirements.html ·
https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_android.html ·
https://docs.godotengine.org/en/stable/tutorials/performance/pipeline_compilations.html ·
https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_images.html ·
https://docs.godotengine.org/en/stable/tutorials/platform/linux/wayland_x11.html ·
https://docs.godotengine.org/en/stable/tutorials/export/exporting_pcks.html · https://godotengine.org/releases/4.7/ ·
https://docs.godotengine.org/en/stable/tutorials/performance/optimizing_3d_performance.html ·
https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/retargeting_3d_skeletons.html ·
https://docs.godotengine.org/en/stable/classes/class_animationmixer.html ·
https://docs.godotengine.org/en/stable/classes/class_navigationagent3d.html ·
Godot's Android sources at the 4.7-stable tag (GodotPlugin.java, GodotActivity.kt). Platforms:
https://developer.android.com/guide/playcore/asset-delivery/texture-compression ·
https://developer.android.com/reference/android/os/PowerManager#getCurrentThermalStatus() ·
https://support.google.com/googleplay/android-developer/answer/9859372 ·
https://learn.microsoft.com/en-us/uwp/schemas/appxpackage/uapmanifestschema/element-uap-protocol ·
https://specifications.freedesktop.org/desktop-entry-spec/latest/ ·
https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.OpenURI.html

**Gaps for Walkdown Plant:** the engine itself (Godot, 0041); the Android deep link (a plugin of ours, 0054); audio
synthesis on the phone (loops made at build time); shader baking only outside CI (release builds on the laptop);
NPC behaviour (ours, 0062), far characters (no impostors: posed meshes, 0064). The Workshop mode (0072): no engine-made cut caps (back faces of closed
shells instead; stencil is experimental in 4.7). Multiplayer (2026-10-26, docs/plant3d/MULTIPLAYER.md): no AEAD or key
agreement in GDScript (an AEAD built from AES-CBC and HMAC, keys from the invite code, 0068); no Opus in Godot (our
GDExtension, 0069); no QR class (our encoder; phones open the link with their camera app); Android's network
permission granted for the whole install. Realism (2026-11-01, 0073): no PDF renderer (our own drawing format for the generated P&IDs);
weather from the engine's depth fog, GPU particles and global shader parameters (to be measured on the Note 9).

## Gaps: what no platform provides, or only some do

These become decision records (docs/decisions/0014 and on):
1. **Protocol and trust core** (signed history, merge, sync protocol): ours on every platform. That is the product.
2. **Ed25519** on Windows and on Android 10–12. X25519, ChaCha20-Poly1305 and AES-GCM exist almost everywhere; Safari
   has no ChaCha. So the cipher choice itself is a decision (AES-GCM is everywhere).
3. **JPEG XL** encode on Windows 10, Android and in Safari; decode on Android and in Edge (Windows' default browser)
   and on Windows 10.
4. **QR decode** on GNOME, on Android without Play services, and in Safari; on Windows possibly packaged-only.
   **QR encode** nowhere.
5. **PDF in Safari** (the browser path needs converted drawings); PDF tile rendering elsewhere is platform-provided
   but its speed on our sheets is **unmeasured**.
6. **Disk encryption** not guaranteed on Windows or GNOME. App-level encryption at rest (N1a) is needed there;
   Android and iOS have it from the platform.
7. **Background sync** impossible in Safari; the browser path syncs only while open.
8. **Importer** geometry and classification: our code on the manager's machine; Poppler is platform-provided on GNOME
   only.
9. **Windows distribution:** a trusted signing certificate is needed for a smooth per-user install and update.
10. **Password hashing** stronger than PBKDF2 is platform-provided only through OpenSSL on Linux.

11. **A secret only the person can read, in a browser** (R8, decision 0062): nowhere. The server serves the web
    app's code, so any key a page holds is reachable by a server that misbehaves. Browser progress stays in that
    browser; the native apps share it between the person's paired devices.

## Walkdown features not yet on every client (UI/UX policy X2)

- **The photo mark in "Equipment by system" on Windows** (#402): the rows say the photo state in words only; the
  search results draw the mark on every client, the systems view on the web, GNOME and Android.

## Measurements needed before deciding

The policy says measure on the target.
- **PDF tile rendering** of our heaviest sheet: time per 512 px tile at 1×, 4× and 16×, with Windows.Data.Pdf,
  Poppler and Android PdfRenderer, against today's merged-SVG approach.
- **Today's app as the baseline:**
  - startup time;
  - installed size (desktop 79 MB, APK 35 MB);
  - steady memory;
  - sync time for a day's changes;
  - measured on a clean Windows, GNOME and mid-range Android device.

## Sources

- MDN browser-compat-data: SubtleCrypto, SyncManager, PeriodicSyncManager, StorageManager, WebTransport,
  RTCDataChannel, Notification, BarcodeDetector (https://github.com/mdn/browser-compat-data); caniuse jpegxl/webp/avif.
  Read again 2026-10-10 for the offline web client: OffscreenCanvas, DecompressionStream, StorageManager, LockManager,
  HTMLDialogElement, Worker (modules), CacheStorage, ServiceWorker, WebAssembly fixed-width SIMD.
- WebKit on stored website data: the 7-day cap and Home Screen web apps
  (https://webkit.org/blog/10218/full-third-party-cookie-blocking-and-more/); quotas, eviction and `persist()`
  (https://webkit.org/blog/14403/updates-to-storage-policy/).
- Windows:
  - CNG algorithm identifiers: https://learn.microsoft.com/en-us/windows/win32/seccng/cng-algorithm-identifiers
  - CNG named curves: https://learn.microsoft.com/en-us/windows/win32/seccng/cng-named-elliptic-curves
  - DPAPI `CryptProtectData`
  - HTTP Server API `HttpInitialize`
  - DNS-SD `DnsServiceRegister` / `DnsServiceBrowse`
  - WebView2 Evergreen: https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/evergreen-vs-fixed-version
  - SQLite included with Windows: https://learn.microsoft.com/en-us/windows/apps/develop/data-access/sqlite-data-access
  - Windows.Data.Pdf `PdfPageRenderOptions`
  - App Installer auto-update: https://learn.microsoft.com/en-us/windows/msix/app-installer/auto-update-and-repair--overview
  - MSIX signing: https://learn.microsoft.com/en-us/windows/msix/package/signing-package-overview
  - Camera barcode scanner: https://learn.microsoft.com/en-us/windows/apps/develop/devices-sensors/pos/camerabarcode-system-requirements
  - BitLocker device encryption: https://learn.microsoft.com/en-us/windows/security/operating-system-security/data-protection/bitlocker/
  - JPEG XL Image Extension (Windows 11 24H2): https://www.ghacks.net/2025/03/03/windows-11-how-to-add-jpeg-xl-support-officially/
- GNOME:
  - installed package versions on Ubuntu 26.04 (`dpkg-query`, GNOME Shell 50.1);
  - glycin formats: https://blogs.gnome.org/sophieh/2025/06/13/making-gnomes-gdkpixbuf-image-loading-safer/
  - portals: https://flatpak.github.io/xdg-desktop-portal/docs/
  - languages: https://developer.gnome.org/documentation/introduction/languages.html
- Android:
  - `Cipher` / `Signature` / `KeyAgreement` / `KeyPairGenerator` reference;
  - `PdfRenderer.Page`;
  - supported media formats: https://developer.android.com/media/platform/supported-formats
  - file-based encryption: https://source.android.com/docs/security/features/encryption/file-based
