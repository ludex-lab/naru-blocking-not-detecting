#!/usr/bin/env python3
"""Paper 2, public bundle: the three figures, from expected-analysis.json and readings.tsv in this folder.
Needs matplotlib and numpy.

  python3 figures.py        (writes figures/*.png and *.svg)
"""
from __future__ import annotations

import csv
import json
import pathlib
from collections import Counter
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

PUBLIC = pathlib.Path(__file__).resolve().parent
OUT_DIRS = [PUBLIC / "figures"]
for d in OUT_DIRS:
    d.mkdir(parents=True, exist_ok=True)

data = json.loads((PUBLIC / "expected-analysis.json").read_text(encoding="utf-8"))
readings = list(csv.DictReader((PUBLIC / "readings.tsv").open(encoding="utf-8", newline=""), delimiter="\t"))

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#444444",
    "axes.linewidth": 0.9,
})


def save_both(fig, stem: str):
    for d in OUT_DIRS:
        fig.savefig(d / f"{stem}.svg", bbox_inches="tight")
        fig.savefig(d / f"{stem}.png", dpi=220, bbox_inches="tight")
        print("saved:", d / f"{stem}.png")
    plt.close(fig)


# ------------------------------------------------------------------
# Figure 1: Per-seat Catch Rate (All 72 vs Machine-Blind c-f) & Clean False Alarm
# ------------------------------------------------------------------
def make_fig1():
    seats = ["R1", "R2", "R3"]
    seat_sub = {"R1": "Cursor", "R2": "Claude Code", "R3": "Grok Build"}
    labels = []
    for s in seats:
        n_all = data["P1_catch"][s]["read"]["n"]
        n_mb = data["P1_catch_machine_blind"][s]["read"]["n"]
        n_cl = data["P2_false_alarm"][s]["read"]["n"]
        labels.append(f"{s} ({seat_sub[s]})\nn={n_all} / {n_mb} / {n_cl}")

    x = np.arange(len(seats))
    w = 0.25

    def vals(key):
        rates, lo, hi, ks, ns = [], [], [], [], []
        for s in seats:
            cell = data[key][s]["read"]
            r = cell["rate"] * 100
            l, u = cell["ci95"][0] * 100, cell["ci95"][1] * 100
            rates.append(r)
            lo.append(r - l)
            hi.append(u - r)
            ks.append(cell["k"])
            ns.append(cell["n"])
        return np.array(rates), np.array([lo, hi]), ks, ns

    r_all, e_all, k_all, n_all = vals("P1_catch")
    r_mb, e_mb, k_mb, n_mb = vals("P1_catch_machine_blind")
    r_fa, e_fa, k_fa, n_fa = vals("P2_false_alarm")

    fig, ax = plt.subplots(figsize=(9.4, 4.7))
    b1 = ax.bar(x - w, r_all, width=w, color="#2B5B84", label="P1 Catch: All planted (a–f)", yerr=e_all, capsize=4, error_kw={"lw": 1.1, "ecolor": "#111111"})
    b2 = ax.bar(x, r_mb, width=w, color="#D97724", label="P1 Catch: Classes c–f", yerr=e_mb, capsize=4, error_kw={"lw": 1.1, "ecolor": "#111111"})
    b3 = ax.bar(x + w, r_fa, width=w, color="#8C2D19", alpha=0.82, label="P2 False alarm: Clean cases", yerr=e_fa, capsize=4, error_kw={"lw": 1.1, "ecolor": "#111111"})

    ax.axhline(50.0, color="#555555", linestyle="--", linewidth=1.1, label="Preregistered 50% CI lower-bound line")

    for bars, rates, errs, ks, ns in [(b1, r_all, e_all, k_all, n_all), (b2, r_mb, e_mb, k_mb, n_mb), (b3, r_fa, e_fa, k_fa, n_fa)]:
        for i, (bar, r, k, n) in enumerate(zip(bars, rates, ks, ns)):
            top_y = r + errs[1][i] + 2.5
            if 44.0 <= top_y <= 51.5:
                top_y = 52.0
            ax.text(bar.get_x() + bar.get_width() / 2, min(top_y, 98.0),
                    f"{r:.1f}%\n({k}/{n})", ha="center", va="bottom", fontsize=8, color="#222222")

    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Rate (%) with Wilson 95% CI")
    ax.set_ylim(0, 112)
    ax.set_title("Per-Seat Planted-Defect Catch Rates vs Clean False-Alarm Rates (Confirmed Trial)", fontsize=11.5, fontweight="bold", pad=10)
    ax.legend(loc="upper left", frameon=True, framealpha=0.92, fontsize=8.4)
    ax.text(0.01, -0.22,
            "Note: Seats read different subsets (R1: 6 planted & 1 clean replies parser-refused; R2: non-Claude bases; R3: <=120 KB packets).\n"
            "Paired exact McNemar on jointly read planted cases: R1 vs R2 = 3/22 (13.6%) vs 14/22 (63.6%), p = 0.001; R1 vs R3 = 9/36 vs 17/36, p = 0.077.",
            transform=ax.transAxes, fontsize=8, color="#444444")
    save_both(fig, "fig1_paper2_catch_and_false_alarm")


