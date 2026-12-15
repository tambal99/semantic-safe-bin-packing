# Simulation validation (submission, 2026-12-14)

Scope: the common final simulation used for the settled outcomes of the Stage B pilot
(`SEMPACK_SIM_GEOM=vhacd`, `src/semantic_packing/evaluation/extended.py`). No pilot episode was
rerun for this note. The tests added here exercise the source code; the overlap statistics are
read from the archived raw records.

## 1. Orientation is applied once

**Source level.** `_create_body_fixed` (hull and vhacd modes) builds the collision shape from the
*unrotated*, box-centred mesh. It applies the planned rotation exactly once, as the body's
`baseOrientation`. The base position is chosen so that the minimum corner of the rotated mesh
equals the planned minimum corner. The legacy path (`SEMPACK_SIM_GEOM=legacy`, kept only to replay
archived results) builds the hull from the already rotated mesh and then gives the body the
rotation again. That is the double rotation.

**Regression test.** `tests/test_sim_orientation.py` uses a non-identity rotation (90° about y) on a
4 × 4 × 12 cm box planned standing upright.

| test | hull | vhacd | legacy |
|---|---|---|---|
| body rotation equals the planned rotation | pass | pass | – |
| world collision bounds = planned bounds | exact (< 0.1 mm) | within 1.5 mm (V-HACD inflation, §2) | – |
| object stays put after 10 s settling (Stab = 100) | pass | pass | **moves**: created lying down 4 cm above the floor and drops (Stab < 100) |

Full suite with a clean environment: **106 passed**. That is the 101 earlier tests plus the
5 new ones. Command: `reproduction.md` §5.

## 2. Initial proxy overlaps: actual count and depth

`pilot_results.csv` previously reported `init_pen_pairs = 3` for every episode. This was an
aggregation bug in `audit/phase2/build_pilot_tables.py`: it took `len()` of the
`{pairs_gt_tol, max_depth_m, tol_m}` dictionary. The script is fixed and the CSV regenerated.

- `init_pen_pairs` is now `stab_detail.initial_penetration.pairs_gt_tol`.
- A new column, `init_pen_max_mm`, gives the deepest overlap.
- No other column changed (66 rows checked cell by cell).
- The values agree with an independent audit of the per-episode table for all 66 episodes.

Overlaps are PyBullet `getClosestPoints` distances between the collision proxies, measured before
the first simulation step. A pair counts when it is deeper than 2 mm.

| Scenario | episodes | mean pairs > 2 mm | range | max depth (mm) | episodes with ≥ 1 pair |
|---|---:|---:|---:|---:|---:|
| Kitchen-Hard+YCB | 33 | 23.09 | 10–49 | 18.29 | 33/33 |
| OPA-standard | 33 | 16.70 | 10–27 | 20.37 | 33/33 |

## 3. Why the proxies overlap when the planned meshes mostly do not

1. **The planned poses are almost free of mesh overlap.** The independent exact-mesh audit of the
   same Stage B planned poses (`geometry_audit.md`) finds 3 confirmed mesh interpenetrations
   > 2 mm in 42 DBLF/META episodes. The proxies show 10–49 overlapping pairs per episode. The large
   majority of simulation overlaps are therefore created by the collision proxies, not by the plans.
2. **V-HACD parts are larger than the mesh.** Measured on 177 cached decompositions (170 OPA, 7 YCB;
   `vhacd_inflation.json`), each part bounding box grows by these amounts per side:

   | statistic | growth per side |
   |---|---:|
   | median | 0.63 mm |
   | 90th percentile | 1.23 mm |
   | maximum | 2.17 mm |
   | meshes above 1 mm | 34 of 177 |

   Two objects planned in contact (gap 0) therefore start with about 1–4 mm of proxy overlap.
   The regression test shows this effect on a plain box: about 0.5–0.9 mm per side.
3. **Convex parts fill concavities and thin features.** Each part is convex, so it covers the open
   side of a hollow or thin region of the mesh. Planned nesting (an object inside a bowl or tub)
   then becomes a proxy overlap. This is the likely cause of the deeper overlaps of 10–20 mm.
4. **Residual planner false negatives.** Proxy false negatives of the planner's own collision check
   are a minor contributor: knife/tub 10.18 mm, pliers/banana 6.94 mm, and an orange/paint-brush
   case of about 2 mm at the tolerance (`geometry_audit.md` §4).
5. **IR-BPP end states.** IR-BPP end-of-episode poses come from IR-BPP's own physics. They contain
   real mesh overlaps of up to 8 mm (Kitchen) and 13 mm (OPA).

**Not done.** No per-pair attribution between causes 2–5 was computed: it would need a rerun of the
simulation with pair identities logged. No alternative proxy (e.g. shrunk V-HACD, or SDF contacts)
was tested.

## 4. Consequences for the reported settled outcomes

- PyBullet resolves the initial overlaps by pushing bodies apart in the first steps. This can
  displace objects, cause falls and escapes, and change settled compatibility independently of the
  plan.
- Settled outcomes (settled SCS_all, settled safe yield, fragile fall/escape, Stab) are therefore
  **diagnostic observations of this specific simulation**. They are not validated measures of
  physical stability.
- The pre-fix legacy Stab numbers (double rotation) must not be used as results.
