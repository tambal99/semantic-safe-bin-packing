# IR-BPP (REF5) validation (Phase 2, Task 3.2)

Data:
- `audit_raw/irbpp_stageB.csv` and `_summary.json`: Stage B, 0.20 m container.
- `audit_raw/irbpp_H030.csv` and `_summary.json`: 30 cm diagnostic.
- `audit_raw/geometry_{kitchen,opa}.csv`: exact geometry audit of the final poses (tunnelling check).

Script: `audit/phase2/irbpp_validation.py`, which only reads the records written by the adapter.
Logs: `logs/stageB_*.log`.

## 1. Effective runtime environment (logged by the adapter in every record, `ref5_info.runtime_env`)

| quantity | value |
|---|---|
| bin, simulation units | 32 × 32 × 20 (scale 100 per metre) |
| bin, metres | 0.32 × 0.32 × 0.20 (requested 0.32 × 0.32 × 0.20) |
| walls / floor | 0.20 m high walls, 0.01 m thick, 0.01 m floor (5 floor bodies) |
| policy training bin | 0.32 × 0.32 × **0.30** m. The released IR-BPP policy was trained with 30 cm walls. |
| gravity / time step / solver | −10 (sim units), 1/240 s, 10 iterations |
| in-loop settle rule | `simulateToQuasistatic`: up to 5 batches × 100 steps. Stops when the new body's linear and angular velocity < 0.01. Fails if the new body's AABB centre leaves the bin. |
| collision geometry in IR-BPP | convex hull of the stable-pose mesh, exported by the adapter |

## 2. Stages, as recorded per object (`ref5_info.stages`)

1. **planned**: IR-BPP's chosen cell, rotation and minimum corner (`planned_flb`).
2. **accepted**: the pose at which the body is spawned (quaternion, AABB).
3. **in-loop settled**: the pose after IR-BPP's own settling, plus an ok/fail flag.
4. **IR-BPP end of episode**: the pose of every body after all objects are placed. Later bodies can
   push earlier ones.
5. **common final evaluation**: the same as for every other planner.
   - The end-of-episode placements are re-simulated in the common V-HACD simulation, with the
     orientation applied once.
   - Objects outside the container by more than 5 mm at the IR-BPP end of episode count as not
     packed.
   - Objects that leave the container in the common simulation count as escaped. They are
     excluded from retained utilization and from settled Y_safe (`escapes counted as failures`).

## 3. Stage B results (seeds 0–2, sums over 3 episodes, 90 input objects per cell)

| dataset | config | attempted | in-loop fail | outside at IR-BPP end (> 5 mm) | dropped > 2 cm after acceptance | packed (common) | retained | escaped | retained mesh util % |
|---|---|---|---|---|---|---|---|---|---|
| Kitchen | REF5 | 75 | 0 | 1 | 3 | 74 | 54 | 20 | 40.3 |
| Kitchen | REF5_L1 | 68 | 0 | 0 | 5 | 68 | 53 | 15 | 39.1 |
| Kitchen | REF5_CTX_DET | 66 | 0 | 2 | 8 | 64 | 50 | 14 | 36.1 |
| Kitchen | REF5_CTX_LLM | 65 | 0 | 1 | 5 | 64 | 52 | 12 | 37.1 |
| OPA | REF5 | 64 | 0 | 18 | 21 | 46 | 45 | 1 | 20.0 |
| OPA | REF5_L1 | 62 | 1 | 13 | 14 | 48 | 47 | 1 | 22.6 |
| OPA | REF5_CTX_DET | 61 | 0 | 15 | 21 | 46 | 45 | 1 | 25.8 |
| OPA | REF5_CTX_LLM | 61 | 0 | 9 | 19 | 52 | 51 | 1 | 22.1 |

- `attempted` excludes the objects for which IR-BPP had no feasible candidate. There were 3–7
  per episode in Kitchen and 6–12 in OPA (`n_no_candidate` in the csv).
- **IR-BPP's own success flag is almost never triggered**: 1 in-loop failure in 522 attempts. This
  is because the flag tests only the new body's AABB centre.
