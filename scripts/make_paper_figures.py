"""Generate the manuscript figures from the archived benchmark results.

  Fig. 2  architecture of the five semantic-integration levels (L0-L4)
  Fig. 4  best mean SCS per reasoning level and dataset
  Fig. 5  qualitative comparison L0 DBLF vs L3 Meta-Agent (3D renders of archived placements)
  Fig. 6  baseline-normalised joint safety-compactness index eta

Figs. 2, 4 and 6 need only this repository. Fig. 5 re-renders the archived placements and
therefore needs the datasets (SEMPACK_DATA) and Open3D with an offscreen (EGL) backend:

  python scripts/make_paper_figures.py                 # all figures
  python scripts/make_paper_figures.py --only 2 4 6    # no datasets needed
  EGL_PLATFORM=surfaceless python scripts/make_paper_figures.py --only 5

Fig. 5 example selection rule (fixed, not tuned by eye): for each dataset the seed with the largest
reduction of hard-rule events (Viol + NeighViol) from L0 DBLF to L3 Meta-Agent; ties broken by the
SCS gain. Badges show the archived metrics of exactly that run.
"""
import argparse
import csv
import json
import os
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Patch, Polygon  # noqa: E402

TABLE = REPO / "results" / "benchmark" / "tables" / "table_benchmark.csv"
ARCHIVE = REPO / "results" / "benchmark"

DATASETS = [  # (archive file, dataset name in records, short label)
    ("ycb", "YCB-Stress", "YCB"),
    ("ir_bpp_kitchen", "IR-BPP-Kitchen-Stress", "IR-BPP"),
    ("opa", "OPA-Full-Stress", "OPA"),
]
LEVEL_OF = {
    "DBLF_L0": "L0", "FIRSTFIT_L0": "L0", "HM_L0": "L0",
    "DBLF_L1": "L1", "FIRSTFIT_L1": "L1", "HM_L1": "L1",
    "DBLF_L2": "L2", "FIRSTFIT_L2": "L2", "HM_L2": "L2",
    "META_L3": "L3", "META_L4": "L4",
}
# b(q): L1/L2 use the L0 run of the same heuristic; L3/L4 use the highest-U L0 method.
BASELINE_OF = {
    "DBLF_L1": "DBLF_L0", "FIRSTFIT_L1": "FIRSTFIT_L0", "HM_L1": "HM_L0",
    "DBLF_L2": "DBLF_L0", "FIRSTFIT_L2": "FIRSTFIT_L0", "HM_L2": "HM_L0",
    "META_L3": None, "META_L4": None,
}
COLORS = {"L0": "#757575", "L1": "#00796B", "L2": "#1565C0", "L3": "#6A1B9A", "L4": "#BF360C"}
LEVELS = ["L0", "L1", "L2", "L3", "L4"]

plt.rcParams.update({
    "font.family": "sans-serif", "font.size": 13, "axes.titlesize": 13,
    "axes.labelsize": 12, "xtick.labelsize": 11, "ytick.labelsize": 11,
    "legend.fontsize": 11, "savefig.dpi": 300, "savefig.bbox": "tight",
    "axes.spines.top": False, "axes.spines.right": False,
})


def load_table():
    rows = {}
    with open(TABLE) as f:
        for r in csv.DictReader(f):
            rows[(r["dataset"], r["config"])] = {
                "scs": float(r["SCS(%)_mean"]), "u": float(r["U_AABB(%)_mean"])}
    return rows


def save(fig, out, name):
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / f"{name}.pdf")
    fig.savefig(out / f"{name}.png")
    plt.close(fig)
    print("wrote", out / f"{name}.pdf")


# --------------------------------------------------------------------------- Fig. 4
def best_scs_by_level(table):
    res = {}
    for _, ds, _ in DATASETS:
        for lv in LEVELS:
            cand = [(table[(ds, c)]["scs"], c) for c, l in LEVEL_OF.items() if l == lv]
            res[(ds, lv)] = max(cand)
    return res


