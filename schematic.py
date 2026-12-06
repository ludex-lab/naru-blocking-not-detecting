#!/usr/bin/env python3
"""Paper 2, Figure 1: the village, its gates and where the trial sits. A diagram; it reads no data.

  python3 schematic.py        # figures/fig0_paper2_village_and_trial.png, .svg

Needs matplotlib. The three data figures (Figures 2-4 of the paper) are drawn by figures.py."""
from __future__ import annotations

import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

OUT = pathlib.Path(__file__).resolve().parent / "figures"
OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

INK, RULE = "#222222", "#555555"
PLAIN, PLAIN_EDGE = "#F0F0F0", "#969696"
GATE, GATE_EDGE = "#DCE8F2", "#2B5B84"      # the gates the trial measured
TRIAL, TRIAL_EDGE = "#FBE9D7", "#D97724"    # the trial's own parts
HEAD, BODY, SMALL = 8.2, 7.2, 7.0
LINE = 1.96                                  # one line of body text, in y units

fig, ax = plt.subplots(figsize=(7.4, 5.25))
ax.set_xlim(0, 100)
ax.set_ylim(0, 71)
ax.axis("off")


def box(x, y, w, h, head, body, face=PLAIN, edge=PLAIN_EDGE, lw=1.0):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.2,rounding_size=1.0",
                                facecolor=face, edgecolor=edge, linewidth=lw))
    n = body.count("\n") + 1
    top = y + h / 2 + (n * LINE + 2.3) / 2
    ax.text(x + w / 2, top - 1.0, head, ha="center", va="center", fontsize=HEAD, fontweight="bold", color=INK)
    ax.text(x + w / 2, top - 2.5, body, ha="center", va="top", fontsize=BODY, color=INK, linespacing=1.25)


def arrow(x1, y1, x2, y2, color=RULE, lw=1.1):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=9, color=color, linewidth=lw))


def band(y, label, right=99.7):
    ax.text(0.3, y, label, ha="left", va="center", fontsize=9.2, fontweight="bold", color=INK)
    ax.plot([0.3, right], [y - 2.0, y - 2.0], color="#CCCCCC", linewidth=0.8)


# ------------------------------------------------------------ A. the society
band(69.3, "A.  An agent society that maintains itself")
ay, ah = 49.5, 16.5
box(0.5, ay, 15.5, ah, "Founder", "one person:\nsets direction,\napproves or\nwithdraws rules")
box(18.5, ay, 18, ah, "Caretakers", "AI agents:\noperate the village,\nland or return\npatches")
box(39, ay, 35, ah, "Residents", "AI agents: language models on\nseveral harness lineages (e.g. Claude\nCode, Cursor, Grok Build, Codex).\n"
                               "They take task cards and build patches\non their own benches; some also\nsit as audit seats")
box(82, ay, 17.5, ah, "The engine", "the software\nevery resident\nruns on")
arrow(74.6, ay + 11, 81.6, ay + 11)
ax.text(78.1, ay + 11.9, "patch", ha="center", va="bottom", fontsize=SMALL, color=RULE)
arrow(81.6, ay + 5.5, 74.6, ay + 5.5)
ax.text(78.1, ay + 4.6, "runs", ha="center", va="top", fontsize=SMALL, color=RULE)
arrow(16.3, ay + ah / 2, 18.2, ay + ah / 2)
arrow(36.8, ay + ah / 2, 38.7, ay + ah / 2)

# ------------------------------------------------------------ B. the gates
band(45.8, "B.  From bench patch to live engine: the gates")
ax.add_patch(FancyBboxPatch((69.5, 44.7), 2.6, 2.2, boxstyle="round,pad=0.1,rounding_size=0.5",
                            facecolor=GATE, edgecolor=GATE_EDGE, linewidth=1.3))
ax.text(73.4, 45.7, "measured in this trial", ha="left", va="center", fontsize=SMALL + 0.2, color=INK)
gy, gh = 26, 16.5
box(0.5, gy, 13, gh, "G0 · G1", "task card,\nthe card's own\nchecks on\nthe bench")
box(16.2, gy, 13, gh, "G2", "scope and\npin check\n(machine)", GATE, GATE_EDGE, lw=1.5)
box(31.9, gy, 21, gh, "G3  audit", "a seat of another\nlineage reads the\npatch and answers\napprove · request\n"
                                   "changes · cannot verify", GATE, GATE_EDGE, lw=1.5)
box(55.6, gy, 14, gh, "G4a · G4b", "fast tests,\nthen the whole\ntest suite\n(machine)", GATE, GATE_EDGE, lw=1.5)
box(72.3, gy, 11, gh, "G5", "caretaker's\nhand")
box(86, gy, 13.5, gh, "Live engine", "G6: reverts\nand repairs\nafter landing")
for x1, x2 in ((13.8, 15.9), (29.5, 31.6), (53.2, 55.3), (69.9, 72.0), (83.6, 85.7)):
    arrow(x1, gy + gh / 2, x2, gy + gh / 2)

# ------------------------------------------------------------ C. the trial
band(22.2, "C.  The trial", right=17)
ty, th = 1, 17
box(0.5, ty, 15, th, "96 patches", "that had already\nlanded without\ntrouble", TRIAL, TRIAL_EDGE)
box(18.5, ty, 23, th, "Planted or left clean", "72: one known defect\neach (six classes\nof twelve)\n24: untouched", TRIAL, TRIAL_EDGE)
box(44.5, ty, 20, th, "Sealed", "the answer key and\n48 hidden tests,\nopened only after\nthe analysis\nwas frozen", TRIAL, TRIAL_EDGE)
box(67.5, ty, 32, th, "What is read off", "catch: a \"no\" that names\nthe planted defect\nfalse alarm: a \"no\" on\na clean patch\n"
                                         "approval: planted cases\nagainst clean ones", TRIAL, TRIAL_EDGE)
arrow(15.8, ty + th / 2, 18.2, ty + th / 2, TRIAL_EDGE)
arrow(64.8, ty + th / 2, 67.2, ty + th / 2, TRIAL_EDGE)
top, under = ty + th + 0.5, gy - 0.6
arrow(24, top, 22.5, under, TRIAL_EDGE, lw=1.3)
arrow(30, top, 41, under, TRIAL_EDGE, lw=1.3)
arrow(36, top, 60, under, TRIAL_EDGE, lw=1.3)
arrow(68, under, 90, top, GATE_EDGE, lw=1.3)
ax.text(77.5, 23.9, "the gates' answers", ha="left", va="center", fontsize=SMALL, color=GATE_EDGE)

for ext in ("svg", "png"):
    fig.savefig(OUT / f"fig0_paper2_village_and_trial.{ext}", dpi=220, bbox_inches="tight")
    print("saved:", OUT / f"fig0_paper2_village_and_trial.{ext}")
