# Walkdown Plant: the realism programme

**Status: DRAFT 2026-11-01**, written before any code; the user's decisions of 2026-11-01 are in (below and decision
0073). Decision: 0073. Milestones: MILESTONES.md, "Realism".
Format: docs/PLANT3D.md format 2 (§14–§21), with the additions of §2 below. The Workshop (docs/plant3d/WORKSHOP.md,
decision 0072, being written in parallel from the user's Workshop spec: its names here follow that spec until K0
settles them) is built first; this programme builds on its component trees and bench models. Everything here is
generic and invented (R1): no plant's procedures, data, drawings or organisation. Where a real practice is
followed, the public source is named (§14).

**The user's decision (2026-11-01).** The user asked how closely the roles the trainee plays resemble the real job,
and chose to add all of the following:
- **Hands-on work and tools** (§3): step-by-step jobs with the right tool, opening covers, disconnecting wires,
  connecting a HART communicator, reading a clamp meter or multimeter, valves, cutting and terminating wires,
  configuring a device, taking a sensor, transmitter or valve apart to find why it fails, doing heavy work yourself or
  ordering technicians to; troubleshooting where the cause is hidden; commissioning and decommissioning.
- **Ageing and breakdowns** (§4): wear over time, failures on their own, deterministic from a seed, with early signs
  for whoever looks.
- **Weather** (§5): rain, sandstorms, heat waves, rare cold, seen and heard, and acting on each part of the plant.
- **Documents and discussions** (§6): generic P&IDs and equipment manuals inside the app; two engineers who differ on
  how to do a job talk it through, and the trainee can take part.
- **Work management** (§7): work orders and job history, spare parts and the stores, shift handover and logbooks,
  planning a major outage.
- **HSE in depth** (§8): job safety analyses and toolbox talks, confined space entry, hot work, work at height,
  near-miss and incident reports, drills, heat stress.
- **Electrical and mechanical crafts and condition monitoring** (§9).
- **Engineering and compliance** (§10): root-cause analysis, management of change with drawing updates, alarm
  management, emissions reporting, the chemistry lab.
- **The rest of the job** (J1–J8, added by the user the same day): operations, electrical, I&C, mechanical, HSE
  and environment, chemistry, stores and planning, people and administration, each as listed there.

**The user's answers (2026-11-01)** to the plan's questions:
1. The parts that don't need the Workshop are built **alongside it**: RE1, AG1, WX1 and DC1 (the generated P&IDs).
   Hands-on work waits for the Workshop's K3 (§12).
2. Ageing runs at a **training rate per scenario**, with real rates also available (§4.3).
3. Weather in free play is **on, seeded by season** for the hot dry climate (§5.1).
4. Emissions are judged against the **IFC / World Bank Group EHS guidelines for thermal power plants** (§10.4).
5. Costs are shown as **man-hours, parts and MWh lost**, with no currency (§15, J7).
6. The generated P&IDs appear **in the plant app only** (§6.1).
7. NPC speech is **text only** (§6.3, §15).

**The rule (R6, as the Workshop states it).** Fake the physics; never fake what the trainee learns from. Free to fake:
how a value is computed (tables, lags, sampled curves made by the content tools), particle rain, the look of dust.
Never faked: which tool fits, the order a job is done in, what a reading means and where it is taken, which way an
effect goes and roughly how much, what a mistake does, what a rule requires and why. Every procedure, failure mode and
limit comes from a public source (standards, manufacturers' published manuals, textbooks, regulators' guidance), cited
here or in the content's own `source` field. Nothing comes from a real plant: the repository is public.

**Reference photos.** The user's photos of a plant in service are private: never committed, cropped or turned into
textures. They were looked at only to judge what is typical (handheld field communicators, bench wiring with
ferrules, colour-coded wire and heat shrink, marshalling cabinets with terminal rows and power supplies, printed
drawings read at the cabinet, fine dust on every flat surface). Nothing of that plant is in this file.

## 1. The pieces, at a glance

| Area | What the trainee does | Built on | New in the engine (both engines, bit for bit) | New elsewhere |
|---|---|---|---|---|
| Hands-on (§3) | jobs step by step with tools and meters, in place at the equipment | the Workshop's component trees, assembly order and bench models (K1a–K3); works and permits (§15); tasks (§16.6) | carried tools, `hand` actions, meter readings, hidden causes | the work view at the equipment; tool catalogue |
| Ageing (§4) | finds early signs, plans the repair, or meets the failure | faults (§7.8), works, readings, bindings | `wear` and `draw` nodes; world streams | trends on the screens |
| Weather (§5) | works in it, sees its effects on the plant | `ext` values (§2 of PLANT3D), zones, reactions | the weather step, clock values | sky, fog, particles, wet and dusty surfaces, sounds |
| Documents (§6) | reads P&IDs and manuals; takes part in discussions | the content (areas, models), the Workshop's trees, `meet` | the `discuss` step | P&ID generator and viewer; manual and discussion formats |
| Work management (§7) | raises, plans and closes work orders; draws spares; hands over; plans an outage | works, staff, the clock | stock, deliveries, logbook entries, scheduled works | the work order panel |
| HSE (§8) | JSAs, toolbox talks, confined space, hot work, height, reports, drills, heat | permits, zones, PPE, unsafe acts, `muster` places | JSA input, entrants, standby and fire watch, heat rules | forms |
| Crafts (§9) | switching, racking, megger, relay tests, batteries; alignment, balancing, bearings, seals, lubrication, packing; vibration, thermography, oil | hands-on, wear, model content | `switch_effects` query | spectrum and thermal views |
| Engineering (§10) | root cause, management of change, alarm rationalisation, emissions, cycle chemistry | event log, first-out, S3's lab | change objects; alarm priority from a value | analysis tools in the debrief |
| The rest of the job (J1–J8) | operations, electrical, I&C, mechanical, HSE and environment, chemistry, stores and planning, people and administration | everything above; S4's staff | J0: grid events, the `count` node, forces and bypasses, permit conflicts, zone barriers, authorisations, duty hours, passes and languages, order approvals | panels and forms per item |

**What stays out of the engine.** Anything that changes the plant, a person or what another player sees is in the
engine (it has to be the same on every player of a session and in the reference, MULTIPLAYER.md §3). Pure views
(a spectrum drawn from model values, a drawing, the RCA board after the run) are the app's and are pinned by app
tests, not vectors.

## 2. Common engine pieces (format 2 additions)

Format 1 is frozen. These are additions to format 2, as LIFTS (§20) and S4 (§21) were: new optional keys, each
gated by its own key, so a plant or scenario without them steps exactly as before. The new behaviour gets its own
vector file, **`ref/vectors/plant3d-realism.json`**, made by `ref/make_plant3d_vectors.py` from `ref/plant3d.py` and
`ref/plant3d_staff.py`, and reproduced by `apps/plant3d/sim` bit for bit on Linux, Windows and the Note 9 (§13).

**What stays byte for byte, and what is regenerated.** The engine milestones (RE1, HW1, AG1, WX1) change no content:
`plant3d-v1.json` and `plant3d-v2.json` regenerated by the new reference equal the committed files (a test). The
content milestones (HW2, AG2, WX2 and later) add states, nodes and `ext` values to the first train, so the runs that
follow its content (v1's `train` and `hot`, v2's `day` and its forks) are regenerated as P1 and W2 did: the same
inputs and events, every earlier value the same at every snapshot, the new values added. Their synthetic items stay
byte for byte. The new digest parts (§2.8) are present only when their keys are, so a run without them keeps its
digests.

### 2.1 The world seed, its streams and the clock values

- A version 2 scenario gains `"world": {"seed": n, "year_day": d, "weather": W, "age": A, "changes": [ids]}` (all
  optional; `seed` a whole number 0 to 2³² − 1, default the staff seed, else 1; `year_day` 1–365, the day of the year
  of the clock's day 1, default 1, for the seasons of §5.1; `age` is `{"months": m}`, 0–600, read by the content tools only, §4.3 and §2.18;
  `changes`, §10.2).
- Draws use §17.5's generator (mix32, xorshift32, 24-bit `r`) on streams of their own, so a person's draws never
  change. A stream belongs to a purpose tag P and an item named by its id (a value name, a fault id, a person id): s =
  mix32(mix32(seed ^ P) ^ h), h the FNV-1a 32-bit hash of the id's UTF-8 bytes (offset 2166136261, prime 16777619,
  products by §17.5's mul32), 1 if s is 0. Adding or moving an item in any file changes no other item's draws. Tags:
  `draw` nodes `0x44524157`, causes `0x43415553` (per fault), weather `0x57454154` (one stream, id `"weather"`), stores
  `0x53544f52` (per part), lab `0x4c414253` (per sample point), NPC slips `0x534c4950` (per person, §3.1).
- **Clock values**, only in a scenario with `world`: `world_hour` (time of day in hours, (C mod 864,000) / 36,000 in
  doubles, C the clock in tenths, §16.1) and `world_day` (C div 864,000). Engine-kept values with slots after the
  isolations' and works' values, read by any node as a machine's state is.
- **Time bases.** The plant clock runs `day_scale` times faster than model time (§16.1). Anything people or the
  calendar measure (wear by running hours, weather's hours and days, averages per clock hour, lead times, heat
  limits) is in clock time; process dynamics (lags, ramps, trips) stay in model time. A clock rate r per clock second
  adds r × 0.1 × `day_scale` per step.

### 2.2 Two new nodes, and renewals

- **`{"draw": table, "init": n}`** (stateful constant): at step 0 takes table(u), u = r / 2²⁴ from its own stream, unless
  the scenario's `init` gives it. The table is an inverse distribution made by the content tools (a bearing's life
  spread, a transmitter's drift direction, a weak battery cell). It never changes during the run.
- **`{"wear": rate, "reset": ref, "max": b, "init": n}`** (stateful): y ← 0 when `reset` reads true, else min(b, y +
  max(0, rate) × 0.1 × `day_scale`), both read as the previous step left them: a clock-rate accumulator. It carries
  wear, and also any sum that resets (an hour's emissions, §10.4: `reset` on the hour's change).