def fig4(table, out):
    best = best_scs_by_level(table)
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.5))
    for ax, (_, ds, label) in zip(axes, DATASETS):
        vals = [best[(ds, lv)][0] for lv in LEVELS]
        bars = ax.bar(LEVELS, vals, color=[COLORS[l] for l in LEVELS], alpha=0.85,
                      edgecolor="white", linewidth=0.5, width=0.6)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.8, f"{v:.0f}",
                    ha="center", va="bottom", fontsize=10)
        ax.set_title(label)
        ax.set_ylim(0, 100)
        ax.grid(True, axis="y", alpha=0.25, linestyle="--")
        if ax is axes[0]:
            ax.set_ylabel("SCS (%)")
    plt.tight_layout()
    save(fig, out, "fig4_scs_by_level")
    return best


# --------------------------------------------------------------------------- Fig. 6
def eta_table(table):
    res = {}
    for _, ds, _ in DATASETS:
        l0 = {c: table[(ds, c)] for c, l in LEVEL_OF.items() if l == "L0"}
        best_u = max(l0, key=lambda c: l0[c]["u"])
        for c, b in BASELINE_OF.items():
            q, base = table[(ds, c)], table[(ds, b or best_u)]
            res[(ds, c)] = ((q["scs"] / base["scs"]) * (q["u"] / base["u"]), b or best_u)
    return res


def fig6(table, out):
    eta = eta_table(table)
    lv_rows = ["L1", "L2", "L3", "L4"]
    grid = np.zeros((4, 3))
    arg = {}
    for j, (_, ds, _) in enumerate(DATASETS):
        for i, lv in enumerate(lv_rows):
            cand = [(eta[(ds, c)][0], c) for c, l in LEVEL_OF.items() if l == lv]
            grid[i, j], arg[(ds, lv)] = max(cand)
    fig, ax = plt.subplots(figsize=(8, 5))
    lo, hi = min(1.0, grid.min()), grid.max()
    im = ax.imshow(grid, cmap="viridis", aspect="auto", vmin=lo, vmax=hi)
    ax.set_xticks(range(3))
    ax.set_xticklabels([d for _, d, _ in DATASETS])
    ax.set_yticks(range(4))
    ax.set_yticklabels(lv_rows)
    ax.set_xlabel("Dataset")
    ax.set_ylabel("Reasoning level")
    ax.set_title("Baseline-normalized joint safety-compactness index")
    for i in range(4):
        for j in range(3):
            v = grid[i, j]
            bright = (v - lo) / max(hi - lo, 1e-6)
            ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=13,
                    color="black" if bright > 0.55 else "white")
    cb = fig.colorbar(im, ax=ax, pad=0.02)
    cb.set_label(r"$\eta = (\mathrm{SCS}_q/\mathrm{SCS}_{b(q)})(U_q/U_{b(q)})$",
                 rotation=270, labelpad=22)
    plt.tight_layout()
    save(fig, out, "fig6_eta")
    return eta, grid, arg