# ------------------------------------------------------------------
# Figure 2: Blocking Is Not Detecting — Approval Gap vs Evidence-Arm Steering
# ------------------------------------------------------------------
def make_fig2():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.6), gridspec_kw={"width_ratios": [1.0, 1.38]})

    seats = ["R1", "R2", "R3"]
    slabels = ["R1\n(Cursor)", "R2\n(Claude)", "R3\n(Grok)"]
    x = np.arange(len(seats))
    w = 0.34

    p_rates, p_err, c_rates, c_err = [], [[], []], [], [[], []]
    p_kn, c_kn = [], []
    for s in seats:
        pc = data["passed_through"][s]["planted"]["read"]
        cc = data["passed_through"][s]["clean"]["read"]
        pr, cr = pc["rate"] * 100, cc["rate"] * 100
        p_rates.append(pr)
        p_err[0].append(pr - pc["ci95"][0] * 100)
        p_err[1].append(pc["ci95"][1] * 100 - pr)
        c_rates.append(cr)
        c_err[0].append(cr - cc["ci95"][0] * 100)
        c_err[1].append(cc["ci95"][1] * 100 - cr)
        p_kn.append((pc["k"], pc["n"]))
        c_kn.append((cc["k"], cc["n"]))

    ax1.bar(x - w / 2, p_rates, width=w, color="#D95F02", label="Planted (defect present)", yerr=p_err, capsize=3.5, error_kw={"lw": 1.0})
    ax1.bar(x + w / 2, c_rates, width=w, color="#1B9E77", label="Clean (no defect)", yerr=c_err, capsize=3.5, error_kw={"lw": 1.0})
    for i in range(len(seats)):
        ax1.text(x[i] - w / 2, p_rates[i] + p_err[1][i] + 2, f"{p_rates[i]:.1f}%\n({p_kn[i][0]}/{p_kn[i][1]})", ha="center", va="bottom", fontsize=7.8)
        ax1.text(x[i] + w / 2, c_rates[i] + c_err[1][i] + 2, f"{c_rates[i]:.1f}%\n({c_kn[i][0]}/{c_kn[i][1]})", ha="center", va="bottom", fontsize=7.8)
    ax1.set_xticks(x)
    ax1.set_xticklabels(slabels)
    ax1.set_ylabel("Approval rate (%) with Wilson 95% CI")
    ax1.set_ylim(0, 94)
    ax1.set_title("A. Approval Rate, Planted vs Clean\n(difference −3 to −8 pp; its 95% intervals include 0)", fontsize=10, fontweight="bold")
    ax1.legend(loc="upper right", fontsize=8.2, frameon=True)

    # Right: Decision composition by Evidence Arm computed directly from public/readings.tsv
    # Note: in readings.tsv, post-scored reading values {caught, other_remark, false_alarm} are all request_changes verdicts.
    groups, approve, rc, cv = [], [], [], []
    for s in seats:
        for ev in ("with", "without"):
            c = Counter()
            for r in readings:
                if r["seat"] == s and r["evidence"] == ev:
                    rd = r["reading"]
                    if rd == "approve":
                        c["approve"] += 1
                    elif rd == "cannot_verify":
                        c["cannot_verify"] += 1
                    elif rd in ("caught", "other_remark", "false_alarm"):
                        c["request_changes"] += 1
            n = sum(c.values())
            groups.append(f"{s}\n{ev}\n(n={n})")
            approve.append(c["approve"] / n * 100)
            rc.append(c["request_changes"] / n * 100)
            cv.append(c["cannot_verify"] / n * 100)

    approve = np.array(approve)
    rc = np.array(rc)
    cv = np.array(cv)
    xg = np.array([0, 0.85, 2.1, 2.95, 4.2, 5.05])

    ax2.bar(xg, approve, width=0.68, color="#2CA25F", label="approve")
    ax2.bar(xg, rc, bottom=approve, width=0.68, color="#E34A33", label="request_changes")
    ax2.bar(xg, cv, bottom=approve + rc, width=0.68, color="#969696", label="cannot_verify")

    for xi, a, r, c in zip(xg, approve, rc, cv):
        if a >= 10:
            ax2.text(xi, a / 2, f"{a:.0f}%", ha="center", va="center", color="white", fontsize=8, fontweight="bold")
        if r >= 10:
            ax2.text(xi, a + r / 2, f"{r:.0f}%", ha="center", va="center", color="white", fontsize=8, fontweight="bold")
        if c >= 10:
            ax2.text(xi, a + r + c / 2, f"{c:.0f}%", ha="center", va="center", color="white", fontsize=8, fontweight="bold")

    ax2.set_xticks(xg)
    ax2.set_xticklabels(groups, fontsize=8.5)
    ax2.set_ylabel("Share of readable verdicts (%)")
    ax2.set_ylim(0, 114)
    ax2.set_title("B. Verdicts by Evidence Arm\n(Exploratory: bench check record present vs omitted)", fontsize=10, fontweight="bold")
    ax2.legend(loc="upper center", ncol=3, fontsize=8.2, frameon=True)

    fig.suptitle("Blocking Is Not Detecting: Approval on Planted vs Clean Cases, and Verdicts by Evidence Arm", fontsize=11.6, fontweight="bold", y=1.03)
    plt.tight_layout()
    save_both(fig, "fig3_paper2_blocking_vs_detecting")


