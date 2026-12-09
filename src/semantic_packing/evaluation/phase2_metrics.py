"""Phase-2 outcome metrics (protocol v2.2): compatibility conditional on packing, safe packing
yield, retained objects at the common final stage, fragile outcomes with denominators.

Definitions (n = number of input objects of the batch):
  SCS_all         = 100 * N_compatible / N_packed            (None = N/A if N_packed = 0)
  Y_safe          = 100 * N_compatible / n                    (0 if nothing packed)
  Y_safe_retained = 100 * N_compatible_retained / n, at the common final stage: only objects whose
                    settled hull lies inside the container (tolerance CONTAIN_TOL) are retained;
                    compatibility is evaluated among retained objects with spatial supports.
Compatibility is the SCS_all event set (scs_all.py); it is a compatibility proxy, not a
damage-free guarantee. Unpacked, escaped and incompatible objects never increase the yields.

Stages: 'planned' (our planners; supports by placement order), 'irbpp_end_of_episode'
(REF5 placements are IR-BPP's own simulated end poses; spatial supports), 'common_settled'
(our common PyBullet post-settling of every method's final configuration; spatial supports).
"""
from .scs_all import evaluate_scs_all

CONTAIN_TOL = 0.005
CONTAINER = (0.32, 0.32, 0.20)


def _inside(lo, hi, C=CONTAINER, tol=CONTAIN_TOL):
    return all(l >= -tol for l in lo) and all(h <= c + tol for h, c in zip(hi, C))


def evaluate_phase2(placements, per_object, info, n_input, volumes, stage, C=CONTAINER,
                    ref5_end=None):
    """placements: [{'id','xyz','aabb'}] in packing order; per_object: common-stage stability
    records (item_id, settled_lo, settled_hi, fell, fragile); info: scs_info; volumes: id -> m3."""
    Vc = C[0] * C[1] * C[2]
    mode = "order" if stage == "planned" else "spatial"
    irbpp_escaped = []
    if ref5_end is not None:      # objects outside the bin at IR-BPP's end stage are failures
        out_ids = {e["item_id"] for e in ref5_end if e["outside_m"] > CONTAIN_TOL}
        irbpp_escaped = [p["id"] for p in placements if p["id"] in out_ids]
        placements = [p for p in placements if p["id"] not in out_ids]
    pa = evaluate_scs_all(placements, info, support_mode=mode)
    packed = [p["id"] for p in placements]
    out = {"stage_primary": stage, "n_input": n_input, "n_packed": len(packed),
           "scs_all": pa["scs_all"], "n_compatible": pa["n_compatible"],
           "y_safe": 100.0 * pa["n_compatible"] / n_input if n_input else None,
           "events": pa["events"], "n_incompatible": len(pa["unsafe_ids"]),
           "events_per_packed": ({k: v / len(packed) for k, v in pa["events"].items()} if packed else None),
           "support_mode": mode, "ambiguous_support_pairs": pa["ambiguous_support_pairs"],
           "fragile_support_0p2": pa["fragile_support_0p2"],
           "mesh_util": 100.0 * sum(volumes[i] for i in packed) / Vc}
    # common final stage
    po = {o["item_id"]: o for o in per_object if "settled_lo" in o}
    retained = [i for i in packed if i in po and _inside(po[i]["settled_lo"], po[i]["settled_hi"], C)]
    escaped = [i for i in packed if i in po and i not in retained]
    sb = [{"id": i, "xyz": po[i]["settled_lo"],
           "aabb": [h - l for h, l in zip(po[i]["settled_hi"], po[i]["settled_lo"])]} for i in retained]
    st = evaluate_scs_all(sb, info, support_mode="spatial")
    frag_in = [i for i in info if info[i]["fragile"]]
    frag_packed = [i for i in packed if info[i]["fragile"]]
    out["common_settled"] = {
        "n_retained": len(retained), "n_escaped": len(escaped), "escaped_ids": escaped,
        "n_not_evaluated": len([i for i in packed if i not in po]),
        "scs_all": st["scs_all"], "n_compatible": st["n_compatible"],
        "y_safe_retained": 100.0 * st["n_compatible"] / n_input if n_input else None,
        "events": st["events"], "ambiguous_support_pairs": st["ambiguous_support_pairs"],
        "retained_mesh_util": 100.0 * sum(volumes[i] for i in retained) / Vc,
        "fragile": {"n_input": len(frag_in), "n_packed": len(frag_packed),
                    "n_retained": len([i for i in retained if info[i]["fragile"]]),
                    "n_fell_in_bin": len([i for i in frag_packed if i in po and po[i]["fell"] and i in retained]),
                    "n_escaped": len([i for i in escaped if info[i]["fragile"]]),
                    "fall_rate_packed": None},
        "contain_tol_m": CONTAIN_TOL}
    f = out["common_settled"]["fragile"]
    if f["n_packed"]:
        f["fall_rate_packed"] = (f["n_fell_in_bin"] + f["n_escaped"]) / f["n_packed"]
    if ref5_end is not None:
        out["irbpp_end_of_episode"] = {"n_outside": len(irbpp_escaped), "outside_ids": irbpp_escaped,
                                       "n_below_floor": sum(1 for e in ref5_end if e["below_floor"]),
                                       "max_outside_m": max([e["outside_m"] for e in ref5_end], default=0.0)}
    return out