# --------------------------------------------------------------------------- Fig. 2
def fig2(out):
    fig, ax = plt.subplots(figsize=(13, 8.6))
    ax.set_xlim(0, 13)
    ax.set_ylim(0, 8.6)
    ax.axis("off")
    grey, dark = "#9E9E9E", "#212121"

    def box(x, y, w, h, title, lines=(), ec=grey, fc="white", tc=dark, lw=1.2, fs=9.5, bold=False):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                    ec=ec, fc=fc, lw=lw))
        n = len(lines)
        ty = y + h / 2 + (0.13 * n if n else 0)
        ax.text(x + w / 2, ty, title, ha="center", va="center", fontsize=fs, color=tc,
                fontweight="bold" if bold else "normal")
        for k, s in enumerate(lines):
            ax.text(x + w / 2, ty - 0.27 * (k + 1), s, ha="center", va="center",
                    fontsize=8, color=tc)

    def arrow(x1, y1, x2, y2, c=grey, ls="-", lw=1.3):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="-|>", color=c, lw=lw, linestyle=ls,
                                    shrinkA=0, shrinkB=0, mutation_scale=11))

    def lvl(y, name):
        c = COLORS[name]
        ax.add_patch(FancyBboxPatch((0.15, y - 0.25), 0.7, 0.5,
                                    boxstyle="round,pad=0.02,rounding_size=0.18",
                                    ec=c, fc=c + "22", lw=1.6))
        ax.text(0.5, y, name, ha="center", va="center", fontsize=11, color=c, fontweight="bold")

    def tag(x, y, s):
        ax.text(x, y, s, ha="left", va="bottom", fontsize=8.5, color="#616161", style="italic")

    # shared stage
    box(1.1, 7.7, 10.2, 0.7, "Feasible candidates (all levels)",
        ("heightmap placement: support, collision, container fit (Eq. 9) · semantic labels frozen once per object",),
        ec="#616161", fc="#FAFAFA", fs=9.5, bold=True)
    ax.text(6.2, 7.55, "candidate selection strategy (per placement step)", ha="center", va="center",
            fontsize=8.5, color="#757575", style="italic")

    gr = ("DBLF · FirstFit · HM",)
    # L0
    y = 6.9
    lvl(y, "L0")
    box(1.1, y - 0.3, 2.1, 0.6, "Geometric ranking", gr)
    arrow(3.2, y, 8.6, y, ls="--")
    box(8.6, y - 0.25, 1.6, 0.5, "Place best")
    tag(10.35, y + 0.05, "no rules, no LLM")
    # L1
    y = 5.75
    lvl(y, "L1")
    box(1.1, y - 0.3, 2.1, 0.6, "Geometric ranking", gr)
    arrow(3.2, y, 3.6, y)
    c1 = COLORS["L1"]
    box(3.6, y - 0.62, 4.75, 1.24, "Semantic filter (hard rules)",
        ("support load ≤ max load; no heavy (>0.2 kg) on fragile",
         "no sharp next to fragile or rollable (both directions)",
         "rollable on an object needs lateral support"),
        ec=c1, fc="#E0F2F1", tc="#004D40", lw=1.6, bold=True)
    arrow(8.35, y, 8.6, y)
    box(8.6, y - 0.25, 1.6, 0.5, "Safe best")
    tag(10.35, y + 0.05, "rules only, no LLM")
    # L2
    y = 4.35
    lvl(y, "L2")
    box(1.1, y - 0.3, 2.1, 0.6, "Safe ranking", ("filter as L1",))
    arrow(3.2, y, 3.45, y)
    ax.add_patch(Polygon([[3.45, y], [4.85, y + 0.55], [6.25, y], [4.85, y - 0.55]], closed=True,
                         ec=grey, fc="white", lw=1.2))
    ax.text(4.85, y + 0.12, "top-2 ambiguous?", ha="center", va="center", fontsize=8.5, color=dark)
    ax.text(4.85, y - 0.15, "Δscore < τ and dist > d", ha="center", va="center", fontsize=7, color=dark)
    arrow(6.25, y, 6.45, y, c=COLORS["L2"])
    ax.text(6.05, y + 0.2, "yes", ha="center", va="bottom", fontsize=8, color=COLORS["L2"])
    box(6.45, y - 0.35, 1.95, 0.7, "LLM tie-break", ("compare the 2 candidates",),
        ec=COLORS["L2"], fc="#E3F2FD", tc="#0D47A1", lw=1.6, bold=True)
    arrow(8.4, y, 8.6, y)
    box(8.6, y - 0.25, 1.6, 0.5, "Best pick")
    arrow(4.85, y - 0.55, 4.85, y - 0.85)
    ax.text(4.95, y - 0.66, "no", ha="left", va="center", fontsize=8, color="#757575")
    box(4.15, y - 1.15, 1.4, 0.3, "Use top-1", fs=8.5)
    tag(10.35, y + 0.05, "LLM only if ambiguous")
    # L3
    y = 2.6
    lvl(y, "L3")
    g3 = "#43A047"
    for k, s in enumerate(["DBLF", "FirstFit", "HM"]):
        box(1.1, y + 0.33 - 0.38 * k - 0.15, 1.1, 0.3, s, ec=g3, fc="#E8F5E9", fs=8.5)
    ax.plot([2.2, 2.4, 2.4, 2.2], [y + 0.33, y + 0.33, y - 0.43, y - 0.43], color=grey, lw=1.1)
    arrow(2.4, y, 2.75, y)
    box(2.75, y - 0.3, 2.3, 0.6, "Best safe from each", ("near-duplicates removed",), fs=9)
    arrow(5.05, y, 5.75, y, c=COLORS["L3"])
    box(5.75, y - 0.45, 2.65, 0.9, "LLM meta-agent",
        ("semantic safety, lateral support,", "base quality of each candidate"),
        ec=COLORS["L3"], fc="#F3E5F5", tc="#4A148C", lw=1.6, bold=True)
    arrow(8.4, y, 8.6, y)
    box(8.6, y - 0.25, 1.6, 0.5, "Best overall")
    tag(10.35, y + 0.05, "cross-heuristic LLM")
    # L4
    y = 1.05
    lvl(y, "L4")
    g4 = "#43A047"
    for k, s in enumerate(["DBLF ×3", "FirstFit ×3", "HM ×3"]):
        box(1.1, y + 0.33 - 0.38 * k - 0.15, 1.1, 0.3, s, ec=g4, fc="#E8F5E9", fs=8.5)
    ax.plot([2.2, 2.4, 2.4, 2.2], [y + 0.33, y + 0.33, y - 0.43, y - 0.43], color=grey, lw=1.1)
    arrow(2.4, y, 2.75, y)
    box(2.75, y - 0.3, 1.6, 0.6, "9 safe candidates", fs=9)
    c4 = COLORS["L4"]
    arrow(4.35, y, 4.75, y, c=c4)
    box(4.75, y - 0.35, 1.6, 0.7, "Cluster", ("group similar poses",), ec=c4, fc="#FBE9E7",
        tc="#BF360C", lw=1.6, bold=True)
    arrow(6.35, y, 6.75, y, c=c4)
    box(6.75, y - 0.35, 1.65, 0.7, "LLM select", ("among cluster reps",), ec=c4, fc="#FBE9E7",
        tc="#BF360C", lw=1.6, bold=True)
    arrow(8.4, y, 8.6, y)
    box(8.6, y - 0.25, 1.6, 0.5, "Best")
    tag(10.35, y + 0.05, "expanded pool + LLM")

    # LLM involvement axis
    ax.annotate("", xy=(12.65, 0.6), xytext=(12.65, 7.1),
                arrowprops=dict(arrowstyle="-|>", color="#616161", lw=1.3))
    ax.text(12.65, 7.2, "no LLM", ha="center", va="bottom", fontsize=9, color="#424242")
    ax.text(12.65, 0.45, "full LLM", ha="center", va="top", fontsize=9, color="#424242")
    ax.text(12.85, 3.9, "LLM involvement", ha="left", va="center", fontsize=9, color="#424242",
            rotation=270)
    for yy in (6.3, 5.0, 3.35, 1.85):
        ax.plot([1.0, 12.4], [yy, yy], color="#EEEEEE", lw=0.8, zorder=0)
    save(fig, out, "fig2_architecture")