- **Renewals:** a work gains `"renews": [wear values]`. Its `done` sets each to 0 in step 3, with its `repairs` and under
  the same rule (only while its isolation is complete after this step's locks). No state or interlock is involved, so
  locks can't leave a renewal half done.
- **Across a jump** (§17.6 and §7.2's day jump) a wear node adds rate × (the gap in clock tenths / 10) once, with the
  rate as the step before the jump left it, then min(b, …). The night's or the week's running ages the plant.

### 2.3 Tools carried

- **`data/plant3d/tools.json`** (format `walkdown-plant-tools`): each tool's `id`, `title`, `kind` (`spanner`,
  `socket`, `screwdriver`, `hex_key`, `pliers`, `stripper`, `crimper`, `torque`, `meter`, `communicator`,
  `test_set`, `lifting`, `gas_detector` …), `size` where it has one (17 mm, PZ2, 5 mm), its modes (meters), and where it
  is kept with how many (`"at": [[place, count], …]`, places of kind `store` or a new kind `toolbox`). Limits: 200
  tools.
- **Input** `[n, "tool", item, 0 | 1, person]`, handled in step 1: taking is refused away from a place that keeps it
  (`where`) or when none is left there (`none_left`: two people can't take the one HART communicator); putting back
  only at such a place. Counts per place and each person's `carried` (at most 12) are state. NPC step `{"tool":
  [items] | "off"}`, as `ppe` (§16.6), failing to its `else` when one is missing.

### 2.4 Hand actions

- A model gains **`hands`**: `{"kks", "action", "component", "tools": [ids], "wrong": {tool id: sentence}, "needs":
  [[value, sentence], …], "set": {...}, "input": state, "range": [lo, hi], "minutes": m, "work": true | false}`.
  `action` is an identifier (`open_cover`, `lift_wire_1`, `connect_hart`, `crack_vent`, `torque_flange`, `fit_spare`
  …); `component` a name in the part kind's component tree; `tools` the tools that do it (any one); `wrong` the
  sentence for a tool a technician might try (a 13 mm spanner on a 17 mm nut, a flat blade on a Pozidriv screw, an
  uninsulated screwdriver on a live terminal); `needs` the permissives in order (the assembly order, "the terminal
  cover is off first"; safety, "the loop is not proved dead"), read as the previous step left them, as ops' are;
  `set` the component states it writes; `input` and `range` a quantity the person gives (a strip length, a torque, a
  shim's thickness) written into that state, refused outside the range as a `set` op's is; `minutes` the clock minutes
  it takes; `work: true` (the default) when it needs an accepted permit of a work on that code.
- **Input** `[n, "hand", kks, action, tool, value or null, person]` in step 1. Event `[n, "hand", kks, action, tool,
  person, "start" | "done" | "refused" | "unknown", [reasons]]`; reasons in order: `authority` (not the acceptor of an
  accepted permit for a work on that code, or another with `accept` and the work's discipline while the acceptor is
  off duty, as §15.5; for `work: false`, lacking `operate_local`), `busy` (the person is in another hand action),
  `tool` (not carried), `wrong_tool` (with its sentence), the failed permissives, then a `value` outside `range`.
- **Time:** with `minutes`, an accepted action starts (event `start`) and the person is busy until the clock reaches
  its end, when its `set` and `input` are written (step 3, after the repairs) and `done` is made. A trainee who leaves
  the equipment's work place (`leave`) or an NPC pre-empted abandons it, with nothing written. Without `minutes` it is
  done at once in step 1. The busy state (action and end clock) is per person.
- **NPCs:** task step `{"hand": action, "kks": code, "tool": id, "value": n}`; a refusal goes to the step's `else`, or
  abandons the task, as an op's does.
- **Writes and locks:** component states carry no `kks` (validator `locked_write` if one names a code of the work's
  own isolation); a hand action never writes a command. Its writes are therefore never skipped by a lock.
- **From the Workshop's data:** the component tree and the assembly order with its refusal sentences (WORKSHOP.md,
  K2) are the source. The realism content tool adds what the Workshop leaves out of its own scope (fasteners' sizes
  and the tools that fit them, torque values, the damaged states of components: the Workshop spec §9 puts tools and
  wear out of its scope) in a file of its own per part kind, `data/plant3d/service/<kind>.json`, beside the Workshop's
  data, and generates the hand actions of each piece of equipment a job names, with states named `<equipment
  prefix>_<component>_<state>`. The validator refuses a hand action whose component the part kind's tree lacks.
- **Names that fit** (with WORKSHOP.md's ids, decision 0072): a value name is an identifier of at most 32 characters
  (PLANT3D.md §1) and a Workshop component id at most 16, so the prefix, the state and the two underscores share the
  other 16. The rule, fixed so that no name is shortened case by case: the equipment prefix is a short alias of at
  most 8 characters given per piece of equipment in the service file (`"alias": "cpt1"` for the first condenser
  pressure transmitter; unique in the plant), and a state name is at most 6 characters (`off`, `open`, `loose`,
  `torn`), so every generated name fits (8 + 1 + 16 + 1 + 6 = 32). The content tool refuses an alias or a state
  over its length, and the validator refuses any value name over 32 characters as it does today (`bad_id`).
- **What a hand action does to the plant** is ordinary model content: a lifted wire opens the loop, the current falls
  to 0, the control system marks the value bad and alarms. Cause and effect stay in the model.
- **Limits:** at most 2,000 hand actions. Values stay within §1's 4,000 a model; the cost per value (§11) is the real
  limit.

### 2.5 Readings through a tool

- A model gains **`meters`**: `{"id", "kks", "point", "tool_kind", "mode", "value", "needs": [...], "else": value or
  number}`. `point` is where the probes or the clamp go (`terminals_sig`, `test_terminals`, `cable_l1`, `cable_both`,
  `jb3_tb_5`), `mode` the meter's mode (`mA_dc`, `V_dc`, `ohm`, `A_ac_clamp`, `hart`), `value` what it shows, `else`
  what it shows when a permissive fails (0 for a clamp round both conductors, an open ohm reading as `1e99`, shown OL).
  Wrong uses are meters too, so their readings are right by construction.
- **Input** `[n, "read", code, value, meter]` (S1's `read` with the meter named): the person must carry a tool of the
  meter's kind (`tool`); `misread` beyond the step's `tol` against the meter's value as the previous step left it.
  Task step `{"read": code, "via": meter}`.
- **The HART communicator** is a meter of mode `hart` with several values (PV, loop current, range, damping, units,
  device status) and its own ops: a version 2 op's `where` may be `hart` (§16.6's `op` step and §17.1's checks gain
  it). The engine refuses a `hart` op with the reason `hart` unless the person carries a communicator and the
  equipment's `connect_hart` state is true. Configuration ops (range, damping, units, loop test, trim) are `set` ops
  with `where: ["hart"]` and their permissives (write protect off; the loop in manual for a loop test).

### 2.6 Hidden causes

- A scenario fault gains **`causes`**: `[{"id", "weight", "set", "repair", "text"}]`; `weight` a whole number or a
  value (read as step 2 left it, rounded down, below 0 as 0; all zero: the first cause), totals ≤ 2¹⁶ (§17.5). A value
  weight lets an earlier mistake make a cause likelier (a ferrule left off raises a loose terminal's weight).
- **When it is drawn:** in step 3, only when the fault is made (a fault not made because a write would be skipped,
  §15.1, draws nothing). One draw from the fault's cause stream, then the cause's `set` written after the fault's own.
  Event `[n, "cause", fault, cause]` after the fault's, which the app hides until the debrief. A trainer's fault applied
  again after a repair draws again. The instructor may name the cause (`[n, "fault", id, cause]`, with its
  `instructor` event): no draw is made then.
- **Repairs:** the fault's `repair` and the applied cause's `repair` are both written (the fault's first). A work's
  **`cures`** lists the causes it puts right: its `done`, and a repair under its permit (§15.5), repair the fault only
  when the applied cause is among them. Otherwise the repair input is answered exactly as one that cures (accepted,
  noted, no `unknown` or refusal), the work's own `set` and `renews` are written, and the fault stays: nothing tells
  the trainee the cause before the plant does. With `causes`, §15.2's "at most one work repairs a given fault" becomes
  "at most one work per fault and cause".

### 2.7 Where everything happens in a step

- **Step 1** (inputs, as §17.1, each where it comes, its event at once): `tool`, `hand` (started, or done at once),
  `read` with a meter, `hart` ops, and the inputs of the later sections: `wo` (§7.1), `issue` and `order` (§7.2),
  `log` and `handover_check` (§7.3), `plan` (§7.4), `jsa` (§8.1), `enter` and `exit` (§8.2), `report` (§8.3), `moc`
  (§10.2), `pace` (§5.3), `weather` (the instructor's), and J0's: `grid` (the instructor's), `force`, `pass`,
  `order_approve`. Their reasons are listed in the order each section gives; `jsa` comes after §15.3's `authority`,
  `state`, `iso_busy`, and `simops` after `jsa`; an authority naming an `auth` record is refused as `authority`.
- **Step 1w** (new, only with `world.weather` or `world.grid`): the clock values (§2.1, with `world`), then the
  weather (§5.1), then the grid events (J0). It writes the `ext` values it drives; every node reads an `ext` value as
  step 1w left it in this step (as a `state` is read as it stands after this step's ops).
- **Step 2:** unchanged, except with `forces` (J0): each forced value's node is computed as before into a slot of its
  own (`<value>_raw`, for the screens' "forced" mark), and the value's own slot then takes the force's `to` (or the
  value held when the force went on), so every later node, and steps 3–9, read the forced value.
- **Step 3:** after §15's locks and automatic moves and the repairs (format 1's, under a permit, then `done`'s, each
  with causes, §2.6): renewals (§2.2), hand actions whose minutes end, then deliveries whose clock time is reached
  (§7.2), in that order.
- **Steps 4–8:** unchanged (alarm priorities from values, §10.2, read as step 2 left them).
- **Step 9:** the staff step gains, each only when its key is present: the `discuss` step (§6.3, key: a discussions
  file), plan slots (§7.4), the standby and fire-watch acts (§8.2, works with `permit` `confined` or `hot` and the
  `standby`/`fire_watch` keys of their tasks), zones' `ppe_when` (§5.3), running on wet stairs (§5.3, zones with
  `"wet_when"`), the heat rule (§8.4, roles with `work_rate` and `world.weather`), NPC slips (§3.1, task steps with
  `slip`), vehicle runs' `needs` (§5.3), and J0's duty-hour limits (`fatigue`: the callout refused, the `fatigue`
  act), zone barriers (`barrier_when`), passes at the gate (`passes`) and who understood what (`languages`). It
  still writes no value: everything it does is an input or a person's
  state, as before.

### 2.8 The digest

The state digest (§17.14) gains, after its staff part and each present only when its key is: the clock values' slots
(they are values: already covered), the weather's kind, last change and stream, its scripted or instructor-set kind
and each driven lag's value; every stream's state (causes, stores, lab, slips); each applied fault's cause; tools'
counts per place and each person's `carried`; each person's busy hand action and end clock, `pace`, heat counters and
rest state (whole clock tenths); stock, orders and deliveries pending; work orders' states and data; logbook and
report counts; JSA records per work; toolbox-talk attendance; entrants per work; plan slots added; change objects'
states; and J0's: the grid event running and its start, each force's state and held value, each person's duty-hour
counters and days worked, the passes issued, the orders waiting for approval, and the `count` nodes' counters (with
the stateful nodes'). Everything the next steps read is in it, as §17.14 requires.

### 2.9 What stays as it is

Permits, isolations and locks, lifts and multiplayer's lockstep keep their rules. Everything here acts through
inputs and values, so a session needs no new message kind: the new inputs travel in commits like any other
(MULTIPLAYER.md §3.1). §17.6's sentence "a jump draws no random numbers" gains "except the weather's hourly draws
(§5.1)" in a scenario with weather.

### 2.10 As built for milestone RE1 (2026-11-01: the world, its streams, the clock values)

- **Where:** `ref/plant3d_world.py` (the reference) and `apps/plant3d/sim/world.gd` (the app's engine), with small
  hooks in `ref/plant3d.py` and `apps/plant3d/sim/engine.gd` (the slots, step 0, step 1w) and the loader's names
  (`plant_model.gd`). Vectors: `ref/vectors/plant3d-realism.json` (`streams`, and `staff`: the synthetic plant with
  staff whose model reads the clock values, its rejects and four runs, as plant3d-v2.json's `staff`), made by
  `ref/make_plant3d_vectors.py --only-realism --write`; `run_vectors.gd --only=realism` replays them (not in its
  default parts). Tests: `tests/test_plant3d_realism.py`, `tests/test_plant3d_sim.py` `GdscriptRealism` (every value's
  bits and the state digests, with the generated program and the interpreter).
- **`world` in RE1** holds `seed` and `year_day` only; `weather`, `age` and `changes` are unknown keys until WX1, AG2
  and EN2 define them. Refused: a `world` in a version 1 scenario (`unknown_key`), not an object (`bad_type`), a seed
  or year day out of range or not a whole number (`bad_number`), a plant without a clock (`bad_ref`).
- **The clock values' names** are readable in every version 2 plant (a value or `ext` value of either name is
  `dup_id`), and their two slots exist only in a scenario with `world`, after every other slot (after the lifts'
  loads too). So that no engine reads a slot that isn't there, a version 2 plant whose content names `world_hour` or
  `world_day` anywhere (the model files, staff.json, a procedure, screens.json, a scenario's faults) needs `world` in
  every scenario (`bad_ref`): `"world": {}` is enough. The app's loader (`plant_model.gd`, not the validator) keeps
  the same guard for what it reads (the model, scenario faults, staff reactions on a value) and refuses a value or
  `ext` value of either name, since the step bench's loads reach it unvalidated.
- **Saved runs and snapshots** don't carry the world's fields: the engine builds them from the scenario (their
  names begin with `_`, which `ui/run_save.gd` leaves out), so a save or a host's snapshot can't change the seed.
- **Step 1w** writes the two values after step 1's inputs and first-out records, so a jump's own step reads the new
  clock; step 0 writes them at C(0). A stateful node reads the previous step's, as for any value.
- **The digest:** RE1 adds no part to the digest tree: the clock values are values (in the digest's doubles), the
  world's seed is a constant, and no stream draws yet. Each later milestone adds its streams' states as §2.8 lists.
- **The byte check:** `plant3d-v1.json` and `plant3d-v2.json` made again by the new reference are byte for byte the
  committed files (`make_plant3d_vectors.py` without `--write`: "up to date").
- **A load of the planned size** (§11): `tools/plant3d/realism_synth.py N` makes N model values shaped like the
  realism content (wear items with their signs, component states and meters, diurnal tables with lags, emissions
  sums and holds, and above 600 the first train's own mix of node kinds) on the last area of the first train, with a
  `world` in every scenario; never shipped. `apps/plant3d/app/step_bench.gd` measures the step over the cold start and
  at base load with and without it: `apps/plant3d/sim/tests/bench_realism.gd` on a desktop, the app's `step=bench`
  option on a phone (the loads pushed as `realism-*.json` into its files folder, the result in `step.txt` there).

| Model step (base load, mean) | built (2,271 values) | + 600 | + 1,000 |
|---|---|---|---|
| Laptop (headless, `bench_realism.gd`) | 0.223 ms | 0.274 ms (+0.051) | 0.302 ms (+0.079) |
| Note 9 (release build, `step=bench`) | 0.418 ms | 0.505 ms (+0.087) | 0.554 ms (+0.136) |

The Note 9 (2026-11-01, a test-signed release build of this branch, battery 26.6 °C at the start; evidence in
`~/kks-work/build/re1/` on the maintainer's laptop): two runs. Each load measures the train as built first; in the
second run that first figure was 0.714 ms (the cold start's 0.708), against 0.418 in the first, while its 600 and
1,000 loads matched the first run's (0.504 and 0.563 ms at base load); the first run's three figures keep the
laptop's ratio (1.87×, 1.84×, 1.83×), so the second run's built figure is taken as the phone's scheduler (the bench
thread on a slow core), not the model. Added cost: about 0.15 µs a value at 600 and 0.14 at 1,000, well under §11's
"roughly 0.7 µs a value" (which was read from the app's walk with the water treatment plant, rendering and staff
alongside, not from the model alone). So the 1,000 values of J0's question cost +0.136 ms in the model alone, within
the 0.4 ms share; in the app the step has measured about 3× the bench's (1.36–1.45 ms in S2's walk against 0.42 here),
and if the added cost scaled the same way it would be about +0.26 ms at 600 and +0.41 ms at 1,000, at the share's
edge. A walk with the load in the app is not possible yet (the app runs only shipped content).

### 2.11 As built for milestone AG1 (2026-11-02: the wear engine)

- **Where:** `ref/plant3d.py` (nodes, works' `renews`, step 0's draws, step 3's renewals) and `apps/plant3d/sim/engine.gd`
  (the interpreter and the straight-line program both), the loader (`plant_model.gd`). Vectors: `plant3d-realism.json`'s
  `wear` (the realism base's plant with a pump that wears: its files, counts, 27 rejects and five runs, laid out as
  `staff`); tests `tests/test_plant3d_realism.py` `WearVectors` (each wear step against the formula, the draws against
  their streams, counts, renewals, the jump, `age_rate`), `GdscriptRealism` (every value's bits and the digests in
  the GDScript engine) and `check_world.gd` (the loader's guards).
- **The nodes** are format 2 node kinds: in a version 1 model file they are refused with format 1's codes (alone
  `bad_kind`, beside another kind that kind's `unknown_key`, as `hold`). A scenario fault's `when` stays stateless, so
  none of them can be one; no op, fault or work writes them (they are not states); a scenario's `init` may give any of
  them (a wear within 0 and `max`).
- **`draw`** (`{"draw": table, "init": n}`): the table is COURSES.md's (linear between rows); with neither its own
  `init` nor the scenario's, step 0 takes table(r / 2²⁴) of the first draw of the stream (world seed, purpose `draw`,
  the value's name), after the scenario's `init` and before the stateless nodes; then it never changes (no program
  entry). The seed is the world's (its own, else the staff's, else 1), so a scenario without `world` draws too.
- **`wear`** (`{"wear": rate, "max": b, "reset": ref, "init": n}`; `max` required, a number ≥ 0; `reset` optional): y ←
  0 when `reset` reads true, else min(b, y + r × k) with r = the rate if it is above 0 (else 0, NaN too), k = 0.1 ×
  `day_scale` computed once, everything as the previous step left it. A plant without a clock can't have one
  (`bad_ref`: it counts clock time). **Across a jump** (§17.6), in the jump's own step: y + r × (gap / 10) first (the
  gap in clock tenths, so the night's clock seconds), then + r × k (the step), then the max; the rate is the previous
  step's. The gap reaches the program through a slot after the constants (laid out with the main program's, so the
  generated script still depends on the model alone), written before step 2 and cleared after it; it is never in a
  snapshot or the digest.
- **`count`** (`{"count": ref, "by": ref, "reset": ref, "init": n}`; `by` default 1, `reset` optional): adds `by` on
  each step in which `ref` reads true and read false the step before, all three as the previous step left them; reset
  true gives 0 (its memory still follows `ref`). Its memory (one per node, in `mem`: so in saves, snapshots and the
  digest) starts as "not seen false", so a `ref` already true at step 0 (a machine running at the start) is not a start.
- **`renews`** on a work: 1 to 32 wear values (each a `wear` node, `bad_ref`; once each, `dup_id`), and the work must
  have an isolation (`missing_key`, as `repairs`: the user's rule that every job that repairs equipment isolates it).
  In step 3, after every `done`'s repairs and `set`, each work whose permit went to done in this step sets its wear
  values to 0 when its isolation is complete after this step's locks (a lock removed by authority in done's own step:
  no renewal); no event of its own (the permit's `done` is the record).
- **`age_rate`** is no engine rule: an ordinary `ext` value that the content multiplies into each wear's rate (the
  vectors' bearing: a duty table of the flow × `age_rate` × a constant), so each scenario gives its own (the user,
  2026-11-01: a training rate per scenario, 50 in the vectors' base; real time is 1, the vectors' second run).
- **The digest:** no new part: the draws, wears and counts are values, and the counts' memory is in `mem`.
- **The byte check:** `plant3d-v1.json` and `plant3d-v2.json` made by the new reference are the committed files.
- **The reference sets `day_scale` before compiling** (and the GDScript engine the clock), since a wear's factor reads
  it; no earlier value depended on the order.

### 2.12 As built for milestone WX1 (2026-11-02: the weather engine)

- **Where:** `ref/plant3d_world.py` (the file's check, the scenario's `world.weather`, the step) and
  `apps/plant3d/sim/world.gd` with `engine.gd`'s `_weather`. Vectors: `plant3d-realism.json`'s `weather` (the realism
  base's plant with weather.json: 44 rejects and six runs); tests `WeatherVectors` (the hourly chain recomputed from the
  stream and the file, each lag step, the season at midnight, the instructor, the jump's draws, the digest, the people's
  draws unchanged), `GdscriptRealism`, `check_world.gd`.
- **`weather.json`** (format `walkdown-plant-weather`, version 1; only in a version 2 plant): `values` (1–16 `{"id",
  "tau"}`: each an `ext` value of plant.json, its lag in clock minutes, above 0), `kinds` (1–16 `{"id", "targets"}`:
  a table over `world_hour` from 0 to 24 per driven value, every value given), `seasons` (1–12 `{"id", "days": [first,
  last], "start": kind, "hourly": [[from, to, weight], …]}`: first > last runs over the year's end; every day of the
  year in exactly one season; whole weights ≥ 0, a pair once, every kind with a total above 0 and at most 2¹⁶ from it,
  so the chain can always move on). `world_wx` (the kind's index in `kinds`) is the third engine-kept value, after the
  clock values, only in a scenario with `world.weather`; its name is reserved like theirs (`dup_id`), and content
  reading it needs `world.weather` in every scenario (`bad_ref`).
- **`world.weather`:** one of `{"season": id}` (seeded; the id must be the season of the scenario's start day, the
  day of the year from `year_day` and the start's day, so a scenario says which season it starts in and the chain
  starts at that season's `start` kind), `{"fixed": kind}`, or `{"script": [[day, "HH:MM", kind], …]}` (1–256 entries
  in time order, the first at or before the scenario's start: the kind at step 0 is the last entry at or before it).
- **Step 1w,** after the clock values: seeded, one draw from the weather stream for each whole hour h the clock passed
  since the step before (C(n − 1) div 36,000 < h ≤ C(n) div 36,000, so a jump's every hour, in order), the next kind
  picked from the current kind's row of the season of hour h's day by §17.5's `choose` ((r × T) >> 24 against the
  running sums; a draw is made at every hour, whether the kind changes or not); scripted, each entry passed in the step
  (C(n − 1) < its clock ≤ C(n)) sets the kind; fixed, nothing. Then each driven value moves toward its kind's table at
  this step's `world_hour`: y + (target − y) × f, f = 1 − e^(−0.1 × `day_scale` / (60 × tau)) computed once; in a
  step with a jump, the value is the target itself. `world_wx` takes the kind.
- **Who reads it:** a stateless node reads this step's driven values and `world_wx`; a stateful node the previous
  step's, as for the clock values and every value (§7.1), so §2.7's "every node reads an ext value as step 1w left it"
  holds for stateless nodes.
- **Events:** `[n, "weather", from, to]` once in a step whose kind at the end of step 1w differs from the kind before
  step 1 (a jump across several changes makes one event for the net change); the instructor's `[n, "weather", kind]`
  sets the kind in step 1 with `[n, "instructor", "weather", kind]` (the seeded chain goes on from it at the next hour, a
  script at its next entry); in a scenario without weather, or with a kind weather.json lacks, it does nothing and makes
  no event. A session carries it from the host's and the instructor seats' slots only (net/input_check.gd, as a
  fault), a save keeps one queued (ui/autosave.gd); the panel's button (ui/inputs.gd) comes with the instructor's
  panel (WX3).
- **The digest** gains, with weather only, the kind and the weather stream's state after the lifts' parts (the driven
  values and `world_wx` are values); a save keeps both (`wx_kind`, `wx_s`), the built tables are rebuilt from the
  scenario.
- **§17.6:** a jump still draws nothing for the people; the weather's hourly draws are made in the jump's step.

**The step's cost (AG1 and WX1 together).** `tools/plant3d/realism_synth.py N --engine` makes RE1's synthetic load with
the engine's own nodes (each wear item a `wear` node, a `draw`n life, the failure against it and a `count`) and the
weather at §11's size (weather.json with ten driven values: the train's `ambient_t` and `ambient_wb` and eight more
`ext` values, eight kinds, a draw an hour); the step bench prints a `WEATHER` line, the weather step alone over 20,000
calls (its lags, and with an hour crossed: a draw and the targets).

| Model step (base load, mean) | built (2,271 values) | + 600 (RE1's shapes) | + 600 `--engine` | + 1,000 `--engine` |
|---|---|---|---|---|
| Laptop (headless, `bench_realism.gd`) | 0.205 ms | 0.261 ms (+0.056) | 0.263 ms (+0.058) | 0.265 ms (+0.060) |
| Note 9, fast core (release build, `step=bench`) | 0.413 ms | 0.498 ms (+0.085) | 0.530 ms (+0.117) | 0.572–0.587 ms (+0.16–0.17) |
| Note 9, slow core (the same loads when the bench thread ran on a slow core) | 0.714 ms (RE1) | 0.790 ms | 0.826–0.837 ms | 0.905–0.916 ms |

| The weather step alone (10 lags, 20,000 calls) | each step (its lags) | a step with an hour crossed (a draw, the targets) |
|---|---|---|
| Laptop | 4.7 µs | 6.1 µs |
| Note 9, fast core | 10.4 µs | 15.6 µs |
| Note 9, slow core | 16.3–16.5 µs | 22.9–23.3 µs |

The Note 9 (2026-11-02, a test-signed release build of this branch, two runs of two loads each; evidence in
`~/kks-work/build/ag1wx1/` on the maintainer's laptop): as in RE1 the bench thread ran some loads on a slow core
(every figure of such a load about 1.6–2× its fast-core twin, the weather's timing with it), so the table keeps the two
apart. On the fast core, AG1's nodes and the weather at §11's size add 0.117 ms at 600 values and about 0.17 ms at
1,000, within the 0.4 ms share; RE1's shapes at 600 measured the same as in RE1 (0.498 ms). **The weather step meets
§11's ≤ 0.02 ms** in every step on both cores (10.4 and 16.4 µs); the step that crosses an hour (one in 6,000 at the
train's `day_scale`) takes 15.6 µs on the fast core and 23 µs on the slow one, so its mean over an hour stays under
0.02 ms. Its first version took 14.0 and 22 µs a step; hoisting the dictionary lookups out of the step and writing the
table lookup in place (the same comparisons and arithmetic; the vectors unchanged) gave these. The phone's battery was
at 29–35 °C over the runs.

### 2.13 HW1's details (settled 2026-11-03, before the code: the hands-on engine)

§2.3–§2.7 leave these open; settled here so both engines and the vectors follow one text.

- **The keys that gate it,** each alone: `tools.json`, a model's `hands` and `meters`, an op's `hart`, a scenario
  fault's `causes`, a work's `cures`, the task steps `tool` and `hand`, a `read` step's `via` and a `hand` step's
  `slip`. A plant without any of them steps, saves and digests as before.
- **`tools.json`** (format `walkdown-plant-tools`, version 1, only in a version 2 plant with staff.json: its places are
  the staff's): `tools`, 1–200 of `{"id", "title", "kind", "size", "modes", "at"}`; `kind` one of `spanner`, `socket`,
  `screwdriver`, `hex_key`, `pliers`, `stripper`, `crimper`, `torque`, `meter`, `communicator`, `calibrator`,
  `test_set`, `lifting`, `gas_detector` (the loop calibrator is a `calibrator`: a meter of its own kind); `title` 1–80 characters; `size` text
  of 1–16 characters; `modes` (1–16 identifiers of at most 16 characters) required on a `meter`, a `communicator` and
  a `calibrator`, and on no other kind; `at` 1–16 `[place, count]`, each place a `store` or the new place kind `toolbox`, once, the count a
  whole number 1–99. The counts per place (file order) and each person's `carried` (tool ids in the order taken, no
  tool twice, at most 12) are engine state, in saves and the digest.
- **Input** `[n, "tool", item, 0 | 1, person]` in step 1, at the person's place as the step before left it. Event
  `[n, "tool", item, 0 | 1, person, "done" | "refused" | "unknown", [reasons]]` (unknown: no such tool, or not 0 or
  1); reasons in order `authority` (no person, not a person, or not the input's player: §17.1), `where` (their place
  doesn't keep it), then taking `none_left`, `carried` (they have one), `full` (12 carried), putting back
  `not_carried`, then `busy` (the tool of their hand action under way: one tool does one job at a time). The NPC step `{"tool": [ids] | "off"}` acts in step 9, as `ppe` does, with the same events: each tool
  not yet carried taken in order, the first refusal fails the step to its `else`; `off` puts every carried tool back
  in order, and fails likewise. The trainee's step is done once they carry them all (`off`: none).
- **Hand actions** as §2.4, and: `tools` may be left out for a bare-hand action (the input's tool is then null);
  `wrong` names tools of tools.json that aren't in `tools`; `minutes` > 0 and ≤ 1440; `work` defaults to true;
  (kks, action) is unique; `component` must be in the part kind's tree (its Workshop data file's components, or
  `body` for a kind without one: WORKSHOP.md §4.1), refused `bad_ref`; a hand action's `set` and `input` are states
  that no op writes (a command, `locked_write`) and that carry no code of the isolation of a work on its code
  (`locked_write`). The engine writes them directly: no lock skips them. A hand action on a locked code is made (the
  job is done under its permit on isolated equipment).
- **Who:** a hand action names a person (null or no staff: `authority`), standing at the code's work place (`where`,
  §2.15). With `work: true` the person must be, for
  some work on that code whose permit is accepted (state 5), its acceptor, or another with `accept` and its
  discipline while the acceptor is off duty (§15.5); with `work: false`, `operate_local`.
- **The tool check:** the input's tool null when the action has `tools`, or a tool not carried: `tool`; a carried tool
  not in `tools` (or any tool for a bare-hand action): `wrong_tool` (the app shows `wrong`'s sentence for it, else a
  general one).
- **Minutes:** the action ends at the clock C + ⌈minutes × 600⌉ (clock tenths); the busy state is (code, action,
  tool, value, end, the person's place at the start). In step 3, after the renewals, each busy person in staff order:
  a step with a jump (§17.6) abandons it, so does the person no longer standing at that place (`leave`, `arrive`
  elsewhere, an NPC walking off); else, at C ≥ end, `set` and `input` are written and the event `done` made.
  Abandoning makes `[n, "hand", kks, action, tool, person, "abandoned", []]` and writes nothing. An NPC whose task is
  pre-empted (§17.3's pause), or whose task step is left any other way while the action is under way (a stop, a
  failure, the task ended), abandons it then, in step 9, with the same event; the action's end is handed only to the
  NPC step that waits on it. Who may is checked when the action starts (a permit suspended meanwhile doesn't stop it).
- **NPCs:** the `hand` step queues the input for the next step's step 1, as an op step does; `done` goes on, `start`
  waits for the end (the step is then not busy, so a higher priority task may pre-empt it), `abandoned`, `refused` or
  `unknown` fail to `else`. The trainee's `hand` step takes their `done` event; a `done` made before the step was
  current counts when the step comes if every state its `set` writes still has that value and its input the step's
  `value` (§17.8, the rule of 2026-10-23).
- **NPC slips:** only on a `hand` step: `"slip": {"per_mille": 1–1000, "set": {...}, "text"}`, the `set`'s states
  written by some hand action (component states). When an NPC's hand step is done, one draw r from the person's slip
  stream: a slip when (r × 1000) >> 24 < per_mille. The slip goes to the next step's step 1 as the NPC's input
  `("slip", person, task, step)`: its `set` written directly, event `[n, "slip", person, task, step]` (the app keeps it
  for the debrief). Players never slip.
- **Meters** as §2.5, with `needs` a list of 0–16 value names (a meter refuses nothing: it shows `else`), `value` a
  value name, `else` a value name or a number, `id` unique, `tool_kind` one of `meter`, `communicator`, `calibrator`,
  `mode` an identifier of at most 16 characters that some tool of that kind lists (lower case, as every identifier:
  `ma_dc`, `ma_clamp`, `hart` for §2.5's `mA_dc`, `A_ac_clamp`, `hart`). Shown: `value` when every need
  reads true as the step before left it, else `else`. A `read` step with `via` (a meter of its code; no show binding
  needed) takes the input `[n, "read", code, value, meter]`; a player without a carried tool of the meter's kind
  listing its mode makes `[n, "read", person, code, value, "tool"]` and the step waits; an NPC without one makes
  `[n, "read", person, code, null, "tool"]` and fails to `else`. Otherwise as S1's read against the meter's shown
  value. Like S1's, the read is matched in step 9.
- **HART:** `hart` joins `local` and `screen` in an op's `where` (version 2); such an op names `"hart": state`, the
  state that says a communicator is connected (made by a `connect_hart` hand action). Made with `where` `hart`, its
  authority is `operate_hart` (a new authority), and after `authority` comes the reason `hart`: the person carries no
  `communicator`, or the state reads false as the step before left it. Everything else is an op's, a locked code's
  refusal included (§15.1: a locked code refuses every op), except under the work's own accepted permit (§2.15).
- **Causes** as §2.6, with: 1–16 causes, ids unique in the fault, `weight` required (a whole number 0–65536 or a value
  name; the constants' total ≤ 65536), `set` required, `repair` optional, `text` 1–200 characters. A value weight is
  read as step 2 left it, rounded down, NaN or below 0 as 0, above 65536 as 65536. The draw: T the total, r the
  stream's next draw, y = (r × T) >> 24, the first cause whose running total exceeds y (T = 0: the first). The
  instructor's `[n, "fault", id, cause]` with a cause the fault lacks does nothing and makes no event. A repair writes
  the fault's `repair` and the cause's, and is not made if any of them would be skipped (§15.1).
- **Cures:** a work's `cures` (1–16 cause ids, unique) needs `repairs`; every scenario with that fault must give it
  those causes (`bad_ref`). Two works may repair one fault only when both have `cures` and no cause is in both
  (else `dup_id`). A work without `cures` cures every cause. A repair under its permit, or its `done`, whose work
  doesn't cure the applied cause writes neither repair and makes no `repair` event; everything else happens as for
  one that cures.
- **A cause's fix** (HW2, §2.16): a cause may carry `fixed`, a value name. A work cures that cause only when, besides
  `cures`, the value reads true (≥ 0.5; NaN false) as step 2 left it, at its `done` or its repair under its permit;
  the instructor's own repair (no permit) ignores it. So a work curing every cause still leaves the fault when the fix
  made was not the cause's.
- **The digest** gains one part after the weather's, only in a run with any of the keys: the tools' counts (file
  order), each person's carried tools (as indexes in tools.json), each person's busy action or null, each cause
  stream's state and applied cause (faults with causes, in scenario order), and each person's slip stream state.
- **Snapshots** gain, with the same keys, `carried` (people with tools), `busy` and `causes` (applied faults' causes).

### 2.14 As built for milestone HW1 (2026-11-03: the hands-on engine)

- **Where:** `ref/plant3d_hands.py` (the reference: tools.json's check, the model's hands and meters, causes and
  cures, the step's pieces, the digest's part) with hooks in `ref/plant3d.py` and `ref/plant3d_staff.py`; the app's
  engine `apps/plant3d/sim/hands.gd` with hooks in `engine.gd`, `staff.gd` and the loader (`plant_model.gd`). Saves
  keep its state and check it (`ui/autosave.gd`), a session carries its inputs (`net/input_check.gd`).
- **Vectors:** `plant3d-realism.json`'s `hands`: the realism base's plant with tools.json (a toolbox and a store),
  the gauge's ten hand actions, five meters and a HART op, a fault with three hidden causes, two works curing
  different causes, an instrument technician's role and two people; 71 rejects and eight runs (tools carried, hand
  actions with every reason, meters and HART, a jump, an NPC's whole job with tools, permits, slips and readings, an
  NPC pre-empted, hidden causes with cures, a value weight). Tests: `tests/test_plant3d_realism.py` `HandsVectors`
  (each reason in order, the timed action's write in step 3, the draws against their streams, cures),
  `GdscriptRealism` (every value's bits and the digests in the GDScript engine, straight-line and interpreter),
  `apps/plant3d/tests/test_run_save.gd` (a save in the middle of an NPC's hand action goes on bit for bit; damaged
  hands-on state refused).
- **The byte check:** `plant3d-v1.json`, `plant3d-v2.json` and `plant3d-bench-v1.json` are what they were, and the
  realism file's `streams`, `staff`, `wear` and `weather` parts too.
- **The step's cost** (`realism_synth.py 600 --engine --hands`: RE1's 600 values, AG1's and WX1's engine nodes and
  weather, 150 hand actions writing the component states, 50 meters, tools.json at the store; `step_bench.gd`'s
  HANDS line times step 3's hands part alone with 12 actions under way in `shift_cold`, 20,000 calls): on the laptop
  (headless) the model step at base load 0.245 ms as built, 0.272 ms with `--engine`, 0.273 ms with `--hands` too:
  the hand actions and meters add nothing to a step with no action under way (they are entries, not nodes); the
  hands part with 12 actions under way is timed by the HANDS line. **The Note 9** (a test-signed release build of main
  at f1f24bf7, `step=bench`, two runs back to back from a cool start at 29.3 °C): the model step at base load 0.531 ms
  with `--engine` and 0.530 ms with `--hands` too (run 1; run 2 0.531 and 0.784 ms, the battery at 30.1 to 31.3 °C by
  then), so the hand actions and meters again add nothing to a step with none under way; the HANDS line, step 3's
  hands part with 12 actions under way, 24.7 µs a call (run 1) and 34.2 µs (run 2), about 5 % of the step that run.
- **From the reviews:** an idle task has no hand step (it isn't paused when a player takes the person); a cause's
  `repair` needs the fault's own and writes no command its work's isolation locks; a save is refused when its tools
  don't add up to tools.json's or its NPC inputs name no person or slip. Not changed: the digest keeps no task
  step's own progress (a waiting `hw`, as an op step's `busy`), as §17.14 says.
- **Left open on purpose (a question for the user):** §15.1's "a locked code refuses every op" holds for HART ops,
  so a transmitter isolated by a lock on its own code can't be ranged or trimmed through the communicator until it
  is unlocked; hand actions are made on a locked code (the job's own work). Settled by the user on 2026-11-03: §2.15.

### 2.15 After HW1 (2026-11-03): HART under the work's own permit, hand actions at the equipment

- **A HART op on a locked code** (the user's decision, 2026-11-03) is made when it is made under the work's own
  accepted permit for that equipment: a work on that code whose permit is accepted (state 5), which holds every
  isolation with a locked point on the code, and under which the person acts (its acceptor, or another with `accept`
  and the work's discipline while the acceptor is off duty: the rule of a hand action's `work: true`, §2.13). Its
  writes are then made as that work's own `done` writes are (§15.1: not skipped by the locks its work holds). Any
  other op on a locked code, and a HART op otherwise (no permit, a permit issued but not yet accepted, another work's
  accepted permit, another person's, after the work's `done`), is refused `<isolation>_locked` as before. Under
  the permit the locks are not named, whatever else refuses it (`hart`, `authority`, a need). A trip's `reset` is not
  made this way (§15.1: it waits for the isolation's removal), and an op naming no person is never under a permit. A machine command made
  this way enters its new state as a command (the machine's own writes stay skipped on the locked code). Both
  engines: `ref/plant3d_hands.py` `hart_permit`, `apps/plant3d/sim/hands.gd` `hart_permit`, called from the op.
- **A hand action is made at the equipment** (found by HW1's blind review): the person must stand at a work place
  of the code (any `work` place in staff.json naming it), else the reason `where`, right after `authority`. This is
  stricter than an op or a lock, whose reach the app checks for the trainee (§17.1): the engine knows places, not
  distances, and a hand action's work place is what it can check. An NPC's `hand` step first walks to the code's
  work place (the first, as `go {"kks"}`), as a `lock` step walks to its point's; the validator refuses a `hand`
  step on a code without a work place (`bad_ref`).
- **Vectors:** `hands` gains a run (the HART op made with the code unlocked, refused with no permit, before the
  accept and under another work's accepted permit, made under the work's own, refused by another person, made
  locally and after the `done`), a run of the NPC's job that goes back to the toolbox after the permit (its first
  hand step walks to the gauge), a run with none of HW1's keys (no tools.json: a run's `files` entry null leaves
  a file of its part out; the HART op under the permit refused `hart` alone, as the app's engine now builds its
  works per code in every run) and a reject (a hand step on a code without a work place); a reference test checks
  the acceptor rule (another acceptor on duty: refused; off duty: made). Two runs changed with
  the place rule: the hand actions' run (the trainee walks from the toolbox to the gauge before acting, so a first
  action at the toolbox is refused `where`; its last HART op, under the trainee's accepted permit, is now made) and
  the jump's (the trainee stands at the gauge). Every other item of the file is what it was (a JSON comparison).

### 2.16 HW2's details (settled 2026-11-03, before the code: the transmitter in the field)

§2.4, §3.1 and §3.3 leave these open; settled here.

- **The service file** (`data/plant3d/service/<kind>.json`, format `walkdown-plant-service` version 1, made by the
  content tool from `tools/plant3d/service/<kind>.py` as the Workshop's data is; checked by `ref/plant3d_service.py`
  against the kind's Workshop data and tools.json): `equipment` (each code with its `alias`, at most 8 characters,
  and `loop`, the model's prefix of its loop values), `states` (`[component, state, words]`, a state of at most 6
  characters), `values` (the nodes the actions' needs read, `$_` standing for the alias), `consts`, `actions` (a hand
  action as §2.4 with its `title`, the `anchors` where the tool goes and its `sources`), `meters` (as §2.5 with a
  `title` and `unit`) and `hart` (the HART ops, with `$_`/`@_` names). The content tool (`tools/plant3d/train_hands.py`)
  writes every piece of equipment's states, nodes, hand actions, meters and HART ops into its area's model; the engine
  never reads the service file, the app reads it for words and anchors only.
- **The first train's tools** (`tools.json`): an I&C toolbox (place `ic_toolbox`, kind `toolbox`, in the maintenance
  workshop) with a 3 mm insulated terminal screwdriver (two), an 8 mm flat blade, a 17 mm spanner, two multimeters
  (`ma_dc`, `v_dc`, `ohm`), a mA clamp meter and one HART communicator. The I&C technician gains `operate_hart`.
- **The condenser pressure transmitters 2 and 3** (aliases `cpt2`, `cpt3`; transmitter 1 carries the trip's reset
  and is not worked on): the terminal cover (`cover_back`) unscrews by hand; the wires lift and land and the terminals
  tighten with the terminal screwdriver; the communicator clips on the signal terminals, the multimeter (mA) on the
  test terminals, the clamp round the positive wire or round the whole cable (reads 0); the multimeter across the
  signal terminals is refused with the reason (on mA it is a short circuit). The cover goes back only with the wires
  landed and everything off the terminals. Each takes its minutes (a quarter to two).
- **The loop in the model:** 4–20 mA over 0–120 kPa(a), held within 3.8–20.5 mA (NAMUR NE 43); a lifted wire stops
  the current, a loose terminal takes 0.3 mA off it; what the control system receives is the transmitter's own value
  while the loop is sound (that very value: every earlier run keeps its values) and the value the current stands for
  otherwise. A HART `set` op writes the sensor trim (`cond_p<k>_trim`, ±5 kPa), added to the transmitter's value; it
  needs the wires landed (a dead loop gives no HART reply: the op's `needs`, and the work view refuses a trim while
  the communicator finds no device).
- **The job with a hidden cause:** a fault "transmitter 2 reads low against its partners" whose cause is a drifted
  sensor (−1.5 kPa) or a loose signal terminal (−0.3 mA), equally likely; one work (`wo_cond_p2_fix`) under the
  transmitter's isolation, its repair putting back the cause's states (the drift and the trim; the terminal). The two
  are told apart at the transmitter (the HART PV against the partners; the multimeter's or the clamp's current against
  the one the transmitter says it sets) and put right by hand (a trim, or the terminals tightened); HW3 adds the other
  three causes and the diagnosis tab (§2.22). Replacing the transmitter waits for the stores (§7.2, after WM2).
- **A cure follows the fix made** (the coordinator's decision, 2026-11-03, on real-world grounds; §2.6 `fixed`): the
  work's `done` clears the fault only when the trainee's own fix matched the drawn cause and left the transmitter
  sound: both causes' `fixed` is `cpt2_sound`, the sensor's error, drift plus trim (`cond_p2_err`), within ±0.3 kPa
  (0.25 % of the 120 kPa span, a usual field calibration tolerance: `cond_p2_trim_ok`), the terminals tight, the
  wires landed and the cover on (found by the adversarial review: a fix per cause alone let a wrong trim made with
  the right tightening, or a loop left dead, clear the fault). A wrong fix (the terminals tightened under a drift, a
  trim under a loose terminal) or a fix left short (the slip) leaves the fault:
  the permit is handed back, and the work must be closed and requested again (by a player: no reaction requests it
  again, and an NPC's job does not check its own fix, so a slip is left for the hold point or the next shift to
  find). The tap offsets of the three transmitters (0, +0.1,
  −0.1 kPa) are real pressure differences at their tapping points, not sensor error: a two-point check isolated from
  the process sees the drift alone.
- **The technician's job:** the work's task does it by hand (tools from the toolbox, the cover, the communicator and
  the multimeter on and read, the fix the readings call for, everything off, the cover on, done, the tools back), so a
  player who orders it (the maintenance supervisor's `assign`) watches the same steps an NPC makes. It chooses the
  fix from what it read, deterministically, with `wait` steps whose `else` skips a fix (one minute each): the
  terminals are tightened (a 3 % slip leaves one short of tight) only when the multimeter's current is more than
  0.15 mA below the AO the transmitter says it sets (`cpt2_loop_low`); the trim is set only when the PV is more than
  0.5 kPa below the partners' mean on the screens (`cpt2_pv_low`; the drift's 1.35 kPa still shows with transmitter
  3's own calibration drift applied too), to the value a two-point check gives (+1.5 kPa,
  the drift undone; the content tool takes it from the cause's own `set`). Its readings carry a tolerance of 0.01 (the
  screens show two decimals), so a value reported as shown is a reading, not a misread.
- **The work view** (§3.3) opens from the card's "Work on it" when the trainee stands at the code's work place; it
  hides the plant's piece (built unmerged, below) and shows the Workshop's component scene of that kind at the same
  transform, lit by the plant's materials; a component's state shows as the Workshop's handling does (a cover off
  stands beside its home, along its explode direction), a lead, probe or clamp as a small mark at its anchor. The tool
  tray lists the carried tools (taking and putting back is on the card at a toolbox); tapping a component lists its
  actions, and the chosen action is sent with the tray's selected tool (none for bare hands). A refusal shows the
  engine's reasons as sentences (`wrong`'s, the need's, else general ones). While an action is under way its
  component moves from its old place to its new over the action's minutes. A meter's screen shows the shown value
  of the meter at the point the person's connected tool sits (its `else` when its needs fail; the communicator's
  "No device found"); the
  communicator's screen lists PV and AO and offers the trim (the reference pressure typed in, the op's value the
  trim that brings the PV to it). Everything is an input, so two players at one transmitter see the same.
- **Equipment with jobs built unmerged** (§3.3): every code a service file names is built as its own node's meshes
  (one per material), not into its 12 m cell, so the work view can hide it.

### 2.17 As built for milestone HW2 (2026-11-04: the transmitter in the field)

- **Where:** the service file `tools/plant3d/service/pressure_transmitter.py` (made into
  `data/plant3d/service/pressure_transmitter.json`, checked by `ref/plant3d_service.py`), the content tool
  `tools/plant3d/train_hands.py` (tools.json, the transmitters' states, 14 hand actions, 5 meters and the HART trim,
  the fault with its two causes, the work, the technician's task, the values the cures and the task read); the app's
  `ui/work_view.gd` (the work view and the tools panel), `builder/work_build.gd` (each work scene, and equipment with
  jobs built unmerged), the Crew panel's hands-on steps, the card's "Work on it", `walk=job` (`app/main.gd`).
- **A cause's fix** (§2.6 `fixed`, the coordinator's decision): in both engines (`cures` in `ref/plant3d_hands.py` and
  `sim/hands.gd`), read as step 2 left it at the done or a repair under the permit. Both causes' fix is `cpt2_sound`
  (§2.16). The technician's task tightens only when the loop reads low and trims (+1.5 kPa) only when the PV reads
  low, so an NPC makes the right fix for the drawn cause and nothing else (the forks' events checked by
  `tests/test_plant3d_hands_content.py` `JobForks`).
- **Vectors:** `plant3d-v1.json` and `plant3d-v2.json` made again with the train's new values; compared run by run,
  keyed by id: every input, event and earlier value unchanged, only values, the snapshots' `carried`, `busy` and
  `causes`, and the forks `npc_hands` (the loose terminal: tightened, no trim) and `npc_hands_drift` (the drift:
  trimmed, not tightened) added; the digests change with the values. `plant3d-realism.json`'s `hands` gains a run (a
  cause's fix: the wrong fix and a repair under the permit leave the fault, the right one under the permit taken
  again cures it) and two rejects; every other item is what it was.
- **Tests:** `tests/test_plant3d_hands_content.py` (the service file, the generated parts, the loop, the causes told
  apart, the fixes and the task's choices, the forks), `HandsVectors.test_cure_follows_the_fix`,
  `apps/plant3d/tests/test_ui_hands.gd` (app shard 2: a full job as the technician through the work view, the tools
  panel and the Crew panel, every reading taken as one, the fault repaired and no trim left).
- **On the laptop** (`walk=job`, headless): the work scene loaded in 7.5 ms, 0.9 MB more memory, 20 draw calls and
  1,460 triangles (budget: 30 draws, 30,000 triangles, 40 MB, 300 ms).
- **From the reviews:** a HART trim needs the wires landed (the op's `needs`; the work view refuses a trim while the
  communicator finds no device); the PV threshold 0.5 kPa, so a partner's own drift doesn't hide the drift; either
  cause cured only with the transmitter left sound (a wrong trim made with the right tightening, or a loop left dead,
  cleared the fault); the task's readings a tolerance of 0.01 (every reading reported from the work view was a
  misread); the work view's items in a MultiMesh of its own ("Cannot set a buffer on a Multimesh" from a duplicate);
  the trainee at the I&C toolbox was taken to be in the control room, whose footprint (its places' box) reaches over
  the workshop's toolbox (`ui/plant_ui.gd`: a nearest place of another room wins). Not changed: an NPC's job does not
  check its own fix (a slip is left for the hold point), and the service check accepts fasteners where the bundle's
  check accepts components only (no action names a fastener yet).
- **Left for HW3:** the other three causes, replacing the transmitter from the stores, the loop check with the
  control room, the debrief's diagnosis tab.
- **The Note 9** (a test-signed release build at 73a79cc0, `walk=job job=30MAG10CP002 probe=1`, 280 s from a cool
  start at 29.4 °C, 2026-11-07): the work scene loaded in 14.8 ms with 0.1 MB more memory, 20 draw calls and 1,460
  triangles (within the work view's budget); with the view open the frame drew 273 draw calls and 233,122 triangles
  (811 and 331,472 before, the walker's view). Tier lean+vis, 11,076 frames: median 25.9 ms, p95 36.3 ms, max
  56.1 ms, none over 100 ms (the frame rule passes without excluding any frame; the kernel reclaimed in 2.42 % of
  the samples, so no frame could have been excused).

### 2.18 As built for milestone AG2 (2026-11-07: the first train ages)

- **Where:** the content tool `tools/plant3d/train_ageing.py` (the items, their life tables, signs, failures, works,
  the scenarios' training rates and ages, `shift_aged`), hooked into `train_model.py`, `train_content.py`,
  `train_staff.py`, `train_areas.py` (seven vibration probes) and the sound library (`bearing_noise`, `gear_whine`,
  `tools/plant3d/sounds/make_sounds.py`). Tests: `tests/test_plant3d_ageing.py`; the day's fork `aged_ccw`
  (`tests/test_plant3d_staff.py` `test_forks`, and the GDScript replay of every fork).
- **Wear in equivalent hours:** a wear's rate is its duty (running 0 or 1; the valve actuators' grease and packing and
  transmitter 3's sensor age by the calendar) times `age_h` = `age_rate` / 3600 (one value, in `bop`, the first
  area), so it grows by an hour for each clock hour of duty at `age_rate` 1 and by `age_rate` hours at a training
  rate. Lives are `draw` nodes over inverse Weibull tables (`life_table`: 13 rows, the 99.5 % life the last), never
  below a floor (an earlier failure is an installation fault, a hidden cause's business, §2.6).

| Kind (items) | Characteristic life η, slope β | P-F interval | Floor | Signs | Failure (its work) |
|---|---|---|---|---|---|
| Motor bearings (CW pumps A–C, closed cooling water A–B, condensate A–B) | 50,000 h, 1.5 ([ISO281]'s spread) | 3,000 h | 7,500 h | vibration on the motor's probe from ISO 20816-3 zone A/B to beyond C/D, the advisory alarm at the C/D boundary (7.1 mm/s group 1, 4.5 group 2), the noise (`bearing_noise`, its gain from the vibration), the shake, the bearing temperature on the screens (its rise over the air, 25 K, up to 110 K at the end over the last 30 % of the interval; the housing lags it by 600 model seconds, so the advisory at 90 °C comes before the failure with the air above about 10 °C at the rate 300, and earlier at slower rates) | the motor trips (`<pump>_fault`): `wo_<pump>_brg`, replace the motor bearings (mechanical) |
| Gear reducers (cooling tower fans 1–10) | 60,000 h, 1.8 ([CTI]) | 4,000 h | 10,000 h | the gear mesh's vibration added to the fan's own probe (0 until P, at most 7 mm/s, so the fan's own 10 mm/s trip comes only with the failure), the advisory alarm at 6.3 mm/s, the gear whine | the fan's vibration fault, which trips it: `wo_ct_fan<i>_gbx` |
| Valve actuators (CW discharge valves A–C) | 35,000 h by the calendar, 2.5 ([NRC-GL89-10]) | 4,000 h | 10,000 h | the running torque on the screens while it strokes, 55 % of the torque switch's setting rising to 100 % | stuck for good (`cw_<x>_v_stuck`): `wo_cw_<x>_act` under the actuator's own supply isolation (the valve stays where it stands) |
| Motor protection (CW pumps A–C) | 200,000 h, 1.0 (a constant hazard, [IEEE493]'s order) | none | 5,000 h | none (§4.2's seeded hazard) | a trip by itself: `wo_<pump>_rly` (electrical) |
| Transmitter 3's sensor | by the calendar since its calibration | | | its drift (direction drawn), 0 for a year, 2 kPa at three ([R3051] far exceeded: a training figure) | none: the week's calibration renews it |

- **Every earlier value kept:** a sign that feeds a value the train had (the fans' vibration, transmitter 3's
  reading) is 0 until the item's P point, and every other sign is a new value. The scenarios that teach operating age
  at `age_rate` 100 from the overhaul (the hot restart two months on), and their items stay below their P points over
  30 clock hours of full duty for their own seeds' lives (`test_earlier_scenarios_reach_no_P_point_in_their_runs`).
  That rate is gentler than §4.3's "signs within a shift" on purpose: a cold start teaches operating, not
  breakdowns, and its runs keep every earlier value; the ageing scenario runs at 300, which meets §4.3. So the vectors'
  content runs keep every input, event and earlier value (below); the digests change with the values.
- **Nothing told:** wear, lives and margins carry no code, so no screen or card shows them; the signs do (the probes'
  readouts, the screens' groups by code, the CW, condensate and auxiliaries screens' trends of the pumps' vibration).
- **The scenarios' ages** (`world.age`, §2.1): each item starts at the months by its duty share (CW pumps 2/3,
  closed cooling water and condensate pumps 1/2, fans 0.8, the calendar's 1), less every whole life the months passed
  (`math.fmod` by its own drawn life, which the content tool draws as the engine will: renewal theory's simplest
  form), so no item starts past its life. **`shift_aged`** (from `shift_cold`): 30 months, seed 663, `age_rate` 300 (a
  bearing's P-F interval in 10 clock hours), closed cooling water pump A running: its bearing shows its signs from
  05:00, fails at about 08:25, the standby starts; the supervisor asks for the permit of the work that repairs it, the
  pump is isolated and a mechanical technician replaces the bearings (the day's fork `aged_ccw`); transmitter 3 reads
  1.5 kPa off its partners, and CW valve B's actuator strokes with a rising torque from about 14:30 and sticks at
  about 03:50 the next morning (signs of their own to find); condensate pump B's bearing and fan 2's gear reducer,
  stopped at the start, are near enough their ends that, once started, they show their signs within the day.
- **Once a run:** a failure is a fault with `when`, made once in a run (PLANT3D §7.8). A renewed item wears again and
  shows its signs again, but does not fail a second time in the same run; at the training rates that takes a whole
  life (from about 40 clock hours at 100 for the shortest, far more for the rest). A second failure needs a fault that
  can be made again (left for AG4's intervals or WM1's work orders).
- **Generic reactions** (PLANT3D §16.7, decided by the coordinator 2026-11-07: AG2's 23 works needed 220 reactions
  against the staff file's 128): a work names its `isolate`, `deisolate` and `assign` tasks as it names its job; one
  reaction per permit state gives them for every work, one reaction on a list of faults asks for the permit of the
  work that repairs each (one for the train, one for the water treatment plant). The content's 128 reactions are 38
  now; read, they are made into the same reactions, grouped by permit state where the file before wrote them work by
  work (two works' permits reaching different states in the same step would have their offers in another order; no
  run of the vectors has such a step, and the day's events are unchanged). Tasks: 460 against a limit raised from 400
  to 800.
  **Later, not built:** the engine could make each work's lock and unlock tasks from its isolation's points (the
  lockers by point kind, the make-safe op), so that a work costs no tasks of its own; worth it when the jobs of
  HW3–HW6 and the crafts near the 800.
- **From the reviews:** a fan's gear reducer at its end stays under the fan's 10 mm/s trip (it had tripped the fan,
  and stopped its wear, before the failure could come); the work tasks are checked before the generic reactions are
  made from them; the heat alarm reachable (above); a CW pump's new works' lock tasks close its discharge valve by
  the handwheel when its actuator has failed (the motor's close moves nothing, and the lock was refused for good;
  the works from before AG2 keep their tasks: a trainer's stuck valve with them stays as it was); transmitter 3's
  calibration sets the field trim back to 0 (a trim made with the renewal corrected the drift twice).
- **The step's cost:** 213 values added (183 of them the items and their signs, within §11's 250; the rest the new
  isolations' safe conditions). On the laptop (`bench_step.gd`, headless, base load, two runs each alternating with
  main's): 166 and 168 µs on main, 200 and 212 µs here, about +0.04 ms of §11's 0.15 for all realism content.
- **The Note 9** (2026-11-08; a test-signed release build of main at 44cba70e, AG2's merge, without the lightmap's
  bake; the frames walk among the crews in the aged train's scenario, `crews=1`, `scenario=shift_aged`, 600 s, a
  fresh install, a cool start at 26.4 °C, `SAMPLE=1`; evidence in `~/kks-work/build/k5a/n9b/` on the maintainer's
  laptop): the frame rule passes (no frame over 100 ms the app causes; the longest 63.7 ms; reclaim in 0.05 % of the
  samples); mean frame 25.85 ms, 49.31 % shown at 60 fps, 99.05 % at ≥ 30 fps; GPU median 19.7 ms, p95 26.2 ms;
  peak PSS 1,128 MB. As WX3's clear runs among the crews (25.70–26.63 ms, 44.6–49.3 % at 60 fps, GPU 19.7–20.9 ms):
  the aged content costs nothing on screen. **The step's cost there:** the model's step with the staff, at 1×,
  1.48–1.60 ms (1.600 ms over the walk; 15.7 ms of model a second on the mean, 26.7 at most; the fast-forward's cap
  15.6×); the scripts' frame 4.93 ms mean (the model 0.32, the staff 0.06). Two pipelines compiled after the first
  5 s; the plant's 0.73 s frame at the start (8 surface pipelines, 4.8 s after the first frame) is there as on every
  build before the Workshop's polish (decision 0072).
- **Vectors:** `plant3d-v1.json` and `plant3d-v2.json` made again with the train's new values; compared item by
  item with the files before, keyed by id: every input of every run and fork unchanged, every event too except in the
  ten cold-start forks that damage a cooling tower fan's blades (`ct_fan<i>_vibration`, and v2's `ct_fan3_service`),
  where the fan's new advisory alarm at 6.3 mm/s adds its two events (on, cleared) and every earlier event is there in
  its order (a meaning the content gained); every earlier value at every snapshot unchanged, the new values added, the
  digests changed with them. The day and every fork of it keep every input, event, state snapshot and end state on
  the content's generic reactions (only the digests moved, with the values and the reactions' indices in the staff's
  sources). Added: the cold start's fork `cep_protection` (the trainer's new faults of the condensate pumps' motors,
  each stopped by its new protection interlock), the day's fork `aged_ccw`, ten staff rejects of the generic forms (after every earlier reject) and
  the staff run written generically (the last; every input, event, state and digest as the first run's:
  `test_generic_run_is_the_first_run`). `plant3d-realism.json`: RE1's reject "a key not known yet" now names `changes`
  (EN2's) where it named `age`, which AG2 defines; six rejects of `age` appended; every other item as it was.
- **Left for WX2:** the GT compressor's and the condenser's fouling and the filters (WX2 drives their rates with dust
  and brings their cleaning procedures). Valve stiction that makes a loop hunt waits for IC3, transmitter 2's drift for
  HW3 (its job's cure reads the sensor's error).

### 2.19 AG3's details (settled 2026-11-08, before the code: condition monitoring)

§9.3 leaves these open; settled here. What is drawn for the trainee is the app's, pinned by app tests; what the engine
does is in both engines bit for bit, with vectors.

- **Two tool kinds** join the kinds read through (§2.5, with `meter`, `communicator`, `calibrator`): `collector` (a
  vibration data collector, mode `vel`: overall velocity in mm/s r.m.s., 10 Hz to 1 kHz as [ISO20816-1] asks) and
  `camera` (a thermal camera, mode `ir`: the spot temperature in °C), and a plain kind `sampler` (an oil sampling kit:
  a vacuum pump, tube and clean bottles). Their meters are ordinary meters (§2.5): a reading is S1's `read` with the
  meter named, its event as every reading's (the code and the value), so **a point's readings are the run's `read`
  events of its code** (routes and trends need no new state: the app lists them from the events, which saves keep).
  One measurement point per code and kind: the collector reads at the motor's or fan's vibration probe code (the
  probe's own bearing, [ISO13373-1]'s measurement point), the camera at the motor's code (its bearing housing).
- **The spectrum is drawn, not read:** the collector's screen draws the point's spectrum from model values named in
  the monitoring file (below): the 1× (residual unbalance) and 2× (alignment) lines, the bearing's defect tones at
  their orders of the running speed (BPFO, BPFI, BSF, FTF from the bearing's geometry, [SKF]'s formulas) with their
  first harmonics, or a gear's mesh tone, and a noise floor; the lines' energy adds up to the overall the meter shows
  (the 1× takes what the tones and the floor leave). Only the overall is recorded: the tones are seen, as a route's
  analyst sees them, before the overall leaves zone A/B (§4.2's order: the spectrum's bearing tones first).
- **A `sample` node** (format 2, stateful, written by no op, fault or work): `{"sample": ref, "spread": table, "hours":
  h, "init": n}`, `hours` above 0 and at most 8,760 (clock hours, the lab's turnaround), `init` default 0. A hand
  action gains **`samples`**: 1 to 16 sample nodes, no repeat (`bad_ref`, `dup_id`), and a hand action may then write
  nothing else (`set` and `input` become optional with `samples`). When such an action is done (in step 1 when it has
  no `minutes`, else in step 3 at its end), each of its sample nodes, in the list's order, takes a sample: ref's value
  as it stands then (the previous step's in step 1, this step's step 2 in step 3) plus `spread`(r / 2²⁴), r the next
  draw of the node's own lab stream (§2.1: purpose `lab`, the id the node's name, the world's seed), queued with its
  due clock (the clock in tenths at the action's end plus `hours` × 36,000). **Results:** in step 3, after the hand
  actions whose minutes end (§2.7, before deliveries), each sample node in model order whose first queued sample is
  due (due ≤ the clock) takes its value and drops it from the queue, then the next while due; event `[n, "lab", node,
  value]` for each. A jump's step delivers every sample due by the clock after it. At most 8 samples queued per node:
  a hand action whose node's queue is full is refused with the reason `lab` (after the failed permissives, before
  `value`). A sample node needs the plant clock (`bad_ref`, as `wear`); it has no entry in step 2's program.
- **Settled in the code (phase 1, the reference):** a timed sampling action checks the queues when it starts; a node
  whose queue filled while it was under way takes no sample at its end (no draw), the action's other nodes still do.
  A `sample` ref may be a number (the oil grade's viscosity). The digest's lab part holds, per sample node in model
  order, its stream's state (every node's, drawn from or not) and its queue's dues and values; the snapshot's `lab`
  lists only nodes with samples queued. The `lab` part of `plant3d-realism.json` is appended after `audio`, and
  `about` gains its sentence (the only earlier item that changes).
- **Who takes a sample:** a hand action with `samples` and `work: false` needs the `sample` authority (S3's, the
  chemists') instead of `operate_local`; the mechanical technician gains it in the first train's staff file.
- **Snapshots, saves, the digest:** the node's value is a value; each sample node's queue (due clock in whole tenths,
  value) is engine state, in saves and snapshots (`lab`: node → queue) and in the digest after the hands part, with
  each node's lab stream state, in model order.
- **The first train's content** (`tools/plant3d/train_monitoring.py`): the collector, the thermal camera and two oil
  sampling kits at the store counter; collector meters at the seven pumps' and ten fans' vibration probes, camera
  meters at the seven pump motors; the pump bearings' defect tone (BPFO, the outer race: the commonest defect, and
  what [ISO13373-2] shows first) a table of the bearing's margin from its P point, so it is seen before the overall
  leaves zone A/B; the fans' gear mesh tone is AG2's gear share of the fan's vibration. Oil samples (a hand action at
  the equipment's work place, ten minutes, with the kit) from the CW pump motors' oil-bath bearings and the fan gear
  reducers: iron (ppm, from the item's margin), the ISO 4406 code at 6 µm (from the margin), viscosity at 40 °C (cSt,
  the oil's grade) and water (ppm), each a sample node with a small lab spread, results after 48 clock hours (a
  commercial lab's usual turnaround, [ASTM-D6224]'s routine tests). The values count against §11's wear signs (the
  tones) and its chemistry share (the oil results).
- **The monitoring file** (`data/plant3d/monitoring.json`, format `walkdown-plant-monitoring` version 1, made by the
  content tool, checked by `ref/plant3d_monitoring.py` against the model): each point's code, kind (`vib`, `ir`,
  `oil`), title, its meter or hand action, the running speed (rpm), the ISO 20816-3 group and zone limits, the
  spectrum's lines (order, value or share), the oil results' nodes with their units and alert and alarm limits, the
  sources. The app reads it for drawing and words only; the engine never reads it.
- **The thermal camera's false-colour picture (the user's call, 2026-11-08: option A):** spot readings first; the
  picture (§9.3: the Workshop's heat view) came with K6's pump and motor kinds (as built below, 2026-11-14).
- **As built (2026-11-08):**
  - **Where:** the reference (`ref/plant3d_hands.py`, `ref/plant3d_monitoring.py`), the GDScript engine
    (`sim/hands.gd`, `sim/plant_model.gd`, `sim/engine.gd`, saves in `ui/autosave.gd`), the content
    (`tools/plant3d/train_monitoring.py`, hooked into the train's model, tools and staff), the monitoring file, the
    app's view (`ui/monitoring_view.gd`, from the card). Tests: `tests/test_plant3d_monitoring.py`, the realism
    file's lab part in `tests/test_plant3d_realism.py` and `tests/test_plant3d_sim.py`, the app's
    `tests/test_ui_monitoring.gd` and `test_run_save.gd`'s lab case.
  - **Content:** 92 values: 14 for the pump bearings' outer race tones (each pump's tone and its margin's table) and
    78 for the oil (13 points, four sample nodes each, and their refs: the CW pump motors' oil baths VG 68, the fan
    gear reducers VG 220). The collector, the camera and two sampling kits at the store counter; 17 collector meters
    (7 pumps, 10 fans), 7 camera meters (the pump motors); 13 oil sampling actions; the mechanical technician gains
    `sample`.
  - **The app's view:** the card of any code of a machine with points (a pump's probe and its motor share their
    system and number) offers "Condition monitoring": one panel with the machine's points. The collector's screen
    (with the collector carried, within reach of the probe) shows the overall the meter shows, its ISO 20816-3 zone
    in words and as a bar with the group's limits, and the spectrum in orders of the running speed: each line from the
    file (a model value, times `by`, times `share`; or a share of the overall), the floor, and the 1× taking what they
    leave; when the lines alone exceed the overall (a machine slowing down) they are scaled to fit and the 1× is
    nothing, so the energy always adds up to the overall. The camera's spot reading shows against the point's alert
    and alarm. Both record S1's `read` with the meter. The oil point's button sends the hand action with the kit
    carried; the ten minutes show under way, the queue at the lab with its next due time, and the lab's report (the
    newest results against their limits, the one before beside them) with a toast when results arrive.
  - **Readings listed from the inputs, not the events:** a reading no task step waits on makes no event in either
    engine (S1 matches reads against the trainee's steps), so the view lists a point's readings from the run's `read`
    inputs with its meter; saves keep the inputs, so routes and trends still need no new state.
  - **Vectors:** `plant3d-realism.json`'s lab part (25 rejects, 4 runs) after `audio`, every earlier part unchanged
    but `about`'s sentence; `plant3d-v1.json` and `plant3d-v2.json` made again with the content: every input, event and
    earlier value unchanged, the new values added, every snapshot's empty `lab: {}`, the digests changed with them.
    The GDScript engine runs every vector bit for bit (the lab results compared as values to 9 decimals, the digests
    bit for bit).
  - **The Note 9** (a test-signed release build at c9781e56, `walk=monitor probe=1`, 300 s from a cool start at
    26.6 °C, 2026-11-08): the mechanical technician at closed cooling water pump A with the collector, the camera and
    a sampling kit, the panel open (its collector's screen at 3.18 mm/s, redrawn as the plant ran at 1×): it opened in
    14.7 ms; the frame drew 699 draw calls and 239,602 triangles (649 and 237,718 before it opened). Tier lean+vis,
    11,844 frames: median 23.4 ms, p95 36.8 ms, max 75.0 ms, none over 100 ms (the frame rule passes without
    excluding any frame; the kernel reclaimed in 6.78 % of the samples, so no frame could have been excused). The
    screen's only long gaps were in the first 16 s, while the app loaded (its first frame at 14.5 s).
  - **Left from the reviews (not changed):** the lab's step looks at every sample node each step (52 in the train;
    keeping the earliest due would skip them while nothing is queued); a save's queued dues are checked as whole
    numbers, not for their order (a tampered queue can only delay its node's results); the due's
    `ceil(hours × 36,000)` adds a tenth for hours that are not exact in binary (both engines alike; the content's
    48 is exact).
- **As built (2026-11-14, the camera's false-colour picture, with K6's pump and motor kinds):**
  - **On the camera's screen, not in a work view:** the pumps have no jobs, so no work view (§3.3) and no unmerged
    piece to swap; the picture is the camera's own screen in the monitoring panel (`ui/thermal_picture.gd`), as the
    collector's screen draws its spectrum: the pump's pre-built Workshop scene (`built/workshop/<kind>.scn`, the motor's
    tree inside it, loaded on a worker thread) in a SubViewport of its own, every component in ws_lit with its heat ramp
    at full strength (`ws_ramp`: no new shader), an iron palette over the picture's range (the coolest to the hottest
    drawn, at least 10 K, whole degrees), a three-quarter view from above, the spot's cross on the monitored housing,
    the hottest component named; drawn again only when a temperature moves by 0.1 K, lit by ambient light alone (so a surface
    shows the scale's colour). What lies below the plant's floor (a vertical pump's column, bowls and bell in their
    pit, and its shaft below the floor, cut by ws_lit's section plane) is not drawn, and the view is framed on what
    stands above: a camera on the floor doesn't see it. Fastener groups are not drawn. A vertical pump's collector
    point is now titled at its top thrust bearing (it was "drive end"), the same bearing as its oil and its hot spot. The
    scene is the kind's (one per kind), not the instance's size.
  - **The temperatures are model values** (§9.3), named per component in the monitoring file's `picture` (kind, spot,
    parts; `ref/plant3d_monitoring.py` checks the kind is the code's, every component of its tree once, every value in
    °C or the air's, and the spot at the camera meter's own value). The monitored bearing (its housing and the bearing:
    the horizontal pump's motor drive end, beside the coupling; a vertical motor's top bracket and thrust bearing, its
    oil bath, the oil points' bearing) at `<p>_brg_t`, rising over its P-F interval; the motor's frame, its other
    bearings, the pump's bearing frame and shaft at a new `<p>_warm_t` (BRG_RISE, 25 K over the air at speed, lagging
    as a housing does: a sound bearing's rise, and about a TEFC frame's); what the water wets at the water's own
    temperature (the CW basin's, the closed cooling water's, the condensate's); the rest at the air's. The winding
    inside the frame is not a value of its own: the camera sees the frame. 21 values (3 a pump), counted with the wear
    signs (AG2's 183 and AG3's 14 tones: 218 of 250). `plant3d-v1.json` and `plant3d-v2.json` made again: the values
    added, nothing else changed but v2's digests.
  - **Tests:** `tests/test_plant3d_monitoring.py` (the picture of every camera point, its checks' refusals, the
    budget), `apps/plant3d/tests/test_ui_monitoring.gd` (at closed cooling water pump A and CW pump A: the picture
    loads, each drawn component at its value and its iron colour, the spot at the meter's value, the running frame
    warmer than the air, a bearing made hot the hottest and the scale holding it, nothing drawn again unchanged, the
    vertical pump's string not drawn).

### 2.20 WM1's details (settled 2026-11-08, before the code: work orders and job history)

§7.1 leaves these open; settled here. What is drawn is the app's, pinned by app tests; what the engine does is in
both engines bit for bit, with vectors. The words follow [EN13306] (notification, corrective, preventive and
condition-based maintenance, the work order) and [ISO55000] (the work's record as the asset's history), the codes
[ISO14224]'s, the planning steps [Palmer]'s (a work order planned before it is scheduled; priority; the backlog).

- **The gate: `workorders.json`** (format `walkdown-plant-workorders`, version 1, optional, with or without staff).
  A model has work orders when the plant has it. It gives `modes` (failure modes and the kinds of finding a
  notification names, [ISO14224]'s Table B.6 across the train's equipment classes), `causes` (failure causes and
  mechanisms, its Tables B.2 and B.3) and `actions` (maintenance activities, its Table B.5): each a list of 1 to 64
  `{"id", "title"}`, ids of at most 22 characters, each once in its list (`dup_id`); and `history` (below). Without
  the file a `wo` input is `unknown`, the works' new keys are `bad_ref`, and the plant steps exactly as before.
- **The works' limit** rises from 128 to 512 in a plant with the file. A work gains three optional keys, read by the
  app, the NPCs and the debrief (the engine checks them, nothing more): `finds` (1 to 8 mode ids, each once: the
  findings on its code that a notification goes to this work for, so the app's notification form matches the code and
  the kind found to a work, §7.1), `codes` (`[mode | null, cause | null, action]`: what the job finds and does, the
  coding an NPC writes and the debrief compares with the trainee's; null for no failure, as a preventive job) and
  `hours` (the planned crew hours, above 0 and at most 10,000: costs are hours, J7).
- **The value `<work>_wo`** for each work, kept by the engine after the lifts' loads, read by any node as the
  permits' are: 0 none, 1 notified, 2 planned, 3 scheduled, 4 in progress, 5 complete, 6 closed, 7 cancelled.
- **The input `[n, "wo", work, action, person, data]`**, in step 1 as it comes, its event at once `[n, "wo", work,
  action, person, "done" | "refused" | "unknown", [reasons]]` (as a permit's). `unknown`, changing nothing: no work
  orders, a work not of the model, an action not below, or data that is not a list. Reasons in this order, every one
  that applies: `authority`, `state`, `permit`, `data`.

| Action | From → to | Who (§16.3 authority, as §17.1 checks it) | Data |
|---|---|---|---|
| `notify` | none, closed, cancelled → notified | any person (with staff: the person named, as every input) | `[mode]`: a mode, or null (nothing named) |
| `plan` | notified → planned | `plan_work` | `[priority]`: 1 emergency, 2 urgent, 3 normal, 4 when convenient ([Palmer]) |
| `schedule` | planned → scheduled | `plan_work` | `[day]`: a clock day (C div 864,000), from the clock's day now to 365 days on |
| `complete` | in progress → complete | `accept` and the work's discipline | `[mode, cause, action, comment]`: mode and cause ids or null, an action id, a comment of at most 120 characters |
| `close` | complete → closed | `close_work` | `[]` |
| `cancel` | notified, planned, scheduled, in progress → cancelled | `close_work` | `[]` |

  - `permit`: `complete` needs the work's permit done, returned, deisolated or closed (6 to 9: the work done);
    `close` and `cancel` need it not live (none, closed or cancelled: 0, 9, 10; the equipment back in service, or no
    job under way). `data`: the data's length or any item not as the table says.
  - Two new authorities, `plan_work` and `close_work` (the maintenance supervisor's in the train's content).
  - A work order notified again after it was closed or cancelled gets a new number: `WO-` and four digits, counted
    from 1 in the run (as permits').
- **In progress by itself** (step 3, after the permits' automatic moves, in model order, each an event `[n, "wo",
  work, "auto", null, "done", [4]]`): a work order notified, planned or scheduled whose permit is accepted or done
  (5, 6) goes to in progress: the job has started (an emergency job worked before it was planned skips the steps
  between, and its record shows it).
- **An NPC writes up their job:** an NPC's `done` (its event in step 1) of a work with `codes` whose work order is in
  progress after the automatic moves completes it in step 3, right after them, with the work's codes and no comment,
  by that person (the event `[n, "wo", work, "complete", person, "done", []]`). The trainee's `done` leaves it in
  progress, for the trainee to code from the panel.
- **The record** of each work's current work order: its number, the clock (tenths) of each move (notified, planned,
  scheduled, started, completed, closed or cancelled; −1 before), the notifier, the mode named, the priority, the day,
  the completer, the codes, the comment and the work. When it is closed or cancelled the record is copied to the run's
  **history** (in that order), so a work notified again keeps its earlier orders. Snapshots carry both; saves keep and
  check them; the digest gains, after the lab's part and the JSAs' (§8.6), the number counter, each work order's
  state and record in model order and the history (the clocks as whole numbers, text as its UTF-8 bytes).
- **NPCs:** a task step `{"wo": action, "work": "$" | work, "data": [...]}` makes the input; without `data` an NPC
  sends `notify` `[the work's first finds, or null]`, `plan` `[3]`, `schedule` `[the clock's day then]`, `complete`
  the work's `codes` and `""` (`bad_ref` for a `complete` step without data on a work without codes), `close` and
  `cancel` `[]`. The trainee does the step by making that action on that work from the panel (any data). The
  validator checks each step's roles hold its authority (§16.6). A reaction `{"on": {"wo": state}}` (a state from
  notified) is made when a work order reaches that state (by an input or by itself), for any work or the reaction's
  `work`, with that work as `$` and as its source (§16.7's rule against flooding). The first train's content: on
  notified, the maintenance supervisor plans it (normal), schedules it for the day and asks for its permit (the
  generic reactions do the rest); on complete, the supervisor waits for the permit's close and closes the order.
  None of it acts unless someone notifies, so every earlier run keeps its inputs and events.
- **The content's history** (`history` in workorders.json, made by the content tool from the wear items and the
  plant's age, §7.1): at most 4,096 past work orders `{"kks", "work" (optional), "ago", "kind", "mode", "cause",
  "action", "hours", "title"}`: a code of the plant (a work's own if `work` is given), `ago` the whole days before the
  clock's day 1 that it was closed (1 to 18,250), `kind` `corrective`, `preventive` or `condition` ([EN13306]),
  mode and cause ids or null (null for a preventive order), an action id, hours as a work's, a title of at most 120
  characters. Read by the app only (each piece of equipment's history is its entries and the run's own closed
  orders); a new run starts from it, and a save's history is its own orders over it.
- **The app:** the work order panel (the open orders by state, priority and day, the backlog's planned hours; the
  closed ones; each order's form with the actions its person may make), the card's "Work orders" (the code's
  history, newest first, and "Report a finding": the kinds the code's works find, matched to the work), and the
  debrief's line per order (its codes against the work's).

### 2.21 As built for milestone WM1 (2026-11-08: work orders and job history)

- **Where:** the reference `ref/plant3d_wo.py` (workorders.json's check, the works' keys, the input, the moves, the
  records, the snapshot's and digest's parts) with hooks in `ref/plant3d.py` and `ref/plant3d_staff.py`; the app's
  engine `apps/plant3d/sim/workorders.gd` with hooks in `engine.gd`, `plant_model.gd` and `staff.gd`; saves keep and
  check the state (`ui/autosave.gd`), a session carries the input (`net/input_check.gd`). The content tool
  `tools/plant3d/train_workorders.py` (the codes, each work's finds, codes and hours, the history) makes
  `data/plant3d/workorders.json`; `train_staff.py` gives the maintenance and shift supervisors `plan_work` and
  `close_work` and appends the two reactions and their tasks after everything before them. The app's
  `ui/wo_panel.gd` (the list, an order's form, a code's history and findings), the card's "Work orders", the permit
  list's "Work orders", the debrief's lines, `walk=workorders`.
- **The content:** 55 works coded (15 modes, 21 causes, 12 actions after ISO 14224's tables); 153 past orders over the
  30 months since the overhaul (the overhaul's renewals, motor regreasing every 3 months, gear reducer oil every year,
  calibrations every year, relay tests every 2 years, cartridge filters every 3 months, and 5 failures), each wear
  item's failures at the lives the engine draws for the ageing scenario's seed, so its last renewal in the history is
  as long ago as that day's wear says (`tests/test_plant3d_workorders.py`).
- **Vectors:** `plant3d-realism.json` gains the part `wo` (49 rejects, 5 runs: the actions and their reasons, the whole
  cycle with no trainee, NPCs carrying a notified order from notification to closure, the trainee as the supervisor
  with an early action, an emergency job in progress straight from notified and actions whose data are null); every earlier part unchanged but `about`'s sentence. `plant3d-v1.json` and `plant3d-v2.json`
  made again with the train's 55 `_wo` values (0 in every run: nobody notifies) and the empty work order parts of the
  snapshots; compared item by item with the files before: every input, event and earlier value unchanged, only the
  digests moved. `plant3d-bench-v1.json` unchanged. Both engines run every item bit for bit.
- **Settled in the code:** a record carries its work's id (its last field), so the run's history names its works; an
  NPC's `schedule` without data schedules for the clock's day when the input is made (step 1), not when it was queued; an input's data
  null is `unknown` in both engines (the reference's queue once turned it into `[]`; a run's vector pins it); the
  bench's plant has no work orders.
- **The app, as settled by the reviews:** the form offers only the actions the person played may make (the engine's
  authority check; free mode all) and names the roles of the staff's content that may; the open orders are listed by
  state, priority, day and number; a work's form is rebuilt only when its own order or permit moves (a completion
  being filled in survives other works' moves), and a completion's choices are forgotten once it is done; a completion too long for one input of a session
  (512 bytes: 120 characters of 4-byte UTF-8 go over) is refused on the form in words, not sent to be dropped. The
  app's engine answers an NPC's completion without data on a work without codes `unknown` (content the validator
  refuses; never a crash).
- **The Note 9** (a test-signed release build of this branch at 2b45e8d8, `walk=workorders probe=1`, 300 s from a
  cool start at 29.9 °C, 2026-11-08): closed cooling water pump A's vibration reported from its motor's card in free
  mode (WO-0001 notified), the panel open on the motor's history, then on the list: it opened in 26.5 ms; the frame
  drew 413 draw calls and 222,289 triangles (404 and 221,289 before it opened). Tier lean+vis, 12,016 frames: median
  21.7 ms, p95 36.2 ms, max 62.3 ms, none over 100 ms (the frame rule passes without excluding any frame; the kernel
  reclaimed in 1.72 % of the samples). The screen's only long gaps were while the app loaded (its first frame at
  13.6 s).
- **Follow-ups (the user's decisions, 2026-11-08, milestone WM2):**
  - **The run's history is capped at 4,096 records**, as the content's: when a close or cancel would make it 4,097,
    the oldest record drops (the newest 4,096 kept, in order). New records are never refused: a close or cancel
    always moves the work order, the counter goes on (`WO-` and at least four digits), and only the oldest closed
    order is forgotten (the debrief's count of orders raised is the counter's; its closed count is of the records
    kept). Both engines (`LIMITS['run_history']`, `RUN_HISTORY`); a save whose history is over the
    limit is refused. Before, a player holding `close_work` could notify and cancel the same work 10 times a turn,
    each a record the digest carried, with no end.
  - **Offered again:** a reaction on a work order's state whose offer finds nobody of its roles on duty is kept, as a
    permit's (§17.10): offered again when someone of its roles comes on duty, at each later shift until taken, while
    the work order is still at that state (notified to complete; one that has moved on is dropped, as a permit's:
    the state is compared, not the order's number, so an order cancelled and notified again in the same step keeps
    the offer for the new order). Only reactions' offers are kept: a task's `call` stays on the permit's rule. So an order notified while no maintenance or shift supervisor is on duty is planned when one
    comes on. The kept offer is the permit's record (the work and the work order's state then); its source names a
    reaction on a work order.
  - **Free mode:** a session slot playing nobody keeps free-mode rights over work orders: it may make every action,
    as with permits (§17.13's free-mode rule; the form offers it every action).
- **Vectors (WM2):** `wo` gains two runs after the five: the history at its limit (4,097 closed records in one step,
  the oldest dropped) and an order offered again when the supervisor comes on (and one cancelled meanwhile, not
  offered); every earlier item of every file unchanged.
- **Tests:** `tests/test_plant3d_realism.py` `WoVectors`, `tests/test_plant3d_workorders.py` (every work coded, the
  history against the ageing scenario, the day's staff planning a notified order and asking for its permit),
  `apps/plant3d/tests/test_run_save.gd` (a save in the middle of a work order goes on bit for bit; 23 damaged saves
  refused: the 14 of the state and records, a number counter below a number given, a record whose number isn't its
  work's, a history over its limit (one at the limit taken), and an NPC's queued work order
  input that is short, names no work, an unknown action or person, data not a list, or a completion without data on
  a work without codes), `apps/plant3d/tests/test_ui_workorders.gd` (app shard 2: who may make each action and their
  roles' words; a finding reported from the card, planned,
  scheduled and cancelled from the form; a calibration completed after its permit's done, refused before it in words;
  the debrief's line).

### 2.22 As built for milestone HW3 (2026-11-10: hidden causes)

- **Settled with the user (2026-11-10, option A):** the condenser transmitters are absolute (0–120 kPa(a)) on a vacuum
  condenser, where a passing manifold valve reads high, not low (§3.1's list was written for a differential
  transmitter). So the symptom is "transmitter 2 reads apart from its partners" (the fault keeps its id `cond_p2_low`)
  and each of §3.1's five causes has its true effect: the sensor drifted low (HW2), a loose signal terminal (HW2), a
  **blocked impulse line** (the reading holds what was trapped in the line while the process moves on), the
  manifold's **test/vent valve passing** (air leaks in while the line is under vacuum: 0.05 kPa per kPa below the
  air's, at most 2 kPa high; nothing at atmospheric pressure, nor into a line vented or shut off by its block
  valve) and **water in the terminal side** past a worn
  cable gland seal (a leak from the return terminal to the housing's earth: 0.6–1.0 mA, jumping on a 7 s cycle, goes
  past the control system's input, so the screen reads low and jumps while the transmitter's own current is right).
  The coordinator's order: HW3 without the replacement; the stores (WM2, §7.2) next, then replacing the transmitter.
- **Earlier runs kept:** drift and the loose terminal weigh 1 as before; the three new causes weigh by a value
  (`cpt2_w_block`, `cpt2_w_pass`, `cpt2_w_wet`, states at 0), so every earlier scenario's draw has the same total and
  draws what it drew. Two new scenarios set them to 1: `shift_vac` (shift_cold's day with both vacuum pumps and closed
  cooling water pump A on from the start: the trainer's day, the fault made and its cause named or drawn by the
  trainer) and `shift_tx` (shift_vac that makes the fault by its `when` once the condenser passes 60 kPa(a) on its
  way down, and its world seed (6; shift_vac 7, every scenario its own) draws the blocked line, the cause that needs the process to move to show itself (a
  fault made by its `when` takes no instructor's cause, §2.6). In the other scenarios the trainer makes the fault and
  may name any of the five; on a cold plant (atmospheric) a passing valve shows nothing, and a blocked line made
  while the process stands still holds the value it has: neither shows until the condenser is under vacuum and
  moving, and the job, finding nothing apart, leaves the fault. Near atmospheric pressure (above about 96 kPa(a))
  the vent test can't tell a blocked line from a clear one (both near the air's).
- **The model** (`train_model.py`, the transmitters' loops; `train_hands.py`, the fault, its values and the job): the
  tapping's pressure goes through a hold while the line is blocked; the manifold's **block valve** shut holds what
  the transmitter saw, and the flange's vent may be cracked only with it shut (venting with it open would let air
  into the condenser: the review's finding); vented, the port is at the air's pressure (101.3 kPa(a)) until the
  block valve is opened again, when a clear line goes back to the process's and a blocked one keeps the air's (a
  latch, reset when the line is blown through); a passing valve adds its air; the communicator's **loop test** (a hand action with an input, the current 3.6–23 mA, on the
  electronics; a second HART `set` op on the same code would be a duplicate op) holds the output, and the control
  system then shows the value that current stands for, past the isolation's hold, so the **loop check** reads the
  screen (the operator's reading on the radio). Every new node passes the old value itself while sound (a select, a
  hold, a sum with 0 last), so every earlier value is unchanged bit for bit. `cpt2_sound` (every cause's `fixed`) now
  also needs the terminal side dry, the gland sealed, the line clear, the manifold's test/vent valve and the
  flange's vent shut, its block valve open and no loop test left on.
- **The tests that tell them apart** (at the transmitter): the PV against the partners (drift low, passing high, a
  blocked line held), the multimeter's or the clamp's current against the AO (loose), the terminal side seen with the
  cover off and the ohms from the terminals to earth with the wires lifted (wet: 40 kΩ, else OL; the wires land
  only with the ohms leads off), the vent test (a blocked line keeps the air's pressure after the block valve is
  opened again), the manifold's valve shut (passing). Fixes: tighten
  (loose), the trim (drift), blow the line through with instrument air (blocked, 15 min), shut the valve firmly
  (passing), dry the terminal side and fit a new gland seal insert with the wires lifted (wet; a 24 mm spanner joins
  the I&C toolbox for the M20 gland). The new hand actions: `dmm_ohm`, `dmm_ohm_off`, `dry_terms`, `reseal_gland`,
  `shut_block`, `open_block`, `crack_vent`, `close_vent`, `blow_line`, `shut_test`, `loop_test`, `end_loop_test`; the meter `ohm`. The service
  file's format gains an action's `input` and `range` (its check, `ref/plant3d_service.py`) and the diagnosis data
  (`causes`: each in a component, what is found there, the bench fault that runs it; `tests`: what a hand action or a
  meter shows; `fixes`; `parts`), checked so that every cause is shown by a test and put right by a fix and no test
  shows every cause.
- **The technician's job** (an NPC's, or a player's playing it): after the readings, each test or fix its readings
  call for, each behind a `wait` whose `else` skips its block: water seen (wires lifted, dried, new seal, wires
  landed), the current low (tightened), the PV apart (the vent test: block valve shut, vent cracked and shut, block
  valve opened; still at the air's: blown through), the PV high
  (the valve shut), the PV low (the trim); then the loop check at 4, 8, 12, 16 and 20 mA, each read back from the
  screen. 64 steps with the toolbox talk (the limit, 64). Its new decisions (the PV apart, high, low; the vent test)
  read transmitter 2 against transmitter 1 alone (its tap 0.1 kPa lower): transmitter 3 ages (AG2) and may stand
  1.5 kPa off, which would move the partners' mean past the tolerance (the adversarial review's finding). It changes the HW2 forks' events (the technician now
  waits a minute at each new decision), the one change to an earlier item, listed below.
- **The debrief's diagnosis tab** (`ui/diagnosis.gd`, the debrief panel's "Diagnosis"): per fault with hidden causes,
  the cause and what was found, each test made at its equipment in order with who made it and what it pointed to or
  ruled out (a reading's meter from the player's input), each fix (the cause's or not), the parts used and whether
  they were needed, the minutes from the fault to the first test that pointed to the cause alone or the first right
  fix, and whether it was put right. Until the fault is put right (or the procedure's run is over) it shows only
  that it is under investigation and how many tests were made: the cause and every verdict stay hidden (the blind
  review's finding: the tab opens at any time during a run); a refused or unknown repair request is not a repair
  (the adversarial review's). The vent test counts only after a vent since the block valve was shut. An NPC's readings carry no meter in their events, so
  only a player's readings and everyone's hand actions are listed. Rebuilt only when what it says changes. A view
  only (nothing in the engine).
- **The failed part in the Workshop** (§3.5): the tab's button opens the Workshop on the kind with the cause's
  component picked, what was found there in the note, and the cause's bench fault made when the bench model has one
  (the blocked line: `impulse_blocked`). Read-only: no part is removed in HW3 (the replacement comes with the stores),
  so the "writable for the removed part" of §3.5 waits for it, as do the bench's drift and the other causes' bench
  faults.
- **The work view:** an action with an input shows a field and its button (the loop test's current); with the
  communicator carried, a line says what the control room reads while a loop test runs; an ohms reading at or above
  10⁶ kΩ shows OL; marks for the ohms leads, for water standing in the terminal side (seen only with the cover off)
  and for the gland's cracked seal insert (so a trainee who dried the water but left the seal sees why the fault
  stays). The manual's
  troubleshooting rows for the blocked line, the passing valve (a row of its own for an absolute transmitter on
  vacuum) and water carry their cause ids and link the new actions; the commissioning section links the loop test.
- **Vectors:** `plant3d-v1.json`: only values added (the new nodes in every snapshot). `plant3d-v2.json`: values
  added; three forks appended to the day (`npc_hands_blocked` on shift_tx, `npc_hands_passing` and `npc_hands_wet`
  named on shift_vac), each found, fixed by its own fix alone and cured, with the loop check; changed: the forks
  `npc_hands` and `npc_hands_drift`, from the technician's first new decision on (the same fix made, later), as the
  job changed. `plant3d-realism.json`: see the comparison in the PR. Digests change with the values.
- **Tests:** `tests/test_plant3d_hw3.py` (each cause's effect, the vent test, the water's leak and ohms, each cure
  only by its own fix, the loop test, the weights and shift_tx's draw, the diagnosis data and its refusals, the job's
  length, the forks), `tests/test_plant3d_hands_content.py` (the job's choices and the five causes in every train
  scenario), `apps/plant3d/tests/test_ui_hands.gd` (the loop check through the work view's field and its control room
  line; the diagnosis tab after the job and its button opening the Workshop on the terminal block).
- **The Note 9** (a test-signed release build of this branch at 93ff274b, `walk=diagnosis probe=1`, 300 s from a
  cool start at 29.9 °C, 2026-11-10): tier lean+vis, 11,877 frames: median 24.9 ms, p95 36.4 ms, p99 40.9 ms, max
  57.9 ms, none over 100 ms (the frame rule passes without excluding any frame; the kernel reclaimed in 1.78 % of the
  samples, as WM1's walk did); the model 24.1 ms a second (2.50 ms a step), peak PSS 1,161 MB, first frame at
  12.0 s; no pipeline compiled after the first 5 s.

### 2.23 WM2's details (settled 2026-11-10, before the code: the stores)

§7.2 leaves these open; settled here. What is drawn is the app's, pinned by app tests; what the engine does is in
both engines bit for bit, with vectors. The words follow [EN13306] (spare part, the maintenance support), the part
taxonomy [ISO14224]'s (equipment class, unit, maintainable item: its Annex A), and the stores' practice [Palmer]'s
(min/max stock levels, the reorder point, parts reserved and issued against a work order, the backlog held for
parts). Lead times are clock days (§2.1).

- **The gate: `stores.json`** (format `walkdown-plant-stores`, version 1, optional, version 2 plants only). A model
  has stores when the plant has it; without it an `issue` or `order` is `unknown`, a service action's `part` and a
  scenario's `stock` are `bad_ref`, and the plant steps exactly as before.
  - `stores`: 1 to 8 `{"id", "title", "place", "self_service"}`: `place` a staff place (checked only with staff),
    `self_service` true for a store anyone draws from (no storekeeper needed at the counter).
  - `parts`: 1 to 512 `{"id", "number", "title", "class", "store", "stock", "min", "reorder", "max", "lead_days"}`
    and optionally `"looks_like": [{"part", "differs"}]` (1 to 8). `id` an identifier of at most 22 characters,
    each once (`dup_id`); `number` the generic catalogue number of §6.2 (`WDP-…`, at most 40 characters, each
    once); `class` the [ISO14224] equipment class or maintainable item it belongs to (text, at most 40);
    `stock`, `min`, `reorder`, `max` whole numbers with 0 ≤ min ≤ reorder < max ≤ 9,999 and stock ≤ max;
    `lead_days` 1 to 365. `looks_like`: another part of the file (not itself, each once) and the sentence (at most
    200 characters) that the fitting check gives when that part is offered in this one's place ("the range code
    on the new transmitter's plate is not the one on the data sheet").
  - Two new authorities: `issue_parts` (the storekeeper's) and `order_parts` (the storekeeper's and the
    maintenance supervisor's), in the train's staff content.
- **Two values per part**, engine-kept, after the work orders' (`_wo`) values, in the file's order: `<part>_stock`
  (on the shelf) and `<part>_due` (on order, not yet delivered), read by any node as `_wo` is. A name that is
  already a value is `dup_id`. A scenario may set `"stock": {part: n}` (0 to the part's `max`) for its start.
- **The input `[n, "issue", part, qty, work, person]`**, step 1, its event at once `[n, "issue", part, qty, work,
  person, "done" | "refused" | "unknown", [reasons]]`. `unknown`, changing nothing: no stores, a part not of the
  file, a work not of the model. Reasons in this order, every one that applies:
  - `authority`: the person check every input has (§17.1; with staff, the trainee names themself);
  - `where`: with staff, a named person not at the part's store's place;
  - `storekeeper`: with staff, a store not self-service, and nobody on duty at its place whose role holds
    `issue_parts` (the person themself counts): the storekeeper hands over what is written on the request, the
    part number the person asked for, and checks nothing else (§7.2);
  - `qty`: not a whole number from 1 to 9,999; `stock`: more than is on the shelf;
  - `work`: in a plant with work orders, the work's order is not planned, scheduled or in progress (2 to 4: parts
    are issued against a work order, [Palmer]).
  Free mode (a slot playing nobody, person null) skips `where` and `storekeeper`. Done: the shelf goes down by qty
  and the work holds qty more of the part (its **issued** parts, kept per work in the part file's order).
- **The input `[n, "order", part, qty, person]`**, its event `[n, "order", part, qty, person, "done" | "refused" |
  "unknown", [reasons], number]` (number null unless done). `unknown`: no stores, a part not of the file. Reasons:
  `authority` (`order_parts`), `qty` (whole, 1 to 9,999), `pending` (the part has 8 orders pending already). Done:
  a purchase order `PO-` and four digits (counted from 1 in the run, as work orders'), due at the clock +
  `lead_days` × 864,000; `<part>_due` goes up by qty. The lead time is the file's: the stores stream (§2.1) draws
  nothing in WM2 (it is WM7's, for cycle counts).
- **Deliveries** (step 3, after hand actions whose minutes end, §2.7): every pending order whose due clock is
  reached, in the order made: the shelf up by qty, `_due` down by it, the event `[n, "delivery", number, part,
  qty]`. A jump's step delivers every order due by the clock after it.
- **Fitting a part** (the look-alike's lesson): a service file's action may name `"part"`, a part of the stores
  file. Such a hand action is made under a work: the first work on the code, in model order, whose permit is
  accepted. Reasons after `value`: `part` when that work holds none of the part (or no such work), else nothing;
  `wrong_part` in its place when the work holds none of the part but holds a part that lists it in `looks_like`
  (the app gives that part's sentence: the permissive reads the new part's plate against the data sheet). The
  part is taken from the work's issued parts when the action starts (an abandoned one gives it back); the removed
  part is the Workshop's (§3.5).
- **Jumps to a date:** `[n, "jump", "HH:MM", days]` with `days` a whole number 0 to 30 (absent: 0) goes to the next
  occurrence of HH:MM, then `days` × 864,000 on; other `days` are refused. In a scenario with `world`, §7.4's
  amendment of §17.6 applies (it is WM2's first use): refused while a permit is issued or accepted and its task
  is not held for the next duty (§17.10), or while anyone is in a hand action; permits requested, approved,
  isolated, done or returned, and held jobs, don't block, and held jobs' locks stay on through the gap. Wear ages
  across it (§2.2); deliveries due inside it arrive in its step.
- **NPCs:** a task step `{"issue": part, "qty": n, "work": "$" | work}` (made at the counter: the step's place is
  the store's) and `{"order": part, "qty": n}`; an `order` step without `qty` orders up to the part's `max`
  (max − stock − due; refused `qty` when that is under 1). The validator checks each step's roles hold its
  authority. The first train's storekeeper is at the counter on their duty days (a routine) and orders a part when
  its `<part>_low` value (stock + due ≤ reorder, a content node the tool makes per part) turns true (a reaction
  `{"on": {"value": …}}`), so stock is kept between the levels without the trainee.
- **The record and the digest:** the PO counter, each part's stock and due, the pending orders (number, part, qty,
  by, ordered clock, due clock) and each work's issued parts. Snapshots carry them; saves keep and check them; the
  digest gains, after the work orders' part, `[counter, stock per part, due per part, pending, issued per work in
  model order]` (clocks as whole numbers).
- **The content** (`tools/plant3d/train_stores.py` → `data/plant3d/stores.json`): the parts of the manuals' spare
  parts lists (§6.2's numbers) for the train's equipment classes, the consumables, and complete units where a
  job replaces one (the condenser pressure transmitters, with a look-alike of another range); levels and lead
  times after [Palmer]'s practice for critical and common spares; the store at the counter (`store_counter`), not
  self-service.
- **The app:** the stores panel (the catalogue by class, each part's number, title, stock, due, levels and store;
  the look-alikes beside each other, as on the shelf), the counter's issue form (the part number written by the
  person drawing, the quantity, the work order), the order form, deliveries due by day; the work order's form
  lists its issued parts; the work view names the part a fitting needs and gives a refusal in words; the
  debrief's parts drawn per work and every look-alike offered; the jump's days.
- **Replacing a transmitter** (HW3's leftover): a sixth cause of the condenser transmitter's fault, `failed` (the
  sensor module failed: the output goes to the NAMUR NE 43 low alarm current and HART reports the sensor failure;
  weighed by a value at 0, so every earlier draw stands), put right only by a new transmitter: the old one
  removed under the permit (wires lifted, the manifold's block valve shut and vented, unbolted), the spare issued
  against the work order, fitted (the part check), its range set with HART from the data sheet, the wires landed,
  the loop check, and the equipment back in service. The removed transmitter opens in the Workshop, writable (§3.5).

### 2.24 As built for milestone WM2 (draft, 2026-11-10: the stores; part 1 the reference, the content, the vectors; part 2 the app's engine, saves, sessions and the app)

- **Where:** the reference `ref/plant3d_stores.py` (stores.json's check, the values, the scenario's `stock`, the
  `issue` and `order` inputs, the deliveries, the fitting check, the snapshot's and digest's parts), with hooks in
  `ref/plant3d.py` (the file, the kept values after the work orders', step 1's inputs, step 3's deliveries after the
  hand actions, `jump(hhmm, days)`), `ref/plant3d_hands.py` (a hand action's `part`, its reasons after `value`),
  `ref/plant3d_service.py` (a service action's `part`) and `ref/plant3d_staff.py` (the two authorities, the `issue`
  and `order` steps for NPCs and the trainee, the jump's days and §7.4's rule, held jobs through a jump). The app's
  engine, bit for bit with it: `apps/plant3d/sim/stores.gd` (stores.json as the engine reads it, the values, the
  inputs, the deliveries, the fitting, the snapshot's and digest's parts; its state `sr_stock`, `sr_due`, `sr_po`,
  `sr_orders`, `sr_issued`, saved with a run as every engine field), with hooks in `engine.gd` (the stores before step
  0, step 1's `issue` and `order`, step 3's deliveries after the hand actions, `jump(hhmm, slot, days)`),
  `plant_model.gd` (stores.json read first, the kept values after the work orders', a scenario's `stock`, a hand
  action's `part`), `hands.gd` (the fitting's reasons after `value`, the part taken, given back when abandoned) and
  `staff.gd` (the NPCs' `issue` and `order` steps, the trainee's and kept ones, the jump's days and §7.4's rule, held
  jobs kept through a jump). Saves (`ui/autosave.gd`) check the stores' state: one stock and one on-order count per
  part agreeing with their values, pending orders of parts of the content with numbers the counter gave (at most 8 a
  part, adding up to each part's on order), issued parts of works and parts of the content, a fitting's busy record
  naming its work, NPC issues and orders, the trainee's kept issues and orders. A session (`net/input_check.gd`)
  carries `issue` and `order`, and the jump's days: a jump vote names its days, and the host commits
  `["jump", "HH:MM", days]` when everyone voted the same (`net/session.gd`).
- **The content:** `tools/plant3d/train_stores.py` makes `data/plant3d/stores.json`: one store, the counter
  (`store_counter`, not self-service), and 43 parts in 30 classes: 41 from the manuals' spare parts lists (PT 9,
  CP 12, CV 7, MV 6, GT 4, ST 3; every number checked against the lists by `tests/test_plant3d_stores.py`) and the two
  complete condenser pressure transmitters, `WDP-PT-UNIT-A3` (range code 3, to 248 kPa: the condenser's 0–120 kPa(a))
  and its look-alike `WDP-PT-UNIT-A4` (range 4, to 2,068 kPa), each listing the other. Levels after [Palmer]:
  insurance spares at 1 to 3 with 6 to 17 weeks' lead time, common spares at a few with 2 to 6 weeks, consumables
  in tens or hundreds with a week or two; every stock starts above its reorder point. `model/admin.json` (the store's
  area) holds each part's `<part>_have` (stock + due) and `<part>_low` (have ≤ reorder); the storekeeper (`store1`,
  days, idle at the counter) holds `issue_parts` and `order_parts`, the maintenance supervisors `order_parts`;
  `train_staff.py` appends 43 reorder tasks (at the counter, 5 minutes' writing, an `order` without qty) and their
  reactions on `<part>_low` after everything before them, so no earlier task's or reaction's index moves.
- **Vectors:** `plant3d-realism.json` gains the part `stores` (65 rejects; 10 runs: an issue's reasons, free mode
  and orders, a plant without work orders, an order and its delivery, a jump to a date with deliveries in its step,
  §7.4's rule, a held job through a jump, the fitting with no part, a look-alike and the right part (taken,
  given back when abandoned), the storekeeper's reorder, an NPC's issue). Earlier items that changed, compared item
  by item: `about`'s sentence; `hands` run 3 (its jump, made before with a hand action under way, is now refused
  under §7.4's rule: its why, events, states and digests). `plant3d-v1.json` and `plant3d-v2.json` made again with the
  train's stores (and again after main's HW3, §2.22, compared item by item with HW3's files): every input, event,
  expectation and earlier value unchanged (in part 1; part 3, below, adds two events to HW3's five forks); the snapshots gain the 172 new values (v1's `train` and `hot`, v2's `wtp`,
  `wtp_cip`, `wtp_regen`) and the `stores` part, as do v2's `day` states (the part only) and every fork's end (the
  part only); v2's `day` digests moved, the day's own and every fork's (the digest's stores part and the new slots),
  HW3's forks `npc_hands`, `npc_hands_drift`, `npc_hands_blocked`, `npc_hands_passing` and `npc_hands_wet` among
  them. `plant3d-bench-v1.json` unchanged.
- **The app:** `ui/stores_panel.gd`, opened from the work order list and the permit list ("Stores"), from an
  order's form ("Draw parts for it at the counter", on the issue form with that order chosen) and, with a person
  played, from the crew panel while they stand at the counter. The catalogue by class, each part's number, title,
  stock, on order, levels, store and lead time (the stock red at 0, amber at or below the reorder point), a part's
  look-alikes drawn right after it ("looks like the one above"); deliveries due by day, with "Jump to the next
  delivery" when it lands within 30 days and the jump's rule allows; the counter's issue form (the part number as the
  person writes it, any case, the quantity, the work order among those planned, scheduled or in progress), which with
  a person played away from the counter offers only "Take me to the store counter"; a part's order form (offered up to
  its max, named by the roles holding `order_parts`). The work order form lists its issued parts. The work view names
  the part a fitting needs under its action, and gives `part` ("No … issued against this job's work order: draw one
  at the store counter") and `wrong_part` (the look-alike's `differs` sentence) in words. The debrief: the parts drawn
  per work and every look-alike offered with its sentence. The crew panel offers the jump's days (the next shift's
  time 1, 2 and 7 days on) beside "Sleep to", both by the engine's rule (`stores_panel.gd` `jump_blocked`). Every
  action is an input through `ui/inputs.gd`; refusals come back in words. `walk=stores` (app/main.gd): shift_aged in
  free mode, the pump's vibration reported and planned, the first part on the shelf drawn against it and the last
  ordered, the panel left on the catalogue for the frames (the STORES line).
- **The Note 9** (a test-signed release build of this branch at ed0f6ec3, `walk=stores probe=1`, 300 s from a cool
  start at 28.7 °C, 2026-11-17): the part issued and the order placed, the panel open on the catalogue: it opened in
  14.0 ms; the frame drew 426 draw calls and 223,445 triangles (404 and 221,289 before it opened). Tier lean+vis,
  11,976 frames: median 22.5 ms, p95 36.1 ms, max 55.1 ms, none over 100 ms (the frame rule passes without excluding
  any frame; the kernel reclaimed in 0.36 % of the samples); 99.33 % of the frames shown at 30 fps or more; no
  pipeline compiled after the first 5 s; peak PSS 1,139 MB. The screen's only long gaps were while the app loaded
  (its first frame at 13.5 s). Two earlier walks the same day had the same result (max 92.4 and 56.9 ms, none over
  100 ms) but the kernel reclaiming in 5.47 % and 2.21 % of the samples, so they were walked again.
- **Tests (part 2):** `tests/test_plant3d_sim.py`'s Godot checks run the realism file's `stores` (`run_vectors.gd`
  `REALISM_PARTS`: 85 of 85 realism items pass, with the straight-line program and the interpreter) and v1 and v2 with
  the train's stores. `tests/test_run_save.gd` `_round_trip_stores`: run 7 saved mid-fitting and run 8 with an order
  pending, each continued bit for bit to its end after the save; 28 damaged saves refused, 4 good variants taken (one an NPC's issue with no work: a `"$"` step of a task given
  without one, which the engine answers `unknown`).
  `apps/plant3d/tests/test_ui_stores.gd` (app shard 2): the shelves and the number as written, the jump to a clock,
  the fitting's words and the debrief's lines in the realism plant, and in the aged plant the order's form, the
  counter's refusals on the form and in words, an issue, the catalogue's look-alikes and levels, an order and its
  delivery line, the debrief, a jump with days, and a person played away from the counter.
- **Settled in the code:**
  - An issue step names its work under `"for"`, not `"work"`: `work` is a step kind of its own (a work of minutes),
    and a step has exactly one kind: `{"issue": part, "qty": n, "for": "$" | work}`.
  - The two values per part are kept per part in the file's order: `<p1>_stock`, `<p1>_due`, `<p2>_stock`, …
  - `stock` is checked only for a quantity that is one (a bad quantity is `qty` alone).
  - Deliveries come after the hand actions whose minutes end and before the lab's results (§2.19 came after §2.7's
    list).
  - A fitting's busy record carries, as a seventh element, the work its part was taken from; an abandoned fitting
    gives the part back to it. Each fitting takes one part. A hand action with `part` is a work's (`"work": false` is
    `bad_value`).
  - A jump's days other than a whole number 0 to 30 are refused as a bad time (`[n, "jump", from, null, "refused"]`).
  - In a scenario with `world`, a jump keeps held jobs held (not skipped, their reaction sources still given); a jump
    that lands inside their person's duty puts them back in the queue at once (event `resumed` each). Without
    `world`, §17.10's skip stands.
  - The digest's issued parts per work are a packed list of (part index, count) pairs in the file's order.
  - An issue step needs `issue_parts`, an order step `order_parts` (the validator's authority rule): only a
    storekeeper issues as an NPC. A technician's job that needs a part (the transmitter's replacement, waiting on its
    own branch) has the storekeeper issue against its work order, or is played.
  - A reorder offer that finds no storekeeper on duty is not kept (§17.12 keeps only abandoned value jobs): only
    free mode draws from the counter without a storekeeper there, and `<part>_low` then stays true with no new edge
    until the part is ordered by hand.
  - The app's engine reads stores.json as far as it runs it (`stores.gd` `read`: ids, stores, levels, look-alikes) and
    refuses a file it can't run; every other rule is the validator's (the reference's `check`), as for the other
    files.
  - The issue form finds the part by its catalogue number as written (spaces round it and case ignored); a number not
    in the catalogue is refused on the form, nothing sent: the storekeeper hands over what is written, so the
    look-alike's lesson is a number copied wrong, not a number that does not exist.
  - A jump vote in a session carries its days only when they are not 0; votes agree when time and days do.
  - A jump's days written as `null` are the same as none (0 days), in both engines (`["jump", "06:00", null]`); only
    the vectors and the API can write it (a session's form is `["s", "i"]`).
  - A whole number of stores.json written as `16.0` (the validator takes it) is a whole number to both engines: an
    order's quantity up to the max and its due clock are whole numbers (`tests/test_plant3d_stores.py`).
  - A service file's action's `part` is looked up in stores.json by the plant's check (`check_files`), `bad_ref`
    when it is not there or the plant has none; the app's engine refuses a store whose place is not a staff place
    when the plant loads (`plant_model.gd`), not at the first walk to it.
  - "Jump to the next delivery" works its jump out when pressed (the list is not rebuilt as the clock goes on within
    the day), and is not offered for a delivery within the next minute (it comes on its own).
  - A save's purchase order count has no cap of 9,999 (the engines have none: PO-10000 follows PO-9999).
  - In a session, a jump vote whose days are not a whole number 0 to 30 is refused (`session.gd` `jump_days`: -1),
    as the engine refuses such a jump, never committed as a plain jump.
  - The UI/UX audit (docs/UI-UX-POLICY.md, 2026-11-15; PR #361's comments hold its tables) changed the stores'
    screens:
    - each part number and PO number can be copied, or written on the counter's request with a press;
    - the levels say "none on the shelf" or "at or below the reorder point";
    - refusals say what to do next;
    - a form's error is shown at its field, with the focus there;
    - the typed number, quantity and work are kept through a visit to the catalogue (each part's order quantity
      too);
    - fields are labelled and named, and quantities have − and + (a gamepad has no keyboard);
    - the order and work order buttons naming roles wrap;
    - notices keep clear of the stores and work order panels and stay on the screen;
    - the debrief says the stores' events in words, without today's stock.
  - The counter's issue form keeps the work chosen by its id across rebuilds (works entering or leaving the list
    while it is open), and a work the trainee chose stays chosen; a chosen work that leaves the list leaves none.
- **Replacing a transmitter (part 3, HW3's leftover; 2026-11-14):**
  - **The sixth cause, `failed`** (`train_hands.FAULT`): the sensor module failed. The output goes to NAMUR NE 43's
    low alarm current, 3.6 mA (`cpt2_ma_f`, after the 3.8–20.5 mA clamp, before the loop test's select: the
    electronics still answer, so a loop test still drives the output), and HART's device status reports it (the new
    meter `$_status`, 1 for a sensor failure); the control system shows what 3.6 mA stands for (−3 kPa(a): the
    `bad` select gains the failure). Weighed by the new value `cpt2_w_fail`, 0 in every scenario but the two new
    ones, so every earlier draw and value stands. Put right only by a new transmitter: `cpt2_sound` now also needs
    the sensor sound, the transmitter bolted to its manifold and its range the data sheet's.
  - **The range:** a new state `$_electronics_urv` (the upper range value set in the transmitter; 0 is the
    commissioned one's, the data sheet's 120 kPa). Above 0 the output's gain is 16/URV through a table over whole kPa
    (`cpt2_rng_k`: there is no division node) and a select keeps the old node otherwise, so every earlier value is
    bit for bit; the screen then shows what the current stands for. A new unit arrives as the factory ships it, its
    range the sensor's upper limit (248 kPa, range code 3): the PV on the screen is 120/248 of the true one until the
    range is set with HART (`set_range`, a hand action with an input, 1–248 kPa). The loop check at forced currents
    can't see the range (the loop test drives the current); the PV read after it, and `cpt2_sound`, do.
  - **The hand actions** (the service file): `remove_tx` (17 mm spanner, 5 minutes) needs the wires lifted, the
    leads off, the manifold's block valve shut and the transmitter vented through its flange's drain/vent valve;
    `fit_tx` (17 mm, 10 minutes, `"part": "pt_unit_a3"`, the complete transmitter WDP-PT-UNIT-A3; the look-alike
    A4 is `wrong_part`) needs the old one off and sets the new unit's states: sensor sound, bolted, URV 248, vent shut,
    cover on, a dry and tight terminal block, no loop test. Both act on the `process_flange` (a hand action's
    component is one of the tree's components, not a fastener group: the state is `$_flange_bolts_off`). Settled
    here: the replacement leaves the gland as it is (the gland stays with the cable), and the old unit's drift and
    trim (`cond_p2_drift`, `cond_p2_trim`, not component states) are not reset by it.
  - **The diagnosis data:** the cause `failed` (in the sensor module; sources [R3051], NE 43 and the HART
    specifications), its tests (`$_status` and `$_ao`, each showing only it), its fix (`fit_tx`) and its part
    (`pt_unit_a3`, "A complete pressure transmitter, range 3"); every cause still has a test and a fix, and every
    two causes are told apart by some test.
  - **The job** (`train_hands.py`; it is at the 64-step limit, so the replacement is tasks of its own). After the
    readings, a wait on `cpt2_alive` (the AO above 3.7 mA) goes on at once for a sound sensor (no minute waited) and
    else to the job's last step, a `choose` of the replacement task; the job's old end (the report, the tools back)
    is a task of its own (`job_cond_p2_fix_end`) chosen by the step before, so the replacement is never reached by
    falling through. A choice keeps the task's work (its permit, its lock, `"$"`). The tasks, appended after every
    earlier task (no index moves), each under the job's work and held overnight as it is:
    - `job_cond_p2_fix_tx` (24 steps): the status read; the work order notified (`else`: already open); the
      storekeeper called (`issue_cond_p2_fix`); in front of the counter (`p_store`: the counter itself is the
      storekeeper's place) until the order is open, then three minutes there; back at the transmitter: the leads off,
      the wires lifted, the block valve shut, the vent cracked, unbolted; the new one fitted. Refused (no spare
      issued, or the look-alike), its `else`: "held for parts" said to the maintenance supervisor, a wait until a
      spare is on the shelf (`cpt2_spare_shelf`, no minutes: held at the duty's end with the lock on, which lets a
      jump to a date pass), then the storekeeper called again, the counter, the fitting.
    - `job_cond_p2_fix_fit` (36 steps): the cover off, the wires landed, the block valve opened, the communicator on,
      a minute, the range set to 120 kPa, the multimeter on, the PV and the status read, the loop check and the close
      (as the job's), then the end task.
    - `issue_cond_p2_fix` (the storekeeper's, priority 2): a wait until the order is open (planned, scheduled or in
      progress, `cpt2_wo_open`), the issue of the spare against it, then an order of the spare without a quantity
      (up to its max; refused `qty` when nothing is missing). The order is there because a scenario's `stock` that
      starts a part at or under its reorder point makes no edge for the reorder reaction.
    - `cpt2_spare_shelf` and `cpt2_wo_open` are content nodes in the store's area (`model/admin.json`, after the
      parts' nodes).
  - **The spare in hand before the plant is touched (part 4, 2026-11-16; the user's choice after the review found
    the job stranded):** with the storekeeper absent the job above called for the spare, took the old transmitter
    off anyway, was refused twice at the fitting and was abandoned, the transmitter off; and a held job's second
    call could make a slow storekeeper issue two spares. Settled:
    - **A step condition** (both engines): `{"wait": {"issued": [part, work], "minutes", "else"}}`, done when the work
      (`"$"`: the task's) holds at least one of the part issued against it and not yet fitted (the record's issued
      parts, §2.23; with `"fitting": true` also one a fitting under way under that work has taken: below). The validator: the part is one of stores.json's (`bad_ref` without the file), the work one of
      the model's or `"$"` with a work given to the task (as the permit wait's), `minutes` and `else` as any wait's,
      `fitting` true or left out (`bad_type`).
      An absent work (`"$"` in a task given none) is never done.
    - **`job_cond_p2_fix_tx`** now: the status read, the work order notified, the storekeeper called, in front of the
      counter until the order is open, then a wait of up to an hour for the spare issued against the order; with it,
      `choose` of `job_cond_p2_fix_swap` (three minutes' writing at the counter, back at the transmitter: the leads
      off, the wires lifted, the block valve shut, the vent cracked, unbolted, the new one fitted, then the second
      half as before). Without it, "held for parts" to the maintenance supervisor, another hour's wait for a slow
      issue (no second call while the first may still come). **Replaced 2026-11-29 (the user's decision, §2.26):**
      with no spare on the shelf the job is no longer held through the nights with the technician's lock on: it is
      handed back, operations keeping the transmitter isolated, and a new permit is asked for when the spare comes
      (§2.26). What follows is the case with a spare on the shelf and nobody to issue it: the order open (the storekeeper
      issues only against an open one), the storekeeper called again, in front of the counter until the spare is
      issued (no minutes: with nobody to issue it, the job is held, the transmitter not taken off, until the trainer
      issues it in free mode: the store's role is not played; a held task resumes at its step, so the technician
      waits where the next duty finds them), then the swap, which starts at the counter (the spare collected) and
      takes the terminal cover off first (the readings left it off; someone may have closed it during a long
      wait). The transmitter is taken off only with the spare in hand (its cover and the meters' leads stay as the
      readings left them while the job waits); the look-alike handed over by a trainer is never offered by the NPC (it waits for the part
      its fitting needs), so `wrong_part` stays the trainee's lesson.
    - **`issue_cond_p2_fix`** checks first: a minute's wait for the spare already issued against the order (and not yet
      fitted), then a minute's wait for the failed sensor still in (`cpt2_sensor_module_fail`: a call kept until the
      storekeeper's duty may come after the fitting, which empties the ledger); either way out goes to
      `issue_cond_p2_fix_seen` (a minute's writing) instead of a second spare. The issue itself, the writing and the
      order up to the max are `issue_cond_p2_fix_do`, chosen when both checks pass. An order still not open after
      two hours goes through the same checks (it may open on the way to the counter) and is then refused `work` at
      the issue; a refused issue goes on to the minute's writing and the order. The checks are made when the call
      is taken, not at the counter: a trainer who issues the same spare by hand in free mode in the minutes between
      (the walk to the counter) gets a second one issued, as they asked.
    - **A fitting under way counts** (the second review, 2026-11-16): the fitting takes the spare from the work's
      issued parts when it starts and cures the sensor ten minutes later, when it ends; a call taken in between
      found neither and issued a second spare. So with `"fitting": true` the `issued` wait is also done while a fitting of that part
      under that work is under way (its busy record names the work, §2.23; both engines): issued and not yet
      fitted. Only the storekeeper's check asks for it: the technician's own waits count the issued parts alone,
      or somebody else's fitting (a trainer's by hand) would send them into the swap to unbolt the new transmitter
      (the third review). A
      check on the old transmitter being off its flange instead was tried and dropped: a trainee who takes the old
      one off before calling for the spare (the look-alike's lesson) would never be issued one.
    - Two spares: an issue task finds the first spare in the ledger until it is fitted, and the failed sensor gone
      after, and the fitting's own part in between; so a second call, queued, held up or kept to the
      storekeeper's duty, issues none. A wait's clock runs
      through a night's hold (§17.10 keeps the step, not the wait's start), so the hour's waits at the counter may
      pass at once on resuming: the checks above make that harmless. If the second call's issue is refused (the
      trainer drew the spare elsewhere in between), the technician waits at the last step until the trainer issues
      one; the same when a day jump drops the second call from the storekeeper's queue (a jump skips queued tasks
      that don't resume, §2.23) while the technician was held at that last wait. The swap's own fitting has no way
      out: if the spare leaves the ledger between the wait and the fitting (only a trainer's own fitting
      does that), the swap is abandoned with the old transmitter off, as any refused hand action's task. A fitting is made under
      the code's work whose permit is accepted; the permits of transmitter 2's works share an isolation, so a
      second one is refused while the job's is open (the day's calibration's request is, in the forks).
    - **Vectors** (made again, compared item by item with 45aae8bd's): `plant3d-v1.json` unchanged;
      `plant3d-realism.json` gains seven rejects of the new wait form (a part not in the file or not a name, no work,
      no `[part, work]` pair, `"$"` in a task given no work, an unknown key, `fitting` not true), nothing else; `plant3d-v2.json`: only
      `npc_hands_failed` (the spare issued, then the swap: cured at step 31,425) and `npc_hands_nospare` (lengthened
      to 106,000 steps: no fitting refused, held at 16:00, the spare issued after the delivery on the second morning,
      the swap, cured at 98,875) changed, and `npc_hands_absent` (shift_fail_absent, 67,000 steps: the storekeeper's
      issue unassigned, held for parts at 16:00, no issue, none of the swap's actions, permit 5 with its lock as a
      held job's) appended; the day and every other fork as before. Made again twice more the same day, each
      compared item by item with the files before: for shift_fail_absent's own world seed (21; only
      `npc_hands_absent` moved) and after the second and third reviews' fixes (`plant3d-v2.json` byte for byte the same:
      no vector takes a call during a fitting or leaves the order unopened for two hours; `plant3d-realism.json`
      gains the seventh reject, nothing else); `plant3d-v1.json` byte for byte the same each time.
    - **Tests:** `tests/test_plant3d_wm2_tx.py` (the job's shape: no hand action before the swap, every way into it
      after the wait for the spare; the issue task's checks; the forks; three calls queued at once issue one spare,
      the issue task before part 4 issued two; a call after the fitting issues none, the ledger-only check issued a
      second; a call taken during the fitting issues none, and a second with the fitting's part not counted), the realism
      rejects, `test_ui_stores.gd` (the crew panel's words for the stores' steps and the waits, one Copy per part
      number for the whole task), `test_ui_hands.gd` (the app's engine: the trainee's second call during their own
      fitting issues no second spare).
    - Left as it is (the user, 2026-11-16): after the issue drops the spare to its reorder point, the storekeeper's
      own order in `issue_cond_p2_fix` orders it up to its max, and the reorder reaction offered by the same drop
      then finds nothing missing: its order is refused `qty` (an event, no effect).
  - **Scenarios:** `shift_fail` (shift_tx with `cpt2_w_fail` 1, world seed 13: it draws `failed`, the spare on the
    shelf), `shift_nospare` (shift_fail with `"stock": {"pt_unit_a3": 0}`, seed 15, `failed` again) and, part 4,
    `shift_fail_absent` (shift_fail with `"staff": {"absent": ["store1"]}`, seed 21, `failed` again).
  - **The app:** the diagnosis tab's review gains `removed` (a hand action of the service file with `part` done at
    the equipment: the old part is off); its button reads "Open the removed part in the Workshop" then, and the
    Workshop opens it writable (`failed.writable`): taken apart there as any part. Opened for a part still in the
    plant (every other cause) it is read only: the slider's taking apart, the guided steps and picking a part up
    are refused with "Read only: this part is still in the plant…" (`workshop.gd` `read_only`), looking (picking,
    hiding, isolating) stays. The work view gives the fitting's refusals in words as before.
  - **Vectors** (made again, compared item by item with this branch's before: `39fb06c4`): `plant3d-realism.json`
    unchanged; `plant3d-v1.json`: only values added (the new nodes in every snapshot); `plant3d-v2.json`: `wtp`,
    `wtp_cip`, `wtp_regen` values added; the day's events and states unchanged (values added); every digest of the
    day and of every fork moved (the digest hashes every value, and the new ones are there from step 0); two forks
    appended: `npc_hands_failed` (shift_fail: the cause drawn, the work order notified, the storekeeper's issue of
    the spare, the old one off, the new one fitted, its range set, the loop check at 0–120 kPa(a), cured, the
    tools back by 33,242 of its 40,000 steps) and `npc_hands_nospare` (shift_nospare: the storekeeper's issue refused
    `stock` and the spare ordered, PO-0001 for 3, 42 days; the trainer hands over the look-alike in free mode, the
    fitting refused `wrong_part` and the job held for parts at 16:00 with its lock; the trainer jumps to 06:00 30 days
    on, acknowledges the vibration alarm the month left (a jump is refused with an alarm unacknowledged, §7.9), and
    jumps to 08:00 12 days on: the delivery in that step, the job resumed, the spare issued and fitted, cured). Changed
    in earlier forks, and only these: `npc_hands`, `npc_hands_drift`, `npc_hands_blocked`, `npc_hands_passing` and
    `npc_hands_wet` each gain two events after the permit's return, the job's done and its end task's start, and the
    job's last `task … done` is now the end task's (`job_cond_p2_fix_end`): every other event, every input,
    expectation, end state and value as before (the choice's draw from the technician's stream changed nothing that
    followed).
  - **Tests:** `tests/test_plant3d_wm2_tx.py` (the low alarm current and the status; only a new transmitter with its
    range cures it, the factory's range reads 120/248; the hand actions' needs, part and input; the weights and the
    two seeds' draws; the diagnosis data; the job's lengths, its way to the replacement and the order of its steps;
    the forks), `tests/test_plant3d_hw3.py` and `tests/test_plant3d_hands_content.py` (the six causes and the
    weights), `apps/plant3d/tests/test_ui_hands.gd` (`_replace`: the trainee as the I&C technician with the sensor
    failed and no spare: the look-alike drawn at the counter and refused at the fitting with its sentence in the work
    view, the storekeeper's issue, the range through the work view's field, the loop check, the diagnosis tab's cause
    and part, the removed transmitter writable in the Workshop; and HW3's failed terminal block read only).

### 2.26 Fixes after the trainee video's review (2026-11-29: work orders first, the I&C JSA, parts returned, the long wait for parts)

The reviews of the trainee video found the game, not the video, at fault in these; each is in both engines bit for bit
where the engine changed, with vectors.

- **The long wait for parts** (the user's decision, 2026-11-29, quoted: "Hand back, ops keep it isolated": when a job
  waits a long time for a part, the technician removes his lock and hands the permit back; the channel stays
  inhibited and isolated under operations' control (the shift supervisor's lock); when the part arrives, a new permit
  is requested). Before, the replacement's job was held through the nights with the technician's personal lock on and
  the permit accepted for as long as the delivery took (42 days in `npc_hands_nospare`).
  - **A permit state and action** (PLANT3D.md §15.3): `handback` (the acceptor's, as `return`, from issued or accepted)
    moves the permit to 11, `handed_back`, without the work's `repairs` or `set` (the work is not done) and with the
    JSA and the talk cleared (as a cancel). The work keeps holding its isolation while any of its points is locked
    (as a cancelled one); `request` is taken from 11 as from closed or cancelled, and is not `iso_busy` for the same
    work's own isolation, which the new permit takes over still locked. Its jobs are abandoned when it is handed back,
    as a suspension's are (§17.10). Locks: an added lock at 11 as at any state; an unlock and a removal by authority
    at 11 as at cancelled; the last lock off lets the isolation go. The handover at a shift change treats 11 as a live
    permit (its locks are taken over by the incoming person of the post, §17.9). A wait on a permit state ends at 11
    as at cancelled; a jump is not refused by it.
  - **The content** (`train_hands.py`): with no spare on the shelf after the hours at the counter, the job's
    `job_cond_p2_fix_hold`: the leads off and the cover on, the shift supervisor called (`ops_take_cond_p2_fix`: their
    own lock on the transmitter, an added lock; the shift supervisor's role gains `lock_instrument`), who then calls
    the technician back (`job_cond_p2_fix_release`, given to the lock's owner, §17.11): their own lock off (a handover's
    second half: another lock stays), the tools back, the permit handed back. The trip vote keeps the channel voting
    tripped all the while (its isolation stays complete). When a spare is on the shelf while the permit is handed back
    (`cpt2_resume` = `cpt2_spare_shelf` and `cpt2_handed_back`, nodes in the store's area), the I&C maintenance
    supervisor asks for a new permit (`resume_cond_p2_fix`); the permit flow then runs as usual (approved, isolated by
    the operations' lock already on, the technician's lock added by the work's isolate task, the JSA, issued, the job
    given again), and once it is accepted the shift supervisor takes their lock off (`ops_free_cond_p2_fix`). The job
    starts again from its first step, finds the sensor failed and draws the spare. A spare on the shelf with nobody to
    issue it is a short wait: held at the counter as before.
- **Work orders before permits** (finding: the permit requested and approved at 0:00, its work order notified at
  07:21): every NPC request of a permit now goes through its work order. A fault's corrective work, the week's list,
  the contractors' works and the discussions' outcomes are **notified** (`notify_fault`, `notify_fault_wtp`, the
  `plan_` tasks, `host_contractors`, the outcomes), and the WM1 reaction plans, schedules and only then asks for the
  permit (`plan_wo`). So a work order is always planned before its permit is requested; an order worked before it was
  planned is an emergency job and its record says so (the work order form's line).
- **The JSA is the work's own discipline's** (finding: an I&C job's JSA credited to the electrical maintenance
  supervisor): a person may carry their post's own `discipline` (PLANT3D.md §16.4; the train's three maintenance
  supervisors: mechanical, electrical, I&C), and a task given for a work goes to the people of its roles whose post has
  the work's discipline when one of them is on duty (§17.3). The JSA, the planning, the job's assignment and its
  toolbox talk of an I&C work are the I&C supervisor's. The hazards: live 4–20 mA loop work is not dead working, so
  `elec_shock`'s controls (an approved voltage tester, insulated tools, rings and watches off) are replaced on the
  instrument loop jobs (`transmitter`, `vib_transmitter`, `probe_check`) by `live_loop` ("a short or an earth on the
  live 4–20 mA loop", [HSG85]) with `loop_drawing` (meters only on the terminals the loop drawing shows, one wire
  lifted at a time, [IEC62382]) and `inform_ccr`; both appended to hse.json's lists.
- **Parts returned and the plate at the counter** (finding: the work order listed the look-alike as issued and not
  the part fitted): the input `[n, "return_part", part, qty, work, person]` (step 1, its event at once with
  `"done" | "refused" | "unknown"` and the reasons `authority`, `where`, `storekeeper`, `qty`, `issued` (the work
  holds fewer), in that order; `unknown` as an issue's): the work holds qty fewer, the shelf qty more. The work
  order's form lists the parts issued and not yet fitted, those fitted and those returned; at the counter it offers,
  for each part the work holds, "Check the plate against the data sheet" (the fitting's part check made before the
  old part comes off: the look-alike's sentence, or that it fits; the app's, no input) and "Return to the stores".

## 3. Hands-on work and tools

### 3.1 What the trainee does

A job starts from a work order (§7) and a permit (§15) and is done at the equipment. Example, the condenser pressure
transmitter reads low against its two partners (an I&C technician's day):
1. Read the work order, the transmitter's manual (§6.2: its troubleshooting table) and the P&ID (§6.1: the
   transmitter, its manifold and its junction box). Do the JSA (§8.1).
2. Take the tools from the I&C workshop's toolbox: a screwdriver set, the HART communicator, a multimeter, a 17 mm
   spanner for the manifold; the permit is issued and accepted; the transmitter is isolated at its root valve (kind `instrument`; the
   manifold's valves are the job's own hand states, so the tests of step 6 can work them), and the control room has
   put the loop in manual.
3. At the transmitter: the **work view** (§3.3) shows it close up, the components of its Workshop tree. Unscrew the
   terminal-side cover (the housing's cover lock first), see the terminal block.
4. Connect the communicator across the loop (the signal terminals or the test terminals) and read PV, loop current and
   status. Connecting it with less than 250 Ω in the loop is refused by the device's silence, not by a sentence: the
   communicator says "no device found", and the manual's page says why (§14 [HART], [R3051]).
5. Measure the loop current with the multimeter at the test terminals (in series without lifting a wire), or with a mA
   clamp round one signal wire. Clamping both wires reads 0: a lesson, from `meters`' `else`.
6. Find the cause (hidden, §2.6): a blocked impulse line, a passing equalising valve on the manifold, drift of the
   sensor, water in the junction box, a loose terminal. Each test's result follows the hidden cause: venting the
   impulse line, closing the equalising valve, a two-point check with a hand pump against a reference gauge, the
   insulation of the cable, a pull on each terminal.
7. Put it right (a new seal on the junction box's gland, the manifold's valve, a trim through the communicator, or a
   new transmitter from the stores, §7.2, configured with the old one's range), close up in the reverse order, and do
   a loop check with the control room operator (on the radio: 4, 8, 12, 16, 20 mA seen on the screen).
8. Hand back the permit; the debrief shows the path: the tests made, the parts used, the time, and whether a part was
   changed that didn't need changing.

The same pattern covers: opening and closing valves (manual valves' handwheels, already local ops), cutting and
terminating wires (strip length, ferrule, crimp, torque: hand actions with their tools; a ferrule left off makes a
loose-terminal cause possible later, §4), taking a valve's actuator off, a positioner's calibration, and taking a
failed part apart at the workshop bench (the Workshop mode itself, opened on the removed part, shows why it failed:
§3.5).

**Heavy work, or ordering it.** A supervisor or engineer may do a job themselves or give it to technicians
(`call`, §16.6): the NPCs then do the same hand actions (their task steps name them), drawn with A1's work animations
at the equipment, and the trainee can watch, check quality points (the task's `say` at a hold point, the trainee's
`pick` to accept or send back) and sign off. NPCs make the mistakes people make: a task step may carry `"slip":
{"per_mille": n, "set": {...}, "text"}`, drawn from the person's slip stream (§2.1) when the step is done (a wire on
the wrong terminal, a flange bolt left finger-tight), so a hold point has something to find. A slip's `set` writes
component states only.

### 3.2 Troubleshooting

- A fault with `causes` (§2.6) is a symptom with hidden causes. The content lists, per symptom, the causes, the tests
  that tell them apart, and what each test shows under each cause (generated into `meters`, `hands` and values).
- Sources for the cause lists are manufacturers' troubleshooting tables and textbooks (§14: [R3051], [FCVH],
  [Liptak], [SKF], [API610]). Each symptom's table names its source in content.
- **The debrief's diagnosis tab**: the tests in order, which cause each ruled in or out, parts replaced, the time to
  find it.

### 3.3 The work view (the app)

- Opened by a job's step or the card's "Work on it" at the equipment, within reach and with the permit in place.
  The camera moves to a close view of the equipment; the plant stays drawn round it.
- The equipment's plant geometry is swapped for its Workshop component scene (pre-built per part kind, K1a), placed
  at the equipment's transform with its component states from the model (a cover off is off). So that one piece can
  be hidden, **equipment with jobs is built outside the merged cells** (its own instance per LOD, baked as any):
  the builder reads the list from the content. Budget §11.
- A tool tray shows what the person carries; an action is a tap on the component, then the tool (or drag the tool
  onto it). Touch, mouse, keyboard and gamepad alike. Meters and the communicator show their own screens, drawn from
  the meter's values. Refusals show their sentence beside the component.
- What changes between steps is drawn interpolated (a cover unscrewing over its `minutes`).

### 3.4 Commissioning and decommissioning

- **Commissioning** a piece of equipment (new, or after a major job): works of kind `commission` with their tasks:
  for an instrument, the loop check and the alarm and trip tests from the field (the control room confirms each); for
  a valve, the stroke test (open, close, times, limit switches); for a motor, the insulation test (§9.1), the bump
  test for rotation, the uncoupled run, then coupled. Each step reads values or makes ops that exist in the model.
  The equipment's `<code>_in_service` state is set at the end, and the screens show "not commissioned" until then.
- **Decommissioning:** isolate, drain, vent and purge (the model's drains and vents), disconnect (hand actions), tag
  "out of service", update the drawing through a change (§10.2).
- Sources: [IEC62382] for loop checks and the commissioning of electrical and instrument systems, manufacturers'
  start-up instructions ([API686] for machinery).

### 3.5 In the Workshop

- A part removed in a job can be opened in the Workshop mode, writable for the removed part only: a realism addition
  (HW3) beside the Workshop's read-only way in from the plant (its K6), using the damaged states of §2.4's service
  data: its component states and the hidden cause show there (a torn diaphragm, a blocked
  impulse line's sludge, a worn seat). The Workshop's bench model runs the failed part (a transmitter with a drifted
  sensor reads 3 % high at the bench).
- The workshops' calibration bench (SITE.md) is a place for bench calibrations with a reference (the job's `read`
  steps against the reference's values).

### 3.6 Maps onto

Works and permits (§15), tasks and their steps (§16.6) with the new `tool`, `hand` and `read via`, reactions for
the NPC side, the Workshop's trees, sentences and bench models, the model's faults (§7.8) and hidden causes (§2.6).
Multiplayer: two players at one transmitter make inputs that the host orders; both see the same cover come off.

## 4. Ageing and breakdowns

### 4.1 What the trainee does

Walks a round and notices that pump B is louder and its bearing housing warmer than A's; looks at the trend on the
screen; measures the vibration (§9.3); raises a work order before it fails; or ignores it and meets the failure at
the worst time. Engineers decide when to stop the pump (a discussion, §6.3). A valve that sticks (stiction) makes
its loop hunt; a fouled filter raises its pressure drop; a transmitter drifts.

### 4.2 How it works

- **Wear items** per piece of equipment, made by the content tools: bearings, mechanical seals, packing, a valve's
  stiction, a transmitter's drift, a filter's or a heat exchanger's fouling, a cooling tower fan's gearbox, the GT
  compressor's fouling, the GT inlet filters (with dust, §5), a motor winding's insulation (with damp, §9.1), a
  battery's cells. Each: a `wear` node whose rate is a table of the duty (running, speed, load, temperature,
  lubrication state, dust), times the ext value `age_rate` (the scenario's compression, §4.3).
- **The P-F curve** ([Moubray], [ISO17359]): each item's early signs are tables of its wear, in the order they
  appear: vibration first (and its spectrum's bearing tones), then audible noise and heat, then smoke or leakage near
  the end. Signs bind as anything does: a `sound` binding's gain, a `show` on a local thermometer, a trend on the
  screen, a `shake`.
- **The failure** is an ordinary fault (§7.8) with `when` = wear ≥ its threshold, the threshold a `draw` node (§2.2):
  each item's life is drawn from the seed at step 0. The same seed fails the same pump at the same step on every
  player and in the reference. A failure may have hidden causes (§2.6: a seal leak from dry running, a bearing from
  over-greasing).
- **Repairs** by works whose `renews` list the item (§2.2); a work that greases a bearing lowers its rate (a
  lubrication state), not its wear.
- **Spontaneous trips** of instruments and electrical parts (a power supply, a relay) with no wear sign are seeded
  hazards: a `draw` time per item (an exponential's inverse table) against the
  item's running clock hours (a `wear` node of running time).

### 4.3 Time

A run lasts hours of model time; real wear takes months. So:
- **The plant's age** (`world.age`, read by the content tools only): the scenario's `init` starts each item at a wear
  the content tool computes from "months
  since overhaul" by duty (so a trainer picks "6 months after the outage").
- **`age_rate`** (an `ext` value): 1 is real time on the plant clock; training scenarios use a rate at which an item
  near the end of its life shows its signs within a shift. The scenario says which (the user, 2026-11-01: a training
  rate per scenario by default, real rates available; the trainee doesn't pick it). A trainee is never told a failure
  is coming; the signs are there for whoever looks.

### 4.4 Maps onto

Values, faults and works; findings (§17.12: a reading out of range given to the supervisor); trends (screens.json's
`trend`); the condition monitoring jobs of §9.3; work orders (§7). No new step kind.

## 5. Weather

### 5.1 The weather step

- **`data/plant3d/weather.json`** (format `walkdown-plant-weather`): weather **kinds** (`clear`, `hot`,
  `dust_haze`, `sandstorm`, `rain`, `thunderstorm`, `cold_clear`, `fog`), **seasons** with the days of the year they
  cover (day of year = (`world.year_day` − 1 + `world_day` − 1) mod 365 + 1), per season a transition table per
  clock hour (`[[from, to, weight], …]`, whole weights, each row's total ≤ 2¹⁶), and per kind and `ext` value a
  diurnal table over `world_hour` with a lag `tau` in clock minutes (the factor 1 − e^(−0.1 × `day_scale` / (60 ×
  tau)) computed once).
- **Step 1w** (after step 1's inputs, before step 2), with weather on: at each step in which the clock passes a whole
  hour, one draw from the weather stream picks the next kind from the current kind's row (event `[n, "weather", from,
  to]` when it changes). Then each `ext` value it drives moves toward its target (its kind's table at `world_hour`) by
  a first-order lag (the factor computed once, as §7.1's), and `world_wx` holds the kind's index. A jump draws once per
  hour crossed, in order, and sets the ext values to their targets (the night passed, §17.6).
- **The ext values** the weather drives: `ambient_t`, `ambient_wb`, `ambient_rh`, `wind` (m/s), `rain` (mm/h),
  `dust` (mg/m³), `visibility` (m), `solar` (W/m²), `lightning` (0/1). They are declared in plant.json's `ext` (the
  content milestone WX2 adds them, and every scenario then sets them as §7.8 says; with weather on, the scenario's
  values are their step 0 values and the weather moves them).
- `world.weather`: `{"season": id}` (seeded), `{"fixed": kind}`, or `{"script": [[day, "HH:MM", kind], …]}` for a
  trainer's day. **Free play has weather on** (the user, 2026-11-01): its scenario carries `{"season": id}` for the
  season of its `year_day`, so the hot dry climate below plays out from the world seed; a scenario that needs clear
  skies says `{"fixed": "clear"}`. The instructor's input `[n, "weather", kind]` (its `instructor` event).
- **Climate:** the generic site is a hot desert plain (SITE.md): long hot dry summers with dust and sandstorms on the
  north-westerly wind, short mild winters with a few rain days, thunderstorms in spring and autumn, rare frost on
  winter nights. Tables from public regional climate data ([WBCCKP]) and WMO's definitions ([WMO]: a
  sandstorm brings visibility under 1 km). No real station's data.

### 5.2 What it does to the plant (model content)

| Effect | Content | Source |
|---|---|---|
| GT output and heat rate fall with ambient temperature | the GT's tables of `ambient_t` (about 0.5–0.9 % of output per °C above ISO conditions for heavy-duty machines) | [GER3567] |
| GT inlet filter loading | a `wear` item fed by `dust` × airflow; filter ΔP alarm, then the GT's runback on high ΔP; filter changes and pulse cleaning are works | [GER3620] |
| GT compressor fouling | wear fed by dust and humidity; output and compressor efficiency fall; offline and online water washes are procedures | [GER3620] |
| Cooling tower | cold water temperature from the wet bulb plus the approach; condenser pressure follows; fan icing on cold nights | [Perry], [CTI] |
| Wet or dusty instruments and panels | water ingress into enclosures with a poor gland (a hidden cause: a ground fault or a drifting signal) more likely with `rain`; dust in panels' filters raises cabinet temperature; outdoor transmitters' displays fade in `solar` heat | [IEC60529], [IEC62444] |
| Rare cold | impulse lines without heat tracing freeze (a held reading, §15.4's `hold` as a fault) | [Liptak] |
| Heat on electrical plant | transformers' and the generator's cooling and loading limits fall with ambient temperature (derating tables); an electronic room whose air conditioning fails heats its cabinets, and electronics' faults follow their temperature | [IEC60076-7], [NFPA850] |
| Lightning | a lightning arrester's counter; a seeded nuisance trip of an exposed instrument loop | [NFPA850] |

### 5.3 What it does to people (staff content and two engine rules)

- **Outdoor work stops** when the weather says so: lifting with the crane or the roof hoist above the crane's wind
  limit, work at height in high wind or lightning, hot work in a sandstorm. The work's `needs` and the task's `wait
  until` read the weather values (no new engine rule); the permit form shows why.
- **Heat stress** (an engine rule, §8.4): WBGT from `ambient_t`, `ambient_wb` and `solar`, work and rest by the
  person's work rate ([ISO7243], [ACGIH]).
- **Slippery stairs and walkways** in rain: zones with `"wet_when": value` (wet stairs) where running is an unsafe act (the app sends the
  trainee's pace as `[n, "pace", "walk" | "run"]` when it changes; NPCs never run). Way times don't change: the walking
  network's times stay fixed (§16.2).
- **Sandstorm PPE:** goggles and dust masks in outdoor zones while `dust` is above a level (zones' PPE as a value:
  `"ppe_when": [[value, [items]]]`, an engine addition read where §16.7 reads a zone's PPE).
- **Visibility:** driving on site stops below a visibility: a vehicle's run gains `"needs": value` (an engine
  addition to §16.8: a run whose value is false at its departure waits, checked each step; riders at its stops keep
  their 30-minute walk rule). The lift's wind limit is its content's permissive (§20).
- **Gating:** `ppe_when` and `wet_when` on zones and the heat rule (roles' `work_rate`) are each off unless their key
  is in the content; the heat rule needs `world.weather` too.

### 5.4 What is seen and heard (the app; not in the vectors)

- **Sky and light:** the photographed sky blended toward an overcast or a dust-laden sky; the sun's energy and the
  ambient light follow `solar` and `dust`; Godot's depth fog (already on as the thin haze, 0057) thickens and takes a
  sand colour in dust, grey in rain; visibility matches the model's `visibility` value.
- **Rain and blown sand:** one particle emitter round the camera (GPUParticles3D, streaks for rain, small sprites for
  sand), cut off under roofs (the build's roof map); splashes as a texture on the ground near the camera.
- **Wet and dusty surfaces:** global shader parameters read by the one weathered shader (0057): wetness darkens and
  adds a sheen to top faces outdoors, and puddles in the yards' low spots; dust lays on top faces after a storm and is
  washed by rain. Uniforms only: no new shader variant (counted, §11).
- **Sound:** rain on roofs and on the ground, wind by `wind`, thunder after a flash (delay by distance), sand hiss.
  CC0 recordings or synth (§11 of PLANT3D), levelled as the library is.
- **Heat:** heat shimmer is left out (screen-space; 0057 left those out), the trainee's heat stress shows in the
  Crew panel.

### 5.5 As built for milestone WX3 (2026-11-02: the weather seen and heard)

- **The first train's weather** (`data/plant3d/weather.json`): the eight kinds of §5.1 and four seasons (winter days
  335–59, spring 60–151, summer 152–273, autumn 274–334) with hourly rows that keep a kind for hours (a sandstorm
  ends with odds of about one in five an hour; summer has no rain, winter its rain, fog and cold nights, spring and
  autumn the thunderstorms). It drives only what is drawn: `wind` (m/s), `rain` (mm/h), `dust` (mg/m³),
  `visibility` (m: under 1 km in a sandstorm, as [WMO]), `solar` (W/m²), `lightning` (0–1) and **`wet`** (0–1, added
  here: how wet surfaces under the sky are, a 25-minute lag, so they dry after the rain). They are new `ext` values of
  plant.json that every scenario sets (clear-weather values); `ambient_t`, `ambient_wb` and the plant's reactions stay
  WX2's, so the weather changes nothing the model computes. **Free play's weather:** the two version 2 scenarios
  (`shift_cold`, a summer day, year day 196; `shift_wtp`, a spring day, year day 100) carry `{"season": id}`; the
  version 1 scenarios can't carry `world` and stay clear (until 2026-11-03: §5.6). `plant3d-v1.json` and `-v2.json`
  were regenerated: the new values added, every earlier value the same.
- **Drawn** (`app/weather_view.gd`), every frame from the model's values eased over 2 s (the model's lags already take
  minutes), so every peer stepping the same run sees the same weather:
  - the depth fog's density 3 / `visibility` (5 % of the light through at the model's visibility), never thinner
    than the clear haze; its colour toward sand with `dust`, grey with `rain`, a pale mist when the view is short
    without either; its sky affect washes the photographed sky toward it below 8 km (no sky shader, nothing
    reprocessed);
  - the sun's energy by `solar` against the clear kind's at the hour (taken `solar`'s lag earlier, as the model's
    lagged value runs behind its table), blended toward a value from the view while the clear sky's sun is low (the
    app's sun stays where the photographed sky's is): no jump at dawn or dusk; its shadows softer under cloud; a
    lightning flash adds light for 0.15 s;
  - one GPUParticles3D round the camera (the phone 2,000 within 25 m, the full tier 8,000 within 40 m: §11), its
    share of them (`amount_ratio`) by how hard it rains (10 mm/h is all) or how much sand blows (dust 1–6 mg/m³),
    rain streaks falling with the wind's push or sand specks along the north-westerly wind; a particle that leaves
    the box re-enters at its other side, and one under a roof is not drawn;
  - **the roof map:** the build rasterises every building's and canopy's plan at half a metre into an R8 texture of
    the roof's height (quarter metres), `built/roof_map.res`, named in the build's manifest; the particles and the
    weathered shader read it as a global parameter;
  - **wet and dusty surfaces:** global parameters of the one weathered shader (`wx_wet`, `wx_dust`, `wx_rain`,
    `wx_roof`, `wx_roof_rect`): under the sky, wet darkens and glosses what faces up (a little the walls), with
    puddles in the ground's low patches and drops' rings on them (full tier only); laid dust (from `dust`, after a
    storm's dust while it settles, gone where wet) pales flat tops; the roof map is read 0.3 m along the surface's
    normal, so a wall's outer face is outdoors and its inner face indoors. The Workshop's bench (its own world, the
    same materials) gets none of it. Uniforms only: no new variant.
  - **Heat shimmer** is left out (screen-space, as 0057 left those).
- **Heard** (ui/sound_player.gd, three new sounds of the synth library, decision 0055): `rain` (loop, also heard on
  the roofs indoors at 0.35), `sand_hiss` (loop, in gusts), `thunder` (a one-shot rumble played after the flash,
  delayed by the strike's distance at 343 m/s and quieter with it, at most three on their way); the wind's existing
  loop follows `wind` (as loud as before at the clear kind's 2 m/s, about +5 dB in a sandstorm).
- **Lightning flashes** fall in 2-second slots of the model's steps: at a slot's first step (the clock's `stepped`,
  with the engine bound as soon as the clock takes it, so a session's catch-up steps count) the slot flashes when a
  32-bit mix of the world seed and the slot's number is under the model's `lightning` there × 0.08, at a step and a
  distance (0.4–6 km) taken from the same number: the same on every device, never this device's random numbers or
  eased values.
- **The instructor's panel** has a button per kind in a scenario with weather (the WX1 input `[n, "weather", kind]`).
- **Measured on the Note 9** (2026-11-02; test-signed release builds without the lightmap's bake, as S4's and DC1's
  walks; the frames walk among the crews, `crews=1`, 600 s, first starts, `SAMPLE=1`; evidence in
  `~/kks-work/build/wx3/` and the worktree's `results/` on the maintainer's laptop):

  | Run (battery at start) | Mean frame | At 60 fps | At ≥ 30 fps | GPU median / p95 | Over 100 ms (the app's) |
  |---|---|---|---|---|---|
  | main, 240 s, warm (31.5 °C; pipelines only, not judged) | 26.61 ms | 48.45 % | 99.11 % | 19.9 / 26.4 ms | 0 |
  | clear 2 (28.3 °C) | 25.70 ms | 49.25 % | 99.10 % | 19.7 / 26.0 ms | 0 |
  | clear 3 (29.3 °C) | 26.63 ms | 44.60 % | 98.36 % | 20.9 / 28.1 ms | 0 |
  | sandstorm 1 (25.1 °C) | 25.94 ms | 48.10 % | 98.87 % | 20.0 / 26.4 ms | 0 |
  | sandstorm 2 (29.6 °C) | 28.45 ms | 37.20 % | 95.14 % | 22.6 / 30.2 ms | 0 |

  The frame rule (no frame over 100 ms the app causes after the first 5 s) passes in every run. The sandstorm's GPU
  median against clear weather: +1.0 ms on the means of the two runs each (20.3 and 21.3 ms), +1.7 ms between the
  two warmest runs (29.3 and 29.6 °C), within §11's +2 ms; the phone's own spread between two runs of the same
  weather is as large (1.2 ms clear, 2.6 ms sandstorm). The first clear run did not start (the phone left adb as it
  began) and was walked again. The first frame's pipelines: main 12
  surface + 7 specialization, WX3 13 + 8 (the particles' draw pipeline; the process shader's compute pipeline is not
  in Godot's counts), compiled in the hidden frame; one pipeline compiled later in every walk, at the WTP (500 s in,
  a 15 ms frame), in clear weather too. First frame 10.2–11.5 s from launch, peak PSS 848–868 MB. Package: the APK
  121.0 MB of 250, +0.30 MB against main (the three sounds, the roof map, the scripts and shaders).
- **Measuring:** `weather=KIND` (app/main.gd, with `crews=1`) fixes the scenario's weather at that kind and its driven
  values at the kind's targets for the start hour, for the rest of that process (a restart into it too); ignored with
  `mp=`. Free play's seeded scenarios start from clear-weather values while their season's chain starts at its
  `start` kind (summer's `hot`): the values lag toward it from step 0.

### 5.6 Every scenario with its season's weather (2026-11-03)

The user (2026-11-03): the five scenarios that were format 1 (`cold_iron`, `hot_restart`, `wtp_cold`, `wtp_normal`,
`wtp_flood`) are made version 2 so that the weather, and the realism pieces after it, work in them; free play's
weather on, seeded by season.
- **The content** (`tools/plant3d/train_content.py`, `train_weather.FREE_PLAY`): each is `"version": 2` with
  `"world": {"year_day", "weather": {"season"}}` as its last key and nothing else new: no `start` (the clock starts at
  plant.json's, day 1 06:00, as before), no `staff` (no people, as before). Each takes the
  season of its crews' twin: `cold_iron` and `hot_restart` as `shift_cold` (summer, year day 196); the WTP's three as
  `shift_wtp` (spring, year day 100). **A world seed each** (the user, 2026-11-03, after #315 had left them all at the
  default 1, so the twins of one season drew the same weather): `"seed"` first in `world`, `cold_iron` 101,
  `hot_restart` 102, `wtp_cold` 103, `wtp_normal` 104, `wtp_flood` 105 (`train_weather.SEEDS`); `shift_cold` and
  `shift_wtp` keep their staff seeds (2 and 3) as the world's. Nothing in the first train's content draws from the
  world seed but the weather (no `draw` node, no seeded fault), so only the weather moved. Format 1
  itself, its validator rules and `plant3d-v1.json`'s synthetic parts are unchanged (its `about` still says "format 1
  vectors": its `train` and `hot` have run version 2 content since P1).
- **The vectors** (made again, then compared by JSON with main's): nothing moved between files. `plant3d-v1.json`'s
  `train` (cold_iron) and `hot` (hot_restart) stay where they are, as P1 left them following the first train's
  content (PLANT3D.md §19); `plant3d-v2.json`'s `wtp` (wtp_cold), `wtp_cip` and `wtp_regen` (wtp_normal) likewise.
  In those five runs every input, event and fork is the same and every value the same but the weather's: each
  snapshot gains `world_hour`, `world_day` and `world_wx`, and the driven values follow the season's kind instead of
  holding the clear values: in the summer runs `wind`, `solar`, `visibility` and `dust` (toward `hot`), in the spring
  runs `wind` and `solar` (spring starts at `clear`, whose other targets are the clear values); `rain`, `lightning` and
  `wet` stay 0. No run crosses a change
  of kind, so no `weather` event is added. Nothing the model computes reads the weather (§5.5), so no model value
  moved. **With the seeds of their own** (made again and compared by JSON with main's after #315, `weather` events
  set aside): every input, event, fork and model value the same; `train` (cold_iron, seed 101) and `hot`
  (hot_restart, 102) and `wtp` (wtp_cold, 103) the same values too (their seasons' first kind holds through each
  run), the summer chain changing to `dust_haze` at step 72,000 in nine of `train`'s forks that run past it (a
  `weather` event each; a fork's `end` holds no driven value); `wtp_cip` and `wtp_regen` (wtp_normal, 104) change to `dust_haze` at step
  12,000 (one `weather` event, `world_wx`, `wind`, `solar`, `visibility` and `dust` after it), as does
  `plant3d-v2.json`'s `train` fork that runs past it (fork 9; its forks carry no snapshot values). Since #315 too,
  `plant3d-v2.json`'s `staff`, `day` and every synthetic item, and `plant3d-realism.json`, are byte for byte main's.
- **What depends on it:** the app lists the same scenarios (by id; none gained `staff`, so none is offered as a crews'
  shift); a save or session snapshot of a run made before is refused as "content has changed" (the content's hash,
  `ui/run_save.gd`), as after any content change, and a session's players must share the content's hash; procedures,
  tours and links name the scenarios by id, unchanged. The app's test of a plant without weather (`test_weather.gd`)
  now makes such a scenario (cold_iron without `world`) instead of starting cold_iron. cold_iron is the app's default
  scenario, so a plain launch, the step bench's loads (`app/step_bench.gd`: the train as built and RE1's shapes
  without `--engine` now both carry the built weather's seven values, and print its `WEATHER` line) and a phone walk
  started in it would run summer's `hot` weather (a little dust and haze, a 12 km view) where earlier ones ran none.
  **So measured runs pin clear weather** (the user, 2026-11-03; MILESTONES' measurement rules): a walk or shot (`walk=…`, `shot=…`,
  `phone/frames.sh`, which writes `weather=clear` into walk.txt) and the step bench (`step=bench`,
  `sim/tests/bench_realism.gd`; its `STEP … weather=` field) run `weather=clear` unless they name another kind
  (`app/main.gd` `measured_weather`; not with `mp=`, where the host's weather rules); the step bench's `--engine`
  loads keep their own seeded weather (their hourly draws are what they measure: the built and plain loads' `WEATHER`
  lines time the fixed kind's step, so §11's 0.02 ms for a draw an hour is judged on the `--engine` load). The phone's
  view shots (`shot=`, `phone/shots.sh`, a GPU time per view) are measurements too and pin clear the same way.
  Free play keeps the season's weather.
  Figures measured before compare with these clear-weather runs (§5.5 measured the weather's own cost).

### 5.7 As built for milestone WX2 (2026-11-08: the weather in the model)

- **Where:** `tools/plant3d/train_wx.py` (every table, value, fault, work and the procedure), hooked into
  `train_model.py` (gt1, ct), `train_weather.py` (the air's tables), `train_ageing.py` (the fans' ice and readings, the
  ages), `train_content.py`, `train_staff.py` and `train_screens.py`; `tools/plant3d/staff_layout.json` gained the
  excitation cabinet's work place (measured on the built plant's mesh, nothing else moved). The filter house stands
  20 m up with no way onto it in the plant yet (its nearest walkable point is 18 m off, beyond the 8 m reach): its
  works are done from the GT's work place until a stair or platform is built.
  Tests: `tests/test_plant3d_wx.py`, the forks `wx_*` of `plant3d-v1.json` (checked as every fork by
  `tests/test_plant3d.py`, replayed by the GDScript engine). No engine change: every piece is a node kind, fault,
  work or machine that both engines had.
- **The air:** weather.json drives `ambient_t` and `ambient_wb` (lag 60 clock minutes each), appended after WX3's
  seven values so that each keeps its place; a table per kind (summer's `hot` day 34 °C at 06:00 to 47 °C at 15:00
  with a wet bulb of 24–25 °C, matching the cold start's 35/25 at its start; `cold_clear` −3 °C at dawn, the only kind
  below 0). The wet bulb is at or below the dry bulb at every hour of every kind, and both lag alike.
- **The gas turbine** ([GER3567], [GER3620]): what the day gives, `gt1_cap` = 250 MW × the ambient factor (1 at 35 °C,
  FIRST-TRAIN's rating; 0.55 % of the ISO output a kelvin) × the inlet pressure drop's (1.42 % a 10 mbar) × the
  compressor fouling's; the load is the least of the setpoint, the HRSG runback, the capability and the filters'
  runback. The setpoint's top stays 250 MW (the generator's and the transformer's rating), so a cool day shows as a
  lower heat rate and margin, a hot one as less output. **Base load** (`gt1_at_base`, which the cold start's and the
  hot restart's `gt_load` steps wait for) is 249 MW or, when the day gives less, its capability less 1 MW. The **load
  fraction** that drives the exhaust's flow and temperature and the HRSG's sliding pressure is of that base load (at base
  load the machine fires at its limit whatever the air; its lost output is mostly the compressor's lighter air, the
  exhaust's heat changes little), so the HRSG and the steam turbine see base load as before; the fuel demand still
  follows the megawatts (about 0.92 of full at 225 MW, as the output and heat rate give). The **heat rate**
  (`gt1_hr`, on the GT screen): 9,750 kJ/kWh at base and 35 °C × ambient, part load, fouling and pressure drop
  factors.
- **The inlet filters:** a cake (kg, the dust caught: `dust` × the air's flow) that pulse cleaning removes on demand
  at 6.5 mbar, and a residue (2 % of what is caught) that only new cartridges remove; the pressure drop goes with the
  flow's square (2.5 mbar clean at full flow). Alarm at 9 mbar, runback to 150 MW at 11 mbar (each after 30 s, as a
  filter house's switches wait: a clock jump's night of dust lands in one step, and the next step's pulse cleans it
  before either comes; a jump also counts a night's strikes as one), cleared below 7. Both
  follow the dust hour for hour, not the training rate (it compresses the calendar between storms, not a storm); the
  scenario's age gives the residue of the months before. A trainer's fault stops the pulse cleaning (`gt1_pulse`,
  repaired by the trainer: a work would isolate the pulse air at the filter house, which has no work place yet, and
  an isolation on the GT's own code would lock the running GT, its stop and its alarms); `wo_gt1_filters` changes
  the cartridges with the GT stopped (its isolation on the GT's code refuses a start meanwhile) and renews both.
- **Compressor fouling:** two wears in equivalent hours of firing (× the training rate), faster in dust (the fine dust
  the filters pass: ×2 at 1.5 mg/m³) and damp air (×1.6 with the wet bulb at the dry bulb): what online washes remove
  levels off near 2.7 % of output; the rest grows to 4 % in 6,000 hours until an offline wash. The washes are the
  machine `gt1_wash` on the GT screen: `wash_online` at load above 150 MW (ten minutes of model time, resets the first
  wear; it stops if the GT leaves the grid or the load falls below 150 MW), `wash_offline` with the start sequence at
  standstill, the rotor at rest on its turning gear and the wheel spaces below 95 °C (half an hour, resets both; a
  start is refused meanwhile, and a start pressed in the same step stops the wash as the rotor is driven up; each
  wash's time starts from 0, also when pressed the step after one ended; `tests/test_plant3d_wx.py` runs it on a fouled compressor). The offline wash is the procedure `gt_wash_offline` from cold iron. **The online
  wash is no procedure:** a procedure starts from its scenario's start, and no scenario starts with the GT loaded; it
  is an op with its permissives and the fork `wx_wash_online`.
- **The cooling tower:** the approach × a factor of the wet bulb (1 at the design 25 °C, 1.6 at 5 °C, 0.85 at 32 °C:
  colder air takes less heat a kelvin, [Perry], [CTI]); ice on the running fans below 2 °C (up to 6 mm/s on their
  probes at −3 °C, building and melting over a clock hour), so a frosty night brings the fans' vibration alarms.
- **Instruments in the weather:** the basin level transmitter's impulse line (no heat tracing) cools with the air
  over a clock hour; below 0 °C the fault `ct_lvl_frozen` (made once) holds the reading (`hold`, §15.4) while the line
  stays below 3 °C, and the makeup's automatic, the screens, the basin alarms and the CW pumps' low-low protection
  read the held value (a frozen transmitter blinds them all; the basin
  level's code moved from the process value to the reading); `wo_ct_lvl_thaw` thaws it and fits tracing. Fan 7's probe
  has a junction box with a poor gland: the rain it takes against a drawn amount (3–30 mm) makes `ct_fan7_ingress`,
  its reading climbing 9 mm/s over two clock hours (20 model minutes), with two hidden causes (water, weight 4; the electronics, weight 1):
  the alarm, and on a running fan (2.5 mm/s of its own) the fan's protection trips it on the false reading;
  `wo_ct_fan7_cy` finds and puts it right and renews the gland's count. **Lightning:** storm seconds between strikes
  near the plant (drawn: 2 minutes to an hour, median 17) counted by the step-up transformer's surge arrester counter
  (`ln_count`, read at the transformer, not on a screen); the drawn strike (the 1st to the 12th) whose surge reaches
  fan 9's vibration loop sends it to full scale (`ct_fan9_surge`): the fan's protection trips it, a nuisance trip;
  `wo_ct_fan9_cy` replaces the transmitter and its surge protector. The fans' protection and alarms read fans 7 and
  9's readings (their codes moved to them); the vibration collector still measures the true vibration, which tells a
  false reading from a real one. The gear whine follows the true vibration, so iced fans whine as a worn gearbox does
  (left as it is: the ice does shake them).
- **Dust in a panel:** the excitation cabinet's air filters (equivalent hours while it excites, × the dust: ×2 at
  1.5 mg/m³) raise its temperature over the air from 4 K to 22 K; the alarm at 55 °C; `wo_gen1_cab` replaces them
  with the excitation off. Outdoor displays fading in the sun is drawn (the app's), left for later.
- **Not in WX2:** the heat on electrical plant (§5.2's derating tables and an electronic room's air conditioning)
  is not in MILESTONES' WX2 row and is left for a later milestone; slippery stairs, stopped outdoor work and the
  sandstorm's PPE are WX4's. **The condenser's fouling,** which AG2 left for WX2 (§2.18), is not built: it follows
  the circulating water's chemistry rather than the weather, so it goes with CH1 (the cooling tower's treatment,
  whose row has "fouling as wear") and OP8 (which finds the loss).
- **The scenarios' first air:** the spring scenarios (`shift_wtp` and the WTP's three) start with their season's
  first kind's air at 06:00 (`clear`: 17/12 °C), not the cold start's summer 35/25 (`train_weather.start_air`).
- **Ages:** `world.age` starts the residue (5.1 kg a month, new cartridges at 150 kg, before the residue alone would
  keep the pulsing on at full flow), the offline fouling (quarterly
  washes), the online fouling (daily washes) and the cabinet's filters (every six months) at their months less their
  renewals: the hot restart two months on, `shift_aged` 30.
- **Staff:** the three faults with works are on the supervisor's generic fault reaction (each asks for its work's
  permit); the five works add 30 tasks (490 of 800).
- **The forks** (base load at the cold start's end, about 17:00 on the summer day, the instructor holding a kind:
  the seeded chain goes on from the instructor's kind at each clock hour, so when an hour's draw moves it the
  instructor sets it again in the next step, `weather_hold` in `ref/make_plant3d_vectors.py`): `wx_sandstorm_pulsed`
  (four clock hours: pulsing holds the drop at 6.5 mbar, no alarm), `wx_sandstorm_no_pulse` (the pulse fault: the
  alarm after 2.2 clock hours, the runback to 150 MW after 2.7), `wx_wash_online`, `wx_wash_offline_refused` (at
  load), `wx_wash_twice` (pressed again the step after: its whole time again), `wx_wash_offline` (from the cold
  start's turning gear step; a start refused during it), `wx_wash_offline_start` (a start in the same step stops it), `wx_cold_night`
  (`cold_clear` held: the line freezes before dawn, ice brings the fans' alarms), `wx_thunderstorm` (fan 7 started
  first; water in its box after 0.7 clock hours, its cause drawn `water`, the false reading trips the running fan
  after 2.4; the strike reaches fan 9's loop after 4.1 hours and trips it).
- **Every earlier run, made again and compared with main's:** every earlier value that the air moves changes (the air
  is no longer a constant 35/25 in any scenario with weather, as §5.1 says; §2's "every earlier value the same"
  cannot hold for what reads `ambient_t` or `ambient_wb`), and with them the step numbers. What stays: in
  `plant3d-v1.json`'s `train` and `hot` and `plant3d-v2.json`'s `train`, every input and every event, in the same
  order, only their step numbers moved from the HRSG warm-up on (the drum warms a little faster; the GT reaches its
  day's base load, 225 MW at 45.7 °C in the cold start and 229 MW at 42.3 °C in the hot restart instead of 250,
  sooner); the steam turbine still ends at 120 MW. Every earlier fork has the same events (the same ones, counted
  alike), except one `weather` event of `st_trip_no_bypass` that its moved steps no longer reach; in eight of the cold
  start's forks that run long after a trip (and `plant3d-v2.json`'s `cond_p2_isolated`) two neighbouring events
  change places, the air having moved one of them by a few steps (a weather change, an alarm's clearing). The WTP's runs (`wtp`, `wtp_cip`,
  `wtp_regen`): every input and event the same, step for step; the snapshots' air and what reads it changed. The
  day and its forks: every input and event the same step for step but the field operators' readings (`read`
  events' numbers: the bearings and stators follow the air), and in `aged_ccw` the bearing's heat alarm 16 steps
  earlier and its clearing 197 steps later (hotter air); the machines gained `gt1_wash`. The digests moved with the
  values. `plant3d-v2.json`'s `staff` and synthetic items, and `plant3d-realism.json`, are byte for byte main's.
- **The step's cost:** 102 values added (gt1 75, ct 27), within §11's 150 for the weather and the wear budget's 67
  left by AG2 for the filters and fouling. On the laptop (`bench_step.gd`, headless, two runs each alternating with
  main's at d62aeb11): the cold start's mean step 231 and 231 µs on main, 247 and 243 µs here, about +0.014 ms;
  model and staff 283 and 285 µs against 297 and 293.
- **The Note 9** (a test-signed release build of this branch at 53afb6e1, `walk=screens probe=1`, 300 s
  from a cool start at 28.1 °C, SAMPLE=1, 2026-11-08; what the milestone draws is the screens' new readouts, so the
  control room's screens in turn): tier lean+vis, 17,942 frames, median 16.7 ms, p95 18.7 ms, max 39.2 ms, none over
  100 ms (the frame rule passes); GPU median 6.7 ms; the model's step 1.80 ms in the app, fast-forward up to 13.9×;
  first frame at 11.3 s. Evidence in `~/kks-work/build/wx2-note9/` on the maintainer's laptop. The app's 87 test
  files passed in the build.

## 6. Documents and discussions

### 6.1 Generic P&IDs

- **Made by the content tools** from the areas and models (`tools/plant3d/pid.py`): every pipe, valve, instrument and
  piece of equipment with its code is already in the content, so the P&IDs are generated and can't disagree with the
  plant. Symbols after ISA-5.1 and ISO 10628 ([ISA51], [ISO10628]); line numbers, sizes and media from the pipes;
  instrument bubbles with their codes; a title block with the generic plant's name and a revision table.
- **Format** `walkdown-plant-drawing` (version 1): sheets of polylines, arcs, filled shapes and text runs in sheet
  millimetres, with hot spots per code. Drawn by the app as one cached 2D mesh per sheet and level of detail, pan and
  pinch zoom, tap a code to open its card or "take me there". Layout is automatic (systems per sheet, flow left to
  right) and checked by the tool (no crossing text, no symbol overlap).
- **Revisions:** an implemented change (§10.2) adds a revision with a cloud round what changed.
- **In Walkdown Plant only** (the user, 2026-11-01): the sheets are not exported for `kks-import` or Walkdown.

#### 6.1.1 DC1's details (settled 2026-11-02, before the code)

Nothing here comes from a real plant's drawings: the sheets are made from the content alone, with the symbols of the
public standards. No new dependency (decision 0073 already chose our own format drawn by the app).

- **The set.** A1 landscape sheets (841 × 594 mm) in an ISO 5457 frame (20 mm filing margin on the left, 10 mm on
  the other sides) with a title block in the bottom right corner after ISO 7200 (the plant's title, the sheet's
  title, its number `WDP-PID-NNN`, revision, sheet n of m, "generated from the content", "not to scale"). Sheet 001
  is the **legend**: every symbol used, the line types, the ISA letters and how a KKS code reads. Then a sheet per
  process area or group of systems, as the tool lists them: gas turbine 1; HRSG 1; the steam turbine and condenser;
  circulating water and the cooling tower; the auxiliaries; the raw water intake; the water treatment plant in three
  (pretreatment and filtered water; reverse osmosis and demineralisation; chemicals, sludge and waste water).
- **What is drawn.** Every equipment item, inline valve and instrument, equipment-mounted instrument and pipe of those
  areas, except what a P&ID does not show by ISO 10628 practice: electrical equipment (breakers, transformers,
  switchgear, excitation cabinets, the static frequency converter), control desks, and lifting gear (hoists, the
  crane, the lift and its gates and calls). Those keep their cards, without a drawing. The tool checks that every
  other code of the model has exactly one **home** hot spot (the place the card's Drawing button opens).
- **Symbols** after ISO 10628-2 (equipment, valves) and ISA-5.1 (instruments), drawn by functions of the tool, one per
  kit part kind (a test fails for a shown part kind without one). Instruments: a field-mounted bubble (no bar), with
  the first letter from the code's measurement letters (CP P, CT T, CL L, CF F, CS S, CY V, CG Z, CB B, CQ A, CW W)
  and the succeeding letters from the part (transmitter T, element E, gauge I, glass G, analyser IT, test point P),
  and the whole KKS code under the letters: a stadium (two half circles joined), since a KKS code is longer than
  ISA's loop number. Drawn uppercase in a single-stroke lettering of our own after ISO 3098 type B (monospace;
  2.5 mm for tags, 3.5 for equipment names, 5 and 7 for titles).
- **Lines.** Process 0.5 mm, DN 300 and over 0.7 mm, instrument process connections 0.25 mm solid; a flow arrow on
  each pipe; a pipe's label is its code, `DN` size and medium. Where two pipes cross, the later one is broken.
- **Layout** (automatic, checked). Flow left to right: equipment in columns by the longest path along the pipes
  (from → to; a cycle broken at its pipe whose source comes later in code order); families (codes differing only in
  their last digits, same part) stacked; equipment with no pipe in rows below. Instruments in a grid above their
  equipment. Pipes routed orthogonally on a 2.5 mm grid round symbols and text (A*, with costs for bends and
  crossings); inline items in their `at` order on the pipe's straight runs; pipe-to-pipe ends as tees; an open end
  ends in an arrow with its medium's name; an end on another sheet in an off-sheet connector (an arrow pentagon)
  naming that sheet and the code at the far end, which the viewer opens when tapped. The tool fails the content check
  if two symbols overlap, a text overlaps another text, a symbol or a line, a code has no home or two, or a character
  is outside the lettering; its output is the same on every run (tested).
- **Format** `walkdown-plant-drawing` version 1, a file per sheet, made by `tools/plant3d/pid.py` at every build of
  the app into `apps/plant3d/built/drawings/` (a view of the content, never committed: the reference validator's
  file list stays the plant format's), and an index `index.json` (`walkdown-plant-drawings`: the sheets in order, each code's home sheet, and the lettering's
  strokes). A sheet holds, in sheet millimetres with y down: `lines` (`[width, dash, [x, y, …]]`, dash 0 for a solid
  line), `circles` (`[width, x, y, r]`), `fills` (closed polygons), `texts` (`[x, y, height, angle, align,
  text]`), `spots` (`[code, x0, y0, x1, y1, home]`), `links` (`[sheet, code, x0, y0, x1, y1]`: the off-sheet
  connectors), `revisions` (`[rev, text]`, the table) and `clouds` (`[rev, x0, y0, x1, y1]`).
- **Revisions.** The shipped sheets are revision 0 ("first issue, generated from the content"). The tool's `revise`
  makes a later revision from changed content with the same generator, every equipment block kept where the
  revision before had it (only what changed moves; a sheet where that no longer fits is laid out afresh): a row in
  the table, and a cloud round every hot spot that is new, gone or moved. DC1 builds and tests that on a synthetic change; EN2's change objects (§10.2) use it.
- **The viewer** (`ui/drawing_view.gd`): full screen, as the control room's screens, with the 3D view off
  (`disable_3d`). A sheet list with Previous and Next above the sheet; drag, the arrows, the D-pad or the left stick
  pan, pinch, the wheel, the triggers and + and − zoom;
  a tap on a hot spot opens the card beside the sheet, a tap on a connector the other sheet at that code; the card's
  **Drawing** button opens the code's home sheet with the code centred and outlined. Opened from the bar
  ("Drawings") and from cards. Levels of detail: three canvas items per sheet, each recorded once when first needed
  (far: one-pixel lines, text of 5 mm and over; middle: one-pixel lines and all text; near: line widths in
  millimetres), the lettering expanded into their line lists; panning and zooming only change their transform.
  A walk option `walk=drawings` opens each sheet in turn and pans and zooms it, for the Note 9's measurement.
- **Budgets** (§11): a sheet opens in ≤ 300 ms on the Note 9, ≤ 40 MB more with the sheets open, the frame rules
  while panning and zooming; DC1's share of the programme's 15 MB of package measured.

#### 6.1.2 As built for milestone DC1 (2026-11-02)

- **The set:** ten sheets (the legend, GT 1, HRSG 1, the steam turbine, CW and the cooling tower, the auxiliaries, the
  intake, three for the WTP), every drawn code once at home; about 250 KB of JSON made in 2–5 s at every build. The
  tool's checks work on the exact geometry: symbols apart; texts clear of other texts and of other owners' lines,
  symbols, circles and filled shapes (and of their own pipe); no line through another owner's symbol (a pipe through
  its own inline items, and a line ending on a symbol, are joints); no two owners' lines along each other; a flow
  arrow on every pipe. A sheet that fails is laid out again with other spacings before the build fails.
- **Layout as built** adds to §6.1.1: an open end whose other end is on a symbol ends just beside it (arrow and
  medium's name) instead of at the margin; each pipe end keeps a straight approach as long as its inline items need,
  reserved before any pipe is routed; a label that fits nowhere on its pipe goes to the nearest free place with a
  leader; a symbol with several pipes on one side is drawn tall enough for them 5 mm apart (round ones keep their size).
- **The viewer as built:** the levels switch at 2.6 and 6 px/mm (below 2.6 the 2.5 mm text is under 6.5 px); at
  most three sheets kept drawn. Measured: the laptop (Iris Xe) median frame 4.1 ms, a level made in ≤ 6.1 ms; the
  Note 9 (`walk=drawings`, 200 s, every sheet panned and zoomed from the whole sheet to 10 px/mm): median 16.7 ms,
  p95 19.2 ms, longest 39.6 ms, none over 100 ms; the screen showed 98.8 % of frames at 60 fps and 99.97 % at
  ≥ 30 fps (the three long gaps it saw are the app's start, before the walk); a sheet's first level ready in ≤ 3.2 ms
  and any level made in ≤ 20.8 ms (budget 300 ms); peak PSS 1,036 MB. Package: +84 KB compressed for the sheets and
  about 19 KB for the viewer's scripts, of the programme's 15 MB (the APK 143.4 MB of 250).
- **Not in DC1:** revisions made by change objects (EN2 calls `revise`); manuals (DC2).

### 6.2 Equipment manuals

- **Format** `walkdown-plant-manual`: COURSES.md's blocks (paragraphs, lists, tables, callouts, figures) per part
  kind, in our own words: description and specifications (from the kit's parameters), installation, commissioning,
  operation, maintenance intervals, **troubleshooting table** (symptom, cause, remedy: the same cause ids as §2.6),
  spare parts list (from the component tree, with part numbers of the generic catalogue, §7.2), safety notes.
  Figures: the Workshop's exploded and cut views rendered at build time.
- Each manual names the public manuals it follows ([R3051] for the transmitter, [FCVH] and [DVC] for control valves
  and positioners, [API610] and a pump maker's IOM for pumps, [SKF] for bearings, [IEEE43] for motors' insulation).
  No text is copied.
- Read in the app from the card, the work order and the job's steps (a link to a section).

#### 6.2.1 DC2's details (settled 2026-11-08, before the code)

The manuals are generic: written for the generic plant's kit parts, in our own words, from public knowledge, each
naming the manufacturers' public manuals and standards it follows for its structure and facts. No manufacturer's
text, no real plant's documents and no photographs are used. They are read in Walkdown Plant only (the user,
2026-11-08), as the P&IDs are. No new dependency (decision 0073: no PDF renderer in Godot, our own formats drawn by
the app).

- **The set** (the parts the trainee works on first): WDP-MAN-001 the pressure transmitter (`pressure_transmitter`:
  calibration, HART, troubleshooting tables), 002 the control valve and its positioner (`valve_control`), 003 manual
  and check valves (`valve_gate`, `valve_globe`, `valve_ball`, `valve_butterfly`, `valve_check`), 004 centrifugal
  pumps (`pump_horizontal`, `pump_vertical`), 005 the steam turbine (`steam_turbine`, an overview) and 006 the gas
  turbine (`gas_turbine`, an overview). A manual covers one or more part kinds; a kind has at most one manual.
- **Where:** each manual's text is a source file `tools/plant3d/manual_texts/<id>.py` (blocks written with a small inline
  markup that the generator turns into COURSES.md runs); the generator `tools/plant3d/manuals.py` adds what comes
  from the content and writes `apps/plant3d/built/manuals/` at every build (`build.sh`, after the P&IDs): a view of
  the content, never committed, as the drawings are.
- **What the generator adds from the content:** the specifications' kit parameters (each parameter of the manual's
  kinds with its range and default, from `kit.json`); every code of those kinds in the plant with its own
  parameters (the "this unit" table the reader shows when the manual is opened from that code's card); the spare
  parts list from the Workshop tree where the kind has one (every component and fastener group, with its material),
  after the manual's own consumables; the figures (below); and the reverse links (which section a work view action
  or a Workshop step opens).
- **Part numbers** (the generic catalogue WM2 takes over, §7.2): `WDP-` + the manual's short code (PT, CV, MV, CP,
  ST, GT) + `-` + the component or consumable id in capitals, `_` as `-` (`WDP-PT-SENSOR-MODULE`). In a manual of
  several kinds a Workshop tree's parts carry the kind's tag first (pumps H and V; valves GA, GL, BA, BF, CH:
  `WDP-CP-H-IMPELLER`), since the kinds' trees share component ids; a consumable whose id a tree also has gives way
  to the tree's row.
- **Format** `walkdown-plant-manual` version 1, a file per manual: `id`, `number`, `title`, `short`, `kinds`,
  `sources` (`[{id, cite, url?}]`), `figures` (`[{id, kind, view, caption, file, w, h}]`) and `sections`
  (`[{id, title, blocks, src}]`). Blocks are COURSES.md §4's `h` (level 3), `p`, `ul`, `ol`, `table`, `callout`
  (kinds `warning`, `caution`, `note`) and `figure`, plus two of the manual's own: `{"trouble": [{"symptom", "cause",
  "remedy", "id"?}]}` (the troubleshooting table; `id` is a §2.6 cause id of a fault on equipment of the manual's
  kinds, and must exist in the content when given) and `{"unit": true}` (the opened code's own parameters). Runs are
  COURSES.md §3's (`b`, `i`, `small`, `num`, `link`); a link's target is `{"section"}`, `{"manual", "section"?}`,
  `{"kks"}`, `{"work": action}` (an action of the kind's service file, §2.16) or `{"workshop": kind, "place":
  component}` (the guided step that places that component, WORKSHOP.md §4.6). `src` lists the ids of the sources a
  section follows. The index `index.json` (`walkdown-plant-manuals` version 1): the manuals in order, each kind's
  manual, each code's unit table, and the reverse links `work` (`"<part>:<action>"` → `[manual, section]`) and
  `workshop` (`"<kind>:<component>"` → `[manual, section]`).
- **The generator's checks** (the build fails): every required section is there (description, specifications,
  installation, commissioning, operation, maintenance, troubleshooting, parts, safety); every link resolves; every
  troubleshooting `id` exists; every cited source is listed and every listed source cited; no text is empty; the
  output is the same on every run (tested).
- **Figures** (§6.2: the Workshop's exploded and cut views rendered at build time): for every kind of a manual with a
  Workshop scene, an exploded view (the take-apart slider at 1) and a cut view (the kind's cutaway planes). The
  build runs headless (CI, and every build but a release), where Godot has no rendering device, so the figures are
  drawn by our own small software renderer at build time (`builder/manual_figures.gd`: the built Workshop scene's
  triangles, a depth buffer, flat shading by the plant's material colours, the cut faces in one colour, outlines
  where the depth or the component changes), the same picture on every build, written as lossless WebP. A kind
  whose Workshop scene comes later (the gas turbine) gets its figures with it, without a change here.
- **The reader** (`ui/manual_view.gd`, `ui/manuals.gd`): full screen on a canvas layer above the Workshop's, with the
  3D view under it off while it shows (as the drawings); a contents list beside the page, Back after following a
  link, Close. Opened from the card ("Manual", with the opened code's unit table), from the work view ("Manual", at
  the section the picked component's actions link to, else the troubleshooting section) and from the Workshop's top
  bar ("Manual", at the section the next guided step's component links to, else the start). A `work` link opens the
  work view at that code when the trainee can work on it there (otherwise it says why: the work view's own
  sentence); a `workshop` link opens the Workshop on that kind with the guided disassembly at that step; a `kks`
  link the code's card.
- **Budgets** (§11): a manual opens in ≤ 300 ms on the Note 9 (its JSON read when first opened, a figure decoded when
  first shown); ≤ 40 MB more with a manual open; the package growth measured and reported against the 250 MB APK.

#### 6.2.2 As built for milestone DC2 (2026-11-08)

- **The set:** the six manuals of §6.2.1, 97 KB of JSON (the index 20 KB: 120 codes' own data, the reverse links of
  10 work view actions and 22 Workshop steps), made in under a second at every build; four figures (the transmitter's
  and the steam turbine's exploded and cut views, 960 × 600, 164 KB of lossless WebP) drawn in 15–23 s on the laptop,
  the same bytes on every run (checked). The gas turbine's figures and Workshop links wait for its Workshop scene;
  the pumps' and valves' for K6's kinds. The transmitter's troubleshooting table carries both of the content's
  causes for it (`drift`, `loose`); HW3's three further causes get their ids when they exist.
- **As built beyond §6.2.1:** the parts list puts the Workshop tree first, then the manual's consumables; a manual
  names the components that come with a sealed one (`comes_with`), and the app's test checks that list against the
  built tree (the steam turbine's thrust collar comes with its rotor). A reverse link opens the section that links
  the most others of its kind (the field procedure for the work view's actions). A Workshop link picks the step's
  component and shows the step's words in the Workshop (it does not take the machine apart up to that step). The
  section's sources are listed at its end ("this section follows, in our own words"). A `num` keeps its spaces
  unbroken. Escape and gamepad B go Back, then close; Start closes; the left stick and Page Up/Down scroll, A presses
  the focused button. While the reader shows, the plant's keys (the map, the panels, the clock), the Workshop's keys
  and camera and the work view's camera wait; the button that opened it keeps no focus; the decoded figures are
  dropped when it closes. Every manual lists figures for all its kinds: those of a kind without a Workshop scene (or
  a cut view of a kind without cutaway planes) are left out, with their blocks, until it has one (a test gives every
  kind a tree and checks the set still makes). The figures carry their camera's `yaw` and `pitch`; the index lists
  them (`figures`) for the renderer. A page's time is measured to its first frame (its text laid out then).
- **Tests:** `tests/test_plant3d_manuals.py` (the set, the same output twice and in another process, links and
  reverse links, causes, units and part numbers, figures, generic words; the checks refuse a broken link of each kind,
  an unknown cause or one of another kind, a missing section, an unlisted or uncited source, bad markup) and
  `apps/plant3d/tests/test_ui_manuals.gd` (the set and its figures, the card's Manual with the unit's data, Next,
  links and Back, the troubleshooting table, the 3D view off and given back, the Workshop's Manual with its view
  paused, Escape, a Workshop link from the Workshop and from the plant, a work link without a role, the work view's
  Manual and a work link picking its part, the parts lists against the built trees).
- **On the laptop** (Iris Xe, `tests/manual_shots.gd`): a page built in 21–65 ms (the transmitter's description with
  its two figures decoded the longest).

### 6.3 Discussions

- **Format** `walkdown-plant-discussion`: a topic tied to a work or a decision, two or three participants by role
  (a maintenance supervisor and the maintenance manager, an I&C engineer and the shift supervisor), each **position**
  with its claims and **evidence** (a manual's section, a standard, a reading or trend of the run, an event), turns of
  lines, and **points where the trainee may speak**: options of their own (support one side with evidence, ask for
  a reading, propose a third way). An **agreement** is reached when its conditions hold (the evidence each side asks
  for has been put; the trainee's picks), and it names the outcome: which task, work or plan follows.
- **Engine:** a new task step `{"discuss": id}` that holds the participants at a `meet` (§16.6). When it starts, if
  no slot's person is a participant, every point takes its `default` and the discussion ends after its clock minutes:
  a discussion between NPCs ends the same way every time. Otherwise each point waits for a `pick` from a slot whose
  person is a participant (the first in the commit's order counts; others' are refused, `state`), at most the point's
  clock minutes, then takes its `default`. All of it is state, so every player agrees. The outcome runs as `choose` does (its task in place of the
  rest). Lines are shown in the meeting and the radio log; no voice.
- **First discussions** (each with its public sources):
  - run a vibrating pump to the weekend's planned stop with extra monitoring, or stop it now ([ISO20816-3] zones,
    the P-F interval);
  - calibrate the transmitter in place or take it to the bench ([R3051]);
  - repack a leaking valve under pressure or isolate it ([FCVH]; the site's rule wins: isolate);
  - restart the steam turbine after a trip before the cause is known, or investigate first ([DOE-RCA]);
  - change an alarm's limit now or through a change ([ISA182], [MOC]).

#### 6.3.1 DC3's details (settled 2026-11-08, before the code)

§6.3 leaves these open; settled here. What the engine does is in both engines bit for bit, behind the plant's
`discussions.json` (without it nothing changes: every earlier item stays byte for byte); what is drawn is the app's,
pinned by app tests. NPC speech is text only (the user, 2026-11-01).

**What real sites do** (public sources, §14): a maintenance supervisor and the maintenance manager, or the I&C
engineer and the shift supervisor, often differ on a job's method, order or isolation; they settle it at a short
meeting by putting evidence (a reading or trend, the manufacturer's manual, a standard, the site's rules), and the
agreed method is what the permit and the work order then carry ([HSG250] for the permit's method and isolations,
[ISO20816-3] and [Moubray] for running a machine on while it is watched, [R3051] for in-place against bench
calibration, [FCVH] for packing, [DOE-RCA] for finding a trip's cause before a restart, [ISA182] and [MOC] for an
alarm limit's change).

- **The file, `discussions.json`** (format `walkdown-plant-discussion`, version 1; a plant file beside `hse.json`,
  only in a version 2 plant with `staff.json`, `unknown_key` and `bad_ref` otherwise): `discussions`, 1–64 of:
  - `id` (an identifier of at most 24 characters, unique), `title` (1–120 characters), `topic` (optional: the work
    it is about, a work of the model, `bad_ref` otherwise);
  - `room` (a room of staff.json) and `roles`: 2–3 different roles of staff.json; the first is the **lead** (the
    one whose task carries the step that runs it), the others **join**;
  - `evidence`: 1–16 `{"id", "kind", "text", …}`: `kind` `manual` (`manual`, `section`: a section of a DC2 manual,
    checked by the manuals' generator and its test, not the engine), `standard` (`cite`: a §14 key), `reading`
    (`code`: a code of the model, `value`: a model value or binding the engine reads as true or false, as `wait`'s
    `until` does) or `rule` (the site's own rule, `text` alone); `text` 1–200 characters;
  - `positions`: one per role, `{"role", "claim", "evidence": [ids]}` (the claim 1–200 characters);
  - `turns`: 1–16 opening lines `{"role", "text"}`, said when it starts;
  - `points`: 1–8 `{"id", "role"?, "minutes", "options", "default"}`: `minutes` 1–30 clock minutes; `options` 2–4
    `{"id", "text", "side"?, "evidence"?: [ids], "lines": [{"role", "text"}]}` (`side` a role of the discussion: the
    position the option supports; `lines` 1–4, said when it is taken; the role `"$"` is whoever picked, the default's
    taker being the point's `role`, else the lead); `default` an option id;
  - `minutes`: 1–120, the clock minutes it takes between NPCs;
  - `agreements`: 1–8 `{"when": [terms], "outcome": {"task"?, "text"}, "lines": [{"role", "text"}]}`: a term is
    `{"point", "option"}` (that option was taken) or `{"value", "is"}` (a reading true or false when it ends); the
    first whose terms all hold is reached; the last has no terms (`bad_ref` otherwise). The outcome's `task` (a task
    of staff.json, not one that reaches the lead's own task through `choose`, `call` or another outcome, `bad_ref`)
    runs in place of the rest of the lead's task, as `choose` does; without one the lead's task goes on.
  Ids are identifiers of at most 24 characters, unique in their list; `bad_ref` for a role, room, evidence, option
  or task that isn't there, `bad_number` for numbers out of range.
- **The step `{"discuss": id}`** (§16.6; `bad_ref` for an unknown discussion, `unknown_key` without
  discussions.json). The validator checks that the task's roles (those who can get it) are all the discussion's
  roles, so the step is either a lead's or a joiner's for everyone who runs it.
  - **The lead's step** is a `meet` (§16.6) in the discussion's room with the other roles: the first free seat,
    waiting for a called person of each joining role in the room (at most 15 clock minutes). A **called** person is
    one on duty with a task at a `discuss` step of this id, current or queued (the joiner's step: their task was given
    to them, by a `call`, a routine's slot or a reaction); another person of the role who happens to be in the room is a
    bystander and takes no part (the user, 2026-11-09). While another discussion of the same id is live the step
    waits. When met, the discussion **starts**: its participants are the lead and, for each joining role, the first
    called person of that role in the room in person order; event
    `["discussion", id, "start", lead, [participants], mode]`. `mode` is `npc` when no slot's person is a
    participant, else `open` (decided at the start, and kept).
  - **Mode `npc`:** after `minutes` clock minutes every point takes its default (events `["point", id, point, option,
    null]` in point order), then the agreement is found.
  - **Mode `open`:** the points come in order; each waits at most its `minutes` for a pick, then takes its default
    (`null` as the taker); a pick takes it at once (the taker's id in the event). After the last point the agreement
    is found at once.
  - **The end:** the first agreement whose terms hold (readings as the model's previous step left them); event
    `["discussion", id, "agreed", agreement index, task or null]`; the lead's step then ends as `choose` does (the
    outcome's task) or is done. A joiner's step is done when the discussion it took part in ends, or when it has
    waited 15 clock minutes in the room and no discussion of that id has started since it arrived.
  - The discussion goes on only in its lead's turns: while the lead is paused (a player taking the lead over, a
    task held for the next duty) it waits (the content makes these tasks not interruptible). A participant joiner
    waits through a pause for at most 15 clock minutes in a row, like the other joiner waits, then its step is done
    (the user, 2026-11-09); the discussion stays live for the lead's return, without them.
- **The input `[n, "discuss", id, point, option]`** (step 1, in the order the inputs were made, before any person's
  turn): `unknown` for ids not in the file; `authority` when the slot's person is not a participant of the live
  discussion; `state` when no discussion of that id is live in mode `open`, the point is not the current one, or it
  was already taken (the first pick in the commit's order counts); else `done`, and the point is taken. Event
  `["discuss", person, id, point, option, "done"|"refused", reasons]`. All of it is state, so every player agrees.
- **State:** per discussion id the live or last instance: its count, lead, participants, mode, start step, current
  point, the step it began, the options taken and by whom, ended or not. It is in the state digest (§17.14) and the
  saved run, after the earlier parts, only with discussions.json.
- **The first five** (the first train; each tied to a job whose method, order, isolation or tools the outcome
  changes, through the existing work, permit and work order machinery):
  1. a CW pump's bearing vibration in zone C: run to the weekend's planned stop with weekly readings, or stop it
     now on the standby pump ([ISO20816-3], [Moubray]);
  2. the condenser pressure transmitter: calibrate in place or at the bench ([R3051], WDP-MAN-001);
  3. a valve's packing leak: tighten under pressure or isolate and repack ([FCVH], WDP-MAN-003; the site's rule
     wins: whatever is argued, the repack is isolated);
  4. the steam turbine after a trip: restart before the cause is known or investigate first ([DOE-RCA],
     WDP-MAN-005);
  5. an alarm's limit that keeps going off: change it now or through a change ([ISA182], [MOC]).
  Each has three roles: the two who differ and the trainee's usual role (an engineer, a technician or the control
  room operator), so a trainee playing it takes part.
- **The app** (text only): a discussion panel while the trainee's person is a participant or in the room (the
  opening lines, each option's lines as points are taken, the agreement's lines and outcome; for a participant in
  mode `open` the current point's options with their evidence, a manual link opening the DC2 reader at that
  section, a reading's value as now shown, and the time left); the lines also go to the radio log. The debrief lists
  each discussion, who took which option and the outcome.

#### 6.3.2 As built for milestone DC3 (reference engine)

The reference engine is `ref/plant3d_discuss.py` (with `ref/plant3d.py` and `ref/plant3d_staff.py`); its vectors are
the realism file's `discuss` part. What §6.3.1 left open, settled the smallest way:
- **The checks beyond §6.3.1:** the room has a door (as a `meet`'s); a `standard`'s `cite` has a §14 key's form
  (`[A-Za-z0-9][A-Za-z0-9.-]{0,23}`, `bad_id`), the key itself checked by the content's test, as a `manual`'s
  `manual` and `section` (identifiers here); a position's `evidence` may be empty; an agreement's `lines` are 1–4 of
  the discussion's roles (no `"$"`), its terms at most 16; a second discussion of an id is `dup_id`; a task running a
  `discuss` step for a role not of the discussion is `authority`; an outcome task is an edge of the "reaches itself"
  check, as `choose`'s tasks are, and runs for the lead's role alone (the discussion's first role, when it may run the
  task) with the task's works: a joiner's step has no outcome, so the joiners' roles need none of its authorities (the
  first reference gave it every role of the task, and refused content whose outcome asks for a permit).
- **The participants** are listed in the discussion's role order; a joining role with nobody called in the room
  after the meeting's 15 minutes is `null` in the event (-1 in the digest), and the discussion starts without it.
  Called: on duty, in the room, and a task current or queued (not held) at a `discuss` step of this id (a trainee's
  joiner task waiting for their acknowledgement counts); the lead's wait for its joiners counts only such people. A participant stays one when it leaves (its step done): a
  trainee's later pick still counts.
- **A pick** in mode `open` takes the point in step 1 (event `["point", id, point, option, taker]` right after the
  input's); the lead's next turn moves to the next point, whose minutes count from that step. In mode `npc` the
  points' events come in point order, all in the step the discussion's minutes end. Lines are not events: the app
  reads them from the file (the opening turns at `start`, an option's lines with its `point`, an agreement's with
  `agreed`).
- **The reasons:** `unknown` alone when the id, the point or the option is not in the file (or not text); else
  `authority` when the slot plays nobody or a live discussion of that id has other participants, and `state` when no
  discussion of that id is live in mode `open`, the point is not the current one, or it is taken (both may be listed).
  The event has no slot, as `jsa`'s.
- **Live** means started, no agreement yet, and the lead still has a task at a step of that discussion (current,
  queued or held): a lead's task abandoned, stopped or skipped by a jump leaves its discussion behind, not live (no
  event; it shows unended in the state) and a later lead's step starts the next one.
- **A joiner** (an NPC) goes to the meeting's first free seat as a `meet` does; a trainee joiner only needs to be in
  the room. Its 15 minutes count from when it first is in the room; a discussion live then, or started since, in
  which it takes part ends its step when it ends; one it is not part of does not stop its 15 minutes. **The lead
  paused:** in its turn a participant joiner whose live discussion's lead is not at the step (the lead's task queued
  or held) notes the step it first saw that (`pz` in the step's state), cleared when it sees the lead at the step
  again; 15 clock minutes after the noted step its step is done. **A lead waiting:** a called joiner whose own 15
  minutes in the room are up waits on while a lead of the discussion is in the room at its step waiting for its
  people (the meeting's 15 minutes running, none of this id live), so it takes part when that wait ends (the first
  train's leads call their joiners at the room's door, and a joiner already near may wait there longer than 15
  minutes for a lead whose other joiner is late). The first train's lead tasks have no `meet` before the
  `discuss` step: that step is the meeting.
- **State** in the staff's part of the run (`StaffRun.disc`), per discussion in file order. **The digest:** at the
  end of the staff's digest list (after the audio part), only with discussions.json: per discussion `[]` before its
  first start, else `[count, lead, participants (PackedInt32, -1 none), mode (0 npc, 1 open), start step, current
  point (the points' count once all are taken), the step the current point began, options taken (PackedInt32, -1
  none), takers (PackedInt32, -1 none or a default), the agreement reached (-1 while unended)]`. **The snapshot:**
  `discussions`, with discussions.json only: `{id: {count, lead, participants, mode, start, point, since, taken:
  [[option, taker or null] or null per point], agreed (null while unended)}}` for each discussion started once.

**In the app** (milestone DC3, after the reference): `sim/discuss.gd` is the GDScript engine's side, bit for bit on
the realism vectors' `discuss` part and the first train's vectors; it reads discussions.json with the staff (only
what the engine leans on: the reference checks every rule), keeps the instances in the engine's `dsc` (one entry per
discussion, `{}` before its first start; saved with the run and checked against the content when one is continued),
and adds the staff digest's part and the snapshot's `discussions`. A session carries the input as three texts. The
app (`ui/discussions.gd`, text only): the crew panel shows the discussion while the trainee's person takes part in a
live one or is in its room (the positions, the opening lines and each option's and agreement's lines as they come;
for a participant in mode `open` the current point's options, each a button, with their evidence: a manual's section
opens in the DC2 reader, a standard by its key, a reading with its value now, a site rule; the clock time the point
ends at and the option that stands then, so the panel is not rebuilt every minute); an ended one stays, with the
agreement and its outcome, while they are in its room, until closed. Every line also goes to the radio log, and the
debrief lists each discussion with who took which option (or the default) and the outcome. The trainee's task line
names a `discuss` step's room and title, with "Take me there".

## 7. Work management

### 7.1 Work orders and job history

- A **notification** (anyone: a finding on a round, an alarm, a trainee's report) becomes a **work order**: planned
  (tasks, crafts, hours, tools, spares, permit type, JSA), scheduled (a day and a crew), in progress (its works and
  permits), complete (findings, failure code after [ISO14224]: failure mode, cause, action), closed by the supervisor.
- **Engine:** in a model with work orders the limit of 128 works rises to 512 (renewals, commissioning, outage
  packages and changes' implementations are works written in advance; a notification is matched to its work by the
  finding's code and kind). Works (§15.2) gain `wo` states as model values (`<work>_wo`: 1 notified … 6 closed) moved by inputs
  `[n, "wo", work, action, person, data]` with authorities as permits have; completion data are ids from lists (no
  free text in the engine but a short comment, as `remove_lock`'s reason).
- **History:** each piece of equipment has a generated generic history (past work orders made by the content tool from
  its wear items and the plant's age) and the run's own. Saved runs keep it; a new run starts from content.

### 7.2 Spare parts and the stores

- **Catalogue** (`walkdown-plant-stores`): parts with generic part numbers made from the component trees and manuals,
  stock per part, minimum and reorder levels, lead time in clock days, the store's places.
- **Engine:** stock counts as engine-kept values; inputs `[n, "issue", part, qty, work, person]` at the store's counter
  (the storekeeper's role or a self-service store), `[n, "order", part, qty, person]`; deliveries arrive at a clock
  time (event). A **wrong part** is a lesson, never a random trick: parts that look alike (two transmitters of
  different ranges, bearings of one bore and different clearance) are in the catalogue, the trainee picks the part
  number, and the fitting action's permissive checks it against the nameplate ("the range code on the new
  transmitter's plate is not the one on the data sheet"). The storekeeper NPC issues what is written on the
  request.
- Waiting days: a job held for a part sits in the backlog; the trainee may jump days: `[n, "jump", "HH:MM", days]`
  goes to that clock time `days` days after its next occurrence (0 to 30), under §17.6's rules as amended in §7.4.
  Wear ages across it (§2.2).

### 7.3 Shift handover and logbooks

- **Logbooks** per post (control room, field, electrical, WTP, maintenance): entries as inputs `[n, "log", book, kind,
  refs, text]` (kind: event, equipment status, instruction, permit, abnormal; refs: codes, works, alarms; text up to 500
  characters). NPCs write entries from their tasks' events.
- **Handover:** the incoming person reads the log and the outgoing person's handover sheet: open permits, isolated
  equipment, shelved and suppressed alarms, equipment out of service, abnormal values, jobs in progress, instructions.
  The engine knows each fact; a trainee who takes over ticks what they were told, a trainee who hands over picks what
  to pass on: input `[n, "handover_check", "given" | "taken", [facts], person]`, facts named by kind and id (`permit`
  and a work, `alarm` and an alarm, `out` and a code). The debrief lists what was missed ("PTW-0012 open with the pump locked out was not handed over").
  Source: [HSG48] on shift handover as a known factor in accidents, [CCPS] guidance.

### 7.4 Planning a major outage

- An **outage plan**: the works of a scheduled outage (from the plant's age and the wear items, an inspection list
  after [GER3620]: combustion and hot gas path inspections as work packages), each with duration, crafts and crew
  sizes, permits and isolations, spares and lead times, cranes, scaffolds. The trainee orders and schedules them on a
  Gantt; the tool shows the critical path and conflicts (two works on one isolation, the crane wanted twice, a
  confined space and hot work in one place).
- **Engine:** the plan is submitted as `[n, "plan", plan id, [[work, role, day, "HH:MM"], …], person]`, which adds
  slots to the people of those roles (as routines' slots, §16.5). The outage then runs with jumps between shifts.
  **Jumps with permits open:** in a scenario with `world`, §17.6's rule becomes: a jump is refused while a permit is
  `issued` or `accepted` and its task is not held for the next duty (§17.10), or while anyone is in a hand action;
  permits requested, approved, isolated, done or returned, and held jobs, don't block, and held jobs' locks stay on
  through the gap (§17.10);
  the debrief gives its length, the hours used, the permits, incidents and what was found late.
- Size: the largest single piece of the programme (§12, WM4).

## 8. HSE in depth

### 8.1 Job safety analysis and toolbox talks

- **JSA** (job safety analysis): before a permit is issued for a work with `"jsa": true`, the acceptor picks the job's
  steps' hazards and controls from a library (`walkdown-plant-hse`: hazards, controls, per job kind). Input `[n, "jsa",
  work, [hazards], [controls], person]`; `issue` is refused (`jsa`) without one. The debrief compares it with the
  work's own list (hazards missed, controls missing). Sources: [OSHA3071], [HSG250].
- **Toolbox talk:** a `meet` of the crew before the work, its topic from the JSA; attendance is recorded; the trainee
  as supervisor gives it by picking the points (checked against the job's hazards).

### 8.2 Confined space, hot work, height

- **Confined space** (works with `permit: "confined"`): the gas test exists (§15.2); now also continuous monitoring
  (the gas detector's values in the model: O₂ 19.5–23.5 %, flammables under 10 % LEL, H₂S and CO under their limits,
  [OSHA146], [L101]), ventilation (a blower's op), an **entry log** (inputs `[n, "enter", work, person]` and
  `"exit"`; the engine keeps the entrants), a **standby person** at the entry place for as long as anyone is inside (an
  unsafe act of kind `standby` otherwise), and a rescue plan picked in the JSA.
- **Hot work** (`permit: "hot"`): combustibles cleared and covered (hand actions), a fire extinguisher at the place
  (a tool), a **fire watch** present during the work and for the time after it that [NFPA51B] requires (an unsafe act
  `fire_watch` if they leave early).
- **Work at height:** the harness clipped (exists in S2's shortcuts), scaffolds with an inspection tag (green: safe;
  red: do not use) as a state of the scaffold, erected and inspected by the contractors' tasks; an unsafe act to use a
  red-tagged scaffold ([WAHR], [HSE-Height]).

### 8.3 Reports and drills

- **Near-miss and incident reports:** the trainee files a report of an unsafe act or event they saw (form: what, where,
  who, immediate cause, picked from lists; input `[n, "report", kind, refs, text]`). HSE NPCs act on reports (a safety
  walk to the place). An incident (an injury in the model: a seeded slip on a wet stair when running, a burn on hot
  work without gloves) is investigated (§10.1 for the method).
- **Fire and emergency drills:** an emergency (a fire alarm in a building, a gas release, a chlorine leak at the
  intake's dosing) by scenario or the instructor; the staff's reactions take everyone to their **muster** place (place
  kind `muster`, §16.2); the headcount compares the muster with who is on site (the engine knows); the emergency
  response team's tasks. Drills are timed and debriefed. Source: [NFPA850], [HSG65].

### 8.4 Heat stress (engine rule)

- **WBGT** outdoors = 0.7 × natural wet bulb + 0.2 × globe + 0.1 × dry bulb ([ISO7243]); the content tool's tables give
  the natural wet bulb and globe temperatures from `ambient_wb`, `ambient_t` and `solar`; indoors the halls' own
  values.
- **Work and rest:** a role's work rate (light, moderate, heavy) and the WBGT give the minutes of work per hour
  ([ACGIH] TLV table); a `work` step outdoors pauses for rest at a shaded rest place when its share is used (an engine
  rule in the staff step, both engines), and the trainee's own work past it is an unsafe act `heat`. Drinking water
  breaks and the buddy system are task steps.
- Heat illness in NPCs is not modelled as a random event; the rule prevents it, and a trainee's breach is debriefed.

### 8.5 Personal audio and the phone (the user, 2026-11-03; milestone HS7)

**The user's request (2026-11-03):** the player's character can listen to music and songs on their own phone; it
affects what they hear of the people around them and of the alarms; if they are caught, they get what a real
combined-cycle plant gives for it.

**What real sites do** (public sources, §14 "For personal audio and the phone"):
- **Why it's banned.** A music player is not hearing protection. Music masks the sounds a worker needs to hear:
  moving equipment, traffic and warning signals ([OSHA-Music]). An alarm must be heard over the noise around it by
  everyone it is for ([OSHA165]). Noise makes warnings harder to hear and people less aware of their surroundings
  ([INDG362]).
- **Where it's banned.** Personal use of devices, listening to music included, is banned in production areas and
  allowed in break rooms and canteens. Headsets are never worn while driving or operating a vehicle or crane
  ([GEH-C25]). Headphones are banned in industrial areas, wherever PPE is required, and near roads; they are allowed
  in dining rooms, break rooms and gyms ([ANAD]). Some sites ban personal headsets anywhere on site
  ([PowerCon]).
- **The phone in hazardous areas.** Anyone entering a hazardous area is told about "contraband items": smoking
  materials, mobile phones, radios and MP3 players ([JSP375]). Equipment in a classified location must be approved
  for it ([OSHA307]). IOGP's life-saving rules forbid phones while driving and ask for full alertness and staying
  out of the line of fire ([IOGP459]).
- **Being caught.** Whoever has stop-work authority stops it, and the violation is documented and disciplined
  ([OR-OSHA], [NFTA]). Discipline is progressive ([Acas]): an informal or verbal warning, then a written warning,
  then a final written warning, then dismissal. A first offence serious enough may go straight to a final written
  warning, and gross negligence can mean dismissal for a first offence. Contractors' site rules add removal from
  the project, temporary or permanent, and re-training of the person, crew or foreman ([PowerCon]).
- **No published rule was found that confiscates the device.** "The supervisor holds it until the end of the shift"
  is this design's way of ending the act at once.

**The rules as modelled.**

| Where | Music (earbuds, headphones) | The phone |
|---|---|---|
| Process and operating areas (staff zones with PPE: halls, yards, the pipe rack, the WTP) | an unsafe act of kind `audio` | allowed (calls, the radio's back-up) |
| Ex zones (classified: the fuel gas station with OP4, the hydrogen areas with HS6; none in the first train yet) | `audio` | an unsafe act of kind `phone`: left at a locker before entering |
| The central control room and the WTP control room (`audio.rooms`: not zones, zones need PPE) | `audio` (the user, 2026-11-03 and 2026-11-07: their operators answer alarms) | allowed |
| Camp, offices, canteen, rest places, the roads (no zone) | allowed | allowed |
| Aboard a vehicle as a passenger (in no zone, §21.4) | allowed | allowed |
| Driving a run (the bus, §21.16) | refused ([GEH-C25], [IOGP459]): the `audio` input refused (`driving`), and taking the driver's seat turns it off | not modelled |

**Answered (the user, 2026-11-03):** personal audio is banned in the central control room too, because its operators
answer alarms; staff.json's `audio.rooms` lists the places beyond the process zones where it is banned, starting with
the control room. And a device taken while the player is off duty is held until the end of their next duty.

**Answered (the user, 2026-11-07):** the engine remembers which locker holds the phone, and it is taken again only
there. A device taken off duty is held until the end of the next duty the player actually works: a duty of their
roster they don't work doesn't give it back. The WTP control room joins `audio.rooms`, beside the central control
room.

**The engine** (both engines bit for bit, behind staff.json's key `audio`; without the key nothing changes. The
synthetic items of `plant3d-v1.json` and `-v2.json` stay byte for byte. The first train's runs carry the key, so they
keep every input, event and earlier value, and their digests and snapshots gain the new parts):
- **`"audio": {"banned": [zones], "ex": [zones], "notice": [min, max], "mask": m, "rooms": [rooms]}`.** `banned`
  (≥ 1) lists the zones where music is an act; `ex` lists the zones where carrying the phone is (each also in
  `banned`). `rooms` (optional, the user, 2026-11-03) lists the rooms (staff.json places' `room`) beyond the zones
  where music is an act too: the first train's control room and the WTP control room (the user, 2026-11-07). A person is in such a room at a place of it, on a way
  whose two ends are in it, or (a player) at the place they last arrived at. The app sends `arrive` within 1.5 m of a
  place, and anywhere inside a banned room's footprint (the plan box round its places, 1 m out) at the room's
  nearest place, so its middle counts too (the adversarial review found the middle of the control room held none). `notice` is how many whole clock
  minutes (0–600) an observer takes to notice. `mask` is the volume (1–100) from which radio calls are missed. With
  the key, the act kinds are `ppe, permit, unsafe, audio, phone`, in that order, for reactions (`on.unsafe`),
  `put_right` and stops.
- **A player's person** has `music` (a volume 0–100, 0 off), `phone` (1 carried, the default; 0 left at a
  locker; 2 held) and, while the phone is left, the locker that holds it (the user, 2026-11-07).
  - Inputs: `[n, "audio", volume]` and `[n, "phone", "leave" | "take"]` (the app sends it at a locker).
    Leaving the phone turns the music off.
  - Events: `["audio", person, volume, "done" | "refused", reasons]` and `["phone", person, what, …]`, with the
    slot last in a session. The reasons are `no_audio` (no key), `held` and `left`; then for `audio` above 0,
    `driving` (the person drives a vehicle's run, §21.16); for `phone`, `left` (`leave` while the phone is in a
    locker already) and `locker` (the place the player last arrived at is not a locker, or, for `take` while the
    phone is left, not the locker that holds it: the user, 2026-11-07; before, any locker would do). A `take` with
    the phone carried changes nothing at any locker. Taking the driver's
    seat for a run turns a player's music off: `["audio", person, 0, "done", ["driving"]]`, the slot last in a
    session.
  - In free mode the inputs do nothing. An NPC plays no music (a person released becomes an NPC with the music
    off).
- **The acts.**
  - `audio`: a player's person with the music on in a `banned` zone.
  - `phone`: a player's person carrying the phone in an `ex` zone.
  - Both start and end as every act does (§16.7), and the detail is the zone.
- **Noticing** (seen reactions, §16.7). For music and phone acts, `seen` adds a delay:
  - **By sight.** Each person of the reaction's roles on duty and sharing a zone with the act draws, when they
    first share it, the whole clock minutes they will take to notice. The draw is uniform in `notice` (min +
    ⌊r·(max − min + 1)/2²⁴⌋), from their own stream (§2.1: purpose `audio` 0x41554449, their id). Leaving the
    zone forgets the draw; meeting the act again draws anew. The first (role order, then index) whose time has
    come notices, and is given the reaction's task. Earbuds are small: a hard hat is seen at once, a bud is not.
  - **By a missed call.** A message to the player's person or role (§16.6 `say`) while the music is at `mask` or
    louder is not heard: event `["missed", person, message, from]`. So is a radio call of the player's role (a task
    called, §16.6 `call`, an NPC's or a player's): `["missed", person, task, from, "call"]`, after the call's event. A call
    and a message from the same caller in one step (an alarm's call of the field operators and its word to them) are
    one exchange on the radio: missed once, by the first of them. If an `audio` act is going on, the caller
    reports them not answering: the act's seen reactions go at once to the first person of their roles on duty,
    wherever they are. The `stop` step walks them to the player (§16.6). This is how colleagues give it away.
  - Everything is from the world's seed and the inputs, so every player of a session sees the same.
  - In the first train, the shift and maintenance supervisors notice music as the HSE officer does. They gain the
    stop-work authority they hold on real sites, so a player in their roles can now stop any unsafe act.
- **Stopping.** A stop of an `audio` or `phone` act turns the music off and holds the device (`phone` = 2, event
  `["held", person, by]`): the supervisor removes it, so the other kind's act ends too.
  - The kind's `put_right` task follows (music off, phone out of the Ex zone).
  - While the phone is held, `audio` and `phone` inputs are refused (`held`).
  - It comes back when the duty it was taken in ends (event `["returned", person]`). This is judged by the clock, so
    a jump into the next duty also gives it back. Taken off duty, it is held until the end of the next duty they
    actually work (the user, 2026-11-03 and 2026-11-07; at first it came back at once, then at the end of the first
    duty of their roster after the stop). A duty is worked when it begins for them: the `duty on` of step 1, or a
    jump landing inside it. A duty of their roster that passes inside a jump's gap (no `duty` events, §17.6) or while
    they are `absent` was not worked and doesn't return it; with no duty in their roster it is never returned. Until
    the duty begins, the clock it comes back at is 2⁶² (`HELD_NEXT`); then it is the duty's end.
- **The digest** gains a part with the key: music, phone and the missed-call flags per person, the observers'
  times per act, and the streams. A phone left at a locker is 3 + the locker's place index in the phone's list
  (the user, 2026-11-07), so the locker is in the digest without a list of its own. The acts' list per person grows to the five kinds. The snapshot gains `audio`:
  {person: [music, phone]} for anyone not at the default.

**What it does to hearing (the app; not in the vectors).** The masking is a level the app computes from the volume:
- At volume v (0–100), every plant sound is lowered on its bus by up to 30 dB × (v/100)^0.7: the bound machines,
  ambience, footsteps, doors, the alarm horn and the vehicles (the bus gains an engine sound bound to its speed).
  The app has no announcements yet; they will go through the same bus.
- The players' push-to-talk voice (MULTIPLAYER.md §8) goes through the same bus when it is played.
- The radio log shows a missed message as "Missed call from …" without its text.
- A late alarm response and a bus heard too late follow from that. The debrief counts the alarms that went
  active while the music was on, and how long it took before they were acknowledged (by anyone: the events don't
  say who).
- Earbuds are drawn on the avatar of anyone whose music is on (the follow-ups): a kit part on the head bone of A1's
  skinned avatars (white buds with their stems, one mesh in the plant's shader), so the others of a session see them
  near; the posed band far away draws none. The radio log shows a radio call missed as "Missed call from …" too.

**The music.** Our own, made by the sound generator ([§11 of PLANT3D.md], decision 0055) as three short procedural
tracks (a chord progression, a bass line, a drum pattern and a melody from a seeded scale, by fixed rules: no
samples, nothing copyrighted). They are Ogg Vorbis built at build time (32–40 s, 0.73 MB for the three), so with the bus's
engine loop (0.08 MB) the APK grows by about 0.8 MB. CC0 tracks were considered and not used: a CC0 track is only as safe as its uploader's claim
([CC0], [CC-FAQ], [FMA]), and our own synthesis has nobody else's rights in it.

**The consequence ladder** (the debrief and the run's record; nothing more in the engine):
- Counted over the run, from the `held` events of the player's person.
- **First:** work stopped, the device held to the end of the shift, a verbal warning. It is logged as an unsafe-act
  observation, and a toolbox talk on personal audio follows at the next shift start.
- **Second:** a written warning.
- **Third or later:** a final written warning. Referred to the plant manager for removal from site, with the
  player's permit-to-work authorisations (issue, accept) suspended pending review.
- A `phone` act in an Ex zone (an ignition source in a classified area: [JSP375], [Acas]'s "serious enough") starts
  the ladder at the written warning.
- The saved run keeps its events, and the debrief works out the ladder from them again when the run is opened.

**Vectors** (`plant3d-realism.json`, part `audio`): the safety staff (S2's) with `audio`. Its rejects cover every key
and limit, and a reaction or put-right of the new kinds without the key. Its runs cover:
- noticing by sight, with two seeds;
- a missed call reporting the act;
- the device held and returned at the end of the duty;
- the phone left and taken, and acts in an Ex zone;
- the inputs refused without the key, and ignored in free mode.
- after the follow-ups (appended): music in the control room (`rooms`), noticed and stopped there; a device taken off
  duty held to the end of the next duty; music turned off at the wheel and refused while driving; a radio call
  missed, and the phone refused away from a locker. The earlier runs that leave the phone now arrive at a locker
  first, and those with music at the mask gain the missed radio calls.
- after the second follow-ups (the user, 2026-11-07; appended): the phone taken only at the locker holding it
  (refused at another, and left a second time refused); a device taken off duty held through a jump past the
  whole next duty, then to the end of the duty after, which a jump lands inside. Three earlier runs keep their
  events and change only their digests: the phone left at a locker (run 2) and the session (run 6) carry the
  locker while the phone is in it, and the device taken off duty (run 10) is held at 2⁶² until its next duty
  begins.

**Budgets.** The engine's cost is per player and per act (a few comparisons a step; draws only when an observer
meets an act). Music playback is one streamed Vorbis player (no new pipelines, ≤ 2 MB PSS). The package grows by
≈ 0.8 MB, within §11's 15 MB.

### 8.6 HS1's details (settled 2026-11-08, before the code: JSA and toolbox talks)

§8.1 leaves these open; settled here. What the engine does is in both engines bit for bit, behind the plant's
`hse.json` (without it nothing changes: every earlier synthetic item stays byte for byte); what is drawn is the app's,
pinned by app tests.

**What real sites do** (public sources, §14 "For JSAs and toolbox talks"): a job hazard analysis breaks the job into
its steps, names each step's hazards and the controls that answer them, best before the work and with the people who
will do it ([OSHA3071]); a permit to work names the hazards and the precautions, and the issuer makes sure they are
in place before it is issued ([HSG250]); the hazards are identified with the workers, and what is found is
communicated to them ([ISO45001] 5.4, 6.1.2, 7.4; [INDG163]'s five steps). IOGP's life-saving rules ask for a valid
permit, isolations verified before work, staying out of the line of fire and safe lifting ([IOGP459]). The toolbox
talk is where the crew hears it, just before the work, and signs that they did.

- **The library, `hse.json`** (format `walkdown-plant-hse`, version 1; a plant file beside `tools.json`, only in a
  version 2 plant with `staff.json`, `unknown_key` and `bad_ref` otherwise): `controls` (1–200 `{"id", "title"}`),
  `hazards` (1–200 `{"id", "title", "controls"}`: the 1–16 controls that answer it, no repeat) and `jobs` (1–100
  `{"id", "title", "hazards"}`: a job kind and its 1–32 hazards, no repeat). Ids are identifiers of at most 24
  characters, titles 1–120 characters; each item may carry `source` (1–200 characters: the §14 key it comes from).
- **A work's `jsa`** names its job kind (an identifier, `bad_id` otherwise; a job id of hse.json, `bad_ref`
  otherwise, and `bad_ref` without hse.json).
  This replaces §8.1's `"jsa": true`: the job kind is the work's own list, which the debrief compares with, and the
  library keeps it once for every work of that kind. **The work's own list:** the job's hazards in their order, and
  each of them's controls in order, each control once.
- **A new authority `jsa`** (§16.3): makes JSAs and gives toolbox talks. §8.1 says the acceptor picks; on site the
  JSA is the performing side's, made by its supervisor with the crew ([OSHA3071], [HSG250]), so the authority goes
  to the supervisors (maintenance, contractors), the engineers and the HSE officers; the first train's technicians
  accept without it. No discipline check: the first train's maintenance supervisors run every trade's jobs (they
  already give them out).
- **The input `[n, "jsa", work, hazards, controls, person]`** (step 1, §2.7): `unknown` (event `["jsa", work,
  hazards, controls, person, "unknown", []]`, nothing else) when the plant has no hse.json, the work is not a work of
  the model or has no `jsa`, `hazards` is not a list of 1–32 hazard ids without repeats, or `controls` not a list of
  0–64 control ids without repeats (a JSA naming no control is valid, and wrong: the debrief says so). Refused with
  the reasons, in this order: `authority` (§17.1's rule, with `jsa`), `state` (the permit is issued or past it, 4–8:
  a JSA is made before its permit is issued, at none, requested, approved, isolated, closed or cancelled). Otherwise
  the work's JSA is these lists and this person, replacing an earlier one; event `[..., "done", []]`.
- **Its life:** the JSA belongs to the work's next or open permit. A `close` or `cancel` of the permit clears it and
  the talk's attendance (the next permit needs its own); a re-issue after a suspension (§15.3) keeps them.
- **The issue refusal:** `issue` of a work with `jsa` and no JSA is refused `jsa`, after `authority`, `state`,
  `iso_busy` (§2.7).
- **The toolbox talk is an input** `[n, "talk", work, points, person]` (step 1): `unknown` (event `["talk", work,
  points, person, "unknown", [], []]`) as the JSA's, `points` being 1–32 hazard ids without repeats. Refused, in this
  order: `authority` (`jsa`), `state` (the permit is not requested to accepted, 1–5: the talk is before the work is
  done), `jsa` (the work has no JSA: the talk's topic is the JSA). Otherwise **attendance**: the giver, and every other
  person on duty at a place of the room of the giver's place (a room as `meet` finds it, §16.6); at a place of no
  room, at that same place; the giver at no place (walking), the giver alone. They join the work's attendance (a later
  talk adds to it); event `["talk", work, points, person, "done", [], [attendees]]`, the attendees' ids in people
  order. The points are what the giver picked; whether they cover the JSA's hazards and the work's own list is the
  debrief's (§8.1: "checked against the job's hazards"), not a refusal.
- **NPC steps** `{"jsa": work}` and `{"talk": work}` (`"$"` the task's work; optional `else`): the validator checks
  the role has `jsa` (`authority`) and the work has `jsa` (`bad_ref`). An NPC's JSA is the work's own list (it knows
  the job); its talk's points are the job's hazards. Done goes on, anything else fails (to `else`). A player's `jsa` step is
  done while the work's JSA is theirs (made in that step or before it, any lists: theirs to get right); a `talk` step
  by their own talk for that work, done in that step.
- **The digest** gains, with hse.json, per work with `jsa` in model order: whether it has a JSA, its hazards' and
  controls' indices in hse.json, its person's index (−1 for none or free mode), and the attendance's person indices
  in order. The snapshot gains `hse`: `{work: {"jsa": [hazards, controls, person], "talk": [persons]}}` for the works
  with a JSA or attendance, once there is one (so the first train's free-play snapshots stay as they were).
- **The first train** (content, `tools/plant3d/train_hse.py`): a library of the hazards and controls its jobs meet
  (rotating parts, stored electrical energy, pressure and heat left in the line, hot surfaces, work at height,
  lifting, manual handling, chemicals of the water treatment plant, a process trip from an instrument job, noise,
  dust), each from [OSHA3071], [HSG250], [IOGP459] or [INDG163], and a job kind for every work. The permit flow gains
  the JSA and the talk: when a permit is isolated, a maintenance supervisor makes the JSA at the maintenance office and
  asks the shift supervisor to issue it (`jsa_permit`, in place of the reaction that had the shift supervisor issue at
  once: an issue before the JSA would be refused); the technician given the job first calls a maintenance supervisor
  to the workshop for its toolbox talk (`talk_mech`, `talk_elec`, `talk_inst`: a `meet` with the trade,
  then the `talk`) and meets them there, then goes to the job. A permit isolated at night waits for the day's
  supervisors, as its job already did (§17.10's offers made again). **What changes:** the first train's runs that
  follow its staff (v2's `day` and its forks) gain the JSA and talk events, and the NPCs' days move with them (the
  supervisors' walks, the jobs a little later): their events and digests are made again, documented in the PR; no
  synthetic item changes.
- **The debrief** (the app; from the events, so saved runs keep it): per work whose JSA or talk the run holds, the JSA's
  author; the hazards of the work's own list it missed, those it named that the list doesn't, and the controls of the
  list it lacks; each talk's points against the JSA's hazards and the job's, and who attended; and **a job started
  without a toolbox talk** (its `accept` by a person not among the attendees; an accept by nobody, free mode's, is
  not counted) listed with the unsafe acts as an observation, as HS7's are. A session's input is at most 512 bytes
  (MULTIPLAYER.md §3.3): the form refuses a pick longer than that in a session and says so (the whole first-train
  library ticked is about 680 bytes; its jobs' own lists 143–220). A player's own JSA, talk or acceptance is marked as theirs.
- **Vectors** (`plant3d-realism.json`, part `hse`): the safety staff with hse.json and works with `jsa`. Its rejects
  cover every key and limit of hse.json, a work's `jsa` without hse.json or naming no job, and an NPC step without the
  authority or on a work without `jsa`. Its runs: the NPCs' JSA, issue and talk with attendance in a room; the
  trainee's JSA refused (authority, state) and unknown (bad lists), the issue refused `jsa` then made; the talk
  refused (state, jsa), given at a place of no room and walking; the JSA and attendance cleared by a cancel and a new
  request; a session; and (the adversarial review) an NPC's JSA step on a task with no work, unknown as a permit
  step's is.
- **The Note 9** (a test-signed release build of HS1's branch at 575b7ffa, `walk=jsa probe=1`: the maintenance
  supervisor at the maintenance office with the permit form's JSA picker open, the plant at 1×; 300 s from a cool
  start at 29.4 °C, SAMPLE=1, 2026-11-08): tier lean+vis, 11,804 frames, median 25.2 ms, p95 36.2 ms, max 55.5 ms,
  none over 100 ms (the frame rule passes; reclaim in 0.63 % of the samples); 1.03 % of the frames shown below
  30 fps; GPU median 19.6 ms; the model's step 2.0 ms in the app; first frame at 14.5 s. An earlier walk the same
  day (from 28.4 °C) was not judged: the kernel reclaimed in 5 % of its samples, and its one frame over 100 ms fell
  inside that reclaim. Evidence in `~/kks-work/build/hs1-note9/` on the maintainer's laptop. The app's 89 test files
  passed in the build.

## 9. Electrical and mechanical crafts, condition monitoring

### 9.1 Electrical

| Job | What the trainee does | Model and engine | Source |
|---|---|---|---|
| Switching programme | writes (orders from a list) and checks a switching programme for taking a motor feeder or a transformer out, then carries it out with a second person checking each step | switchgear ops with interlocks as permissives; the query `switch_effects(list)` makes the list's ops one per step in a copy of the run, then 100 steps, against a copy without them (as §15.6's `lock_effects`), and says what would trip or lose supply | [HSG253], [IEC61936] |
| Racking an MV breaker | open, rack from service to test to withdrawn, close the earthing switch, lock and tag; arc-flash PPE by the panel's label | breaker position states with the interlocks (racking only open; earthing only withdrawn), PPE zones per panel | [NFPA70E], [IEEE1584] |
| Prove dead | test the voltage detector on a known source, test the circuit, test the detector again | hand actions in order; skipping a step is an unsafe act | [HSG85] |
| Insulation test (megger) | at 500 V or 1 kV, 1-minute and 10-minute readings, the polarization index | a meter whose values come from the winding's insulation wear and the damp (`ambient_rh`, rain); PI under 2 fails | [IEEE43] |
| Protection relay test | secondary injection: current steps, the relay's operating time against its curve | a test set's current as a `set` op, the trip time from the relay's curve table (IEC standard inverse sampled by the tool) and a `timer` | [IEC60255-151] |
| Battery and UPS | float voltage, cell voltages and a weak cell (a `draw`), electrolyte level or impedance, the discharge test, the UPS transfer test | values and wear per string | [IEEE450], [IEEE1188] |

### 9.2 Mechanical

| Job | What the trainee does | Model and engine | Source |
|---|---|---|---|
| Laser alignment | soft foot check, readings of offset and angle, the shim and move values worked out, shims and moves made, readings again | the readings are linear functions of the feet's positions (sum and product nodes made by the tool); tolerances by speed; misalignment feeds the bearings' wear and the 2× vibration | [Piotrowski], [API686] |
| Balancing | single plane: initial reading, a trial weight, the correction worked out by vectors, the correction fitted | the 1× amplitude and phase from the unbalance's components (tables of sine and cosine made by the tool); the balance grade's limit | [ISO21940-11] |
| Bearing replacement | pull, heat the new bearing (induction heater, 110 °C limit), fit, set clearance, lubricate | the Workshop tree's hand actions; fitting cold or hammering is refused with why | [SKF] |
| Mechanical seal | change a cartridge seal: set the setting clips, remove after fitting | hand actions; a seal fitted dry wears fast (a cause later) | [API682] |
| Lubrication | grease quantity by the bearing's size (G = 0.005 × D × B), interval, the right grease; over-greasing heats the bearing | a lubrication state in the wear rate | [SKF] |
| Valve packing | tighten the gland evenly by the torque, or repack with the valve isolated | packing leak as wear; a stem stuck by overtight packing (stiction) | [FCVH] |

### 9.3 Condition monitoring

- **Vibration:** a data collector (a tool) at measurement points marked on the bearings: overall velocity (mm/s RMS)
  against [ISO20816-3]'s zones, and a spectrum the app draws from model values: 1× (unbalance), 2× (misalignment),
  bearing defect frequencies from the bearing's geometry (BPFO, BPFI, BSF, FTF, [SKF]), a noise floor. Routes and
  trends (readings kept per point in the run).
- **Thermography:** a thermal camera tool: the work view's false-colour picture of the component temperatures (model
  values per component of the Workshop tree), drawn with the Workshop's heat view (WORKSHOP.md K3/K4b), so no new
  shader; hot spots on terminals (a loose connection's cause), bearings, steam traps.
- **Oil analysis:** a sample taken (a hand action), sent to the lab, results after clock days: viscosity, water, ISO
  4406 cleanliness, wear metals, from the item's wear with a small lab spread (the lab stream). Source: [ASTM-D6224],
  [ISO4406].

## 10. Engineering and compliance

### 10.1 Root-cause analysis after a trip

- After a trip, the RCA tool (in the debrief and from the event list during the run) lays out the run's evidence: the
  first-out, the events around it, the trends, the hand actions' findings (a burnt terminal), the people's
  statements (discussions, §6.3, with the operators who were there). The trainee builds the causal chain (events and
  conditions linked, the "why" asked until a cause that can be acted on) and picks actions. It is checked against the
  scenario's hidden cause and contributing faults.
- View only (no engine): the evidence is what the run recorded. Method: [DOE-RCA].

### 10.2 Management of change and drawing updates

- **Change objects** in the model (`changes`): what it changes (a setpoint, an alarm limit or priority, a new or
  removed instrument, a logic change that content provides as alternative states), the reviews (engineering, operations,
  HSE), approval, implementation (a work), commissioning (§3.4), the drawing's revision (§6.1), training of the shifts
  (logbook instruction), closure. States as values `<change>_moc`, moved by inputs `[n, "moc", change, action,
  person]` with a new authority `approve_change`.
- A setpoint or limit that a change governs is a `state` whose `set` op has `needs` on `<change>_moc` being
  implemented; an **alarm's priority from a value** (`"priority_of": state`, an engine addition) lets
  rationalisation change it: read as step 2 left it, rounded to the nearest whole number and clamped to 1–3; a change
  while the alarm is active changes its colour and counts, never its state (no new horn). Reactions, fast-forward and
  §15.6 read the priority in force.
- **Into the next run:** a run's implemented changes are listed in its save; a new run may start with them
  (`world.changes`), whose implemented states the engine sets at step 0, so the next run's alarms show the effect.
- **Drawings:** the P&ID generator makes, in advance, the revised sheets of each change object that alters what a
  drawing shows; the viewer shows the revision whose change is implemented.
- Source: [MOC] (CCPS), [OSHA119] (l).

### 10.3 Alarm management

- From the run's events: alarms per operator per 10 minutes, floods (more than 10 in 10 minutes), standing alarms,
  chattering alarms, the top ten "bad actors", shelved alarms and for how long; against [EEMUA191] and [ISA182]'s
  benchmarks. Shown in the debrief and a control room screen.
- Rationalisation: the trainee proposes a change (§10.2: priority, limit, deadband as the
  `clear` value of a limit state, suppression by plant state; an alarm's `delay` stays content) with
  its reason; implemented, the next run's alarm rates show the effect.

### 10.4 Emissions reporting

- The GT's model gains NOx, CO and O₂ at the stack as tables of load, ambient temperature and the combustion mode (lean
  premix above a load, diffusion below), and a CEMS (continuous emissions monitoring) with its analysers: drift, a
  daily zero and span check with calibration gases (an I&C job), a failed analyser's substitute data.
- Hourly and daily averages corrected to 15 % O₂ (`wear` nodes as clock accumulators reset on the hour's change,
  `hold` nodes keeping the last hour's result, §2.1–§2.2), limits from a generic
  regulatory frame: the IFC / World Bank Group EHS guidelines for thermal power plants ([IFC-EHS]; the user,
  2026-11-01: their limits for combustion turbines on natural gas and their fuel-oil alternative), an exceedance report
  and the operators' response (load change, combustion mode).

### 10.5 The chemistry lab and sampling

- The HRSG's cycle chemistry: the sample panel's analysers (specific and cation conductivity, pH, sodium, silica,
  dissolved oxygen, phosphate where dosed) and grab samples analysed in the lab with their methods' times, against
  normal and action levels after the IAPWS technical guidance ([IAPWS-TGD]); dosing (ammonia, phosphate) and
  blowdown as ops; a condenser tube leak as a fault with its signs (cation conductivity and sodium rising).
- Builds on S3's chemists and samples (§17.12) and the WTP.

## J. The rest of the job (the user, 2026-11-01)

The user added every other part of the plant's work they listed: operations, electrical, I&C, mechanical, HSE and
environment, chemistry, stores and planning, people and administration. They are numbered J1–J8 here so that they
can't be confused with PLANT3D.md's §15–§21, which this file cites by bare number. Each item names what the trainee
does, how it maps onto the engine and the content, its public source (§14) and its milestone (MILESTONES.md). The R6
rule holds for all of them. Like everything here, it is generic: a typical combined-cycle plant's equipment as the
sources describe it, never a real plant's.

### J0. What the engine gains, and what it costs

Most items are content (model values, ops, faults, works, tasks), staff content or views. Ten are small engine
additions, each gated by its own key so a plant or scenario without it steps exactly as before, each with its items
in `plant3d-realism.json` and in both engines bit for bit:
- **Grid events** (OP1, key `world.grid`): `grid.json` (format `walkdown-plant-grid`) gives events (a load request, a
  frequency dip, the grid lost, the grid back), each a table over clock seconds since it began of the `ext` values
  `grid_hz` and `grid_demand`; `world.grid` is `{"script": [[day, "HH:MM", event], …]}`, and the instructor's input
  `[n, "grid", event]` (its `instructor` event) starts one. Driven in step 1w after the weather; without weather, step
  1w runs for the grid alone. No draws.
- **A `count` node** (AG1, as a node kind it is refused where format 1 is read): `{"count": ref, "by": ref, "reset":
  ref, "init": n}` adds `by` (as the previous step left it) on each step where `ref` turns true; for starts, trips and
  operations counted by events (the gas turbine's starts and trips for its intervals, J7; a breaker's operations).
- **Forces and bypasses** (IC1, key `forces` in the model): `{"id", "value", "to": number | "hold", "kind": "force" |
  "bypass", "needs": [...]}`; input `[n, "force", id, "on" | "off", person, reason]` with a new authority
  `approve_force`, refused with its `needs`' sentences. While on, every reader of the named value reads `to` (or the
  value as it stood when the force went on) in place of the value step 2 computed; the value itself, for the screens'
  "forced" mark, is still computed. A bypass of a trip channel is the authorised override that STAFF.md §3 leaves out
  of format 2: it keeps a 2-out-of-3 trip at 2 out of 2. Forces are handover facts (kind `force`, §7.3) and listed in
  the digest.
- **Permit conflicts** (HS5, key `conflicts` in the works file): pairs of permit kinds that must not be live in one
  area at once (hot work beside a confined-space entry or a gas line opened, radiography beside any work, a lift over
  a live work); `issue` is refused with the reason `simops` (after `jsa`) while a conflicting permit is issued or
  accepted in a listed area.
- **Zone barriers** (HS6, key `barrier_when` on zones): `[[value, sentence]]`; while the value is true, entering the
  zone is an unsafe act of kind `barrier` (a radiography exposure, a hydrogen purge), read where §16.7 reads zones.
- **Authorisations** (PA1, key `auth` on people and on authorities): a person's records `{"auth": id, "until_day":
  d}`; an authority that names an `auth` is held only while `world_day` ≤ `until_day`, so an expired authorisation
  is refused as `authority` is today, with the sentence naming the record.
- **Duty hours** (PA2, key `fatigue` in staff.json): each person's clock tenths on duty in the last 24 clock hours and
  consecutive days worked; a callout or a held-over task that would pass the content's limits is refused for an NPC
  (the step's `else`), and the trainee's own work past them is an unsafe act of kind `fatigue`.
- **Passes** (PA4, key `passes` at a gate place) and **languages** (PA4, key `languages` on people): a person or
  vehicle without a valid pass is stopped at the gate (the guard's task issues one: input `[n, "pass", who, kind,
  person]`); a `say`, a toolbox talk's point or a handover fact reaches a hearer only if they share a language with
  the speaker or a person sharing one with each is at the `meet`; otherwise the debrief lists it as not understood.
- **Order approvals** (WM5, key `approvals` in the stores file): an `order` (§7.2) above the file's quantity or
  criticality level waits for `[n, "order_approve", order, person]` by a person with a new authority
  `approve_order` before its lead time starts.

**Budgets.** These additions together are within §11's staff step and weather step shares (they are per-person
counters, lookups at an input, and one more table in step 1w). The new plant systems are not: the fuel gas and
distillate systems, the emergency diesel, instrument air, fire water and CO₂, the switchyard and excitation add
model values to the first train (estimated 300–400, as built per milestone). §11's 600 values were sized before them,
and at about 0.7 µs a value on the Note 9 the two together would pass the 0.4 ms share. RE1 measured the step at
600 and at 1,000 added values (§2.10).

**Decided by the user (2026-11-02): the extra plant systems load per scenario.** The fuel gas and distillate systems,
the emergency diesel, instrument air, fire water and CO₂, the switchyard and excitation are optional content: each
scenario names the systems it loads, and a scenario without them steps without their values, so §11's 600 values
(and its 0.4 ms) stay the share of every scenario that loads none of them; one that loads some counts their values on
top, measured with the milestone that adds them. An "everything" day (every system loaded) is allowed on laptops and
is measured on the Note 9 (the user's words: allowed on laptops, measured on the phone). This unblocks OP4, OP5, OP6,
IC4, EC3 and EC6; how a scenario names its systems is settled with the first of them (OP4), in the content format
(PLANT3D.md format 2), with vectors of a scenario with and without a system.

### J1. Operations

| Item | What the trainee does | Model, engine | Source | Milestone |
|---|---|---|---|---|
| Grid dispatch: load changes | takes the grid operator's dispatch instruction on the radio (repeat back), ramps the block within its ramp rate, logs it | the dispatcher's instructions as grid events (J0); the block's load set op and ramp limits are model content | [NERC-COM002], [RfG] | OP1, OP2 |
| Frequency response | watches the governor answer a frequency dip by its droop (about 4–5 %), no operator action inside the deadband; reports the response | `grid_hz` from a grid event; the GT's droop and deadband as tables in the model | [RfG], [NERC-BAL003], [GER3567] | OP2 |
| Islanding | the grid is lost: the block runs back to house load or trips, the operator stabilises the island and resynchronises (EC3) | grid lost as an event; house-load and trip logic in the model | [RfG], [NFPA850] | OP3 |
| Black start | restores the block from dead: the black-start diesel, the essential boards, the GT started on its own power, energising the line to the grid on the operator's instruction | the black-start diesel and the boards as model content; the grid operator's steps as a scenario's grid events | [NERC-EOP005] | OP3 |
| Fuel gas supply | rounds of the fuel gas station (filters' ΔP, the knock-out drum's level, the heater keeping superheat above the dew point, pressure regulation); a low gas pressure trip | the station's values, faults and works; filters as wear items (§4) | [GEI41040], [GER3620] | OP4 |
| Dual-fuel changeover | changes over to distillate under load and back by procedure, with the purge and the limits on time on liquid fuel | the GT's fuel modes as a machine; the distillate system | [GEI41047], [GER3620] | OP4 |
| Emergency diesel test run | the monthly start and loaded run (or load bank), the readings, the auto start on loss of the essential board | the diesel, its batteries (wear, §9.1) and the transfer logic in the model | [NFPA110] | OP5 |
| Fire protection tests | the fire pumps' weekly run, a deluge valve's trip test, detectors and call points with the fire alarm panel | fire water and detection as model content; tests as tasks | [NFPA25], [NFPA72], [NFPA850] | OP6 |
| CO₂ lockout before entry | locks out the GT enclosure's CO₂ release (the lock-off valve and the panel's inhibit) and proves it before anyone enters; restores it after | an isolation of the CO₂ system (§15.1) as the entry work's `needs`; entering without it is an unsafe act | [NFPA12] | OP6 |
| Duty/standby changeovers | the rota's changeover of duty and standby pumps and fans, testing the standby's auto start | tasks on a routine (§16.5); auto-start logic exists | [Moubray] (hidden failures of standby units) | OP7 |
| Performance and heat-rate monitoring | reads heat rate and corrected output against expected, finds the loss (compressor fouling, condenser fouling, a passing drain), the weekly performance report | nodes computing heat rate and corrections to reference conditions from fuel flow, output and ambient (§5); the report is a view | [ASME-PTC46], [ASME-PTC22], [GER3567] | OP8 |

### J2. Electrical

| Item | What the trainee does | Model, engine | Source | Milestone |
|---|---|---|---|---|
| Excitation and synchronising | AVR in auto and manual, the capability curve's limits, synchronising with the synchroscope within the voltage, slip and phase limits, the check-synch relay's block | the generator's voltage, VArs and limits as tables; synchronising as an op with the limits as permissives | [IEEE-C50.13] | EC3 |
| Transformer oil DGA | takes an oil sample, reads the lab's dissolved gases, interprets them (key gases, ratios) and decides: resample sooner, or take the transformer out | the gases as tables of a hidden cause (overheating, partial discharge, arcing) and wear; results after clock days from the lab stream (§2.1) | [IEEE-C57.104], [IEC60599] | EC4 |
| Earthing tests | the earth grid's resistance by fall of potential, bonds checked | a meter whose value comes from the grid's state and a seeded corroded bond | [IEEE81], [IEEE80] | EC5 |
| Cathodic protection | pipe-to-soil potentials at test posts against the protection criterion, the transformer-rectifier's output | values per test post; a coating defect as a cause | [ISO15589-1] | EC5 |
| Cable fault location | after a failed insulation test: pre-location by time-domain reflectometry, pinpointing, the repair joint | the fault's distance a `draw` node; the meter's trace from it | [IEEE400] | EC5 |
| Switchyard operations | switching in the switchyard under the grid operator's control: instructions repeated back, isolators and earth switches in their interlocked order | switchyard positions and interlocks (as EC1's) | [NERC-COM002], [IEC61936], [HSG253] | EC6 |
| Emergency lighting tests | the monthly short test and the yearly full-duration test, a fitting that fails early | fittings' batteries as wear items; tests as tasks | [NFPA101] | EC7 |

### J3. I&C

| Item | What the trainee does | Model, engine | Source | Milestone |
|---|---|---|---|---|
| Forcing and bypass register | applies a force or bypass with its approval and reason, keeps the register, removes it after the job; finds a forgotten one at handover | forces (J0); the register is a view of them | [IEC61511] | IC1 |
| SIS proof tests | proof-tests a trip loop: bypass, inject at the sensor, see the logic and the final element act, restore, record | content over IC1's bypasses, hand actions and meters | [IEC61511], [ISA-TR84.00.03] | IC2 |
| PID loop tuning | a step test in manual, reading dead time and lag from the trend, tuning gains, seeing hunting from stiction (§4) rather than tuning | a loop's gains as states set by ops with authority; the process response is content | [Astrom], [Liptak] | IC3 |
| Instrument air | compressors, dryers (dew point), the receiver and header; low air pressure drives valves to their fail positions | the air system in the model; a dryer's failure brings moisture causes (§2.6) | [ISA7.0.01] | IC4 |
| Calibration traceability | uses only tools within their calibration date, whose certificates trace to a reference; a job done with an out-of-date tool is a finding and its readings are suspect | tools gain a calibration-due day (tool states, §2.3) | [ISO17025], [ISO10012] | IC5 |
| Fire and gas detector bump tests | bump-tests the portable gas detector before use and tests fixed detectors with test gas | tools' and detectors' states; a failed bump takes the tool out | [OSHA-SHIB-bump], [IEC60079-29-2] | IC5 |
| DCS backups, USB policy, patching | the engineering station's backups, the removable-media rule (scan kiosk), patches approved through a change (§10.2) | content and a hidden cause (an unscanned stick); views | [IEC62443], [NIST800-82] | IC6 |
| Vibration monitoring system setup | proximity probes' gap voltage and scale factor checked, alarm and trip settings and their time delays and voting | the monitor's values and meters | [API670] | IC7 |
| GT combustion tuning | combustion dynamics and emissions read per mode, the tuning's adjustments, a seasonal retune as ambient changes | tables of fuel split, dynamics and NOx/CO (§10.4) | [GER3568], [GER3620] | IC8 |
| Instrument tube compression fittings | cuts, deburrs, makes up a fitting (the turns from finger-tight, the gap gauge), leak-tests it | hand actions; a fitting under-tightened is a leak cause | [Swagelok] | IC9 |
| Ex hazardous-area inspections | visual, close and detailed inspections of equipment in a hazardous area (gland, enclosure, marking against the zone) | Ex equipment's states; defects as seeded findings | [IEC60079-17], [IEC60079-14] | IC9 |

### J4. Mechanical

| Item | What the trainee does | Model, engine | Source | Milestone |
|---|---|---|---|---|
| GT borescope inspection | borescopes the compressor and hot gas path through the ports, grades what is seen against limits | findings as tables of AG's wear (pictures generated per grade); a view through the tool | [GER3620] | MC3 |
| Combustion and hot-gas-path inspections | the inspection packages, their scope and their findings, due by J7's counts | works per package (the outage, WM4, uses them) | [GER3620] | MC3 |
| HRSG tube leaks and NDT | spots a tube leak's signs (makeup up, noise, a drum's level), locates it in the outage, chooses the NDT method (UT thickness, radiography, magnetic particle, dye penetrant) and reads the result | leak as a fault with a cause (flow-accelerated corrosion, corrosion fatigue) tied to chemistry (§10.5) | [Dooley], [ASME-V] | MC4 |
| In-place safety valve testing | tests a safety valve's set pressure in place with a lift-assist device, adjusts, seals | a meter of the lift force against the system pressure | [ASME-PTC25], [API576] | MC5 |
| Statutory pressure-vessel inspections | the written scheme of examination, inspection due dates, preparing a vessel for the inspector | due dates in clock days; works | [PSSR], [API510] | MC5 |
| Lifting gear certification and lift plans | slings and shackles with thorough examination dates and tags, a lift plan for the crane or a hoist (weight, radius, wind limit, exclusion zone) | lifting gear as tools with due days; the plan's limits as the lift work's `needs` (with §5.3's wind) | [LOLER], [L113], [ASME-B30], [BS7121] | MC6 |
| Steam trap surveys | a trap route with ultrasound and temperature, failed open or closed traps found, losses estimated | traps' states as seeded causes; thermography (§9.3) | [DOE-Steam] | MC7 |
| Corrosion under insulation | picks suspect locations (temperature range, damaged cladding), removes insulation, inspects | findings as `draw` nodes per location | [API583] | MC7 |
| Chemical cleaning | an HRSG or condenser chemical clean as an outage job: when it is due (deposit loading), the steps, the waste | works and their chemistry; waste to EV1 | [BW-Steam] | MC8 |
| Welding qualifications | checks a welder's qualification and continuity and the procedure for a repair before hot work starts | welders' records as authorisations (J0, PA1) | [ASME-IX], [ISO9606-1] | MC9 |

### J5. HSE and environment

| Item | What the trainee does | Model, engine | Source | Milestone |
|---|---|---|---|---|
| Site and contractor induction | inducts a visitor or contractor before they work; an uninducted person working is an unsafe act | an induction record as an authorisation (PA1) | [HSG159] | HS4 |
| First aid and CPR | the first response to an injured person (danger, response, call for help, CPR steps), the shift's first aiders | an incident scenario's tasks and picks (no injuries shown, §15) | [ERC], [OSHA151] | HS4 |
| The emergency response team | the ERT's call-out, roles and equipment in a drill | staff tasks on an emergency (§8.3) | [OSHA156], [NFPA850] | HS4 |
| Permit and lockout audits | samples live permits and lockouts against a checklist, records findings | a view over the permits and locks; findings as reports (§8.3) | [HSG250], [OSHA147] | HS5 |
| Simultaneous operations | sees conflicting permits in one area refused and plans around them | permit conflicts (J0) | [HSG250] | HS5 |
| Hydrogen hazards | a hydrogen-cooled generator's hydrogen: purity, purging with CO₂ before air, no ignition sources, the barrier during a purge | model values; a zone barrier (J0) | [NFPA55], [NFPA850] | HS6 |
| Chlorine hazards | the chlorine dosing area's detection, PPE and a leak drill | dosing area content; a drill (§8.3) | [NIOSH-NPG] | HS6 |
| Radioactive level gauges | the gauge's shutter locked before work near it, the controlled area | the shutter as an isolation point; a zone barrier | [IAEA-GSR3] | HS6 |
| Radiography barriers | the barrier and warning signs round an NDT exposure, nobody inside | a zone barrier during the exposure work | [IAEA-SSG11] | HS6 |
| Waste and spill response | waste segregation and records; a spill (transformer oil, diesel unloading) contained with the spill kit and reported | tasks, tools (spill kit) and a report | [IFC-EHS-Gen] | EV1 |
| Wastewater discharge monitoring | samples and analyses the discharge (pH, oil and grease, suspended solids, residual chlorine, temperature rise) against the limits, reports an exceedance | values from the WTP and cooling tower content; the lab stream | [IFC-EHS], [IFC-EHS-Gen] | EV2 |
| Noise surveys | a sound level meter round the plant, the hearing protection zones and the boundary's limits | a meter of model sound levels; zones' `ppe_when` (§5.3) from them | [IFC-EHS-Gen], [L108], [OSHA95] | EV2 |

### J6. Chemistry

| Item | What the trainee does | Model, engine | Source | Milestone |
|---|---|---|---|---|
| Cooling tower water treatment | cycles of concentration, blowdown, scale inhibitor and biocide dosing, the Legionella risk assessment and samples (results after days) | values; dosing as ops; fouling as wear (§4); the lab stream | [L8], [HSG274], [CTI] | CH1 |
| Fuel gas analysis | the gas chromatograph's composition, heating value and Wobbe index, sulphur and dew point against the turbine's fuel specification | values from the supply's content | [ISO6974], [ISO6976], [GEI41040] | CH2 |
| Lab instrument calibration | pH and conductivity meters calibrated with buffers and standards before use, the calibration log | lab tools' states (as IC5) | [ASTM-D1293], [ASTM-D1125], [ISO17025] | CH3 |
| Chemical inventory and safety data sheets | the inventory, GHS labels, the safety data sheet read before use, the risk assessment | content and views | [GHS], [OSHA1200], [COSHH] | CH3 |

### J7. Stores and planning

Costs are man-hours, parts and MWh lost, never money (the user, 2026-11-01): a budget is a number of crew hours, parts
drawn and generation lost.

| Item | What the trainee does | Model, engine | Source | Milestone |
|---|---|---|---|---|
| Purchase requisitions and approvals | raises a requisition for a part not in stock; approval levels by quantity and criticality | order approvals (J0) | [Palmer] | WM5 |
| OEM service engineers and long-term service agreements | what the agreement covers (the OEM's engineer leads inspections, the plant's staff support), booking the engineer, their arrival as a scheduled person | an OEM role in staff content with its scope as authorities; arrival as a plan slot (§7.4) | [GER3620] | WM5 |
| Budgets and KPIs | availability and forced outage rate, MTBF, PM compliance, backlog in crew weeks; the month's hours and parts against the budget | views from the run's events and works | [IEEE762], [EN15341] | WM6 |
| Critical spares policy | ranks parts by criticality and lead time, sets minimums for critical spares | catalogue content (§7.2) | [ISO55001], [Palmer] | WM7 |
| Spares preservation and shelf life | preservation rounds (stored motors' shafts turned), parts past their shelf life (elastomers, batteries, grease) refused at issue | parts' expiry days and preservation states | [ISO2230], [SKF] | WM7 |
| Stock audits | cycle counts; a discrepancy traced to an unrecorded issue | counts from the stores stream (§2.1) | [Palmer] | WM7 |
| GT maintenance intervals in equivalent operating hours and starts | sees the inspections fall due by the factored hours and starts (fuel, load, trips counting as several starts), plans the next outage from them | `wear` nodes for factored hours and `count` nodes (J0) for starts and trips, tied to AG's wear | [GER3620] | AG4 |

### J8. People and administration

| Item | What the trainee does | Model, engine | Source | Milestone |
|---|---|---|---|---|
| Training records and authorisations | the training matrix, who may issue, accept or isolate, an authorisation that expires mid-run | authorisations (J0) | [HSG250], [HSG65] | PA1 |
| Fatigue and overtime | callouts within the duty-hour limits; a tired person kept on is a risk the debrief names | duty hours (J0) | [HSG256], [API755] | PA2 |
| Daily and monthly reports | the shift's daily report (generation, events, faults, permits) and the month's (KPIs, J7) | views from the run's events | [IEEE762] | PA3 |
| ISO and insurance audits | prepares for and takes part in a management-system audit and an insurer's survey; findings and actions | an auditor's visit as staff content; findings as reports | [ISO9001], [ISO14001], [ISO45001], [FM-DS] | PA3 |
| Visitors and vehicle passes | the guard issues visitor and vehicle passes at the gate; escorts | passes (J0) at S4's gate | [HSG136], [HSG159] | PA4 |
| Multinational crews and language barriers | a crew without a shared language: an interpreter or a shared-language person at the toolbox talk, pictograms on signs | languages (J0) | [HSG48], [HSE-Migrant] | PA4 |

## 11. Budgets on the Note 9

The frame rules and §18.4's shares don't change (MILESTONES.md: ≥ 95 % of frames at ≥ 30 fps, none over 100 ms that
the app causes, both in normal play; peak PSS ≤ 1.5 GB; first walkable frame ≤ 15 s; ≤ 13.5 s per first start).
The programme's share, measured in each milestone that draws or runs something new:

| | Note 9 (`lean+vis`) | Laptop (`full`) |
|---|---|---|
| Model step, all realism content together | ≤ 0.4 ms added; the whole step ≤ 2.1 ms (§18.4), so fast-forward keeps ≥ 12× | ≤ 0.15 ms |
| Values added to the first train (the step's cost grows with them: the WTP's 600 values made the step about 1.4× as long, roughly 0.7 µs a value on the Note 9) | ≤ 600 in all: wear items and their signs ≤ 250 (about 40 items of ≤ 6 values: only items a scenario uses get sign tables), component states and meters ≤ 200 (equipment with jobs only; a state no node reads costs a slot, not an evaluation), weather, emissions and chemistry ≤ 150. RE1 measures the step on a synthetic model of this size before any content is written, and at 1,000 values for J0's question (the new plant systems of J1–J4) | |
| Staff step (heat rule, entrants, plans, discussions) | within §18.4's 0.3 ms at the shift change | |
| Weather step | ≤ 0.02 ms (one draw an hour, ten lags) | |
| Weather drawn (worst kind: sandstorm or rain; measured among A1's crowd with `crews=1`, where the S2 walks had the least headroom) | GPU ≤ +2 ms median; one emitter, ≤ 2,000 particles within 25 m | ≤ +1 ms; ≤ 8,000 within 40 m |
| New pipelines | the particle shader (≤ 4 pipelines) and the Workshop's heat-view variant when the thermal camera is first taken (as many as 0072 counts), both compiled in a hidden frame (0060: the particle shader at start, within the 13.5 s margin); wetness and dust as global parameters of the weathered shader: no new variant (counted before and after) | same |
| Work view | counted against the plant's budgets, not the Workshop's (the plant stays drawn): the component scene ≤ 30 draw calls and ≤ 30,000 triangles (the plant piece it replaces hidden), ≤ 40 MB more PSS, loaded on a worker thread ≤ 300 ms; any Workshop shader variant it uses (the heat view for thermography) counted as new pipelines below; equipment with jobs built unmerged: at most 2 pieces per 12 m cell and ≤ 12 more draw calls in any view of the plant; measured in HW2 | |
| Document view | the 3D view stops drawing while a document fills the screen; a sheet opens in ≤ 300 ms; ≤ 40 MB for open sheets | |
| Sounds | ≤ 3 more players for weather | |
| Memory | ≤ 60 MB more peak PSS | |
| Package | ≤ 15 MB more for the whole programme (the APK limit is 250 MB, the user 2026-11-01) | |

A milestone that misses a budget is not done; cutting something the trainee learns from to meet it is the user's
call.

## 12. Order

The Workshop is built first (K0–K6, WORKSHOP.md). The realism pieces that don't need it are built **alongside it**
(the user, 2026-11-01): RE1, AG1, WX1 and DC1 (the generated P&IDs). Hands-on work waits for the Workshop's K3 (HW1
needs it); everything else follows its dependencies in MILESTONES.md. Within realism:
- **foundations first:** the engine pieces (§2) in four milestones that add no drawing (RE1: world seed, streams,
  clock values and the step's cost at the planned size, with no Workshop dependency; then AG1 and WX1 alongside the
  Workshop, and HW1 after its K3), each with its vectors;
- **then the tracks**, each adding one kind of load measured alone: hands-on (HW2–HW6), ageing and monitoring
  (AG2–AG3), weather (WX2–WX4), documents (DC1–DC3), work management (WM1–WM4), HSE (HS1–HS3), crafts (EC1–EC2,
  MC1–MC2), engineering (EN1–EN4), and the rest of the job (J1–J8): operations (OP1–OP8), electrical (EC3–EC7), I&C
  (IC1–IC9), mechanical (MC3–MC9), HSE and environment (HS4–HS6, EV1–EV2), chemistry (CH1–CH3), stores and planning
  (WM5–WM7, AG4), people and administration (PA1–PA4). The engine additions of J0 come first in their tracks (OP1,
  AG1's `count`, IC1, HS5, HS6, WM5, PA1, PA2, PA4), each with its vectors;
- **the outage (WM4) last**: it uses nearly everything.

The table with sizes, needs and what each ships is in MILESTONES.md.

## 13. Tests

- **Vectors** (`plant3d-realism.json`): `valid` and `reject` for every new key and error code; `steps` pinning the
  `draw` and `wear` nodes (step 0, reset, max, the scenario's `init`), the streams (an item added or moved in any file changes no other's draw; a person's draws unchanged with a world), tools carried and their refusals, hand actions (each reason,
  the order, a locked code), meters and `read via` (misread, `else`), HART ops, hidden causes (a work that doesn't cure, answered as one that does;
  no draw for a fault not made; the instructor's cause; value weights), renewals under a lock, hand actions with
  minutes (busy, abandoned by leaving), tools' counts per place, jumps with permits open and wear across a jump,
  the weather step (hour boundaries, a jump across hours, scripted and fixed weather, the instructor's input), stock and
  deliveries, logbook and report inputs, the JSA refusal, entrants and the standby and fire watch acts, the heat rule,
  change objects and `priority_of`, `discuss` with and without a trainee, `plan` slots, `switch_effects`; J0's grid
  events (scripted, the instructor's, step 1w without weather), `count` nodes, forces and bypasses (a later node and a
  trip reading the forced value, the raw slot, `approve_force`), the `simops` refusal, zone barriers, expired
  authorisations, duty-hour limits, passes and languages, order approvals; runs on the
  first train's content with forks per area; the digests of every 50th step.
- **The byte check:** after the engine milestones, `plant3d-v1.json` and `plant3d-v2.json` regenerated by the new
  reference equal the committed files; after a content milestone, their synthetic items still do, and their content
  runs keep every input, event and earlier value (§2).
- **Content checks** (Python): every hand action's component exists in its part kind's tree; every cause has a test that
  tells it from the others; every manual's troubleshooting causes exist; the P&ID generator's output is deterministic
  and every code of the model appears on a sheet; weather tables cover every hour and season.
- **App tests:** the work view's swap and restore of the equipment, the meter screens against model values, the
  document viewer's hot spots, weather's global parameters at each kind, a full job played (`tests/test_ui_hands.gd`).
- **The Note 9** per §11; the walk gains a `weather=` option and a `job=` option (the work view open).

## 14. Sources

Standards (bought, not copied: cited for what they require, in our words):
- [ISA51] ANSI/ISA-5.1, Instrumentation symbols and identification. · [ISO10628] ISO 10628-1/-2, Diagrams for the
  chemical and petrochemical industry. · [ISA182] ANSI/ISA-18.2, Management of alarm systems for the process
  industries. · [EEMUA191] EEMUA 191, Alarm systems: a guide to design, management and procurement. · [ISO14224]
  ISO 14224, Collection and exchange of reliability and maintenance data for equipment. · [EN13306] EN 13306,
  Maintenance: maintenance terminology. · [ISO55000] ISO 55000, Asset management: overview, principles and
  terminology. · [ISO17359] ISO 17359,
  Condition monitoring and diagnostics of machines: general guidelines. · [ISO20816-3] ISO 20816-3, Mechanical
  vibration: evaluation of machine vibration, industrial machines. · [ISO21940-11] ISO 21940-11, Rotor balancing:
  rigid rotors. · [ISO4406] ISO 4406, Hydraulic fluid power: solid contamination code. · [IEC60076-7] IEC 60076-7, Power transformers: loading guide for mineral-oil-immersed
  transformers. · [ISO7243] ISO 7243,
  Ergonomics of the thermal environment: heat stress by the WBGT index. · [IEC60529] IEC 60529, Degrees of protection
  provided by enclosures (IP code). · [IEC62444] IEC 62444, Cable glands. · [IEC62382] IEC 62382, Control systems in
  the process industry: electrical and instrumentation loop check. · [IEC61936] IEC 61936-1, Power installations over
  1 kV AC. · [IEC60255-151] IEC 60255-151, Measuring relays and protection equipment: over/under current protection.
  · [IEEE43] IEEE 43, Recommended practice for testing insulation resistance of electric machinery. · [IEEE450] IEEE
  450, Maintenance, testing and replacement of vented lead-acid batteries. · [IEEE1188] IEEE 1188, the same for VRLA
  batteries. · [IEEE1584] IEEE 1584, Guide for performing arc-flash hazard calculations. · [NFPA70E] NFPA 70E,
  Electrical safety in the workplace. · [NFPA51B] NFPA 51B, Fire prevention during welding, cutting and other hot work.
  · [NFPA850] NFPA 850, Fire protection for electric generating plants. · [API610] API 610, Centrifugal pumps. ·
  [API682] API 682, Pumps: shaft sealing systems. · [API686] API RP 686, Machinery installation and design. ·
  [ASTM-D6224] ASTM D6224, In-service monitoring of lubricating oil for auxiliary power plant equipment.

Public guidance and regulations (free to read):
- [HSG250] UK HSE, Guidance on permit-to-work systems, https://www.hse.gov.uk/pubns/books/hsg250.htm · [HSG253] UK
  HSE, The safe isolation of plant and equipment, https://www.hse.gov.uk/pubns/books/hsg253.htm · [HSG85] UK HSE,
  Electricity at work: safe working practices, https://www.hse.gov.uk/pubns/books/hsg85.htm · [HSG48] UK HSE,
  Reducing error and influencing behaviour (shift handover), https://www.hse.gov.uk/pubns/books/hsg48.htm · [HSG65]
  UK HSE, Managing for health and safety, https://www.hse.gov.uk/pubns/books/hsg65.htm · [L101] UK HSE, Safe work in
  confined spaces (ACoP L101), https://www.hse.gov.uk/pubns/books/l101.htm · [WAHR] The Work at Height Regulations
  2005, https://www.legislation.gov.uk/uksi/2005/735 · [HSE-Height] UK HSE, Working at height,
  https://www.hse.gov.uk/work-at-height/ · [OSHA146] US OSHA 29 CFR 1910.146, Permit-required confined spaces,
  https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.146 · [OSHA119] US OSHA 29 CFR 1910.119,
  Process safety management, https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.119 · [OSHA3071] US
  OSHA 3071, Job hazard analysis, https://www.osha.gov/sites/default/files/publications/osha3071.pdf · [DOE-RCA] US
  DOE-NE-STD-1004-92, Root cause analysis guidance document · [IFC-EHS] IFC/World Bank, Environmental, Health and
  Safety Guidelines for Thermal Power Plants (2008), https://www.ifc.org/ehsguidelines · [IAPWS-TGD] IAPWS technical guidance
  documents on cycle chemistry (volatile treatments, phosphate and NaOH treatments, instrumentation),
  https://www.iapws.org/techguide.html · [WMO] WMO, Manual on codes / International Cloud Atlas (dust and sand storm
  definitions), https://cloudatlas.wmo.int · [WBCCKP] World Bank Climate Change Knowledge Portal (regional climatology),
  https://climateknowledgeportal.worldbank.org · [ACGIH] ACGIH TLV for heat stress and strain, as summarised by US
  OSHA's Technical Manual section III chapter 4, https://www.osha.gov/otm/section-3-health-hazards/chapter-4 ·
  [HART] FieldComm Group, HART protocol, https://www.fieldcommgroup.org/technologies/hart · [MOC] CCPS, Guidelines
  for the management of change for process safety (Wiley, 2008) · [CCPS] CCPS, Guidelines for risk based process
  safety (Wiley, 2007).

Manufacturers' published manuals and handbooks:
- [R3051] Emerson, Rosemount 3051 pressure transmitter reference manual (loop resistance for HART, troubleshooting,
  trim). · [DVC] Emerson, Fisher FIELDVUE DVC6200 instruction manual (positioner calibration). · [FCVH] Emerson,
  Control Valve Handbook (packing, stiction, troubleshooting). · [SKF] SKF, Bearing maintenance handbook and rolling
  bearings catalogue (mounting, heating, relubrication quantity, defect frequencies). · [GER3567] GE Power Systems,
  GER-3567H, GE gas turbine performance characteristics (F. J. Brooks, 2000). · [GER3620] GE Vernova, GER-3620P,
  Heavy-duty gas turbine operating and maintenance considerations (revision P, 2021; inspections, filters, washing,
  factors on intervals),
  https://www.gevernova.com/gas-power/resources/technical-downloads/ger-3620p-operation-maintenance-considerations. ·
  [Fluke] Fluke application notes on clamp meters and 4–20 mA loop calibrators.

Textbooks:
- [ISO281] ISO 281, Rolling bearings: dynamic load ratings and rating life (the Weibull spread of bearing lives). · [IEEE493] IEEE 493 (Gold Book), Design of reliable industrial and commercial power systems (failure rates of motors and protection). · [OREDA] OREDA Offshore and Onshore Reliability Data handbook, its public summaries (pumps' and fans' failure modes and rates). · [CTI] Cooling Technology Institute, guidance on cooling tower gear reducers and their maintenance. · [NRC-GL89-10] US NRC Generic Letter 89-10 and 96-05, motor-operated valve testing (running torque, periodic verification), https://www.nrc.gov/reading-rm/doc-collections/gen-comm/gen-letters/1989/gl89010.html
- [Moubray] J. Moubray, Reliability-centred Maintenance (the P-F curve). · [Liptak] B. Lipták, Instrument Engineers'
  Handbook. · [Piotrowski] J. Piotrowski, Shaft Alignment Handbook. · [Perry] Perry's Chemical Engineers' Handbook
  (cooling towers). · [CTI] Cooling Technology Institute, publications on cooling tower performance.

For the rest of the job (J1–J8):

Standards (bought, not copied; NFPA's codes are also free to read online after sign-in):
- [NFPA110] NFPA 110, Emergency and standby power
  systems · [NFPA12] NFPA 12, Carbon dioxide extinguishing systems (lockout before entry) · [NFPA25] NFPA 25,
  Inspection, testing and maintenance of water-based fire protection systems · [NFPA72] NFPA 72, National fire alarm
  and signaling code · [NFPA101] NFPA 101, Life safety code (emergency lighting tests) · [NFPA55] NFPA 55, Compressed
  gases and cryogenic fluids code (hydrogen) · [ASME-PTC46] ASME PTC 46, Performance test code on overall plant
  performance · [ASME-PTC22] ASME PTC 22, Performance test code on gas turbines · [ASME-PTC25] ASME PTC 25, Pressure
  relief devices · [ASME-V] ASME BPVC Section V, Nondestructive examination · [ASME-IX] ASME BPVC Section IX, Welding
  qualifications · [ASME-B30] ASME B30 series, Cranes, hoists and slings · [BS7121] BS 7121, Code of practice for
  safe use of cranes · [ISO9606-1] ISO 9606-1, Qualification testing of welders · [IEEE-C50.13] IEEE C50.13,
  Cylindrical-rotor synchronous generators (capability, synchronising limits) · [IEEE-C57.104] IEEE C57.104,
  Interpretation of gases generated in mineral oil-immersed transformers · [IEC60599] IEC 60599, Interpretation of
  dissolved and free gases analysis · [IEEE81] IEEE 81, Measuring earth resistivity, ground impedance and earth
  surface potentials · [IEEE80] IEEE 80, Safety in AC substation grounding · [ISO15589-1] ISO 15589-1, Cathodic
  protection of pipeline systems: on-land pipelines · [IEEE400] IEEE 400, Field testing and evaluation of the
  insulation of shielded power cable systems · [IEEE762] IEEE 762, Definitions for reporting electric generating unit
  reliability, availability and productivity · [EN15341] EN 15341, Maintenance key performance indicators · [IEC61511]
  IEC 61511, Functional safety: safety instrumented systems for the process industry (bypasses, proof tests) ·
  [ISA-TR84.00.03] ISA-TR84.00.03, Mechanical integrity of safety instrumented systems · [ISA7.0.01] ANSI/ISA-7.0.01,
  Quality standard for instrument air · [ISO17025] ISO/IEC 17025, Competence of testing and calibration laboratories
  · [ISO10012] ISO 10012, Measurement management systems · [IEC62443] IEC 62443, Security for industrial automation
  and control systems · [IEC60079-29-2] IEC 60079-29-2, Gas detectors: selection, installation, use and maintenance
  · [API670] API 670, Machinery protection systems · [IEC60079-17] IEC 60079-17, Explosive atmospheres: electrical
  installations inspection and maintenance · [IEC60079-14] IEC 60079-14, Explosive atmospheres: electrical
  installations design, selection and erection · [API510] API 510, Pressure vessel inspection code · [API576] API
  RP 576, Inspection of pressure-relieving devices · [API583] API RP 583, Corrosion under insulation and fireproofing
  · [API755] API RP 755, Fatigue risk management systems · [ISO6974] ISO 6974, Natural gas: composition by gas
  chromatography · [ISO6976] ISO 6976, Natural gas: calorific values, density and Wobbe index from composition ·
  [ASTM-D1293] ASTM D1293, pH of water · [ASTM-D1125] ASTM D1125, Electrical conductivity of water · [ISO55001] ISO
  55001, Asset management systems · [ISO2230] ISO 2230, Rubber products: guidelines for storage · [ISO9001] ISO 9001,
  [ISO14001] ISO 14001, [ISO45001] ISO 45001 (quality, environmental, occupational health and safety management
  systems: their audits).

Public guidance and regulations (free to read):
- [RfG] Commission Regulation (EU) 2016/631, requirements for grid connection of generators (frequency response,
  islanding), https://eur-lex.europa.eu/eli/reg/2016/631/oj · [NERC-BAL003] NERC BAL-003, Frequency response and
  frequency bias setting · [NERC-EOP005] NERC EOP-005, System restoration from blackstart resources · [NERC-COM002]
  NERC COM-002, Operating personnel communications protocols (all three free at
  https://www.nerc.com/pa/Stand/Pages/ReliabilityStandards.aspx)
- [IFC-EHS-Gen] IFC/World Bank, General EHS Guidelines (2007: wastewater, noise, hazardous materials, waste),
  https://www.ifc.org/ehsguidelines · [OSHA-SHIB-bump] US OSHA, Verification of calibration for direct-reading
  portable gas monitors (2013), https://www.osha.gov/publications/shib093013 · [NIST800-82] NIST SP 800-82r3, Guide
  to operational technology security, https://csrc.nist.gov/pubs/sp/800/82/r3/final · [PSSR] The Pressure Systems
  Safety Regulations 2000, https://www.legislation.gov.uk/uksi/2000/128, with HSE's ACoP L122 · [LOLER] The Lifting
  Operations and Lifting Equipment Regulations 1998, https://www.legislation.gov.uk/uksi/1998/2307 · [L113] UK HSE,
  Safe use of lifting equipment (ACoP L113), https://www.hse.gov.uk/pubns/books/l113.htm · [DOE-Steam] US DOE,
  steam system tip sheets (inspect and repair steam traps), https://www.energy.gov/eere/amo/steam-systems ·
  [HSG159] UK HSE, Managing contractors, https://www.hse.gov.uk/pubns/books/hsg159.htm · [ERC] European
  Resuscitation Council guidelines, https://cprguidelines.eu · [OSHA151] US OSHA 29 CFR 1910.151, Medical services
  and first aid · [OSHA156] US OSHA 29 CFR 1910.156, Fire brigades · [OSHA147] US OSHA 29 CFR 1910.147, Control of
  hazardous energy (periodic inspection of lockout procedures) · [OSHA95] US OSHA 29 CFR 1910.95, Occupational noise
  exposure · [OSHA1200] US OSHA 29 CFR 1910.1200, Hazard communication (all four at
  https://www.osha.gov/laws-regs/regulations/standardnumber/1910) · [L108] UK HSE, Controlling noise at work (L108),
  https://www.hse.gov.uk/pubns/books/l108.htm · [NIOSH-NPG] NIOSH pocket guide to chemical hazards (chlorine),
  https://www.cdc.gov/niosh/npg/ · [IAEA-GSR3] IAEA GSR Part 3, Radiation protection and safety of radiation sources ·
  [IAEA-SSG11] IAEA SSG-11, Radiation safety in industrial radiography (both at
  https://www.iaea.org/resources/safety-standards) · [L8] UK HSE, Legionnaires' disease (ACoP L8),
  https://www.hse.gov.uk/pubns/books/l8.htm · [HSG274] UK HSE, Legionnaires' disease technical guidance, part 1
  (evaporative cooling systems), https://www.hse.gov.uk/pubns/books/hsg274.htm · [GHS] UN Globally harmonized system
  of classification and labelling of chemicals, https://unece.org/about-ghs · [COSHH] UK HSE, COSHH,
  https://www.hse.gov.uk/coshh/ · [HSG256] UK HSE, Managing shift work, https://www.hse.gov.uk/pubns/books/hsg256.htm
  · [HSG136] UK HSE, A guide to workplace transport safety, https://www.hse.gov.uk/pubns/books/hsg136.htm ·
  [HSE-Migrant] UK HSE, Migrant workers (communication across languages), https://www.hse.gov.uk/migrant-workers/ ·
  [FM-DS] FM Global property loss prevention data sheets (free with registration),
  https://www.fmglobal.com/research-and-resources/fm-global-data-sheets.

Manufacturers' published documents:
- [GEI41040] GE, GEI-41040 (now GE Vernova's), Specification for fuel gases for combustion in heavy-duty gas turbines
  (revisions up to at least M, 2011; the current revision not confirmed: supplied with the turbine) · [GEI41047] GE,
  GEI-41047 (now GE Vernova's), Gas turbine liquid fuel specifications (revision H is the one contracts cite; the
  current revision not confirmed) · [GER3568] GE Power Systems, GER-3568G, Dry low NOx combustion systems for GE
  heavy-duty gas turbines (L. B. Davis, S. H. Black, 2000) · [Swagelok] Swagelok, Tube fitter's manual (MS-13-03) and
  the tube fitting installation instructions (MS-12-01, with the gap inspection gauge),
  https://www.swagelok.com/toolbox/tube-fitting-manual.

Checked 2026-11-02 (web search): every GE number above appears with that title in public sources; GEI-41040 and
GEI-41047 are not published for download (they come with a turbine) and were seen only in summaries and contracts, so
they are cited for what those say of them until a copy is in hand.

Textbooks:
- [Astrom] K. J. Åström, T. Hägglund, Advanced PID control (ISA, 2006) · [Dooley] **unverified**: cited from memory as
  R. B. Dooley, W. P. McNaughton, Boiler and HRSG tube failures: theory and practice (2016); no book of that title and
  year was found on 2026-11-02. It is probably EPRI's report Boiler and heat recovery steam generator tube failures:
  theory and practice (1012757, three volumes; its authors and year not confirmed), an EPRI product that is not free
  to read. MC4 needs a public source in its place (or the user's choice to cite EPRI's) before its content is written
  · [BW-Steam] Babcock & Wilcox, Steam: its generation and use (chemical cleaning) · [Palmer] R. D. Palmer,
  Maintenance planning and scheduling handbook (McGraw-Hill).

For JSAs and toolbox talks (§8.6; checked 2026-11-08): [OSHA3071] (above: a job's steps, their hazards and the
controls, made with the workers), [HSG250] (above: the hazards and precautions on the permit, in place before it is
issued), [ISO45001] (above: 5.4 workers' participation, 6.1.2 hazard identification, 7.4 communication), [IOGP459]
(below: a valid permit, isolations verified, the line of fire, safe lifting, work at height) and [INDG163] UK HSE,
Risk assessment: a brief guide to controlling risks in the workplace, https://www.hse.gov.uk/pubns/indg163.pdf.

For personal audio and the phone (§8.5; checked 2026-11-03):
- [OSHA-Music] US OSHA, Use of music headphones on construction sites (letter of interpretation, 2019-09-06),
  https://www.osha.gov/laws-regs/standardinterpretations/2019-09-06-0 · [OSHA165] US OSHA 29 CFR 1910.165(b)(2),
  employee alarms perceivable above ambient noise, https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.165
  · [OSHA307] US OSHA 29 CFR 1910.307, hazardous (classified) locations,
  https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.307 · [INDG362] UK HSE, Noise at work: a brief
  guide, https://www.hse.gov.uk/pubns/indg362.pdf · [JSP375] UK MOD, JSP 375 Vol 1 Ch 9 (DSEAR), para 15(d),
  contraband items in hazardous areas, https://assets.publishing.service.gov.uk/media/5f89b951d3bf7f49a9a4f184/20201007_JSP375_Vol1_Chapter_09_V1.3_Dangerous_Substances_and_Explosive_Atmospheres_Regulations_FINAL_1_.pdf
  · [IOGP459] IOGP Life-Saving Rules (Report 459), https://www.iogp.org/life-savingrules/ ·
  [Acas] Acas Code of Practice on disciplinary and grievance procedures,
  https://www.acas.org.uk/acas-code-of-practice-on-disciplinary-and-grievance-procedures/html · [OR-OSHA] Oregon
  OSHA's advice on earbuds, Safety+Health (2025-10-21), https://www.safetyandhealthmagazine.com/27462-earbuds-in-the-workplace-theyre-a-risk/
  · [NFTA] NFTA, Ear buds and head phones policy 07-01-09 (2022), https://cms.nfta.com/media/l42jhez4/07-01-09-ear-bud-and-head-phone-policy-jhl.pdf
  · [PowerCon] Power Construction, Subcontractor site safety requirements (2023),
  https://www.powerconstruction.net/sites/default/files/docs/Subcontractor%20Site%20Safety%20Requirements%20and%20Procedures%202023_0.pdf
  · [GEH-C25] GE Vernova Hitachi Nuclear Energy, C-25 Personal and portable electronics (rev. 6, 2025),
  https://www.gevernova.com/content/dam/gevernova-nuclear/global/en_us/documents/about/geh-supplier-information/geh-supplier-doc-library/C-25-Personal-and-Portable-Electronics.pdf
  · [ANAD] US Army, Headphones prohibited in industrial shop environments, https://www.army.mil/article/214428/headphones_prohibited_in_industrial_shop_environments
  · [CC0] Creative Commons CC0 1.0, https://creativecommons.org/publicdomain/zero/1.0/ · [CC-FAQ]
  https://creativecommons.org/faq/ · [FMA] Free Music Archive licence guide, https://freemusicarchive.org/License_Guide.
  The Energy Institute and EEMUA guide on portable self-energised devices in potentially explosive atmospheres (2019) is
  the industry's own on phones in Ex areas; its page refused to load (403) and it is not cited for anything here.

## 15. Not in this programme (deliberately)

- Real physics (fluids, heat, electrics, structures): tables and lags only (R6).
- Free text that the engine interprets: the engine records short texts (reasons, log entries, reports) but never
  reads them.
- Injuries shown on people, or anything graphic: incidents are reported and investigated, not shown.
- Speech for NPCs: discussions and the radio are text only (the user, 2026-11-01; the platforms' text-to-speech is
  noted in CAPABILITIES.md, not used).
- Real plant documents, procedures or data, and anything taken from the user's photos.
- Exporting the generated P&IDs to Walkdown or `kks-import` (the user, 2026-11-01: the plant app only).
- Money: costs are man-hours, parts and megawatt-hours lost, never currency (the user, 2026-11-01).
