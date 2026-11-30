# Walkdown Plant

The walkable 3D plant (decision `docs/decisions/0054-walkdown-plant-app.md`; engine: `0041`; content format:
`docs/PLANT3D.md`). A Godot 4.7.2 project, pinned by `tools/plant3d/bench/fetch_godot.sh` (SHA-512).

What it has today, and where each is specified:
- the first train, walkable and operable, with its screens, alarms, procedures and faults (`docs/plant3d/FIRST-TRAIN.md`);
- the water treatment plant, the site and the camp (`WATER-TREATMENT.md`, `SITE.md`);
- staff with roles through the full day, permits to work and isolations (`STAFF.md`, PLANT3D.md format 2);
- multiplayer sessions on a LAN (`MULTIPLAYER.md`); the online relay's Worker (`relay-plant/`, built, not deployed)
  and the voice codec (`voice/`) exist, and using them in the app is the later milestones MP4 and MP5;
- lifts and hoists (decision 0071);
- the Workshop: one kind taken apart, run on its bench and seen inside (`WORKSHOP.md`, decision 0072);
- the realism programme (`REALISM.md`, decision 0073): so far its engine base, wear, weather (drawn and heard), the
  generated P&IDs and the hands-on engine.

The milestones and their state are in `docs/plant3d/MILESTONES.md`; the user's guides and pictures are on the wiki
(Walkdown Plant, Workshop, Weather).

Equipment and pipes are made by the parts kit (`kit/`, its README: frames, node names, moving parts, budgets,
materials). Platforms, floors, stairs, ladders, doors, buildings, pits, slabs, fences and the pipe rack are solid
geometry at their described positions, made by the builder.

## Layout

