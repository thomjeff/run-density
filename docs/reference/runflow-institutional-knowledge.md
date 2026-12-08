# Runflow institutional knowledge

**Document type:** standalone technical knowledge transfer for the Fredericton Marathon AI assistant  
**Product:** Runflow (Race Density & Flow Intelligence)  
**Repository:** `run-density` (historical name; do not invent new runtime identifiers with it)  
**Knowledge baseline:** source and docs as of 8 December 2026, plus the local Create and Execute apps that were running while this document was written  
**Product release named in `CHANGELOG.md`:** v3.2.0 (2026-11-15). The `[Unreleased]` section above it is empty.  
**Role of this file:** continuity layer for strategic and operational planning, and for guiding later Runflow development, when the assistant does not have the repository open. Grok Build remains the partner that reads and changes source. When this file and the code disagree, the code, `analysis.json` for the run in question, and `config/density_rulebook.yml` win. Say so.

This file is written so it can be dropped into a ChatGPT plugin knowledge base. It is not a user manual and it is not a substitute for a specific run's artifacts.

---

## 1. How to read status labels

Every material claim below is tagged. Use the tag. Do not promote a lower tag because the idea appears in an older chat, a prompt, or a UI label.

| Tag | Meaning |
|-----|---------|
| **Implemented** | Present in the live pipeline or UI and backed by the cited module. |
| **Design decision** | A recorded choice about how the product should work, with a rationale in docs, changelog, or code comments. The behaviour may already be implemented. |
| **Proposed** | Described as future, parked, or placeholder. It is not the current engine. |
| **Unvalidated** | An assumption, threshold, or catalog that the code uses or the docs repeat, without a recorded empirical check against race-day observation. |
| **Stale** | A document or comment that conflicts with a later implemented path. Do not teach it as current behaviour. |

---

## 2. What the assistant is for

**Implemented product purpose.** Runflow models where participants are on a road-race course through the day, how tightly they pack, and where fields from different events meet, pass, or oppose each other. The audience is race organisers and operations planners for a multi-event marathon weekend, developed against the Fredericton Marathon shape (Full, Half, 10K, 5K, with legacy Elite/Open 5K ids still loadable).

The assistant that reads this file should be able to:

- Explain a Plan result (density, flow, junctions, motion, progression, locations) in operational language.
- Compare start-time, field-size, and pace-shape options using the formulas in this file, and say what would have to be re-run in Create to know the answer.
- Tell a developer which module owns a behaviour, and which ideas are still parked.
- Refuse to invent a mitigation quantity. Expected density after a wave change is a new analysis run, not a verbal estimate, unless the user is explicitly doing arithmetic on published inputs.

**Design decision.** ChatGPT (or any plugin built on this file) is a supporting resource to Grok Build. It preserves domain memory. It does not replace the repository, the rulebook, or a published Day Plan.

---

## 3. Product surfaces observed locally

**Implemented.** Two processes, two ports, no shared filesystem.

| App | URL observed | What it is |
|-----|----------------|------------|
| Create | `http://localhost:8080` | Build + Plan. Author the race, run analysis, inspect results, publish a Day Plan ZIP. |
| Execute | `http://localhost:8081` | Race day. Import that ZIP. Identity is `plan_id`, stored in Postgres. |

Create health on this machine returned `{"ok":true,"status":"healthy","version":"v2.0.0"}`. Execute `/ready` returned `"runtime":"execute"` and the same version string. That string is the fallback in `app/version.py` when no git tag is visible inside the container. It is not the product release. Treat `CHANGELOG.md` as the release record (v3.2.0).

**Implemented Create catalog (observed).** The Runs page listed Fredericton 2027 analyses: Saturday runs with 1 day and 2 events (about half a minute of compute) and Sunday runs with 1 day and 3 events (about 5 minutes). Descriptions included `FM2027 (SAT)`, `FM2027 (SUN)`, `FM2027 (SUN - Half Blake)`, `FM2027 10K River Trail`, `FM2027 10K University`, `FM2027 10K BAG`, and an older `Official Analysis` row with 2 days and 5 events. Those rows are local history, not a specification of the 2027 race.

**Implemented Execute catalog (observed).** Plans page actions: Import, Activate, Deactivate, Archive, Restore, Replace participants, Location sheets for volunteers, Assignments for this Day Plan. At most one plan is active. Import does not activate.

**Stale.** `README.md` still says current version v3.1.0 and describes Execute as "Reopen · Participants · Incidents". v3.2.0 replaced that with Plans, Operations, Participants, and Cases (changelog heading still says Incidents in older sections; the v3.2 nav is Plans | Operations | Participants | Cases). `docs/README.md` is dated against v3.1.0. Prefer this file and `CHANGELOG.md` for product shape.

---

## 4. Purpose, evolution, and design philosophy

### 4.1 Purpose

**Implemented.** The original scope was spatial density on shared course segments. The product grew three questions that stay separate on purpose:

1. **Density.** How many people occupy a piece of pavement at a clock time, and how that compares with Level of Service (LOS).
2. **Flow.** Which events share a segment, and who catches, passes, merges, or meets head-on.
3. **Operations projection.** When the first, the bulk, and the last modelled participant reach a place, so marshals, medical, and traffic can stand up and stand down.

Density does not read Flow's interaction counts, and Flow does not define LOS. `app/core/density/compute.py` states that independence in its module header. **Design decision.** Mixing the two produced a real bug: an older density path treated `pace` as km/h. v3.0.0 removed that path from the live clock. See section 8.

### 4.2 Evolution (release spine)

Dates are changelog dates. Detail lives in `CHANGELOG.md`.

| Release | What changed for the domain |
|---------|-----------------------------|
| v1.x through v1.8 | Density reports, temporal flow, bins, heatmaps, rulebook flagging. Hardcoded Fredericton days, events, and file paths. |
| v2.0.0 (2025-12-14) and v2.0.2 (2025-12-25) | **Design decision, now implemented.** Issue #553: no hardcoded analysis inputs. A run is whatever the API request says. `analysis.json` is the single source of truth for that run. Event names are lowercase. Start times are minutes after midnight. |
| v2.0.4–v2.0.6 | Flow-zone exports, runner-level zone participation, stricter fail-fast. |
| v2.0.8–v2.1.0 (through 2026-08-15) | Leg library, event recipes, corridor pairing, trajectory/motion clock, location timings from that clock, segment-first Flow UI, junctions. |
| v3.0.0 (2026-08-18) | **Implemented.** Density and Flow evaluate closed-form `km(t)` on `runners_snapshot.parquet`. Build / Plan / Execute chrome. Runner datasets are an immutable library. Execute race-day clock was still a placeholder. |
| v3.1.0 (2026-10-22) | Execute becomes a race-day workspace (reopen, participants, incidents). Plan gains Progression. |
| v3.2.0 (2026-11-15) | Create and Execute are separate images. Org Settings. Packages assemble courses and runners only. Static clearance playbook. Execute Operations is map-first with GPS. 5K is a first-class event. Race Roster import. |

### 4.3 Design philosophy (binding on future work)

These are **design decisions** that the live code enforces.

1. **Configuration is the source of truth.** A required value comes from the request, the package export, or `analysis.json`. Missing width, schema, start time, or runner file fails the run. `docs/dev-guides/ssot-failfast-rules.md`.
2. **One global clock.** Events start at different minutes, but every comparison uses seconds from local midnight. `docs/dev-guides/developer-guide.md` ("Global Time Grid").
3. **Names are not synonyms.** Course, leg, segment, location, and pass are different objects. `docs/architecture/domain-glossary.md`.
4. **Product name is Runflow.** Repository name stays `run-density` until a deliberate rename. Docker service for Create is `runflow-create`.
5. **Author once, snapshot, analyse, publish.** Legs are edited in the org library. Courses are frozen snapshots. A package assigns one course per event and one runner dataset, then freeze-copies the CSVs analysis will read. Plan publishes an immutable Day Plan ZIP. Execute imports that ZIP and never recomputes density.
6. **Constant pace is the model.** Hills, fatigue, walk breaks, GPS tracks, and did-not-finish are outside the engine. Say that whenever a time is quoted.
7. **Race-specific numbers are templates.** Map centre, hotspot segment ids, and suggested start times live in `app/core/race_templates/sample_fredericton.py`. v2 analysis uses the request. The template is a UI suggestion until a person applies it.
8. **No silent width or schema.** A segment without `width_m` or `schema` does not get a default in the analysis path. `DynamicWidthProvider` returning 3.0 m is a **proposed** placeholder and is not the live width source.

