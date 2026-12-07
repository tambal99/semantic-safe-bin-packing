# Real candidate-selection requests and responses

Taken verbatim from the archived run records (`results/benchmark/*.jsonl`, field `llm_decisions`;
model gemini-2.5-flash-lite, API-default generation parameters). The response is the JSON object
returned by the model; only `choice` affects the placement.

## DBLF_L2 — IR-BPP-Kitchen-Stress, seed 0, object `light_bulb_poisson_010` (2 candidates)

Request:

```text
You are a physics-aware bin packing robot. Select the SAFEST and most STABLE placement.

ITEM: light_bulb_poisson_010  size=0.069x0.115x0.068m | mass=0.10kg | material=glass | fragility=0.90 | rollable=False

Candidate A [DBLF]  lateral_supports=2/4  base=FLOOR  height=0.0cm
  Sides: L:WALL | R:EMPTY(25cm) | F:063-a_marbles(solid) | B:EMPTY(2cm)

Candidate B [DBLF]  lateral_supports=2/4  base=FLOOR  height=0.0cm
  Sides: L:063-a_marbles(solid) | R:EMPTY(17cm) | F:hunts_paste(solid) | B:EMPTY(10cm)


SELECTION RULES (apply strictly in this order):
1. SEMANTIC SAFETY (highest priority — eliminates candidates):
   - NEVER place a sharp item adjacent (any side) to a fragile or rollable item.
   - NEVER place a heavy item (mass > 1kg) directly on top of a fragile item.
   - Eliminate any candidate that violates these rules before comparing others.
2. STABILITY (most important for remaining candidates):
   - Prefer the candidate with the highest lateral_supports count (walls + touching items).
   - More lateral supports = less chance of tipping under gravity = better stability.
   - Stacking on a solid non-fragile item (fragility < 0.3) is FINE and often more stable than floor placement.
3. BASE SAFETY: if base is ON-ITEM, verify that item.mass_kg <= base max_load_kg. If not, prefer alternative.
4. HEIGHT: last tiebreaker — prefer lower placement height (more compact = more stable overall).

Reply ONLY JSON: {"choice": "A", "reason": "one sentence explaining the deciding rule"}
```

Response:

```json
{
 "choice": "A",
 "reason": "Candidate A is selected because it offers more lateral support, making it more stable than Candidate B."
}
```

## META_L3 — IR-BPP-Kitchen-Stress, seed 0, object `063-a_marbles` (2 candidates)

Request:

```text
You are a physics-aware bin packing robot. Select the SAFEST and most STABLE placement.

ITEM: 063-a_marbles  size=0.074x0.085x0.072m | mass=0.06kg | material=glass | fragility=0.40 | rollable=True

Candidate A [DBLF]  lateral_supports=2/4  base=FLOOR  height=0.0cm
  Sides: L:WALL | R:EMPTY(25cm) | F:light_bulb_poisson_007(fragile) | B:EMPTY(13cm)

Candidate B [FIRSTFIT]  lateral_supports=2/4  base=ON light_bulb_poisson_007 (fragility=0.9, max_load=0.2kg)  height=9.4cm
  Sides: L:WALL | R:EMPTY(25cm) | F:WALL | B:EMPTY(23cm)


SELECTION RULES (apply strictly in this order):
1. SEMANTIC SAFETY (highest priority — eliminates candidates):
   - NEVER place a sharp item adjacent (any side) to a fragile or rollable item.
   - NEVER place a heavy item (mass > 1kg) directly on top of a fragile item.
   - Eliminate any candidate that violates these rules before comparing others.
2. STABILITY (most important for remaining candidates):
   - Prefer the candidate with the highest lateral_supports count (walls + touching items).
   - More lateral supports = less chance of tipping under gravity = better stability.
   - Stacking on a solid non-fragile item (fragility < 0.3) is FINE and often more stable than floor placement.
3. BASE SAFETY: if base is ON-ITEM, verify that item.mass_kg <= base max_load_kg. If not, prefer alternative.
4. HEIGHT: last tiebreaker — prefer lower placement height (more compact = more stable overall).

Reply ONLY JSON: {"choice": "A", "reason": "one sentence explaining the deciding rule"}
```

Response:

