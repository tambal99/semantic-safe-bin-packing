"""Figure 2 (architecture): the first-submission drawing with minimal corrections for the Phase 2
implementation (SEMPACK_SHORTLIST=v2): DET/LLM selector, rank merge, orientation-aware dedup, fixed-order fallback.

Usage: python make_architecture_v2.py out.pdf
"""
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon

plt.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42})
GREY, GREEN, TEAL, BLUE, PURPLE, ORANGE = "#e8e8e8", "#dff0d8", "#d4f0ec", "#dbe9fb", "#ece0f5", "#fde3d5"
EDGE = {GREY: "#888888", GREEN: "#4a8a3a", TEAL: "#1f8f80", BLUE: "#1f5fbf", PURPLE: "#6a2c9a", ORANGE: "#d0501a"}
LEVEL = {"L0": "#666666", "L1": "#1f8f80", "L2": "#1f5fbf", "L3": "#6a2c9a", "L4": "#d0501a"}

fig, ax = plt.subplots(figsize=(11.0, 6.1))
ax.set_xlim(0, 112)
ax.set_ylim(0, 61)
ax.axis("off")


def box(x, y, w, h, text, fc=GREY, bold_first=False, fs=7.2):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.25,rounding_size=0.8",
                                fc=fc, ec=EDGE.get(fc, "#888888"), lw=1.0))
    lines = text.split("\n")
    step = 1.45
    top = y + h / 2 + (len(lines) - 1) * step / 2
    for k, line in enumerate(lines):
        first = bold_first and k == 0
        ax.text(x + w / 2, top - k * step, line, ha="center", va="center",
                fontsize=fs + (0.5 if first else 0), weight="bold" if first else "normal",
                color=EDGE.get(fc, "black") if first else "black")


def arrow(x0, y0, x1, y1, label=None, dashed=False):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                arrowprops=dict(arrowstyle="-|>", lw=1.0, color="#444444", ls="--" if dashed else "-"))
    if label:
        ax.text((x0 + x1) / 2, (y0 + y1) / 2 + 0.9, label, ha="center", fontsize=6.4, color="#1f5fbf")


def level(y, name):
    ax.add_patch(FancyBboxPatch((0.8, y - 2.4), 6.2, 4.8, boxstyle="round,pad=0.2,rounding_size=1.2",
                                fc="white", ec=LEVEL[name], lw=1.6))
    ax.text(3.9, y, name, ha="center", va="center", fontsize=11, weight="bold", color=LEVEL[name])


def note(y, text):
    ax.text(97.0, y, text, ha="center", va="center", fontsize=6.4, style="italic", color="#666666")


ax.text(55, 59.6, "Candidate selection strategy", ha="center", fontsize=10, style="italic", color="#555555")
rows = {"L0": 54.0, "L1": 45.0, "L2": 34.5, "L3": 22.0, "L4": 8.5}
for i, (n, y) in enumerate(rows.items()):
    level(y, n)
    if i:
        ax.plot([1, 106], [y + (list(rows.values())[i - 1] - y) / 2] * 2, color="#dddddd", lw=0.8)

# L0
y = rows["L0"]
box(9, y - 2.2, 19, 4.4, "Geometric ranking\nDBLF · FirstFit · HM")
arrow(28.5, y, 66, y, dashed=True)
box(66.5, y - 2.0, 15, 4.0, "Place best")
note(y, "No rules, no LLM")

# L1
y = rows["L1"]
box(9, y - 2.2, 19, 4.4, "Geometric ranking\nDBLF · FirstFit · HM")
arrow(28.5, y, 33, y)
box(33.5, y - 3.6, 22, 7.2, "Semantic filter\nno heavy on fragile\nno sharp near fragile\nrollable needs support",
    fc=TEAL, bold_first=True, fs=6.9)
arrow(56, y, 66, y)
box(66.5, y - 2.0, 15, 4.0, "Safe placement")
note(y, "Rules only, no LLM")

# L2
y = rows["L2"]
box(9, y - 2.2, 19, 4.4, "Geometric ranking\nDBLF · FirstFit · HM")
arrow(28.5, y, 32.5, y)
ax.add_patch(Polygon([[32.8, y], [42.5, y + 4.2], [52.2, y], [42.5, y - 4.2]], closed=True,
                     fc="white", ec="#444444", lw=1.0))