# --------------------------------------------------------------------------- Fig. 5
FRAGILE_TAGS = {"fragile", "glass", "ceramic", "concave"}
COL_VIOL = (0.70, 0.05, 0.05)
COL_SHARP = (0.80, 0.45, 0.15)
COL_FRAGILE = (0.35, 0.75, 0.95)
COL_ROLL = (0.65, 0.90, 0.30)
COL_NEUTRAL = (0.92, 0.92, 0.92)


def load_records(stem):
    recs = {}
    with open(ARCHIVE / f"{stem}.jsonl") as f:
        for line in f:
            r = json.loads(line)
            recs[(r["seed"], r["config"])] = r
    return recs


def pick_seed(recs):
    def key(s):
        a, b = recs[(s, "DBLF_L0")], recs[(s, "META_L3")]
        drop = (a["viol"] + a["neighviol"]) - (b["viol"] + b["neighviol"])
        return (drop, b["scs"] - a["scs"])
    seeds = sorted({s for s, _ in recs})
    return max(seeds, key=key)


def violating_ids(rec):
    """Objects taking part in an event counted by Viol or NeighViol (same rules as the metrics)."""
    tags = {k: {t.lower() for t in v} for k, v in rec["item_tags"].items()}
    mass = rec["item_mass"]
    P = rec["placements"]
    bad = set()
    for p in P:
        x, y, z = p["xyz"]
        dx, dy, dz = p["aabb"]
        for o in P:
            if o["id"] == p["id"]:
                continue
            ox, oy, oz = o["xyz"]
            odx, ody, odz = o["aabb"]
            # support events (evaluate_violations)
            if abs((oz + odz) - z) <= 0.01 and x < ox + odx and x + dx > ox and y < oy + ody and y + dy > oy:
                frag = any(t in " ".join(tags[o["id"]]) for t in FRAGILE_TAGS)
                if mass[p["id"]] > (0.3 if frag else 10.0) or (frag and mass[p["id"]] > 0.2):
                    bad |= {p["id"], o["id"]}
            # neighbour events (evaluate_neighbor_violations)
            if "sharp" in tags[p["id"]] and ({"rollable", "fragile"} & tags[o["id"]]):
                if not (z < oz + odz and z + dz > oz):
                    continue
                xt = abs(x - (ox + odx)) < 0.03 or abs((x + dx) - ox) < 0.03
                yt = abs(y - (oy + ody)) < 0.03 or abs((y + dy) - oy) < 0.03
                if (xt and y < oy + ody and y + dy > oy) or (yt and x < ox + odx and x + dx > ox):
                    bad |= {p["id"], o["id"]}
    return bad