- **The losses appear later:**
  - **Kitchen:** up to 8 of about 25 packed objects per episode escape in the common simulation
    (20/74 for REF5).
  - **OPA:** IR-BPP's end-of-episode state already has 9–18 objects per cell outside the
    footprint by more than 5 mm (up to 15 cm). These count as not packed. A further 1 escapes.
  - Objects pushed after acceptance (drops > 2 cm) are frequent in OPA: 14–21 per cell.

## 4. The 30 cm diagnostic (REF5 only, deterministic, `SEMPACK_CONTAINER_H=0.30`)

In this diagnostic the planner, IR-BPP's bin and the common evaluation all use the 30 cm container
on which the released policy was trained.

| dataset | H | attempted | outside at IR-BPP end | dropped > 2 cm | packed (common) | retained | escaped | retained mesh util % |
|---|---|---|---|---|---|---|---|---|
| Kitchen | 0.20 | 75 | 1 | 3 | 74 | 54 | 20 | 40.3 |
| Kitchen | 0.30 | 88 | 0 | 6 | 88 | 71 | 17 | 37.5 |
| OPA | 0.20 | 64 | 18 | 21 | 46 | 45 | 1 | 20.0 |
| OPA | 0.30 | 70 | 21 | 41 | 49 | 48 | 1 | 16.6 |

Reading:
- **Kitchen.** The taller bin lets IR-BPP place almost all objects: 88/90 against 75/90. About
  19 % still escape in the common simulation (17/88), against 27 % at 0.20 m.
- **OPA.** The objects outside the footprint at IR-BPP's end of episode **do not decrease** with
  30 cm walls: 21 against 18. Pushed objects double: 41 against 21.
  - So the OPA losses are not caused by the 0.20 m wall height. They come from IR-BPP's in-episode
    dynamics with these (large, convex-hull-simulated) objects.
  - The 0.20 m container therefore does not by itself explain IR-BPP's weaker OPA results.
- These are 3 seeds per cell, deterministic. They are a diagnostic, not part of the comparison.

## 5. Tunnelling check

Argument:
- IR-BPP simulates every object as its convex hull, and the real mesh lies inside its hull.
- Therefore a real-mesh interpenetration at IR-BPP's end of episode deeper than the solver's
  contact slop implies hull interpenetration: a solver error or tunnelling.
- The exact geometry audit (`geometry_audit.md`) on the REF5* end-of-episode poses is the check.

Kitchen (12 REF5* episodes):

| config | box-overlapping pairs | confirmed > 2 mm | max depth | episodes with any |
|---|---|---|---|---|
| REF5 | 216 | 8 | 4.8 mm | 3/3 |
| REF5_L1 | 174 | 3 | 7.9 mm | 2/3 |
| REF5_CTX_DET | 180 | 5 | 4.4 mm | 3/3 |
| REF5_CTX_LLM | 166 | 7 | 6.1 mm | 2/3 |

- All confirmed Kitchen interpenetrations are **≤ 8 mm**. No object is inside another.
- This is consistent with PyBullet contact slop on convex hulls under load, not with tunnelling,
  which would give depths of the order of an object size.
- **Containment.** 25–35 objects per cell are outside the walls by more than 1 µm, but by at most
  2–13 mm, depending on the cell. These are the hulls resting against the 1 cm thick walls. At the 5 mm tolerance only
  0–2 per cell remain (table in §3).

OPA (12 REF5* episodes):

| config | box-overlapping pairs | confirmed > 2 mm | ambiguous > 2 mm | max confirmed | outside > 1 µm (max) |
|---|---|---|---|---|---|
| REF5 | 219 | 5 | 4 | 13.0 mm | 46 (143 mm) |
| REF5_L1 | 190 | 1 | 5 | 2.5 mm | 47 (103 mm) |
| REF5_CTX_DET | 183 | 0 | 4 | – | 46 (129 mm) |
| REF5_CTX_LLM | 177 | 0 | 8 | – | 46 (151 mm) |

- **No object-through-object case was found.** The deepest OPA interpenetration is 13 mm (REF5).
  That is larger than the Kitchen values.
- **Ambiguous pairs** involve open meshes, whose interior is undefined.
- **Conclusion.** No evidence of tunnelling in either dataset.
- **IR-BPP's real failure mode in OPA** is different: bodies pushed outside the walls during the
  episode (§3, §4). The common evaluation counts them as not packed.