ax.text(42.5, y + 1.1, "A ≈ B ?", ha="center", va="center", fontsize=7.6, weight="bold")
ax.text(42.5, y - 1.3, "score diff ≤ 0.05\ndist ≥ 5 cm", ha="center", va="center", fontsize=5.9,
        linespacing=1.15)
arrow(52.4, y, 56.5, y, "yes")
box(57, y - 2.6, 16, 5.2, "LLM tie-break\ncompare 2 candidates\nby safety + stability", fc=BLUE, bold_first=True, fs=6.9)
arrow(73.5, y, 77, y)
box(77.5, y - 2.0, 12, 4.0, "Best pick")
ax.plot([42.5, 42.5, 83.5], [y - 4.2, y - 5.3, y - 5.3], color="#444444", lw=1.0)
arrow(83.5, y - 5.3, 83.5, y - 2.3)
ax.text(62.0, y - 4.6, "no: use top score", ha="center", fontsize=6.4, color="#1f5fbf")
note(y, "LLM only if ambiguous")

# L3
y = rows["L3"]
for k, (lab, dy) in enumerate((("DBLF", 4.2), ("FirstFit", 0.0), ("HM", -4.2))):
    box(9, y + dy - 1.5, 11, 3.0, lab, fc=GREEN, fs=6.9)
    ax.plot([20.5, 22.5], [y + dy, y + dy], color="#444444", lw=1.0)
ax.plot([22.5, 22.5], [y - 4.2, y + 4.2], color="#444444", lw=1.0)
box(30, y - 2.5, 24, 5.0, "Best from each algo\n(duplicates removed)", fs=7.0)
arrow(22.5, y, 29.5, y)
arrow(54.5, y, 68.5, y)
box(69, y - 3.0, 16, 6.0, "LLM or DET\nselector\nsame candidates", fc=PURPLE, bold_first=True, fs=6.8)
arrow(85.5, y, 88, y)
note(y + 4.9, "Cross-algorithm selection")

# L4
y = rows["L4"]
for k, (lab, dy) in enumerate((("DBLF top-3", 4.2), ("FirstFit top-3", 0.0), ("HM top-3", -4.2))):
    box(9, y + dy - 1.5, 11, 3.0, lab, fc=GREEN, fs=6.4)
    ax.plot([20.5, 22.5], [y + dy, y + dy], color="#444444", lw=1.0)
ax.plot([22.5, 22.5], [y - 4.2, y + 4.2], color="#444444", lw=1.0)
arrow(22.5, y, 25.5, y)
box(26, y - 3.0, 18, 6.0, "Merge by rank\nup to 9 candidates", fs=7.0)
arrow(44.5, y, 47.5, y)
box(48, y - 3.0, 17, 6.0, "Deduplicate\n< 2 cm, same orient.\nkeep first", fc=ORANGE, bold_first=True, fs=6.6)
arrow(65.5, y, 68.5, y)
box(68.5, y - 3.0, 17.5, 6.0, "Select\nLLM or DET if spread ≥ 5 cm,\nelse first", fc=PURPLE, bold_first=True, fs=6.0)
arrow(85.5, y, 88, y)
note(y + 4.9, "Deduplication + selection")
box(88.5, rows["L3"] - 2.0, 10, 4.0, "Best overall", fs=7.0)
box(88.5, rows["L4"] - 2.0, 10, 4.0, "Best", fs=7.0)

ax.text(55, 1.0, "All levels: collision-checked candidates.   L1–L4: object-specific orientations and deterministic safety rules.", ha="center", fontsize=6.8, color="#333333")
ax.annotate("", xy=(110.5, 3.5), xytext=(110.5, 57.5), arrowprops=dict(arrowstyle="-|>", color="#999999", lw=1.0))
ax.text(109.4, 30, "LLM involvement", rotation=90, ha="center", va="center", fontsize=6.6, color="#777777")

fig.savefig(sys.argv[1], bbox_inches="tight", pad_inches=0.05)
fig.savefig(sys.argv[1].rsplit(".", 1)[0] + ".png", dpi=170, bbox_inches="tight", pad_inches=0.05)