```json
{
 "choice": "B",
 "reason": "Candidate B has more lateral supports, offering better stability than Candidate A."
}
```

## META_L4 — IR-BPP-Kitchen-Stress, seed 0, object `063-a_marbles` (3 candidates)

Request:

```text
You are a physics-aware bin packing robot. Select the SAFEST and most STABLE placement.

ITEM: 063-a_marbles  size=0.074x0.085x0.072m | mass=0.06kg | material=glass | fragility=0.40 | rollable=True

Candidate A [DBLF]  lateral_supports=2/4  base=FLOOR  height=0.0cm
  Sides: L:WALL | R:EMPTY(25cm) | F:light_bulb_poisson_007(fragile) | B:EMPTY(13cm)

Candidate B [FIRSTFIT]  lateral_supports=2/4  base=ON light_bulb_poisson_007 (fragility=0.9, max_load=0.2kg)  height=9.4cm
  Sides: L:WALL | R:EMPTY(25cm) | F:WALL | B:EMPTY(23cm)

Candidate C [HM]  lateral_supports=1/4  base=FLOOR  height=0.0cm
  Sides: L:EMPTY(2cm) | R:EMPTY(21cm) | F:light_bulb_poisson_007(fragile) | B:EMPTY(15cm)


SELECTION RULES (apply strictly in this order):
1. SEMANTIC SAFETY (highest priority — eliminates candidates):
   - NEVER place a sharp item adjacent (any side) to a fragile or rollable item.
   - NEVER place a heavy item (mass > 1kg) directly on top of a fragile item.
   - Eliminate any candidate that violates these rules before comparing others.
2. STABILITY (most important for remaining candidates):
   - Prefer the candidate with the highest lateral_supports count (walls + touching items).
   - More lateral supports = less chance of tipping under gravity = better stability.
   - Stacking on a solid non-fragile item (fragility < 0.3) is FINE and often more stable than floor placement.
3. BASE SAFETY: if base is ON-ITEM, verify that item.mass_kg <= base max_load_kg. If not, prefer alternative.
4. HEIGHT: last tiebreaker — prefer lower placement height (more compact = more stable overall).

Reply ONLY JSON: {"choice": "A", "reason": "one sentence explaining the deciding rule"}
```

Response:

```json
{
 "choice": "B",
 "reason": "Candidate B has the highest lateral support count, making it the most stable option."
}
```

## REF5_LLM — IR-BPP-Kitchen-Stress, seed 0, object `light_bulb_poisson_007` (2 candidates)

Request:

```text
You are a physics-aware bin packing robot. Select the SAFEST and most STABLE placement.

ITEM: light_bulb_poisson_007  size=0.115x0.095x0.095m | mass=0.25kg | material=glass | fragility=0.90 | rollable=False

Candidate A [IR-BPP]  lateral_supports=2/4  base=FLOOR  height=0.0cm
  Sides: L:EMPTY(22cm) | R:WALL | F:EMPTY(20cm) | B:WALL

Candidate B [IR-BPP]  lateral_supports=2/4  base=FLOOR  height=0.0cm
  Sides: L:EMPTY(20cm) | R:WALL | F:EMPTY(22cm) | B:WALL


SELECTION RULES (apply strictly in this order):
1. SEMANTIC SAFETY (highest priority — eliminates candidates):
   - NEVER place a sharp item adjacent (any side) to a fragile or rollable item.
   - NEVER place a heavy item (mass > 1kg) directly on top of a fragile item.
   - Eliminate any candidate that violates these rules before comparing others.
2. STABILITY (most important for remaining candidates):
   - Prefer the candidate with the highest lateral_supports count (walls + touching items).
   - More lateral supports = less chance of tipping under gravity = better stability.
   - Stacking on a solid non-fragile item (fragility < 0.3) is FINE and often more stable than floor placement.
3. BASE SAFETY: if base is ON-ITEM, verify that item.mass_kg <= base max_load_kg. If not, prefer alternative.
4. HEIGHT: last tiebreaker — prefer lower placement height (more compact = more stable overall).

Reply ONLY JSON: {"choice": "A", "reason": "one sentence explaining the deciding rule"}
```

Response:

```json
{
 "choice": "A",
 "reason": "No rule could distinguish between the candidates, so candidate A was chosen arbitrarily."
}
```