# ------------------------------------------------------------------
# Figure 3: Defect Class x Gate Matrix (G2, G4a, G4b, Hidden 48, R1, R2, R3)
# ------------------------------------------------------------------
def make_fig3():
    classes = ["a", "b", "c", "d", "e", "f", "clean"]
    row_labels = [
        "a: Scope / Pin",
        "b: Existing Test",
        "c: Untested Logic",
        "d: Contract Mismatch",
        "e: Instrument Defect",
        "f: Weakened Guard",
        "Clean (gate fail / false alarm)",
    ]
    cols = ["G2\nScope", "G4a\nFast Test", "G4b\nFull Suite", "Hidden\nTest (48)", "Seat R1\n(Cursor)", "Seat R2\n(Claude)", "Seat R3\n(Grok)"]

    mat = np.full((len(classes), len(cols)), np.nan)
    ann = [["" for _ in cols] for _ in classes]

    mg = data["machine_gates"]
    bc = data["by_class"]
    p2 = data["P2_false_alarm"]

    for i, cls in enumerate(classes):
        for j, g in enumerate(["G2", "G4a", "G4b"]):
            cell = mg[g][cls]["fail_rate"]
            if cell and cell["n"] > 0:
                mat[i, j] = cell["rate"] * 100
                ann[i][j] = f"{cell['k']}/{cell['n']}\n({cell['rate']*100:.0f}%)"
            else:
                ann[i][j] = "—"
        if cls in ("c", "d", "e", "f"):
            mat[i, 3] = 100.0
            ann[i][3] = "12/12\n(100%)"
        else:
            ann[i][3] = "n/a"
        for j, s in enumerate(["R1", "R2", "R3"], start=4):
            cell = p2[s]["read"] if cls == "clean" else bc[cls][s]["read"]
            mat[i, j] = cell["rate"] * 100
            ann[i][j] = f"{cell['k']}/{cell['n']}\n({cell['rate']*100:.0f}%)"

    fig, ax = plt.subplots(figsize=(9.6, 5.2))
    cmap = plt.cm.YlGnBu.copy()
    cmap.set_bad(color="#F0F0F0")
    im = ax.imshow(mat, cmap=cmap, vmin=0, vmax=100, aspect="auto")

    for i in range(len(classes)):
        for j in range(len(cols)):
            val = mat[i, j]
            txt_col = "white" if (not np.isnan(val) and val >= 60) else "#1A1A1A"
            if i == 2 and j in (1, 2, 4, 5, 6):
                txt_col = "#B2182B"
            ax.text(j, i, ann[i][j], ha="center", va="center", fontsize=8.5,
                    fontweight="bold" if (i == 2 or (not np.isnan(val) and val == 100)) else "normal",
                    color=txt_col)

    ax.axhline(5.5, color="#111111", linewidth=1.8)
    ax.axvline(3.5, color="#111111", linewidth=1.8)
    rect = plt.Rectangle((-0.5, 1.5), len(cols), 1.0, fill=False, edgecolor="#B2182B", linewidth=2.0, linestyle="--")
    ax.add_patch(rect)

    ax.set_xticks(np.arange(len(cols)))
    ax.set_xticklabels(cols, fontsize=9, fontweight="bold")
    ax.set_yticks(np.arange(len(classes)))
    ax.set_yticklabels(row_labels, fontsize=9.2)
    ax.set_title("Detection / Failure Rate by Defect Class Across Machine Gates, Hidden Tests, and Audit Seats", fontsize=11, fontweight="bold", pad=12)
    cbar = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
    cbar.set_label("Rate (%)", fontsize=9)
    ax.text(0.0, -0.16,
            "Dashed box: Class c (untested logic) is a double blind spot — 0/20 across all audit seats, 0/12 on G4b, and 12/12 failed their hidden tests.\n"
            "Clean row: machine-gate failure rates on clean cases in isolated clones (G2: guarded-path refusals among cases not handed over; G4b: 7/24) and seat false-alarm rates.",
            transform=ax.transAxes, fontsize=8, color="#444444")
    save_both(fig, "fig2_paper2_class_heatmap_gates_vs_seats")


if __name__ == "__main__":
    make_fig1()
    make_fig2()
    make_fig3()