def color_for(tags, bad):
    if bad:
        return COL_VIOL
    s = " ".join(tags)
    if "sharp" in s:
        return COL_SHARP
    if "fragile" in s:
        return COL_FRAGILE
    if "rollable" in s or "spherical" in s:
        return COL_ROLL
    return COL_NEUTRAL


def mesh_paths(dataset):
    from semantic_packing.experiment import load_pool
    pool = load_pool(dataset)
    if isinstance(pool, dict):
        pool = [it for v in pool.values() for it in v]
    return {it.id: it.mesh_path for it in pool}


def render(rec, paths, png, size=900):
    import open3d as o3d
    from semantic_packing.geometry.mesh import TwoLevelGeometry
    from semantic_packing.experiment import CONTAINER

    r = o3d.visualization.rendering.OffscreenRenderer(size, size)
    sc = r.scene
    sc.set_background([1, 1, 1, 1])
    sc.set_lighting(sc.LightingProfile.SOFT_SHADOWS, (0.577, -0.577, -0.577))
    sc.scene.set_indirect_light_intensity(55000)
    sc.scene.add_directional_light("fill", [0.9, 0.92, 1.0], [-0.4, 0.6, 0.5], 25000, False)
    sc.scene.add_directional_light("top", [1.0, 0.98, 0.95], [0, 0, -1], 12000, False)
    mat = o3d.visualization.rendering.MaterialRecord()
    mat.shader, mat.base_roughness, mat.base_reflectance = "defaultLit", 0.45, 0.35
    line = o3d.visualization.rendering.MaterialRecord()
    line.shader, line.line_width = "unlitLine", 2.0
    w, d, h = CONTAINER.size
    pts = np.array([[0, 0, 0], [w, 0, 0], [w, d, 0], [0, d, 0], [0, 0, h], [w, 0, h], [w, d, h], [0, d, h]])
    ls = o3d.geometry.LineSet(o3d.utility.Vector3dVector(pts), o3d.utility.Vector2iVector(
        [[0, 1], [1, 2], [2, 3], [3, 0], [4, 5], [5, 6], [6, 7], [7, 4], [0, 4], [1, 5], [2, 6], [3, 7]]))
    ls.colors = o3d.utility.Vector3dVector([[0.4, 0.4, 0.4]] * 12)
    sc.add_geometry("box", ls, line)
    bad = violating_ids(rec)
    for i, p in enumerate(rec["placements"]):
        m = TwoLevelGeometry(paths[p["id"]]).mesh.copy()
        T = np.eye(4)
        T[:3, :3] = np.array(p["R"])
        m.apply_transform(T)
        m.apply_translation(-m.bounds[0] + np.array(p["xyz"]))
        om = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(np.asarray(m.vertices)),
                                       o3d.utility.Vector3iVector(np.asarray(m.faces)))
        om.compute_vertex_normals()
        om.paint_uniform_color(color_for(rec["item_tags"][p["id"]], p["id"] in bad))
        sc.add_geometry(f"o{i}", om, mat)
    diag = float(np.linalg.norm([w, d, h]))
    c = np.array([w / 2, d / 2, h / 2])
    eye = c + np.array([diag * 1.2, -diag * 1.0, diag * 1.0])
    r.setup_camera(50.0, c.tolist(), eye.tolist(), [0, 0, 1])
    o3d.io.write_image(str(png), r.render_to_image(), 9)
    del r


def crop_to_content(img, pad=0.04):
    """Crop a rendered panel to the scene (pixels differing from the background), kept square."""
    bg = img[2, 2, :3]
    mask = np.abs(img[..., :3] - bg).sum(-1) > 0.03
    ys, xs = np.where(mask)
    cy, cx = (ys.min() + ys.max()) / 2, (xs.min() + xs.max()) / 2
    half = max(ys.max() - ys.min(), xs.max() - xs.min()) * (0.5 + pad)
    y0, y1 = int(max(cy - half, 0)), int(min(cy + half, img.shape[0]))
    x0, x1 = int(max(cx - half, 0)), int(min(cx + half, img.shape[1]))
    return img[y0:y1, x0:x1]