| Folder | What |
|---|---|
| `kit/` | the parts kit: every equipment part of `data/plant3d/kit.json` made from its parameters, the materials and their CC0 textures (fetched by `kit/fetch_textures.sh`) |
| `builder/` | the content build: `data/plant3d` to `built/` (a scene per area, the ground and the site round the areas, the materials, the sky, the bake scene, `plant.json`, the walking directions' navigation mesh `nav.res` from `nav_bake.gd`, the staff's lines and the room beside them and the crowd's lanes from `staff_paths.gd` and `lane_room.gd`). It runs at build time, never at app start. (Not `build/`: the repository ignores every `build/` folder.) `builder/bake/` is the editor plugin that bakes the lightmap |
| `app/` | the app: start and tiers (`main.gd`, `quality.gd`), loading (`plant.gd`), the walker (`player.gd`), doors, the overview map, the touch controls and settings (`hud.gd`), About (`about.gd`), scripted routes (`autopilot.gd`, `routes.gd`), walking directions (`walk_route.gd`), the interiors loaded near their doors (`interiors.gd`), the people's lines and lanes (`staff_ways.gd`, `lanes.gd`), keeping them apart (`keep_apart.gd`), doors opening for them (`people_doors.gd`) and their feet on the stairs' treads and the ladders' rungs (`stair_treads.gd`) |
| `ui/` | the interaction layer: the engine run at 0.1 s steps (`sim_clock.gd`), equipment cards (`card.gd`), alarms (`alarm_panel.gd`), procedures and tours (`procedure_panel.gd`, `procedure_tracker.gd`), the instructor's faults, bindings on the parts (`bindings.gd`), sounds (`sound_player.gd`), the player's phone and music (`phone.gd`, REALISM.md §8.5), links (`links_in.gd`), condition monitoring and the thermal camera's false-colour picture (`monitoring_view.gd`, `thermal_picture.gd`, REALISM.md §2.19), the saved run (`autosave.gd`, `run_save.gd`); `plant_ui.gd` ties them together |
| `people/` | the people's source files: KayKit's CC0 animations and mannequin (`people/kaykit/`, committed, each file pinned by SHA-256 in its `SOURCE.json`; `people/fetch_kaykit.sh` checks them against the archive). The build makes the people from them (`builder/people/`: our own bodies, work clothes and PPE on KayKit's skeleton, its clips retargeted, our own work poses, the posed band's meshes) into `built/people/`; the app draws them (`app/people.gd`) |
| `addons/walkdown_plant_android/` | editor-only: the export plugin that adds the `walkdown-plant://` intent filter to the Android manifest (decision 0056) |
| `msix/` | the MSIX: its manifest (identity, alias, the `walkdown-plant` protocol), `make-msix.sh` (the package, as Walkdown's), `logos.gd` (the logos from `icon.svg`) |
| `net/` | multiplayer (docs/plant3d/MULTIPLAYER.md, decisions 0067–0068; milestone MP2, LAN sessions): the session layer (`session.gd`: the lobby, commits, the jitter buffer, digests and resync, late join and rejoin), its keys and AEAD (`crypto.gd`, `code.gd`), packets and reliable streams (`wire.gd`, `stream.gd`), the inputs it takes (`input_check.gd`), snapshots and saved sessions (`snapshot.gd`), the invite's QR code (`qr.gd`), the other players in the plant (`others_view.gd`), Android's multicast lock (`android_net.gd`); `net/tests/` the multi-instance harness (below) |
| `sim/` | the behaviour engine (the model's evaluator). It has its own owner; the project hosts it (`walkdown_plant/sim/path` in `project.godot`) |
| `tests/` | the app's tests: `run_tests.gd` runs every `test_*.gd` |
| `workshop/` | the Workshop mode (docs/plant3d/WORKSHOP.md, decision 0072): the space and its orbit camera (`workshop.gd`, `orbit.gd`), the explode slider (`explode.gd`), guided assembly and disassembly (`assembly.gd`), the tree and properties panels (`panels.gd`), the bench model run and drawn (`bench_clock.gd`, `bench_view.gd`, `run_panel.gd`), the live plant's equipment mirrored on its bench, read only (`mirror.gd`), the X-ray, cutaway and section views and their shaders (`views.gd`, `ws_*.gdshader*`) |
| `voice/` | `wdp_voice`, the voice codec's GDExtension (Opus; decision 0069), built from pinned sources (its README) |
| `phone/frames.sh` | one frame-time run on a phone |
| `flatpak/` | the Flatpak (`io.github._5wHN28Dg.WalkdownPlant`, on `org.godotengine.godot.BaseApp//4.7`); `build.sh` makes its AppStream release entry from the version |

## Build

```
apps/plant3d/build.sh                       # content check (ref/plant3d.py), content build, tests
apps/plant3d/build.sh export                # and the exports, headless, unbaked, unsigned, into export/check/ (CI)
tools/plant3d/bench/offscreen.sh apps/plant3d/build.sh bake      # and the lightmap's bake (a GPU, Godot's editor)
tools/plant3d/bench/offscreen.sh apps/plant3d/build.sh release   # release exports, shaders baked
apps/plant3d/flatpak/build.sh BUILD_DIR     # the Flatpak from the release's .pck; installs nothing
apps/plant3d/msix/make-msix.sh VM_IP CERT.pfx OUT.msix   # the MSIX from the release's exe (a Windows VM packs it)
```

`release` and `bake` need a rendering device; `release` bakes the lightmap before it exports. The shader baker and the export run under a private display
(`offscreen.sh`), never with `--headless` (decision 0041). Before the bake it gives the editor an empty script
documentation cache (`builder/bake/script_doc_cache.gd`): on a fresh checkout the editor otherwise loads every script
on a thread of its own while the bake opens its scene, and crashed (6 of 7 bakes, 2026-10-20). It makes:

- `export/walkdown-plant.apk`: arm64-v8a, signed with the plant's own key;
- `export/walkdown-plant-debug.apk`;
- `export/linux/walkdown-plant.x86_64` and `.pck`;
- `export/windows/WalkdownPlant.exe` and `export/windows-arm64/WalkdownPlant.exe`: the `.pck` is embedded, the exe
  is not signed; the MSIX packages carry them.

Every build writes `built/build_info.json`: the commit it was made of and whether the checkout had changes. About
shows it, and the release tool finds it inside the APK and the exe.

The Android key is `~/.config/kks-explorer/signing/walkdown-plant.jks`, with its passwords in
`walkdown-plant.properties` next to it. It is not Walkdown's key (0054). Godot needs the store and key passwords to
be the same.

The content build refuses what it can't draw and names the file, the item and the rule:

- a door in a wall with no door opening;
- a pipe through a wall with no opening;
- a pipe through a stair's walking space;
- a stair or ladder whose ends meet nothing walkable once stairwells and hatches are cut;
- a structure part it has no geometry for.

The build cuts a stairwell into a platform or floor that a stair passes through, and a hatch where a ladder passes.
It adds handrails along edges where nothing walkable continues.

## Run

The app on this laptop: `godot --path apps/plant3d` after `build.sh`. Options go after `--`:

| Option | What it does |
|---|---|
| `--quality=full` or `--quality=lean+vis` | uses that tier |
| `--walk=frames --seconds=600` | the scripted frame-time walk |
| `--walk=camp --seconds=600` | the frame-time walk through the site and the camp (milestone C1): to the plant gate, along the road to the camp, into block 1 and the mess hall, and back; its interiors load on the way |
| `--walk=climb` | the test's route |
| `--walk=hoist` | up HRSG 1's stair to the roof hoist's pendant and back, looped (LIFTS L4: the hoist in view) |
| `--walk=gate --seconds=600` | the shift change at the plant gate (milestone S4d): the crews, the clock run to 05:40 first, then the gate road's walkway looped past the bus stop and the gate house at 1x |
| `--walk=drive --seconds=600` | the driver who steers (milestone S4e, PLANT3D §21.16): the day's bus driver among the crews, the clock run to 05:30 first (the engine driving), then the app drives the runs from the cab (app/bus_drive.gd pilot): on its lane, stopping at each stop, leaving by the timetable; the result's DRIVE lines |
| `--walk=screens` | the control room's screens, each in turn for 10 s: their frame cost (`MIMIC` line) |
| `--walk=drawings` | the generated P&IDs, each in turn for 10 s, panned and zoomed from the whole sheet to 9 px/mm and back: their frame cost and how long each sheet and level took to make (`DRAWINGS` line) |
| `--shot=NAME@x,y,z,yaw,pitch;…` | saves PNG views and quits |
| `--walk=workshop --kind=KIND` | the Workshop's scripted 3 minutes on one kind (default the first the build has): taken apart, a part moved, put back step by step, run on its bench with the X-ray, cutaway, section and faults, on an orbiting camera, then back to the plant; its `WORKSHOP` lines (entry, exit, triangles, bench steps) |
| `--walk=workshop --mirror=CODE` | the Workshop walk opened as the card opens it, the plant's equipment CODE mirrored on its bench, read only (K6, WORKSHOP.md §6.5; its kind unless `--kind=` names one): logs what is mirrored and what not |
| `--walk=workshop --kind=KIND --bench_speed=X` | the Workshop walk with its bench run at X× (past the Run panel's 2×; the walk logs it): measured at 30× (K5b; the walk then lets the bench step as many steps a frame as that speed needs): the steam turbine (the plant's 300 s soak at 800 rpm) and the gas turbine (its 480 s purge) reach full speed before the faults |
| `--weather=KIND` | the scenario's weather fixed at that kind (`data/plant3d/weather.json`: clear, sandstorm, rain, …) from the start; walks, shots and the step bench without it run in clear weather (a walk with `--mp` takes the host's), free play keeps its seasonal weather |
| `--map=1` | starts on the overview map |
| `--scenario=ID` | the scenario the plant starts in (default `cold_iron`) |
| `--procedure=ID` | follows that procedure or tour from the start |
| `--panels=alarms,procedure,crew,card:CODE,drawings,drawing:CODE,settings,toasts` | opens these panels (`toasts`: a notice every 10 s, for a measured walk) |
| `--speed=fast` | starts the plant in fast-forward |
| `--ui_size=1.5` | the UI size (as the settings' "UI size": 1 to 2; a phone's `walk.txt` may give it too, to measure a walk at another size) |
| `walkdown-plant://kks/CODE`, `walkdown-plant://procedure/ID[/STEP]` | a link (docs/PLANT3D.md §6), anywhere on the command line; a start with a link takes none of the options above (a crafted link could add its own) |
| `--fx_off=fog,lightmap,shadow`, `--fx_on=ssao,sdfgi,ssil,volfog,glow` | effects off or on, to measure what each costs |
| `--walk=frames --crowd=N` | the walk among N people (`app/crowd.gd`: walking the route both ways and at work beside it, kept round the walker): what people cost; `--people_skinned=N` that many skinned avatars instead of the tier's, `--people_shadows=0` without their shadows; the result's `PEOPLE` line has their CPU time and the bands' counts |
| `--walk=frames --crews=1` | the walk among the crews at work (S2's and S3's staff, `shift_cold` unless `--scenario` names another with staff, no role taken, at normal speed unless `--speed=fast`): what the staff cost, the frame rules' `crews` walk; with `--probe=1` the result's `SCRIPTS` lines give each part's time in the scripts a frame (the model, step 9, the people, the Crew panel, the UI, the screens, bindings, sounds, the saves; `app/script_cost.gd`) |
| `--fx_on=bicubic` | the lightmap's bicubic filter where the app turns it off (phones, Adreno GPUs: `app/lighting.gd`), to see that fault again |
| `--fx_off=occlusion`, `--fx_off=farview`, `--fx_off=wtp`, `--fx_off=interiors` | the buildings' occluders unused; the merged far views unused (every piece drawn at every distance, as before them: `builder/plant_builder.gd` `far_merge`); the WTP and intake hidden; the rooms near their doors never loaded: to measure what each costs or saves |
| `--probe=1` | (with a walk) `frames.csv` beside `result.txt`: per frame the physics steps, the scripts, the draw (the render thread and any wait for the GPU) and the GPU time (`app/frame_probe.gd`) |
| `--pipeline_save_mb=N` | saves the pipeline cache every N MB of new pipelines (the project: 0.25) |
| `--walk=frames --mp=CODE@HOST[:PORT]` | the walk in a LAN session, joined as it starts (a phone takes it from `walk.txt` too: `phone/frames.sh`'s `WALK_EXTRA`); `--mp_inputs=N` makes an input every N seconds; the result's `SESSION` lines give the session layer's time a frame, the input-to-effect delays, the RSA key's time and the snapshot's load and swap |
| `walkdown-plant://join/CODE` | a link that joins that session (MULTIPLAYER.md §1.1); a phone's camera app opens it from the host's QR code |

Controls (R7):

- **Keyboard and mouse:** W A S D to walk, Shift to run. Click the view to capture the mouse, then the mouse looks
  around. F flies (Space and C for up and down), M opens the map, E opens a door, Esc shows the settings.
- **Gamepad:** the sticks walk and look. The left stick is analogue: pushed a little it steps slowly, about three
  quarters of the way it walks, all the way it jogs; clicking it runs. Y flies, Back opens the map, A opens a door, Start shows the settings, X goes
  back to the control room.
- **Touch:** two sticks, Godot's own `VirtualJoystick`, driving the same actions as a gamepad's sticks: move on the
  left (analogue, as the gamepad's), look on the right. There are buttons for Fly, Map, Use, Settings, and Up and Down while flying.
- **Gamepad or touch** (`app/input_mode.gd`): with Settings → Touch controls on Automatic (the default), a gamepad
  connecting (or one connected at the start, or its buttons or sticks used) hides the touch sticks, Fly, Use and the
  flying buttons, names the gamepad's buttons in the bar and a line under the status, and gives the top panel the
  focus (a D-pad, stick or A press that switched doesn't also move that focus on); a new touch brings the touch controls back until the
  gamepad is used again, and so does the last gamepad disconnecting (on a desktop, a key or a mouse click too).
  Always keeps them shown, Never hidden. A stick hidden under a thumb lets its actions go.
- **The plant (ui/):** E (gamepad A) or a click or tap on a part opens its card; L (D-pad up) the alarms, P (D-pad
  left) procedures and tours, T the permits to work (gamepad: a card's permit button or the procedures panel), K
  (D-pad down) pause and run, the full stop (D-pad right) fast-forward, H (X) to the control room and its screens,
  Esc (B) closes the top panel. The bar under the buttons does the same by touch.
- **The control room screens:** the arrows (D-pad) move between items, Enter (A) opens one, Page Up and Down (LB
  and RB) change screen, + and − zoom; by touch, drag to pan, pinch to zoom, tap to open.
- **Walking and running** (`app/player.gd`): a slow step 0.5 m/s, a walk 1.4 m/s (the settings' "Walking pace":
  slow 1.1, normal 1.4, brisk 1.7), a jog 3 m/s (a stick all the way), a run 4 m/s (Shift or the stick's click). Keys
  walk at the pace. "Run key toggles" in the settings makes Shift and the stick's click switch running on and off
  (for players who can't hold a key); a toggled run ends when the walker stops. The walker speeds up at 4 m/s² and
  slows down or turns at 10 m/s². On a stair it goes at most 0.8 m/s in plan walking and 1.4 running; a ladder is
  climbed at 0.8 m/s whatever the gait. Footsteps follow the speed: longer strides the faster (about 2 a second at a
  walk, 3 running), softer slow steps and louder running ones. The eye dips and sways at the footsteps' rate while
  walking, unless "Reduced motion" is on. Touch has no run button: its stick goes up to a jog. There is no crouching.
- **UI size** (settings, issue #382): 100 % to 200 %, applied at once and kept in `user://settings.cfg`. A phone
  starts at the least size that gives its buttons 48 dp and its text 14 sp on its own screen (UI-UX-POLICY T1, S1:
  `ui/widgets.gd` phone_ui_size, from the screen's density and the canvas: 150 % on the Note 9, 180 % on a phone 360 dp
  tall), a desktop at 100 %; the list marks that size "(default)", and either can go above or below it. Everything
  drawn on the canvas grows with it (the window's content scale: the panels, both bars, the HUD, the Workshop's panels),
  and the layouts follow the smaller canvas: where the bar doesn't fit on one row (every phone, a desktop at
  a large size) the HUD's buttons (Fly, Use, Map) and the bar share ONE compact row at the top, the clock on two lines, as many
  buttons as fit (Alarms, Procedures, the speed's first) and the rest with Settings in **More**; the panels begin below
  it and scroll, a panel's tabs go into its body when they would take a third of its height, and the control room's
  screens go over the whole row where they would keep under 30 % of the height for the screen itself. The touch sticks
  keep their size on the screen, and the Workshop's view its pixel count (its resolution scale grows with the size). It
  is also the policy's text size setting (S2). A phone's log says what it was given (`ui size: window …, density …`).
- **Ladders:** walk into a ladder facing it to climb it. To go down, step backwards over the edge at its top.
- **Map:** drag to pan, use the wheel or pinch to zoom, and right-drag or turn two fingers to rotate. Tap a floor to
  go there.

## Operating the plant (ui/)

The plant runs as soon as the app starts, in the `cold_iron` scenario, at 1×. The engine (`sim/`, unchanged)
steps every 0.1 s of plant time whatever the frame rate. Fast-forward is offered while the engine allows it (no
unacknowledged alarm, no active priority 1 alarm, no machine in a step to watch) and stops by itself when that
changes, or when a procedure step is done. It is capped so that the model takes at most a quarter of one core,
from the measured cost of a step: 60× on a laptop, about 18× on the Note 9 (1.4 ms a step) before the water
treatment plant's model, 9–13× with it (W2: 1.9–2.7 ms a step), and about 31–33× since the engine runs its model as
generated straight-line code (0.8 ms a step, the same results bit for bit: apps/plant3d/sim/README.md).

- **Cards:** the code with its meaning from the plant's key table, where it is (and "Go there": a short flight, or
  at once with "Reduced motion" on), its state and values, its alarms and its operations. An operation is offered
  where the content's `where` says: within 6 m of the equipment for `local`, in the control room for `screen`.
  Permissives that fail are listed in the content's words; a refused operation says why (a failed permissive, the
  sequence's state, a trip whose cause is still there, a value out of range). A 0–1 command is typed in per cent.
- **Drawings** (`ui/drawings.gd`, `ui/drawing_view.gd`; docs/plant3d/REALISM.md §6.1.1): the P&IDs of the generic
  plant, made from the content at every build by `tools/plant3d/pid.py` into `built/drawings` (symbols after
  ISO 10628-2 and ISA-5.1; nothing from a real plant). The Drawings button opens them, a card's Drawing button at
  its code (centred and outlined); the plant is not drawn behind them. Drag, the arrows or the left stick pan;
  pinch, the wheel, + and − or the triggers zoom; Page Up and Down (LB and RB) change sheet; a tap (Enter, or A at
  the cross) on a code opens its card, on an off-sheet connector the other sheet at that code. Electrical
  equipment, control desks and lifting gear are on no P&ID and have no Drawing button.
- **Manuals** (`ui/manuals.gd`, `ui/manual_view.gd`; docs/plant3d/REALISM.md §6.2.1): generic equipment manuals for
  the kit's parts (the transmitter, the control valve, manual and check valves, pumps, the steam and gas turbines),
  written in `tools/plant3d/manual_texts/`, completed from the content at every build by `tools/plant3d/manuals.py`
  into `built/manuals`, their figures drawn from the Workshop scenes by `builder/manual_figures.gd` (a software
  renderer: the build has no rendering device). Opened from a card's Manual (with that unit's own data), the work
  view's Manual and the Workshop's; links open another section, a code's card, the work view's action or the
  Workshop's step. `tests/manual_shots.gd` takes pictures of the reader (under `offscreen.sh`).
- **Control room screens** (`ui/mimic.gd`, `ui/screens_model.gd`, `ui/trends.gd`; docs/PLANT3D.md §7.11): the
  Control room button (H, gamepad X) and the operator desks open them, at a desk only: the main control room's (the
  train's screens and the water treatment plant's overview) or the water treatment plant's own (its screens), each
  showing the screens screens.json gives its desk (PLANT3D §14 `desks`); an operation from the screens is offered
  only at a desk that shows its code, and its card says which desk does. An overview of the
  train (key values with their trends, a tile per screen with its drives and alarms) and a screen per system, made
  from the model and `screens.json`: drives, valves, breakers and sequences with their state, values with their
  units, what the next operation needs, alarms by priority (on the item, the tab and the banner), trends. Grey,
  with colour only for the abnormal (ISA-101). A tap on an item opens its card beside the screen: the same
  operations, permissives and refusals. Redrawn 4 times a second, not every frame; a trend keeps 20 minutes of plant
  time, a sample every 5 s.
- **Alarms:** active ones (unacknowledged first, flashing), shelved ones (10 min, 30 min or 1 h of plant time),
  those suppressed by design, and the latched trips with each group's first out. The horn follows the highest
  unacknowledged priority.
- **Procedures and tours:** the current step's text with its links, the operations it expects (ticked when done),
  why, the equipment pointed at in the plant (a frame and an arrow, and an arrow at the screen's edge with its
  distance); a step ends by itself when its `done` value turns true. "Pause when a step is done" stops the plant
  there. A tour's Next and Back fly to each stop, or the trainee walks with the arrow. A step with `"go": "walk"`
  (every tour stop, most procedure steps) shows the way on foot to what it points at: chevrons on the floors, up and
  down stairs and ladders, from wherever the trainee stands, and the arrow's distance is then the walk's.
- **Instructor mode** (settings): the scenario to restart in (`cold_iron`, `hot_restart`) and the scenario's trainer
  faults: Apply, then Repair (a repaired fault can be applied again). The trainee repairs a fault at its equipment
  too, under its work's permit to work (docs/PLANT3D.md §15.5): the card there shows it while the fault is applied and
  offers it within reach once the permit is accepted and its isolation is in place (and says why not otherwise). The
  debrief lists every repair. Instructor mode is open to anyone, but visible: every instructor action is an event of
  the run, marked in the debrief ("by the instructor"), and a run with any says so at the top of the debrief and in
  the saved run's offer (docs/PLANT3D.md §15.5).
- **Locks at a shift change** (docs/PLANT3D.md §15.1, §17.9): a point holds one or more personal locks. At a
  handover the incoming person's lock goes on first ("Take over the lock" on the permit form, within reach), then
  the outgoing person removes theirs ("Remove my lock (handed over)"); NPCs do the same in their handover tasks. A
  lock left on by someone gone off shift is removed by the supervisor by authority, naming whose lock it was; while
  the work is issued or accepted, that suspends it (back to approved).
- **Permits to work** (`ui/permit_panel.gd`, `ui/permits.gd`; docs/PLANT3D.md §15): the plant's works and their
  permits. A work's form shows its number (PTW-0001), state, steps, its isolation's points with how each is made safe
  and which are locked, the next actions and the history. In free mode the trainee plays each role in turn (the
  button says whose step it is: the maintenance supervisor requests, the shift supervisor approves, issues and closes,
  the technician accepts, finishes and hands back). Each point is locked and tagged at its equipment (within reach,
  as a local operation; Go there flies there). Before a lock is sent the engine is asked what it would do
  (§15.6, on a worker thread, the button saying it is checking): a lock that would trip a machine or raise a priority
  1 alarm is warned about and sent only on "Lock it anyway" (the focus on "Don't lock"). The permit is isolated when the last lock is on and de-isolated when
  the last is off. A locked code refuses its operations (the card says why), skips every automatic write (a standby
  pump's auto-start) and suppresses its alarms; an isolated transmitter holds its reading and votes tripped. The
  screens and cards show a padlock and the permit's number; the debrief has a Permits tab.
- **Crews** (`ui/crew_panel.gd`, `ui/people_view.gd`; docs/PLANT3D.md §16–§18.7, milestone S1): the Crew button (R)
  in a run with staff (`shift_cold`: the day shift, the plant cold; the panel offers it in other runs). At the
  shift's start the plant waits for a role: the shift supervisor, a control room operator, a field operator (each
  with the round of their area) or the electrical authorised person, each person on duty or coming on; or free
  mode. The panel then shows the role's current task step by step (Take me there, Write down a reading, Send a
  message, Call, a choice), the tasks waiting, "Seen" for what is new (fast-forward waits for it), the readings sheet
  with each reading in range, out of range or misread, the radio between the roles (and the role's requests to other
  roles), and "Sleep to" the next shift when the plant is quiet and no permit is open. Ops made while playing are
  the person's: from the screens (`screen`) or at the equipment (`local`), refused when the role lacks the
  authority or the op lacks that `where`; permits and locks are the person's too. The NPC colleagues are capsules in
  the plant and dots on the map (by role's colour) until their avatars (milestone A1). The staff's step costs 17 µs
  a step on average on the laptop and 56 µs at the shift change (`sim/tests/bench_step.gd`, `STEP phase=staff_*`;
  2026-10-23, the machine shared with other jobs): about 0.18 ms there on the Note 9 at its usual 3.3 times, within
  the 0.3 ms of PLANT3D.md §18.4 (not yet measured on the phone).
- **Maintenance and safety** (milestone S2; docs/PLANT3D.md §17.11): every role but the guards' plays, the
  technicians, maintenance supervisors, HSE officers, the contractors and their supervisor too. The Crew panel's PPE
  part says what the trainee wears and what each zone they are in needs (entering one says so too), puts the PPE on
  or takes an item off at a locker (a task's PPE step: "Put it on", or "Take me to a locker"), and names their own
  unsafe acts; a role that may stop work sees the unsafe acts in its zones, goes to the person ("Take me to them")
  and stops the work within 3 m ("Stop the work"). The walker's zones go to the engine as zone inputs. People wear
  the hard hat on their head where their zone needs it and they wear it, in the hand elsewhere. The debrief has a
  Safety tab (every unsafe act, every stop) and a Your tasks tab. A work step counts only where it started: a
  trainee called away in the middle (a lock elsewhere, say) gets "Take me there" back to it. With S2's staff (56 people) the staff's step
  first cost 122 µs at the shift change on the laptop (0.40 ms on the Note 9 at 3.3 times, over §18.4's 0.3 ms):
  phase 2 asked everyone off site about locks left and phase 5's safety walk went through everyone every step; both
  now look only at the lock holders and the people with an act going on, 46 µs a step on average and 62 µs at the
  shift change (2026-10-25; about 0.20 ms on the Note 9), the same results bit for bit.
- **Handwheels:** a CW pump's discharge valve whose actuator has lost its supply is worked at the valve: Open or Close
  by handwheel, Stop turning (five minutes over the full travel).
- **Bindings:** the kit's moving pieces are children of the equipment's node named by their channel (`shaft`,
  `blades`, `handwheel` turn about their own Y axis; `stem`, `contacts` move along it by the `travel` meta; `disc`
  turns by the `angle` meta; `needle` from `angle0` to `angle1` about its own Z; `level` scales Y); lamps are
  `lamp_<kind>`. Until the kit has them, small markers stand in. Local displays show their value within 8 m.
- **Sounds:** played from `built/sounds` (tools/plant3d/sounds) when it is there; silent otherwise.
- **Links out:** a course link in a procedure opens Walkdown's course (`walkdown://course/…`); Walkdown takes
  `kks` and `course` links on Android, GNOME and Windows (decision 0058; `ui/links_in.gd` `WALKDOWN_TAKES`). Without
  Walkdown installed, the plant says so.

## Multiplayer (MP2: this Wi-Fi)

"Together" on the bar: host a session (a scenario, or the saved session), or join one by its code (and the host's
address when the network keeps devices apart). The host's panel shows the code, its link and QR code, and the
players; roles are claimed in the lobby (the Crew panel's role list claims too) and the host starts the run. The bar's
Pause, 1× and Fast go to the session: anyone pauses, the host or the one who paused runs again, fast-forward starts
when everyone is ready, at the slowest device's rate. MULTIPLAYER.md §14 says what was built.

The harness (`net/tests/`, CI's `multiplayer` job): `python3 -m unittest discover -s apps/plant3d/net/tests -v`
(Godot from `$GODOT` or the pinned fetch; `WDP_KEEP=1` keeps each instance's folder, log and output). Each run starts
headless players of the first train on the loopback (`instance.gd`, with a plan of actions), some through the network
simulator (`netsim.py`), and checks every player's digests and events against the others' and against one engine fed
the host's commits (`replay.gd`). A device session uses `instance.gd` as the host on this laptop, bound to every
interface (`--local=0`), with `--data=built/content`. A Windows VM joins with `vm_session.py`. The engine's vectors run on a phone
with `tools/plant3d/vectors_android.sh`.

## Saved runs

A run continues after Android has killed the app or the app was closed (the user, 2026-10-19: a cold start takes 10
minutes and more). `ui/autosave.gd` saves the whole run to `user://run.save`:

- **When:** every 5 s of real time while the run changes (the plant's step, an input, the speed, the procedure's
  progress, the trainee's place or view), and at once when the app goes to the background, loses the focus, is
  closed or Back is pressed (Android: `NOTIFICATION_APPLICATION_PAUSED`; the desktops: focus out, the window
  closed). The periodic save copies the state on the main thread and encodes and writes it on a worker thread; the
  save on going to the background is made at once, on the main thread.
- **What:** the engine's whole state (every script variable of `sim/engine.gd` except those built from the model and
  the scenario: `m`, `sc`, `names`, `ix`, `n`, `timing`, `step_us` and every name beginning with `_`, which is how
  the engine names its compiled program; so the values, the stateful nodes' memory, machines, latched trips and
  first-outs, alarm states with their delay counts, acknowledgements and shelves with their end steps, the faults
  applied, the inputs queued for the next step, every input made and the event log the debrief reads); the
  scenario; the clock's speed, the fast-forward asked for and "pause when a step is done"; the procedure or tour
  (its id) and the tracker's whole state (every script variable but `proc` and `steps`); the last procedure
  followed, kept for the debrief after it was closed (`run`: its id, whether it is the current one, its tracker); the operations' results
  on the cards and those sent and not yet answered; the trainee's position, heading, pitch and whether flying.
  The alarm list's times are rebuilt from the event log. New state in the engine or the tracker is saved with no
  change to the save (`tests/test_run_save.gd`).
- **At start**, a saved run is offered: Continue (the plant, the procedure, the trainee where they were; the run
  then goes on bit for bit as it would have) or New run (a new run in the default scenario, which replaces the save).
  The plant waits, paused, behind the offer (nothing can be walked or worked) and nothing is saved until the trainee
  chooses. A start the command line asks for
  (`walk`, `shot`, `scenario`, `procedure`, `speed`) offers nothing and saves to `user://run-options.save`, never
  over a trainee's run. New run keeps the run it replaces as `run.save.prev` (one step back, by hand), and the offer
  says so.
- **After an update** (issue #447; a tier-2 change of the UI and UX policy, 8.5, **on since the owner's OK** of
  2026-11-23 on #474: the project setting `walkdown/carry_saves_over`, removed in the first release after that OK;
  until then an `override.cfg` beside a raw export's exe (not the MSIX or Flatpak, whose folders are read-only, nor
  Android, which needs a build) with `[walkdown]` and `carry_saves_over=false` turns it off; off, the offer is plant-v0.3.0's, which refuses a save of another
  build and replaces it at New run; `tests/save_offer_shots.gd` makes the screenshots of both): a save of another build (another app version or other content) is offered too,
  and says which version saved it. Continue makes the run again in this build (`ui/run_migrate.gd`): the engine is
  deterministic and every change a run makes to the plant is an input in its log, so a fresh engine of this build is
  fed every saved input at its step up to the saved step, a slice of 20 ms per frame while the offer shows how far it
  is; Back (which takes the keyboard's and gamepad's focus) gives the offer again, New run gives the run up. Before
  that wait, every part the offer and the run made again use is checked (`why_not`, `parts_why`). An action whose
  outcome comes out otherwise (an operation done in the saved run and refused or unknown in this plant, say: the
  engine decides an input at its step, so the outcomes in the event list are compared, not the input logs) is listed
  before anything is replaced, with Continue anyway or New run. The procedure's progress, the panels' records and the trainee's place are kept as saved; the event positions
  the procedure's progress holds (its deviations' operations among them) are moved to the same plant steps in the new
  event list; fields a newer build added get their fresh values. Where the model has changed, the plant can come out
  a little differently from the saved run: the trainee's actions are the same. The file as saved is first kept aside
  as `run-kept-<version>-<date>.save` beside `run.save` (`-2`, `-3`… when taken), and the offer names it.
- **A save that can't be continued** (switched on: a newer version's or save format, damaged, a state that doesn't fit, a scenario
  this plant hasn't, a shared session's run, an action this build doesn't know) says why, names the file it is kept
  under (`run-kept-<version, "newer" or "damaged">-<date>.save`) and offers only a new run; choosing it copies the
  save there before anything replaces it. If the copy fails (storage full or not writable), nothing is replaced and
  the offer says so: the trainee can free space and start again, or choose Replace it (Continue anyway after a run
  made again), which keeps the save as `run.save.prev` until the next new run, as New run always did. Only the
  trainee deletes a kept file: Settings' **Saved runs kept aside** (the owner, 2026-11-21, #474; with the same
  switch) lists them by name, date and size, newest first (a second window lists `run.save`'s too), each with
  Delete, which asks in its row first ("… can't be undone", Keep focused, then "Delete for good" in the destructive
  style, `W.destructive`); what it did is said in the list. On the desktops it also has Show folder (the app's data folder in the file manager), where a kept
  file can be opened again by the version that made it, by copying it back as `run.save`; on Android the folder is
  private, so there a kept file can only be deleted. `tests/test_run_save.gd` loads the save the release before wrote
  (`tests/fixtures/run-0.3.0.save`, made by plant-v0.3.0's own autosave with `tools/plant3d/old_saves/`).
- **A second window** (a link opened on a desktop while the app runs starts one): `run.save.lock` holds the pid of
  the window that saves to `run.save`, renewed every 5 s; while that window runs, another one offers nothing and saves
  to `run-second.save`. Each process writes its own `.tmp` (`run.save.tmp.<pid>`). Not on Android (one instance).

**The file** (`ui/run_save.gd`), little-endian:

| Bytes | What |
|---|---|
| 8 | `WDPSAVE\n` |
| 4 | the save format, 1 |
| 8 | the payload's length |
| 32 | SHA-256 of the payload |
| … | the payload: one Dictionary in Godot's binary Variant encoding (`var_to_bytes`, no objects), so doubles keep every bit |

The payload's parts, each required, no others: `app` (the app's version: `application/config/version`, `+`, the first 16 hex digits of `built/code.sha256`,
which `build.sh` makes from `sim/*.gd` and the scripts whose state is saved or read back: `ui/run_save.gd`,
`ui/autosave.gd`, `ui/procedure_tracker.gd`, `ui/plant_ui.gd`, `ui/sim_clock.gd`, `app/player.gd`; an export keeps
scripts only compiled, so the app can't hash its code itself. A save of any other build is made again from its
inputs, not put back as it is), `content`
(SHA-256 over every file of `built/content`, by sorted path, with its length), `scenario`, `saved_unix`, `engine`
(field → value), `clock` (`speed` 0 paused, 1 1×, 2 fast-forward; `ff_want`; `pause_on_hold`), `procedure` (an id,
or `""`), `tracker` (field → value, `{}` without a procedure), `run` (`{}`, or `procedure`, `same`, `tracker`:
`{}` when `same`), `ui` (`results`, `pending`), `player` (`pos` a
Vector3 in Godot's axes, `yaw`, `pitch`, `fly`).

**Written atomically:** the bytes go to `run.save.tmp.<pid>`, which is then renamed over `run.save`: a reader finds the
previous save or the new one, never half of one, whenever the app is stopped. Where a rename can't replace a file
in one step (Windows), a complete `.tmp` beside `run.save` is read too: the newest complete one (by `saved_unix`)
is taken. There is no
fsync (Godot has none): after a power cut right after a save, a file system may hold neither file whole; the app
then says so and starts a new run.

**Loaded strictly:** a file over 64 MiB, a wrong magic, a length that is not the file's, a hash that does not match,
a payload that is not a Dictionary of exactly those parts of those types is refused as damaged; another save format is refused as such;
another app version or other content is made again from its inputs (above), and the result is checked as any save
is; engine or tracker state whose fields are not this
version's, of other types (where the field is typed: an untyped field takes any value but an object), or (an array the fresh engine holds non-empty, sized by the model) of another length, a
procedure or scenario the plant doesn't have, a step index outside the procedure, a clock, panel record or place
that is not of its kind or not finite; and contents the app indexes with (a machine state or alarm state that
doesn't exist, malformed inputs, events, operations' records or procedure log, a tracker position past the logs)
even under a matching hash, are refused. Nothing of a refused save is applied, and the save is kept aside (above). A save over 64 MiB is not written.

**Cost:** measured by `tests/bench_save.gd` at the end of the cold start (76 events, 37 KB): on this laptop the
copy on the main thread takes 0.11–0.15 ms, encoding 0.5 ms and writing 0.15–0.23 ms. The Note 9 runs the model
5 times slower (1.4 ms a step against 0.28 ms), so about 0.75 ms on its main thread and 4.5 ms in all: the encoding
and the write are kept off the frame.

## Android: a Gradle export

The Android presets are Gradle builds, so that the export plugin can add the intent filter for links (decision 0056).
`build.sh` installs Godot's template into `android/` (ignored by git) from the export templates, pins its Gradle by
SHA-256 and runs it on a JDK 17 (`tools/plant3d/fetch_jdk.sh`; Gradle 8.11 doesn't run on JDK 25). The release is
exported unsigned and signed afterwards with `apksigner` (Android SDK build-tools 35 or later, for `zipalign -P`), so
the key never reaches Gradle; every APK is checked for the intent filter (`aapt2`). Every build dependency Gradle
resolves is checked against `android-gradle-verification.xml` (0056). The build tools that have published advisories
are raised to fixed versions by `android-gradle-pins.gradle`, which `build.sh` applies from the template's
`settings.gradle`; every configuration Gradle can lock is locked, with a locked mirror of lint's and aapt2's detached ones, by the lockfiles in `android-locks/`, which the required dependency
check scans (decision 0070). `PLANT_GRADLE_WRITE_VERIFICATION=1 build.sh export android-debug android-release` with an
empty `GRADLE_USER_HOME` records the verification file and the lockfiles again. On the desktops a link opens a second
instance when the app already runs.
`phone/links.sh` checks links on the Note 9 (a cold start and a running app).
## Light, sky and materials (R9, decision 0057)

- **The lightmap** (`builder/lightmap.gd`, `builder/bake/`): every static mesh gets lightmap UV2 at build time
  (Godot's unwrapper, a texel of 0.33 m, 0.5 m on the ground); the bake (Godot bakes only in its editor, on a GPU)
  lights them with the sky, the light the sun bounces, the halls' lamps and the sun's shadow beyond the real-time
  distance (shadowmask). The sun's direct light and sharp shadow stay real-time. Instanced and moving pieces take
  the sky's ambient light, not the bake's probes (one probe per 12 m cell left a blue motor or a red
  handwheel almost black in shade: a trainee must see their colours). Kept as RGBE9995 (no ASTC HDR on the Note 9). A build without the bake (CI)
  lights the plant by the sky and the sun alone.
- **The sky** (`builder/sky.gd`): a CC0 photographed sky (Poly Haven) with its sun taken out; the sun becomes the
  DirectionalLight3D at the photograph's own sky-to-sun ratio. AgX tonemapping, a thin haze.
- **The materials** (`kit/weathered.gdshaderinc`): the CC0 sets with grime, run-off streaks, dust on top faces, rust,
  paint wear where hands go, wet ground round the cooling tower, jointed yards, the road's centre line, drawn bar
  gratings; from one build-made noise in world space.
- **The site** (`builder/site.gd`): concrete yards in the areas' bounds, gravel between, a ring road with kerbs and a
  drain, a boundary wall, the country to the far plane with low hills.
- **Per tier:** both get the bake and the haze. SSAO, SSIL, volumetric fog, glow and SDFGI were measured on the
  laptop and left out (0057; SSAO cost the full tier its 60 fps).
- `apps/plant3d/about.json` (from `tools/about.py --plant`) lists the CC0 assets; the build packs it.

## The minimum GPU (decision 0076)

- **Windows and Linux:** a GPU whose driver supports Vulkan 1.0 or Direct3D 12 (feature level 12_0): Godot's minimum
  for its Forward+ renderer (https://docs.godotengine.org/en/stable/about/system_requirements.html). For example Intel
  HD Graphics 510 or newer (6th generation Core, Skylake), AMD GCN (Radeon HD 7700 or newer; the low-end HD 7000 models are older TeraScale chips) with a current driver,
  NVIDIA Kepler or newer (GeForce GTX 600 and 700; the low-end GT 610–630 are mostly Fermi). The examples are for
  Windows drivers; on Linux, Mesa also gives Vulkan to some older Intel chips (Broadwell, and incompletely Haswell),
  and AMD's later low-end rebrands of TeraScale chips (such as the Radeon R5 230) have no Vulkan at all.
- **Not caught:** a Linux computer whose only Vulkan driver is Mesa's software one (lavapipe) stays on Forward+, drawn
  on the CPU, and gets no message; so does a Linux Haswell (HD 4400) on Mesa's incomplete Vulkan driver (hasvk), unmeasured.
- **Smooth play (the speed class, the user's verdict on #455):** roughly Intel Iris Xe or a GPU at least as fast. Iris Xe is
  measured for #445 (2026-11-19) on the owner's Iris Xe laptop (Linux, Vulkan): a release-style export (lightmap baked, shaders compiled at load), `full` tier, a 1600 × 900 window at 60 Hz, the 10-minute frames walk: median 16.7 ms, p95 18.3 ms, p99 21.1 ms, longest 44.2 ms, none over 100 ms, 100.0 % of frames at 30 fps or better (85.5 % at 60), GPU time p95 10.9 ms (one other app used the GPU, about 1 %). At the laptop's native 2880 × 1800 the `full` tier misses the rules (decision 0041's bench: p95 34.7 ms), so smooth means a window of about 1600 × 900 on such graphics; a GPU at least as fast (for example a GeForce GTX 1050 or Radeon RX 460 (or 560), the first two Godot's recommended GPUs) is an estimate, not measured here. Older graphics that meet the minimum above run, but slowly: the tier probe gives them `lean+vis`, unmeasured
  there.
- **Android:** Android 10 or newer with Vulkan (the Mobile renderer); the Note 9 is the minimum (0041).
- **Below it:** Godot falls back to its Compatibility renderer (OpenGL 3.3, or ANGLE on Direct3D 11). Plant runs, but
  no tier is tuned for it: an Intel HD Graphics 4400 walked it at about 12 frames a second (#432). At such a start a
  message comes before the plant loads (`app/min_gpu.gd`): what the computer lacks, that it will be slow, Continue
  anyway or Quit, and "Don't show this again" (`[graphics] min_gpu_notice_off` in `user://settings.cfg`). Escape and
  gamepad B mean Continue anyway. Not on phones, and not for a scripted start (`walk=`, `shot=`, `mp=`, `probe=` and the like: `SCRIPTED` in the script). **On
  since the owner's OK** of 2026-11-23 on #455 (the UI and UX policy's tier 2, 8.5): the project setting
  `walkdown/min_gpu_message`, removed in the first release after that OK; until then an `override.cfg` beside a
  raw export's exe (not the MSIX or Flatpak: read-only folders) with `[walkdown]` and `min_gpu_message=false` turns
  it off.

## Quality tiers (R9)

The tiers are the bench's measured presets (0041):

- `full` is for laptops (Forward+).
- `lean+vis` is for phones (Mobile renderer). It draws at 60 % resolution with FSR, with a 2048 px shadow atlas and
  shadows to 40 m. Its LOD threshold is 4 px, and `detail` pieces are cut at 3 px.

The Compatibility fallback gets `lean+vis` too; it is below the minimum GPU (above): about 12 fps on an Intel HD Graphics 4400 (#432).

Choosing a tier:

- A choice in the settings wins.
- Phones take `lean+vis`.
- A desktop measures its GPU once per graphics adapter at first start: the `full` tier on the heaviest view, 120
  frames. A median GPU time over 12 ms gives `lean+vis`. The result is kept in `user://settings.cfg`.

## Tests

```
godot --headless --fixed-fps 60 --path apps/plant3d --script res://tests/run_tests.gd [-- --only=test_walk]
PLANT_TEST_SHARD=1 apps/plant3d/build.sh tests   # one of CI's shards of the test files (tests/shards.py app)
```

CI runs the test files in shards side by side (`tests/shards.py`, `APP`; `tests/test_shards.py` checks that every file
runs in exactly one): shard 0 in the job that makes the exports, the others in `app-tests`. A new test file goes to
shard 0; one that makes a shard grow past about 150 s on the laptop (a quarter of `build.sh`'s 600 s on CI) goes to
another shard or one of its own.

- `test_walk`: up the 30 m stair tower of HRSG 1, across the roof, up the stack's ladder to +40, and back down to the
  ground; the condenser pit's stair; every stair and ladder both ways; and the walking directions: from the control
  room the path finder reaches every tour stop and the equipment of every procedure step with `"go": "walk"`, and the
  walker follows those routes, procedure by procedure, stop after stop, and the path finder's ways up and down every
  stair and ladder (about 6.7 km, run; 2.5 minutes). It fails if the walker is stuck for 5 s, falls below the floor
  it walks on, or ends out of reach of the equipment.
- `test_gait`: walking and running: a stick's push to a speed, keys at the pace, Shift and the stick's click (held and
  toggled), a touch stick, gradual speeding up and slowing down, the settings' pace, a stair's and a ladder's limits
  running and walking, the footsteps' stride and level, the head bob and reduced motion. `test_walk` walks every
  stair and ladder walking, running and at the slow pace; `test_gait` climbs a flight at the slowest step (0.5 m/s).
- `test_gamepad_switch`: gamepad or touch: connecting and disconnecting, the last input used, the settings' Automatic,
  Always and Never and the old saved values, no touch stick left pressing after a gamepad press, and the top panel's
  focus when the gamepad takes over.
- `test_ui_walk_route`: the walking directions in the app (shown, redrawn, found again off the way, hidden in flight
  and by other steps) and the gamepad's X for the control room.
- `test_frames_route`: the phone's walk, once.
- `test_builder`: geometry, stair layout, the build's refusals and cuts.
- `test_quality`: picking the tier.
- `test_kit`: every part of `kit.json` is made, with valid meshes at every LOD within its triangle budget, its moving
  nodes and plate points.
- `test_ui_cold_start`: the cold start driven through the UI only (the procedure panel, cards, the time bar) to base
  load; the engine's inputs, events, step ends and final state must be the reference's (`ref/vectors/plant3d-v1.json`
  `train`).
- `test_ui_screens`: the control room screens: every code of the model on exactly one screen or left out with its
  reason, a value added to the model landing on its screen, reached only in the control room (button, desks, Esc),
  redrawn at a few hertz, states and alarms that follow the plant, and operating from a screen through the card
  (a refused start, then the same start done); legible: every code whole, every name in two lines, a readable zoom
  at opening (the overview at its key values on a phone), no word over the screens just opened; `walk=screens`.
  `test_ui_screens_cold_start`: `test_ui_cold_start` with every
  operation the screens offer made by a click on its screen.
- `test_run_save`: saved runs: a run saved and put back into a fresh engine continues bit for bit (also with state
  the engine doesn't have yet), damaged and foreign files refused, the atomic write, Continue and New run at start.
  `tests/bench_save.gd` measures a save's cost.
- `test_ui_operate`, `test_ui_alarms`, `test_ui_links`, `test_ui_clock`, `test_ui_parts`: operations offered and
  refused, alarms acknowledged and shelved, links, the clock and its cap, moving parts and sounds.
- `test_ui_repair`: a fault applied and repaired from the instructor's panel and applied again, repaired by the
  trainee at its equipment under its accepted permit (not before, within reach only; the work's done then repairs
  nothing), a CW valve without its supply opened by its handwheel and stopped, the debrief's repairs, a run saved
  with a repair waiting.
- `test_ui_permit_warning`: what a lock would do (docs/PLANT3D.md §15.6): a lock that trips nothing sent once
  checked; one that would trip the steam turbine warned about, answered by touch, gamepad and keyboard.

A test stopped by a script error counts as failed (the runner counts script errors). `tests/ui_shots.gd` saves
screenshots of the UI in use: `tools/plant3d/bench/offscreen.sh godot --path apps/plant3d --script
res://tests/ui_shots.gd -- --out=DIR`; `tests/mimic_shots.gd` (same arguments, `--phone` at
`--resolution 2960x1440` for the phone's scale) saves every control room screen and prints what drawing them costs.
On the Note 9 (2026-10-19, debug build, `WALK_EXTRA="walk=screens\n" phone/frames.sh`, 100 s): frames median
16.7 ms, 99.95 % at 30 fps or more; the screens' pieces drew in 0.38 ms a frame on average, 71 of 5,969 frames over
2 ms, 13 ms at most (a screen's first drawing when it is shown). That counts the pieces only: the tabs, the alarm
banner and the flow lines are drawn besides, so the frame times above are the measure.
The lightning's flash analysis (UI-UX-POLICY A10, issue #443): `tests/flash_capture.gd` records the rendered frames of
a night thunderstorm (`offscreen.sh godot --path apps/plant3d --script res://tests/flash_capture.gd -- --out=FILE
[--speed=60] [--seconds=60] [--soft]`) and `tools/plant3d/flash_analysis.py FILE` counts WCAG 2.3.1's general and red
flashes in them per second of real time. Measured 2026-11-19 on this laptop (60 s each, 29 to 44 fps): before the
real-time limit, at 60x up to 4 flashes in a second (86 in all, a fail); after it, at 60x at most 1 (25 in all) and
at 1x 1; with Reduced motion none (the mean luminance moves by 5 % at most); never a red flash.
That analyser is a model of the rule; the analysis itself is EA's IRIS (decision 0077), on Godot Movie Maker videos
of the same storm (`flash_capture.gd --movie`, each frame 1/60 s of the player's time): `IRIS_APP=… tools/plant3d/flash_iris.sh
OUT_DIR`. Measured 2026-11-21 (960 x 540, IRIS's default settings with its pattern detection turned on, which they leave off): before the real-time limit, at 60x, **Fail** (up
to 8 luminance transitions in a second, 35 flash-fail and 38 extended-fail frames); after it, **Pass** at 60x (60 s:
at most 2 transitions, one flash, in any second; no warning frame), at 1x (120 s) and with Reduced motion at 60x and
1x (one transition in all: the app's first frame, the sky to the plant); never a red transition or a pattern. At 1x
a flash less than 2 s after the last lit one is heard, not seen (a flash falls anywhere in its 2 s slot, so two can
come 0.1 to 1.9 s apart), and which flashes are lit depends on this device's frames, so peers in a session can see
different ones.
`tests/reduced_motion_shots.gd` (`--phone`, `--ui-size=X`) shows the settings' Reduced motion row and ticks it with the
keyboard.
**No lightning flashes** (the owner, 2026-11-21, #443) is a settings row of its own: the lightning glows softly
instead of flashing (`weather_view.gd` `wants_soft`), the same as with Reduced motion, without the rest of Reduced
motion. It is on whenever Reduced motion is (shown ticked, not changeable, saying so) and its own setting otherwise,
kept in `settings.cfg` (`no_flashes`). With both off, the flashes keep the 2 s cap that IRIS passed (`test_flash_rate`).
`tests/no_flashes_shots.gd` shows the row, ticks it by the keyboard and shows it with Reduced motion on.
**The photosensitivity notice** (the owner, 2026-11-22, #443: "Yes, once at first start"; the rulebook's GM8.3)
comes once, at the first start, before the plant loads (`app/flash_notice.gd`): the plant has weather with lightning,
each flash lights the whole scene, at most one every 2 s, also in fast-forward; "No lightning flashes" is a box on the
notice itself, and Reduced motion turns it on too. However it is closed (Continue, Escape, gamepad B, a tap) it is
kept as seen (`[ui] flash_notice_seen` in `settings.cfg`); Settings' "About flashing light" shows it again (Close; its
box changes the setting at once), and About carries its words. Not for a scripted or measured start, nor a run of a script (`--script`: tests, shots). **On since the owner's
check** (#443; the UI and UX policy's tier 2, 8.5): the project setting `walkdown/flash_notice`; an `override.cfg`
beside a raw export's exe with `[walkdown]` and `flash_notice=false` turns it off; the switch goes in the next release. `test_flash_notice`
checks it; `tests/flash_notice_shots.gd` (under `offscreen.sh`, `--resolution WxH`, `--pseudo`) shows it at UI sizes
100, 150 and 200 %, with Reduced motion on, and as opened again from Settings.
`tests/workshop_shots.gd` (same arguments, `--phone` for the Note 9's screen and scale, `--ui-size=X`, `--kinds=a,b`)
saves each Workshop kind with its panels, and with its guided steps started.
- `test_workshop_layout`: the Workshop's panels on a desktop and on the Note 9, each at the UI size's 100 % and 150 %
  (#382's setting), for every kind: they fill the screen, the tree, the properties, the bench and the tools are
  shown apart and big enough, no control is squeezed or cut and each scrolls into view, the text is the theme's size,
  the step line and the strip have a backing, a long text scrolls, and the guided steps start from the tools.
- `test_ui_size`: the size a phone starts at (48 dp buttons, 14 sp text: the Note 9 at its density 420 and at Godot's
  class 480, a 360 dp tall phone, 16:9 phones, phones too small for 48 dp at 200 %); then on a desktop's canvas at
  100 %, 150 % and 200 % and on the Note 9's, a 360 dp tall phone's and 16:9 phones' (at the phone's scale) at their
  default and at 200 %: the HUD's buttons, the bar and its clock on screen and apart, the compact row ONE row in the
  top fifth with the clock, Alarms and More, More's list holding the rest and Settings and doing what they do, the
  sticks at a thumb's size, every panel inside the canvas below the bars with its Close on screen and nothing running
  out at its sides, the screens keeping 30 % of the height, 48 dp targets and 14 sp text on a phone at its size or
  above, the Workshop's way back and its view's pixels; chosen in the settings it applies at once, is saved and taken
  by the next start. `tests/ui_size_shots.gd` shoots the same panels (`--phone`, `--density=`, `--ui-size=1.5`).
- `test_about`: About from the settings (gamepad A), what it shows (version, commit, the assets with their licence,
  Godot's notices), scrolling by D-pad, stick, Page Down and Home, and back by Esc, B and Back.
- `test_kit_build`: the built plant's nodes, cells and plates (every valve, inline ones too, carries its tag plate).
- `test_look`: the polish pass (0057): ceilings (liner, roof steel, lamps hung from purlins between rafters, decking
  and beams under decks, clear of machines through them), plinths and flashings, louvres and windows, the palisade
  seen through and its streaks' top, the shader's streaks and its ruts on every tier, the retroreflective sign board.
- `test_photo`: the photo pass (0057): floors by finish (tiles, bare concrete, gratings over the gas turbine's
  trenches), the tiles' sheen, roof trusses, the halls' frame and overhead cranes clear of the trusses, the
  transformers' firewalls, gravelled yards, striped kerbs, the pipes' stencilled
  names drawn as a sign's text, black valves and grey actuators.
- `test_realism`: lightmap UV2 and the bake scene, back faces of walls, the sky's sun, the weathered materials, the
  site, each tier's effects.
- `test_flash_rate`: the lightning's flashes at every clock speed (paused, 1x, fast-forward to 60x, jumps) and frame
  rate, through 120 s of real time each: never more than 3 flashes (pairs of opposing changes of 10 % of the light) in
  any second, and none with Reduced motion on (UI-UX-POLICY A10, issue #443).
- `test_bake_prep`: what `build.sh` does before the bake (CI cannot bake): the editor's script documentation cache.
- `test_frame_probe`: `probe=1`'s frames.csv and `pipeline_save_mb`.

Physics runs with the headless renderer.

Frame times on the laptop: `tools/plant3d/bench/offscreen.sh apps/plant3d/export/linux/walkdown-plant.x86_64 --resolution
1600x900 -- --quality=full --walk=frames --seconds=600 --out=DIR` (add `--probe=1` for where the time goes), with
nothing else on the GPU: `python3 tools/plant3d/bench/gpu_clients.py 10` before and during the run lists what else
uses it (an idle editor's GPU work cost the full tier its 60 fps, decision 0057).

Frame times on the Note 9: `tools/e2e_devices.py phone 285d2a7c153f7ece -- apps/plant3d/phone/frames.sh
285d2a7c153f7ece 600` (the phone's lock; never `adb kill-server`: other runs share the adb server). Only `io.github.walkdown.plant` is ever installed. The script refuses a locked phone.

## About

Settings → About (gamepad: A on the focused button) shows the version (`application/config/version` in
`project.godot`), the commit of the build and whether it had local changes, the licence and source, the CC0 assets
of `about.json` (from `tools/about.py --plant`; the build copies it to `built/about.json`) with the CC0 text, and the
Godot Engine's licence, copyright notices and third-party licences (`Engine.get_license_text()`,
`get_copyright_info()`, `get_license_info()`). It scrolls by touch, the wheel, arrows or W/S, Page Up/Down, Home and
End, the D-pad and either stick; Esc, B, Start or Back returns to the settings.

## Report a problem (#446)

Settings → About → **Report a problem** (`app/report.gd`), on since the owner's OK of 2026-11-23 on #505: the
project setting `walkdown/report_problem` (on by default, removed in the first release after that OK;
`Report.switch_override` in tests). It shows the whole report first: the
app's version and commit, platform, device, processor and memory, the renderer and adapter, window and UI size, the
scenario and plant time, and the last 100 log lines (kept in memory by a `Logger` from the start, in UTC); the run's
inputs only when ticked. Player names and session codes (registered by `net/session.gd` as it sees them), addresses,
the user's folders and login name are left out; a join link's path is never logged. What happened is typed in a box of
its own, kept as a draft in `user://report-draft.txt` until a save succeeds. Save to a file (the system's dialog),
Share (Android's share sheet), Copy, or open a public issue (a link of at most 2,000 characters; longer reports are
copied to paste, over 60,000 characters saved to attach). The root README says what a report holds and that an issue
is public, in the README (the owner's verdict on #505). Tests: `tests/test_report_problem.gd`; shots: `tests/report_shots.gd`.

## Releasing

A plant release is a GitHub release of this repository tagged `plant-vX.Y.Z`, published **not as latest**:
GitHub's latest release is what Walkdown's updater reads, so it must stay Walkdown's (decision 0054 §8). The whole
procedure, with the keys, is on the wiki's Releasing page. In short, from a clean checkout of the release commit:

1. `python3 tools/plant_release.py bump X.Y.Z` (project.godot and the Android version name and code), commit, push,
   merge; wait for CI.
2. `tools/plant3d/bench/offscreen.sh apps/plant3d/build.sh release`: the signed APK, the Linux `.pck`, both Windows
   exes, baked.
3. `apps/plant3d/msix/make-msix.sh VM_IP ~/.config/kks-explorer/signing/windows-msix.pfx WalkdownPlant.msix`
   (`KKS_MSIX_PASS` from `windows-msix.password`), and with `KKS_WIN_ARCH=aarch64` `WalkdownPlant-arm64.msix`; copy
   `windows-msix.cer` next to them. Tests use `make-msix.sh --test-cert DIR` only.
4. `apps/plant3d/flatpak/build.sh --bundle walkdown-plant.flatpak BUILD_DIR --disable-rofiles-fuse` (the option where FUSE is not available to flatpak-builder, as for Walkdown).
5. `python3 tools/plant_release.py X.Y.Z DIR --notes notes.md`: a dry run that checks everything; then the same with
   `--publish`. It refuses unless the version is the app's, the checkout is clean and on origin/main (and `plant-vX.Y.Z` on
   origin, if there, names it), the APK and both MSIX packages carry the commit without local changes (the MSIX signed as `CN=Walkdown`, for the architecture its name says), every package is within
   its size budget (the APK at most 250 MB since 2026-11-01; the MSIX packages and the Flatpak bundle at most 300 MB, still compressed
   wherever it costs nothing: the user, 2026-10-23), every CI run
   on the commit has passed, and GitHub's latest release is a Walkdown `vX.Y.Z`; it creates the release with
   `--latest=false` and checks afterwards that the latest release is still Walkdown's (and makes it latest again if
   not). `tools/release.py` makes Walkdown's own releases latest explicitly, behind the same checks.
   The release commit must have had the Walkdown Plant app workflow run on it (it runs only when plant files change):
   release the merge that bumped the version, or start the workflow on a branch whose head is that commit
   (`gh workflow run plant3d-app.yml --ref BRANCH`). The tools also check the APK's signer (`CN=Walkdown Plant`,
   with the Android SDK's apksigner), the MSIX packages' publisher, architecture, version and signature, and
   `windows-msix.cer`; the bundle refuses a `.pck` not built from the checkout's commit without changes.