---

## 5. Vocabulary

**Implemented.** Canonical table is `docs/architecture/domain-glossary.md`.

| Term | Meaning |
|------|---------|
| **Leg** | Reusable GPX route in the org library. One leg can appear in many courses. |
| **Course** | Named frozen distance snapshot (for example "10K University") composed from legs at save time. Later leg edits do not change it. |
| **Segment** | Analysis interval after export. Key is `seg_id`. One leg occurrence becomes one or more segment rows. |
| **Location** | Point of interest. Human id is `loc_id`. |
| **Pass** | One timed visit to a location. Outbound and return share `loc_id` and differ by `pass_id`. |
| **Package** | Race configuration: assigned courses, a runner dataset, clearance rules, exports. Path `runflow/config/{config_id}/`. |
| **Run** | One analysis execution. Path `runflow/analysis/{run_id}/`. Immutable once written. |
| **Day Plan** | Immutable ZIP published from Plan and imported by Execute. Identity is `plan_id`, not `run_id`. |
| **Peak Window** | Clock time of the worst density bin on a segment. Field name heritage: `active_window`. It is the worst moment, not the whole time the segment is occupied. |
| **Field Window** | First-to-last modelled occupancy of a segment. |
| **Flow** | Cross-event interaction (co-presence, overtake, counterflow, merge). Artifact: `flow.csv` and zone metrics. |
| **rate** | Bin throughput in persons per second. Never call this Flow. |

**Implemented ID rule.** `seg_id` is not `leg_id`. `loc_id` is not `pass_id`. `event_duration_minutes` (an input cap, in minutes) is not `actual_event_duration` (a derived last-finisher minus gun, formatted HH:MM).

**Implemented event ids** (`app/utils/constants.py`, seed for Build → Settings; live catalog is `runflow/org/settings.json`):

| id | Distance | Offered on new packages |
|----|----------|-------------------------|
| `full` | full | yes |
| `half` | half | yes |
| `10k` | 10k | yes |
| `5k` | 5k | yes |
| `elite` | 5k | legacy; existing packages still load |
| `open` | 5k | legacy; existing packages still load |

API and CSV event names are lowercase. Display labels ("10K", "Half") are a UI concern.

---

## 6. System architecture

### 6.1 Create pipeline (canonical)

**Implemented.** `docs/architecture/canonical-paths.md`.

```text
Build (Legs, Courses, Runners, Packages, Settings)
        │  build race exports
        ▼
Package files: segments.csv, flow.csv, locations.csv, {event}.gpx, {event}_runners.csv
        │  Plan Overview → New analysis, or POST /runflow/v2/analyze
        ▼
app/core/v2/analysis_submit.py → app/core/v2/pipeline.py
        │
        ├─ analysis.json                         SSOT for this run
        ├─ trajectory (Phase 2.5)                samples.parquet + runners_snapshot.parquet
        ├─ density                               app/core/v2/density.py
        ├─ flow                                  app/core/v2/flow.py → app/core/flow/flow.py
        ├─ bins                                  app/core/v2/bins.py → app/bins_accumulator.py
        ├─ locations                             arrival_at_km on the snapshot
        └─ reports                               Density markdown; Flow CSV is the operator artifact
```

Staged stop (`--through`): `trajectory`, then `locations`, then `full`.

**Implemented storage.**

```text
runflow/analysis/{run_id}/analysis.json
runflow/analysis/{run_id}/{day}/motion/runners_snapshot.parquet
runflow/analysis/{run_id}/{day}/motion/samples.parquet
runflow/analysis/{run_id}/{day}/bins/
runflow/analysis/{run_id}/{day}/reports/
runflow/analysis/{run_id}/{day}/computation/
```