def fig5(out):
    import matplotlib.image as mpimg
    order = [DATASETS[0], DATASETS[2], DATASETS[1]]  # YCB, OPA, IR-BPP (manuscript order)
    panels, meta = {}, {}
    tmp = out / "fig5_panels"
    tmp.mkdir(parents=True, exist_ok=True)
    for stem, ds, label in order:
        recs = load_records(stem)
        seed = pick_seed(recs)
        paths = mesh_paths(ds)
        for cfg in ("DBLF_L0", "META_L3"):
            rec = recs[(seed, cfg)]
            png = tmp / f"{stem}_seed{seed}_{cfg}.png"
            render(rec, paths, png)
            panels[(stem, cfg)] = png
            meta[(stem, cfg)] = {"seed": seed, "viol": rec["viol"], "neighviol": rec["neighviol"],
                                 "scs": rec["scs"], "num": rec["num"], "highlighted": len(violating_ids(rec))}
    fig, axes = plt.subplots(2, 3, figsize=(12, 7.8), gridspec_kw={"hspace": 0.06, "wspace": 0.04})
    rows = [("DBLF_L0", "(a)  L0 DBLF baseline"), ("META_L3", "(b)  L3 Meta-Agent")]
    for r_, (cfg, rl) in enumerate(rows):
        for c_, (stem, ds, label) in enumerate(order):
            ax = axes[r_, c_]
            ax.imshow(crop_to_content(mpimg.imread(str(panels[(stem, cfg)]))))
            ax.axis("off")
            if r_ == 0:
                ax.text(0.5, 1.02, f"{label} (seed {meta[(stem, cfg)]['seed']})", transform=ax.transAxes,
                        fontsize=11, ha="center", va="bottom", color="#222")
            m = meta[(stem, cfg)]
            ev = m["viol"] + m["neighviol"]
            ax.text(0.03, 0.03, f"Viol: {m['viol']}   NeighViol: {m['neighviol']}   SCS: {m['scs']:.0f}%",
                    transform=ax.transAxes, fontsize=8.5, ha="left", va="bottom",
                    color="#C62828" if ev else "#2E7D32")
        axes[r_, 0].text(-0.04, 0.5, rl, transform=axes[r_, 0].transAxes, fontsize=12,
                         ha="right", va="center", rotation=90, color="#222")
    fig.legend(handles=[Patch(facecolor=COL_VIOL, label="Violation"), Patch(facecolor=COL_SHARP, label="Sharp"),
                        Patch(facecolor=COL_FRAGILE, label="Fragile"), Patch(facecolor=COL_ROLL, label="Rollable")],
               loc="lower center", ncol=4, frameon=False, fontsize=9, bbox_to_anchor=(0.5, -0.01))
    plt.subplots_adjust(left=0.07, right=0.99, top=0.94, bottom=0.07)
    save(fig, out, "fig5_qualitative")
    return meta


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="+", default=["2", "4", "5", "6"])
    ap.add_argument("--out", default=str(REPO / "results" / "generated" / "paper_figures"))
    a = ap.parse_args()
    out = Path(a.out)
    table = load_table()
    summary = {}
    if "2" in a.only:
        fig2(out)
    if "4" in a.only:
        best = fig4(table, out)
        summary["fig4_best_scs"] = {f"{ds}|{lv}": {"scs": round(v[0], 3), "config": v[1]}
                                    for (ds, lv), v in best.items()}
    if "6" in a.only:
        eta, grid, arg = fig6(table, out)
        summary["fig6_eta_all"] = {f"{ds}|{c}": {"eta": round(v[0], 4), "baseline": v[1]}
                                   for (ds, c), v in eta.items()}
        summary["fig6_best_per_level"] = {f"{ds}|{lv}": c for (ds, lv), c in arg.items()}
    if "5" in a.only:
        meta = fig5(out)
        summary["fig5_panels"] = {f"{s}|{c}": m for (s, c), m in meta.items()}
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "figure_data.json", "w") as f:
        json.dump(summary, f, indent=2)
    print("wrote", out / "figure_data.json")


if __name__ == "__main__":
    main()