Day codes: `fri`, `sat`, `sun`, `mon`. Current product runs are one day; the day comes from the run. There is no Plan day dropdown. **Design decision** (Issue #841).

### 6.2 Plan views

**Implemented** (Tabler shell, `docs/architecture/canonical-paths.md`):

Overview, Density, Flow, Junctions, Motion, Progression, Locations.

`/segments` redirects to Density. `/reports` redirects to Overview. Overview **Exports** downloads Reports and Data Files as ZIPs.

### 6.3 Execute

**Implemented.** Separate image (`app.execute_app`). It does not mount Build/Plan routes. It does not recompute density. It imports a Day Plan and operates:

- **Plans.** Lifecycle of the ZIP. Volunteer sheet URLs `/locsheets/{plan_id}/{loc_id}` are public and do not change the active plan.
- **Operations.** Map of closed / reopen-next / reopened locations. Human confirms reopen. GPS (Traccar/OsmAnd) can show positions and SOS. GPS never writes reopen.
- **Participants.** Start roster from the plan. Can start a case.
- **Cases.** EOC scribe. Lifecycle Open / Assigned / Closed. Catalogs of reported problems and care actions have **not** been reviewed by first-aid agencies (**unvalidated** operational content inside an **implemented** screen). Changelog v3.1.0 and v3.2.0.

**Proposed.** Live race-day clock that moves clearance with the real clock (Issue #830) is parked. The clearance playbook that did ship is static. Section 16.

### 6.4 What is not the canonical path

**Stale or non-canonical**, from `docs/architecture/canonical-paths.md` and `docs/architecture/deprecation-ledger.md`:

- Flat v1 report endpoints on `app/main.py` as the way to author a race.
- Module names containing `new_`, `legacy`, or `old` as a delete signal. Several `new_*` modules are shims onto `app/core/reports/density/`.
- `generate_bins_geojson_with_temporal_windows` in `app/density_report.py`, which stamps bin times from a fixed date and a hardcoded 5.5 min/km pace. The live bin clock is the trajectory snapshot.
- `DensityAnalyzer.los_areal_thresholds` inside `app/core/density/compute.py` (bands at 0.11, 0.17, 0.20 p/m²). Operational LOS is the rulebook. Section 9.4.

---

## 7. The constant-pace clock

This is the formula every later section depends on. **Implemented** in `app/core/trajectory/crossing.py`. Model label on Progression: "Modeled constant-pace from chip times — not GPS". Metadata: `MOTION_MODEL_VERSION = constant_pace_v1`, `MOTION_TIME_SOURCE = modeled_constant_pace`.

### 7.1 Definitions

| Symbol | Unit | Source |
|--------|------|--------|
| `gun_sec` | seconds from local midnight | `start_time` (minutes) × 60 |
| `start_offset_sec` | seconds | Runner CSV `start_offset`. Missing offset is treated as 0 in the trajectory helpers. |
| `pace` | minutes per kilometre | Runner CSV `pace`. Must be > 0. Uploads reject pace > 30 min/km (`app/core/baseline/validation.py`). |
| `km` | kilometres along that event's compiled course | GPX / recipe cumulative distance |
| `distance` | kilometres | Runner CSV. One value per event file. Finish of that runner's event. |

Local midnight is a naive clock. Display timestamps for run history use `America/Halifax` (`DISPLAY_TIMEZONE`). Analysis itself is not timezone-converted minute by minute.

### 7.2 Formulas

```text
pace_sec_per_km = pace_min_per_km × 60
start_sec       = gun_sec + start_offset_sec
arrival_sec(km) = start_sec + pace_sec_per_km × km
km(t)           = (t_sec − start_sec) / pace_sec_per_km
speed_mps       = 1000 / pace_sec_per_km
```

Status of `km(t)` (`elapsed_km_at`):

- `t < start_sec` → `not_started`, km = 0
- `km >= finish_km` → `finished`, km = finish_km
- otherwise → `on_course`

**Worked check (implemented arithmetic, illustrative inputs).** Gun 07:00 is `420 × 60 = 25200` seconds. Offset 30 s. Pace 6.0 min/km. At 10 km:

```text
arrival = 25200 + 30 + (6 × 60 × 10) = 28830 s = 08:00:30
```

**Design decision (v3.0.0, Issue #862 / #869).** Density concurrency and bin windows use this closed form on `runners_snapshot.parquet`. They do not scan the 5-second `samples.parquet` grid. Flow's segment cache is filled from the same snapshot. The 5-second grid remains for Motion occupancy and Stream Passage. Locations first/last use `arrival_at_km` after the pin is projected to a course km. Do not restore the older `pace × seconds / 3600` position formula; that treated pace as km/h and inflated concurrency. A parity note in the v3.0.0 changelog: against golden run `7Te3perYQVabto9n9caJqk` (FM2027 10K River Trail), Flow.csv and Locations.csv matched v2.1.0 exactly; bin density correlation was about 0.98; density peak concurrency dropped because the old engine's km/h bug was removed.

`calculate_concurrent_runners` in `DensityAnalyzer` still contains the `/3600` expression on the fallback branch that runs only when no trajectory presence object is attached. The v2 path attaches presence. Treat the `/3600` branch as **stale** if it is ever reached.

### 7.3 Start-time contract

**Implemented.** `app/core/v2/start_time.py`.

- Unit: integer minutes after midnight.
- Inclusive range: **300–1200** (05:00–20:00).
- Not a full civil day (0–1439). A midnight start fails validation.

`event_duration_minutes` on the API is an integer from 1 to 500 (`app/api/models/v2.py`). It is a fallback when an event has no runner rows. When runners exist, duration is computed from them (section 14).

### 7.4 Sample Fredericton schedule (UI suggestion only)

**Design decision.** `app/core/race_templates/sample_fredericton.py`. Applied only if a person accepts it in the run-analysis dialog.

| Event | start_time (min) | Clock | event_duration_minutes |
|-------|------------------|-------|------------------------|
| full | 420 | 07:00 | 390 |
| half | 440 | 07:20 | 180 |
| 10k | 460 | 07:40 | 120 |
| 5k | 480 | 08:00 | 45 |
| elite (legacy) | 480 | 08:00 | 45 |
| open (legacy) | 510 | 08:30 | 75 |

**Stale relative to this table.** `docs/user-guide/flow_zones.md` (2026-01-06) narrates a Sunday example with 10K at 440 (07:20, 618 runners) and Half at 460 (07:40, 912 runners). That is a historical analysis narrative, not the template and not a rule. Any real run's starts are in its `analysis.json`.

Hotspot segment ids preserved during bin coarsening in that template: `F1`, `H1`, `J1`, `J4`, `J5`, `K1`, `L1`. Map centre: latitude 45.9620, longitude −66.6500. These are sample-course ids, not universal geography. **Design decision** (Issue #798 Phase 8): race-specific constants are not algorithm law.

---

## 8. Participant density

### 8.1 What is counted

**Implemented.** A person counts in a segment during a time bin when their constant-pace path overlaps that bin's time interval and that event's kilometre interval on the segment (`{event}_from_km`, `{event}_to_km`).

`TrajectoryPresence.count_unique` (`app/core/trajectory/presence.py`):

- Time window is half-open `[t0, t1)`.
- A runner is on course between `start_sec` and `finish_t`.
- Kilometre overlap: the runner's km span in the window intersects the event interval.
- The count is **unique `runner_id`s**, so a person is not counted twice for moving through the segment during one bin.
- Events on the segment are unioned. Someone in two events would be two rows; runner files are per event.

Segment-level areal density in `DensityAnalyzer.calculate_density_metrics`:

```text
length_m     = (to_km − from_km) × 1000
area_m2      = length_m × width_m
areal        = concurrent_runners / area_m2          # persons per m²
crowd        = concurrent_runners / length_m         # persons per m of course
```

**Design decision (Issue #251).** If several events use the segment, length is the **longest single event's** `to−from`, not the min-to-max across events. Min-to-max concatenated disjoint ranges and invented a false length.

Per-event experienced density exists (`calculate_per_event_experienced_density`) so a report can say what the Full field felt, separate from the combined occupancy.

### 8.2 Bins (the operational density surface)

**Implemented.** `app/bins_accumulator.py`, fed by positions from `fill_mapping_from_samples`.

For each segment and time window, each runner present near the window midpoint contributes one position in metres from the segment start and one speed in m/s.

```text
bin_len_m   = bin_size_km × 1000
area_m2     = bin_len_m × width_m
density     = count_in_bin / area_m2                         # p/m²
mean_speed  = sum(speed_mps in bin) / count_in_bin
rate        = density × width_m × mean_speed                 # persons per second
```

Positions are clipped to `[0, length_m)`. The last partial bin is shorter in the feature's `end_km`, but the density divisor in this function is the full `bin_len_m × width`, not the shortened length. **Unvalidated** as an operational concern: a short tail bin can understate density. Flag it if someone is reading the last bin of a segment.

**Implemented unit split** (`docs/reference/quick-reference.md`, `app/flagging.py`, `app/utilization.py`):

```text
rate_per_m_per_min = (rate_p_s / width_m) × 60
                   = density × mean_speed_mps × 60
```

Canonical stored throughput is `rate` in persons/second. `rate_per_m_per_min` is the width-normalised form the rulebook's flow thresholds use. The rulebook YAML header calls that unit "runners/min/m". Same quantity.

**Implemented defaults that are not a specific run's settings.** A run's `analysis.json` wins.

| Knob | Value in code | Where |
|------|----------------|-------|
| Spatial bin | 0.1 km (100 m); fallback 0.2 km | `DEFAULT_BIN_SIZE_KM`, `FALLBACK_BIN_SIZE_KM` |
| Bin time window | 60 s | `DEFAULT_BIN_TIME_WINDOW_SECONDS` |
| DensityConfig.bin_seconds | 30 s | `app/core/density/models.py` (older density-engine default) |
| DensityConfig.step_km | 0.3 km | same; sub-segment stepping, not the map bin |
| In-window tolerance for "who is here" | ±30 s around the window midpoint | `WINDOW_TOLERANCE_SEC` |
| Minimum segment length to analyse | 50 m | `DensityConfig.min_segment_length_m` |
| CSV numeric export | 4 decimal places | `docs/reference/quick-reference.md` |
| Recipe km rounding | 3 decimal places (1 m) | `docs/dev-guides/segment-library-2027.md` |

Bin generation can be turned off with `ENABLE_BIN_DATASET=false`.

### 8.3 Level of Service

**Implemented source of truth:** `config/density_rulebook.yml` version 2.2, read only through `app/rulebook.py`. LOS is classified from **areal density only**. Rate can change severity. Rate never changes the LOS letter.

Global bands, **inclusive upper bound** (`<=`):

| LOS | Areal density (p/m²) | Label in the rulebook |
|-----|----------------------|------------------------|
| A | 0.00–0.36 | Free flow |
| B | 0.36–0.54 | Comfortable |
| C | 0.54–0.72 | Moderate |
| D | 0.72–1.08 | Dense |
| E | 1.08–1.63 | Very dense |
| F | above 1.63, up to 999 | Extremely dense |

Map colour breaks (`MAP_DENSITY_THRESHOLDS`) match the same edges: green 0.36, yellow 0.54, orange 0.72, red 1.08.

**Implemented schema: start corral** (more tolerant). Bound in the rulebook to segment id `A1`. Flow reference 500 warn / 600 critical runners/min/m.

| LOS | p/m² |
|-----|------|
| A | 0.0–0.5 |
| B | 0.5–0.8 |
| C | 0.8–1.2 |
| D | 1.2–1.6 |
| E | 1.6–2.0 |
| F | above 2.0 |

**Implemented schema: on_course_narrow.** Rulebook binding when segment type is funnel, merge, bridge, or finish. Flow reference 300 warn / 400 critical runners/min/m. No private LOS bands; global bands apply.

**Implemented schema: on_course_open.** Rulebook binding when segment type is road, trail, or turn. No flow-reference thresholds, so rate alone does not flag. Global LOS bands apply.

**Design decision (Issue #616).** The segment row's `schema` column is what the run uses. Legal values: `start_corral`, `on_course_narrow`, `on_course_open`. A missing or unknown schema fails the load. The YAML `binding:` block documents intent; it is not a silent substitute for an empty cell.

**Unvalidated.** The numeric bands are an operational rulebook for Fredericton, described in code comments as tuned to observed density and to roughly a 10% flagging rate. They are not a cited Fruin table copied line for line. The start-corral note in `app/density_report.py` says start-corral LOS is not Fruin and that flow-rate governs safety there. Do not tell a race director these are a published highway standard unless someone has done that comparison outside this repo.

### 8.4 Flagging and sustained exposure

**Implemented** in `app/rulebook.py` `evaluate_flags`, policy from the rulebook:

- Watch density at LOS **C**. Critical density at LOS **E**.
- Utilization cohort: `"window"` (percentile computed inside the time window, course-wide).
- `utilization_pctile` in `config/density_rulebook.yml` is **90** (top 10%). The comment says this replaced 95.

Severity, highest match wins:

| Severity | Rule in `evaluate_flags` |
|----------|--------------------------|
| critical | (LOS ≥ C and utilization ≥ policy percentile) or LOS ≥ E or rate ≥ schema critical |
| caution | LOS ≥ C, or LOS ≥ C and rate ≥ schema warn |
| watch | utilization ≥ policy percentile only, or rate warn only |
| none | otherwise |

**Stale conflict to keep in view.** `config/reporting.yml` still says `utilization_pctile: 95` and "top 5%". `app/core/bin/summary.py` loads that file into `FlaggingConfig`. The live bin flagging path computes a percentile and then calls `evaluate_flags`, which thresholds with the **rulebook** value (90). `reporting.yml` also comments `min_los_flag` as "1.0 people/m²", which does not match LOS C at 0.54. When interpreting a flagged bin, use the rulebook policy and the `los_class` stored on the bin. Do not quote the reporting.yml comment as the threshold.

**Implemented operational reading** (prompt in `docs/ai-analysis/ai-analysis-prompt.md`, which is instructions to an analyst, not a measured result):

- Compare flagged duration with the Peak Window duration. A long flagged duration and a short Peak Window means the segment is elevated for a long time, not only at the single worst bin.
- The prompt's readiness labels (Operational, Operational with monitoring, Conditional, Not ready) and the cut-points it suggests (flagged bin percentage 5%, 10%, 15%, 20%; flagged duration 30, 100, 200 minutes; RES above 4.5) are **proposed analyst conventions**. They are not enforced by the engine.

### 8.5 Time over threshold and narrative smoothing

**Implemented constants.**

- Default TOT thresholds in code: 10, 20, 50, 100 (the unit in the report glossary is seconds above E/F). Confirm the column in the artifact before quoting.
- Sustained-period narrative keeps a run of the same LOS only when it lasts at least 2 minutes (`MIN_SUSTAINED_PERIOD_MINUTES`). Shorter flips are noise.

### 8.6 Runner Experience Score (RES)

**Implemented.** `app/core/v2/res.py`. Issue #573. Range 0.0–5.0. It does not recompute density. It aggregates existing segment peak density and peak rate.

Per event, weight each segment by that event's length on the segment divided by the event's total course distance (`max(to_km) − min(from_km)` across its segments). Then:

```text
rpm              = (avg_rate_p_s / avg_width_m) × 60
density_penalty  = max(0, (avg_density − 0.72) / 0.72)     # 0 below threshold
flow_penalty     = max(0, (rpm − 90) / 90)
RES              = clamp(5.0 − 2.0 × flow_penalty − 1.5 × density_penalty, 0, 5)
```

Constants: `RES_HIGH_DENSITY_THRESHOLD = 0.72` (the global LOS D edge), `RES_HIGH_FLOW_THRESHOLD = 90` runners/min/m, flow weight 2.0, density weight 1.5.

A multi-event group then weights those event scores by participant counts from `analysis.json`.

**Unvalidated.** The weights and the "5 is a perfect day" origin are engineering choices. They are not a surveyed runner-experience instrument. A low RES means the distance-weighted peaks sat above those thresholds. It does not by itself mean an injury outcome.

---

## 9. Flow, shared segments, and corridors

### 9.1 What Flow is

**Implemented.** Flow answers: on a piece of course used by two streams, how do those streams overlap in time?

`flow.csv` is the operator artifact (Issue #600). Flow markdown generation is deprecated. Pairs must exist for the requested events or analysis fails. The generator is `build_flow_csv_from_segments()` in `app/core/course/flow_csv.py`.

A flow row names `event_a`, `event_b`, each event's own km window, a `flow_type`, and a direction. `cp_km` and zone geometry are on **event A's kilometre ruler**. Event B can be at a different km on its own course when the shared pavement is not the same distance from both starts. The Fredericton example in `docs/user-guide/flow_zones.md`: on segment F1a, 10K `zone_start_km_a` = 5.8 while Half `zone_start_km_b` ≈ 2.7. That difference is course design, not a bug.

### 9.2 How shared course is authored

**Implemented.** `docs/dev-guides/segment-library-2027.md`, `docs/user-guide/race-configuration.md`.

1. **Same leg, same direction, two events.** Both recipes include the leg. Export writes one segment row with both event flags and both km windows, plus an `overtake` flow row.
2. **Same leg twice in one recipe** (out-and-back). Two occurrences, two `seg_id`s. Self-pairing is implicit. Flow emits `counterflow,bi` between the two passes, including same-event (Full outbound versus Full return).
3. **Two legs, one physical corridor, opposite directions.** `paired_with` on the leg. Pairing is symmetric (`apply_leg_pairing`). Flow emits counterflow rows for event combinations present on the two passes.
4. **Merge.** `flow_type = merge`. Junction compute treats Full and Half on the "to" streams as merge partners (`MERGE_PARTNER_EVENTS` in `app/core/junction_flow/compute.py`).

| Situation | flow_type | direction |
|-----------|-----------|-----------|
| Same way, catching and passing | `overtake` | `uni` |
| Head-on on one leg | `counterflow` | `bi` |
| One stream joins another | `merge` | `uni` |
| Keep the geometry, skip interaction analysis | `none` | as drawn |

Same-event rows with identical A and B km windows are not auto-generated. `flow_overrides` in the package manifest still exist for exceptions.

**Design decision (Issue #959).** A leg repeated in the same direction still generates overtake rows. **Design decision (Issue #961).** When the A and B kilometre ranges do not overlap, zone pass scoring uses the zone's own km boundaries rather than assuming a shared numeric range.

### 9.3 Overtake definition

**Implemented** (`app/core/flow/flow.py`, true-pass scan, and `app/overlap.py`).

Arrival at a kilometre:

```text
arrival = start_min × 60 + start_offset_sec + pace_min_per_km × 60 × km
```

A **true pass** of A over B on a segment: A arrives at the segment start **after** B (A is behind) and arrives at the segment end **before** B (A is ahead). The converse is B over A. Tolerance for "same time" is `TRUE_PASS_DETECTION_TOLERANCE_SECONDS = 2`. The scan also keeps pairs who are merely within that tolerance at a checkpoint, or "running together" within 4 seconds at both ends. Those are co-presence-like hits inside the true-pass point list. Minimum overlap duration elsewhere in flow defaults to `DEFAULT_MIN_OVERLAP_DURATION = 5` seconds.

Convergence points are searched at `DEFAULT_CONVERGENCE_STEP_KM = 0.01` (10 m). A convergence point is the first place runners from the two events actually overlap in time. No temporal overlap means no convergence point, even if `flow_type` is `overtake`.

Zones are built around those points. Conflict length defaults:

| Segment length | Conflict length |
|----------------|-----------------|
| ≤ 1.0 km | 100 m |
| 1.0–2.0 km | 150 m |
| > 2.0 km | 200 m |

`DEFAULT_CONFLICT_LENGTH_METERS = 100`. `CONVERGENCE_POINT_TOLERANCE_KM = 0.1`. The January 2026 user guide's "zones are ~100–150 m" matches the short and medium bands.

**Implemented count semantics.** Read the field, then the artifact.

- Zone metric `overtaking_a` / `overtaking_b` in the engine is the set of runners **who did the passing** (Issue #552 comment: count the overtaker, not the person who was passed). Separate sets track who was overtaken.
- `docs/user-guide/fz_runners.md` records a real example: zone A3a index 8 had `overtaking_b = 188` while `fz_runners` listed 54 distinct side-B runners in the overtaking role. The zone figure can be a **total of pass events**. The runner file is **who**, once per role per zone. It does not store how many times, or who passed whom.
- `docs/user-guide/flow_zones.md` describes `overtaking_b = 31` on A2a as "31 unique 10K runners were passed". That sentence conflicts with Issue #552 and with the fz_runners guide. **Stale** as a definition. Use it only as a narrative of that Sunday file. For a new run, read the column meaning off the code path above, and prefer `fz_runners` when the question is "who".

Other zone fields, as documented and consistent with the code's set logic:

| Field | Meaning |
|-------|---------|
| `overtaken_a` / `overtaken_b` | Distinct runners on that side who were passed at least once in the zone |
| `copresence_a` / `copresence_b` | Distinct runners co-located long enough to meet the dwell rule, not merely a fly-by |
| `unique_encounters` | Distinct A–B pairs that met the proximity test. Can be large when overtaking and copresence are both zero, because a brief bin co-location counts as an encounter and not as a classified interaction |
| `participants_involved` | Union of bibs across overtaking, overtaken, and copresence |
| `multi_category_runners` | Bibs that appear in more than one of those categories |

Copresence can be zero while overtaking is positive: a fast pass that never dwells.

**Implemented performance split.** Small zones use `calculate_zone_metrics_vectorized_direct` (all pairs in memory). Large zones use `calculate_zone_metrics_vectorized_binned` (time bins of `TEMPORAL_BINNING_THRESHOLD_MINUTES = 10` when overlap is long; spatial bins when the conflict zone exceeds `SPATIAL_BINNING_THRESHOLD_METERS = 100`). As of 2026-01 both paths return runner sets for `fz_runners`. **Design decision:** direct path for precision, binned path to stay in memory.

`SUSPICIOUS_OVERTAKING_RATE_THRESHOLD = 0.5` flags an overtaking rate above 50% of the field as suspicious. That flag is a data-quality tripwire, not a medical threshold. **Unvalidated** as a universal cutoff.

Pace-similarity labels in `app/utils/constants.py`: within 1.0 min/km is "similar"; 2.0 min/km is the moderate-difference threshold. These are narrative helpers.

### 9.4 Junctions

**Implemented.** `app/core/junction_flow/compute.py`. Constant-pace presence at an authored junction node.

- Default nearby proximity: **20 m** (`JUNCTION_SEGMENT_PROXIMITY_M`).
- Node dwell for co-presence gating: **30 s** (`NODE_DWELL_SEC`).
- Runners are split into quintiles of pace within the event. Quintile 1 is the fast end (lowest min/km). Quintile 5 is the slow end. `qcut` into 5 bins; if paces are too coarse, rank-based bins are used.
- Roles include crossing, crossed, joining, through.

### 9.5 Motion

**Implemented.** Consumer of the 5-second sample grid, not a second physics model.

| Constant | Value | Role |
|----------|-------|------|
| `MOTION_SAMPLE_INTERVAL_SEC` | 5 | Sample grid |
| `MOTION_DEFAULT_PLACE_BUFFER_M` | 30 | Default place half-width |
| `MOTION_STREAM_WINDOW_SEC` | 300 | Stream Passage reporting bucket |
| `MOTION_VISIT_KM_GAP` | 0.5 km | Split visit episodes |
| `MOTION_QUINTILE_PARTNER_DWELL_SEC` | 300 | Nearest-partner pairing window |

**Design decision, written into the code** (`app/core/motion/movement_drilldown.py`): Stream Passage volumes are same-window concurrent stream presence. They are not proof that two people met or crossed. The quintile matrix pairs each entry on the row stream with the nearest entry on the column stream inside the same reporting window.

---

## 10. Pace distributions and forecasting

### 10.1 Runner file contract

**Implemented.** One CSV per event, named `{event}_runners.csv`. Required columns: `event`, `runner_id`, `pace`, `distance`. `start_offset` is the per-runner stagger in seconds. Within one file, `distance` is a single value. `runner_id` is unique inside the file. Across files in one dataset, `runner_id` is unique (Issue #852). Pace must be positive and at most 30 min/km.

Race Roster import is implemented (Issue #965): actuals can be imported; a scenario is a **new** dataset with `source_dataset_id` lineage. Datasets are immutable. Editing a forecast means creating another dataset, not overwriting the actuals.

A package stores `runners_dataset_id` and freeze-copies the event files it needs. Analysis reads the package copies. Extra event files in the dataset are allowed. A dataset that lacks one of the package's events cannot be assigned.

### 10.2 Baseline percentiles

**Implemented.** `app/core/baseline/calculator.py`.

Sort pace ascending (fast first, because the unit is min/km). Quantiles at 0, 5, 25, 50, 75, 95, 100:

| Name | Quantile | Band used for sampling |
|------|----------|------------------------|
| P00 | minimum (lead pace) | fastest 5%: 0.00–0.05 |
| P05 | 5th | |
| P25 | 25th | next 20%: 0.05–0.25 |
| P50 | median | mid 50%: 0.25–0.75 |
| P75 | 75th | |
| P95 | 95th | bottom 20%: 0.75–0.95 |
| P100 | maximum (last pace) | slowest 5%: 0.95–1.00 |

"Fast" is a **smaller** min/km. A positive pace-change percentage makes people slower.

### 10.3 Scenario generation

**Implemented.** `app/core/baseline/generator.py`. Issue #676.

- Percentile-shaped pace change: anchors at those seven quantiles, piecewise linear multiplier `1 + chg_pXX`, applied by the runner's rank in the current file, then re-sorted so pace stays monotonic.
- New runners, when the field grows: uniform random rank inside the band, pace interpolated on the new quantile anchors, `start_offset` sampled from the baseline offsets. The code comment says "no skew".
- Headcount allocation uses the band shares 5 / 20 / 50 / 20 / 5. Floor, then remainder handed out in order mid_50, next_20, bottom_20, fastest_5, slowest_5.
- Issue #958: preview and create can share a deterministic random generator. If they do not, two clicks can differ. Treat an unseeded preview as **unvalidated** against the file that will actually be saved, and re-check the saved CSV.

**Unvalidated.** The generator assumes the historical shape, stretched at the quantile anchors, is the right forecast. It does not model a new course profile, weather, or a charity wave. Those are judgement outside the file.

### 10.4 What forecasting is not

**Design decision.** Runflow does not fit a parametric distribution (no lognormal, no declared Gaussian). The forecast is the empirical pace list, optionally warped at seven quantiles and resampled. Finish-time waves (section 14) are a histogram of that list, not a regression.

---

## 11. Course segmentation

**Implemented authoring.** `docs/user-guide/race-configuration.md`.

```text
Org legs  →  named courses (frozen)  →  package assigns one course per event
        →  Build race exports  →  segments.csv + flow.csv + locations.csv + {event}.gpx
```

A segment row carries at least: `seg_id`, `seg_label`, `width_m`, `schema`, `direction`, `flow_type`, a `y`/`n` flag per event, and `{event}_from_km` / `{event}_to_km` for each event that uses it.

`width_m` is usable width for density (the user guide's examples: 1.5 m for a trail lane, 3.0 m for a full trail). It is an authored number. It is not measured from imagery in the live path.

**Implemented location projection.**

| Constant | Value | Meaning |
|----------|-------|---------|
| `LOCATION_SNAP_THRESHOLD_M` | 50 m | Farthest a pin may sit from the centreline and still project |
| `LOCATION_SEGMENT_CLAMP_M` | 50 m | A pin that projects slightly past a segment end is clamped in, rather than timed at the segment midpoint |
| `LOCATION_SETUP_BUFFER_MINUTES` | 45 min | `loc_start` sits this far before the earliest runner start |
| `LOCATION_MAP_RADIUS_M` | 400 m | Snapshot map around a location |

Off-course types include `traffic` and `extract`. Aid and extract pins are not forced onto the line the way an on-course pin is (`LEG_MAP_NO_SNAP_LOCATION_TYPES`). Location type `course` was merged into `traffic` with an on/off-course placement (Issue #948).

Stitch tolerance for joining leg GPX is `STITCH_TOLERANCE_M` in the segment library. Per-event kilometres are measured along the stitched polyline and rounded to 1 m so location reports and GPX slices agree (Issue #786).

**Design decision.** Server-owned recipe kilometres must not be overwritten by a stale browser save (`_preserve_recipe_segment_kms`). A fresh apply writes freshly measured km.

---

## 12. Staggered starts and event architecture

Three different "staggers" exist. Keep them apart.

| Mechanism | Unit | Where it lives | What it does |
|-----------|------|----------------|--------------|
| Event gun | minutes after midnight, 300–1200 | Package / analysis request | Whole event starts together on the global clock |
| `start_offset` | seconds after that gun | Each runner row | Chip or corral delay for one person |
| Within-event waves | not a separate engine | Operational advice in the rulebook | Start-corral mitigations say "hold the next wave 30–60 s" or "insert 15–30 s between pulses". Those sentences are rulebook text. They change the model only if someone edits offsets or guns and re-runs |

**Implemented.** All events share one time axis anchored at the earliest gun. A later event is not shifted onto a private clock. That is what makes a 07:00 marathon and a 07:40 10K occupy the same bridge at a comparable timestamp.

**Implemented day model.** A run has a day because its events do. Saturday and Sunday are separate runs in the current catalog (one day each). An older "Official Analysis" row in the local Runs list had 2 days and 5 events; multi-day in one run is historically supported (`event_summary` in `analysis.json`, Issue #566) and is not the current Plan UX default.

**Design decision.** Elite and Open remain legacy 5K-distance event ids so old packages open. New packages are offered Full, Half, 10K, and 5K. The org settings file can evolve the catalog; `RACE_EVENTS` in `app/utils/constants.py` is the seed.

**Unvalidated as a planning rule, implemented as text.** Start-corral actions in the rulebook ("reduce wave size by 10–20%", "extra 15–30 s") are operational suggestions attached to the schema. The engine does not simulate a pulse gate. To test a wave plan, encode it as `start_offset` values or as separate event guns and run analysis again.

---

## 13. Lead, last, and location timing

All of these use section 7. They answer different questions. Quoting "the last runner" without saying which definition is a common planning error.

### 13.1 Predicted finish of an event

**Implemented.** `app/core/v2/timings.py`.

```text
finish_sec = gun_sec + start_offset_sec + pace_min_per_km × 60 × distance_km
first      = min(finish_sec) over runners in the event
last       = max(finish_sec) over runners in the event
actual_event_duration = last − gun          # HH:MM, clamped at 0
```

If the event has no runner rows, last finisher falls back to `gun + event_duration_minutes`.

Day start is the earliest gun. Day first finisher is the earliest event first. Day last finisher is the latest event last. Day end follows that last finisher.

**Implemented finish waves (Issue #743).** Finishes are counted in 20-minute blocks aligned inside each hour: 00–19:59, 20–39:59, 40–59:59. A finish exactly at HH:20:00 belongs to the second block. Empty blocks are omitted. Each block has per-event rows plus an `all` row. Output columns: `day`, `time_window_start`, `time_window_end`, `event`, `count`.

### 13.2 Location first, peak, last

**Implemented.** `app/location_report.py` `compute_timing_window`. Arrivals are `arrival_at_km` at the projected course km, per pass, and also per event (Issue #828).

Sort arrival seconds:

- `first_runner` = earliest
- `last_runner` = latest
- `peak_start` = the arrival at index `floor(n × 0.25)`
- `peak_end` = the arrival at index `floor(n × 0.75)`

One runner: peak collapses to that single time.

This peak is the **middle half of arrivals at a point**. It is not the density Peak Window, and it is not LOS.

### 13.3 Progression: Lead, Mid-pack, Last

**Implemented.** `frontend/static/js/map/progression.js` and `app/core/progression/payload.py`.

The map interpolates the whole snapshot on the event GPX (downsampled to at most 400 points).

| Marker | Rule |
|--------|------|
| **Lead** | On-course runner with the greatest km at clock t. When the current leader's status becomes `finished`, Lead is cleared. The engine does **not** promote the second person. |
| **Mid-pack** | One fixed person, chosen up front: sort the event by modelled finish time, tie-break `runner_id`, index `floor(0.50 × (n − 1))`. Late chips stay in this sort. |
| **Last** | On-course runner with the smallest km, among people whose `start_offset` is at or below the **99th percentile of start offsets** in that event: index `floor(0.99 × (n − 1))` on the sorted offsets. Offsets later than that cap do not inherit Last. When the main-wave tail has finished, Last is cleared rather than handed to a late chip. |

**Design decision (Issues #881, #885).** The wallboard "course-active window" is a different object again: first modelled start through last modelled finish, and late chips **do** extend it. Clock t0 for the replay is the first gun, not the first chip.

### 13.4 Clearance versus last runner

**Implemented.** `app/core/clearance/playbook.py`. The static playbook's clear time for a location is `last_runner` from the locations report (the maximum if several rows share a subject). It does not use the density peak and it does not use Stream Passage. Pair and group rules are AND-logic, cycle-checked, authored on the package Clearance tab (`clearance_rules.json`).

**Proposed.** A live clearance clock that advances with race morning (Issue #830) is parked. v3.1.0 already said reopen uses Plan `loc_end` plus a human confirm. GPS and SOS do not auto-reopen a location.

### 13.5 Which "last" to use in a planning sentence

| Question | Use |
|----------|-----|
| When is the course empty of this event? | `actual` last finisher, or Progression course-active end. Includes late chips. |
| When can a marshal at a point expect the bulk? | Location `peak_start`–`peak_end` (P25–P75 of arrivals). |
| When is a point clear of modelled traffic? | Location `last_runner`. This is what the static playbook uses. |
| Who is at the back of the mass start on the Progression map? | Last, with the 99th-percentile offset cap. A sweeper with a huge offset will not wear this marker. |
| When was density worst on a segment? | Peak Window. Not a person. |

---

## 14. Assumptions, constraints, and limitations

### 14.1 Model assumptions (implemented, and unvalidated against stopwatch reality)

The engine assumes all of the following. None of them is a measured race-day residual in this repository.

1. Pace is constant from gun to finish. No hills, no fade, no walk breaks, no toilet stops.
2. The course distance in the runner file matches the GPX the event was stitched from. A mismatch moves every arrival.
3. People stay on the centreline of an authored width. Lateral weaving is not modelled. Density is count divided by `length × width`, which is a spatial average across the bin, not a local pack inside the bin.
4. `width_m` is the usable width the organiser typed. Cones, parked cars, and spectators shrinking the road are invisible unless someone edits width and re-runs.
5. Everyone in the file starts and finishes. There is no DNF process in the clock. A person who will drop out still occupies the course to the finish in the model.
6. `start_offset` is the only within-event delay. Corral behaviour that is not in the file does not exist.
7. Interaction is pairwise on a shared segment or at a junction node. A crowd forming off the GPX (bag check, toilet queue) is out of scope.
8. Motion "together" means "inside the same 5-minute reporting bucket", unless a tighter dwell is applied. The code says this explicitly.
9. Unique-runner density counts assume one row per person per event. Duplicate `runner_id` inside a file is rejected at upload. Duplicate people under two bibs would double-count.

### 14.2 Structural constraints the model will show and cannot remove

**Design decision**, reflected in the analyst prompt and in the rulebook mitigations:

- A narrow authored width raises areal density linearly. Half the width doubles density for the same count.
- A shared segment with staggered guns creates a catch zone whose location moves with the pace gap and the start gap. Changing the gap requires a new run.
- Counterflow on a corridor pair is a geometry fact. The model can time it. It cannot invent a second bridge.
- Start-corral schema expects flow-rate management (pulses), and the density number alone is the wrong safety sentence there. The rulebook says so.

### 14.3 Known numerical and product limitations

| Item | Status |
|------|--------|
| Short final spatial bin uses full `bin_len_m` as the area divisor | Implemented behaviour; density in that bin is biased low. Unvalidated how often planners read it. |
| `DensityAnalyzer` local LOS table (0.11 / 0.17 p/m²) | Stale relative to the rulebook. Do not quote it. |
| GeoJSON helper with pace 5.5 min/km and a fixed 2025-05-11 timestamp | Stale path. Not the bin clock. |
| `reporting.yml` utilization P95 versus rulebook P90 | Both files exist. Live `evaluate_flags` uses the rulebook. |
| Rulebook flow units in the YAML header versus canonical `rate` in p/s | Both are implemented. Convert with section 8.2 before comparing a bin `rate` to 300 runners/min/m. |
| Flow zone user guide versus overtaker-versus-overtaken | Stale guide sentences. Section 9.3. |
| README and docs index still describe v3.1.0 Execute | Stale. Section 3. |
| Health endpoint version `v2.0.0` inside containers without git tags | Implemented fallback. Not the release. |
| First-aid problem and care catalogs | Implemented as pick-lists. Unvalidated clinically. Changelog states they have not been reviewed by first-aid agencies. |
| Clearance playbook | Implemented as static `last_runner` logic. It is not a crowd-dynamics clearance model. |
| Dynamic width from GPX | Proposed. The class returns 3.0 m and is not the analysis width. |
| `fz_runners` | Implemented for who-was-involved. Pairwise "who passed whom" and pass counts per runner are not in that file. The audit parquet is the detailed pairwise store. |
| Runner Experience Score weights | Implemented. Unvalidated as a human-factors score. |
| LOS band origins | Implemented policy. Unvalidated against a cited external standard. |
| Scenario RNG | Implemented. Unseeded preview can differ from the saved file. |

---

## 15. Architectural and analytical decisions, with rationale

| Decision | Rationale recorded in the repo | Status |
|----------|--------------------------------|--------|
| `analysis.json` per run, no hardcoded Saturday/Sunday event lists | Issue #553. The same binary must run a 10K-only test and a three-event Sunday. | Implemented |
| Fail the run when schema, width, or files are missing | Silent defaults (width 3 m, schema `on_course_open`) had produced plausible wrong reports. `ssot-failfast-rules.md`. | Implemented |
| Density and Flow are separate engines | Density counts everyone. Flow counts interactions. Sharing counts double-counted or dropped people. | Implemented |
| Closed-form `km(t)` on the snapshot | The 5 s grid was expensive and the old pace unit bug lived in the density loop. One formula for locations, progression, density, and flow. v3.0.0. | Implemented |
| Keep the 5 s grid for Motion | Stream Passage needs enter/exit samples. The grid is a consumer, not the clock. | Implemented |
| Legs in an org library, courses as snapshots | Fix a road once; freeze a course so a package does not change under a later edit. | Implemented |
| Corridor pairing instead of one bidirectional scribble | Opposing traffic needs two km rulers. A single line cannot time outbound and return. Issue #785. | Implemented |
| Event A's km ruler on flow zones | One spatial frame for the zone index even when event B's odometer differs. | Implemented |
| Overtake counted on the passer; overtaken stored separately | Issue #552. A single number cannot mean both "who passed" and "who was passed". | Implemented |
| `fz_runners` stores presence in a role, not every pass | Avoids row explosion. The guide states this as a deliberate trade. | Implemented |
| LOS from areal density only | Rate and LOS were being conflated. `app/rulebook.py` module header. | Implemented |
| Start corral has its own LOS and flow references | A start pen is not an open road. Flow rate is the safety sentence. | Implemented |
| Global clock, per-event guns | Staggered starts are the thing the product exists to study. | Implemented |
| Create publishes a ZIP; Execute does not recompute | Race morning must stay up if analysis data is large. Execute image is purpose-built (`Dockerfile.execute`). v3.2.0 records a Sunday ZIP smoke: image about 299 MB, `/ready` first response about 309 ms. Those figures are a recorded measurement for that build, not a permanent SLA. | Implemented |
| Human confirms reopen; GPS does not | A position fix is not evidence the road is clear. Issues #925, #928. | Implemented |
| Static clearance uses `last_runner` | Peak density can end long before the last person. Standing down at the peak would strand the tail. Issue #832, as shipped in v3.2.0. | Implemented |
| Progression Lead does not promote a successor | The operational question "has the leader gone" is different from "who is first now". | Implemented |
| Progression Last ignores the extreme offset tail | A late chip was painting "Last" and hiding the mass field. The 99th percentile cap is the implemented compromise. | Implemented |
| Mid-pack is one P50 finisher, not a moving percentile | A stable person can be explained. A percentile that changes identity every frame cannot. Issue #885. | Implemented |
| Course-active window includes late chips | Clear-the-road time must include them even if the map marker does not. Issue #881. | Implemented |
| Vanilla JS, Jinja, Leaflet, no SPA build | `docs/dev-guides/developer-guide.md`. One image, no Node toolchain. | Implemented |
| Product vocabulary frozen in the glossary | Agents were inventing `segment_id` versus `seg_id` and breaking CSVs. Issue #798. | Implemented |
| Live clearance clock | Needs a race-morning timebase and a scientific clearance model. Parked as #830. | Proposed |
| Clinical review of case catalogs | Named as not done. | Proposed / unvalidated |
| GPX-derived width | Placeholder only. | Proposed |

---

## 16. Validation

### 16.1 What is validated in software

**Implemented.**

- Unit tests cover start-time range, glossary presence, corridor pairing symmetry, flow CSV pairing, recipe kilometres not overwritten by stale saves, org-versus-package leg resolution, clearance rule cycles, runner dataset assignment, and a long list of issue-numbered regressions under `tests/unit/`.
- GitHub Actions: Code Quality (flake8, black, isort on `app/`) and combined-image route smoke (`docs/dev-guides/release-preservation.md`).
- Runner upload validation: columns, positive pace, pace ≤ 30, unique `runner_id`, single distance.
- `flow.csv` must contain the pairs the run asks for, or the run fails.
- v3.0.0 changelog records a parity check against golden run `7Te3perYQVabto9n9caJqk`: Flow.csv and Locations.csv exact versus v2.1.0; bin density correlation about 0.98; peak concurrency changed because the km/h bug was removed. That is a software-to-software check, not a check against chip mats.
- `config/reporting.yml` contains CI guardrails (`max_p95_abs_rel_err: 0.02`, flow validation against `data/flow_expected_results.csv`). Treat those as historical reconciliation gates. Confirm a given workflow still runs them before citing a current pass.

### 16.2 What is not validated

**Unvalidated**, and the assistant should say so:

- No published comparison in this repository of modelled arrival versus Fredericton chip times, mat splits, or GPS.
- LOS bands and RES weights are policy, not a fit to incident logs.
- The 2-second true-pass tolerance, 5-second minimum overlap, 30-second junction dwell, and 50% suspicious-overtake flag are engineering constants.
- Case-type and care-action lists are not agency-approved.
- A scenario file is not a forecast skill score. It is the baseline shape with the requested quantile edits.

### 16.3 How to validate a planning claim

**Design decision for the assistant.**

1. Name the run id and the `analysis.json` inputs (events, guns, runner file, segment width).
2. Quote the metric with its unit and its definition from this file (Peak Window versus `last_runner` versus Lead).
3. If the claim is "what if we move Half by 10 minutes" or "what if the field is 20% larger", the validated method is a new runner dataset and a new analysis run. Arithmetic on a single peak (scale density by headcount) is a first-order sketch only when width, pace shape, and stagger stay fixed, and it ignores overtake location. Label that sketch as unvalidated.
4. Do not invent marshal counts, medical staffing, or a density reduction in p/m² from a prose mitigation.

---

## 17. Outstanding development priorities

Taken from the v3.1.0 and v3.2.0 "not in this release" notes, parked issue numbers, deprecation ledger, and code that is explicitly a placeholder. The `[Unreleased]` changelog section is empty, so this list is the open design residue, not a committed sprint.

| Priority | Status | Why it matters |
|----------|--------|----------------|
| Live race-day clock, Issue #830 | Proposed, parked | Execute can display modelled `last_runner` and a human reopen. It does not move a clearance recommendation as the morning clock advances. |
| Scientific clearance model on top of #832 | Proposed | The shipped playbook is AND-rules over `last_runner`. It does not model how long a marshal needs after the last person, or density decay. |
| Clinical review of incident problem and care catalogs | Unvalidated content in an implemented screen | The changelog says first-aid agencies have not reviewed them. Do not present the lists as medical protocol. |
| Remove `new_*` shims after one release | Design decision, deprecation ledger | `app/new_density_report.py`, `app/new_density_template_engine.py`, `app/new_flagging.py` re-export the canonical package. |
| Retire unused `segments.html` and `reports.html` templates | Proposed in the deprecation ledger | Routes already redirect. |
| Rename residual `bin_km` / `run-density` runtime labels | Design decision, deferred | Glossary says rename opportunistically. Do not start a new identifier with `run-density`. |
| Dynamic width from GPX | Proposed placeholder | Until it exists, width is authored and density scales with that number. |
| Pairwise overtake export in the always-on flow artifacts | Proposed by the flow-zone guide's "future" notes; partially superseded | `fz_runners` answers who. It still does not answer how many times or which bib. Audit parquet is the heavy store. |
| Flow markdown | Deprecated | Keep teaching `flow.csv` and the Flow UI. |
| Single utilization percentile | Inconsistency, not a feature | Rulebook 90 versus `reporting.yml` 95. A future edit should make one file the authority and delete the other number. |
| README / docs index caught up to v3.2.0 | Stale docs | Execute nav, version banner, and "placeholder Execute" sentences in older docs will mislead an assistant that trusts `README.md` over `CHANGELOG.md`. |

---

## 18. Source index

Read these first when the repository is available. This document paraphrases them; it does not replace them.

| Topic | Path |
|-------|------|
| Product overview (partially stale on version and Execute nav) | `README.md` |
| Release truth | `CHANGELOG.md` |
| Vocabulary | `docs/architecture/domain-glossary.md` |
| Live call graph | `docs/architecture/canonical-paths.md` |
| What may be deleted | `docs/architecture/deprecation-ledger.md` |
| Templates versus algorithm law | `docs/architecture/race-templates.md` |
| Fail-fast rules | `docs/dev-guides/ssot-failfast-rules.md` |
| v2 developer principles, global clock | `docs/dev-guides/developer-guide.md` |
| Leg library and corridor pairing | `docs/dev-guides/segment-library-2027.md` |
| Authoring workflow | `docs/user-guide/race-configuration.md` |
| Field names and the Flow-versus-rate rule | `docs/reference/quick-reference.md` |
| Flow zone narrative (treat definitions with care; section 9.3) | `docs/user-guide/flow_zones.md` |
| Who-was-in-the-zone file | `docs/user-guide/fz_runners.md` |
| Analyst prompt and readiness labels | `docs/ai-analysis/ai-analysis-prompt.md` |
| LOS, schemas, flag policy | `config/density_rulebook.yml`, `app/rulebook.py` |
| Reporting config (watch the P95 conflict) | `config/reporting.yml` |
| Clock | `app/core/trajectory/crossing.py`, `app/core/trajectory/presence.py` |
| Start-time contract | `app/core/v2/start_time.py` |
| Bin density and rate | `app/bins_accumulator.py` |
| Segment density | `app/core/density/compute.py`, `app/core/density/models.py` |
| Flow engine | `app/core/flow/flow.py`, `app/overlap.py`, `app/core/course/flow_csv.py` |
| Junctions | `app/core/junction_flow/compute.py` |
| Motion semantics | `app/core/motion/movement_drilldown.py`, `app/core/motion/stream_passage.py` |
| Finish times and 20-minute waves | `app/core/v2/timings.py` |
| Location first/peak/last | `app/location_report.py` |
| Progression Lead / Mid-pack / Last | `app/core/progression/payload.py`, `frontend/static/js/map/progression.js` |
| RES | `app/core/v2/res.py` |
| Pace forecast | `app/core/baseline/calculator.py`, `app/core/baseline/generator.py`, `app/core/baseline/validation.py` |
| Clearance playbook | `app/core/clearance/playbook.py` |
| Constants | `app/utils/constants.py` |
| Fredericton UI suggestions | `app/core/race_templates/sample_fredericton.py` |
| Pipeline entry | `app/core/v2/pipeline.py`, `docs/architecture/canonical-paths.md` |

---

## 19. Formula card

Copied here so a planning conversation can proceed without opening the repository. Units are part of the formula. Dropping them is how the km/h bug happened.

```text
pace_sec_per_km = pace_min_per_km × 60
start_sec       = start_time_min × 60 + start_offset_sec
arrival_sec(km) = start_sec + pace_sec_per_km × km
km(t)           = (t_sec − start_sec) / pace_sec_per_km          # before finish
speed_mps       = 1000 / pace_sec_per_km

areal_density   = concurrent_runners / (length_m × width_m)      # p/m²
crowd_density   = concurrent_runners / length_m                  # p/m
bin_density     = count_in_bin / (bin_len_m × width_m)           # p/m²
rate_p_s        = bin_density × width_m × mean_speed_mps         # persons/second
rate_per_m_min  = (rate_p_s / width_m) × 60                      # persons/min/m

RES = clamp(5 − 2×flow_penalty − 1.5×density_penalty, 0, 5)
density_penalty = max(0, (d − 0.72) / 0.72)
flow_penalty    = max(0, (rpm − 90) / 90)

Mid-pack index  = floor(0.50 × (n − 1))          # by modelled finish time
Last offset cap = offset at floor(0.99 × (n − 1))  # by start_offset
Location peak   = arrivals at floor(0.25 n) and floor(0.75 n)
```

Global LOS inclusive edges (p/m²): 0.36, 0.54, 0.72, 1.08, 1.63. Start-corral edges: 0.5, 0.8, 1.2, 1.6, 2.0. Start time legal range: 300–1200 minutes after midnight.
