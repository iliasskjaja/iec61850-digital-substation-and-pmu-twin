#!/usr/bin/env python3
"""
generate_assets.py

Generates the five 300 DPI engineering figures of the 225 kV / 22 kV
digital substation twin into ../assets/:

  1. iec61850_digital_substation_architecture.png - 3-tier IEC 61850
     architecture (Process / Bay / Station) mapped to the 6 languages
  2. goose_retransmission_timing.png - GOOSE T0/T1/T2 burst vs Class P1 3 ms
  3. pmu_synchrophasor_rocof_plot.png - PMU dashboard (ddelta, f, ROCOF)
  4. iec61850_logical_node_hierarchy.png - LN / Data Object hierarchy
  5. substation_single_line_and_trip_wiring.png - CAD-style single-line
     diagram + 110 V DC breaker trip-coil schematic

Run:  python3 generate_assets.py
(c) Iliass Kjaja - 225 kV / 22 kV Digital Substation Twin
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Circle, Rectangle

DPI = 300
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")
os.makedirs(ASSETS, exist_ok=True)

C_STATION = "#1f4e79"   # station level blue
C_BAY     = "#2e75b6"   # bay level
C_PROCESS = "#548235"   # process level green
C_ALARM   = "#c00000"
C_GRID    = "#bfbfbf"


def box(ax, x, y, w, h, text, fc, fs=9, tc="white", ec="black", lw=1.2, bold=True):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                 boxstyle="round,pad=0.012", fc=fc, ec=ec, lw=lw))
    ax.text(x + w/2, y + h/2, text, ha="center", va="center",
            fontsize=fs, color=tc, fontweight="bold" if bold else "normal")


def arrow(ax, x1, y1, x2, y2, label="", color="black", ls="-", lw=1.4, fs=8,
          label_off=(0, 0.12)):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="<->",
                 mutation_scale=13, color=color, ls=ls, lw=lw))
    if label:
        ax.text((x1+x2)/2 + label_off[0], (y1+y2)/2 + label_off[1], label,
                ha="center", fontsize=fs, color=color, style="italic")


# ============================================================================
# 1. Three-tier IEC 61850 architecture
# ============================================================================
def fig_architecture():
    fig, ax = plt.subplots(figsize=(13, 8.2))
    ax.set_xlim(0, 13); ax.set_ylim(0, 8.2); ax.axis("off")

    # Tier bands
    ax.add_patch(Rectangle((0.15, 5.9), 12.7, 2.1, fc="#eaf1f8", ec="none"))
    ax.add_patch(Rectangle((0.15, 3.1), 12.7, 2.5, fc="#eef4fb", ec="none"))
    ax.add_patch(Rectangle((0.15, 0.15), 12.7, 2.6, fc="#eef6ea", ec="none"))

    ax.text(0.35, 7.75, "STATION LEVEL", fontsize=11, fontweight="bold", color=C_STATION)
    ax.text(0.35, 5.35, "BAY LEVEL", fontsize=11, fontweight="bold", color=C_BAY)
    ax.text(0.35, 2.5, "PROCESS LEVEL", fontsize=11, fontweight="bold", color=C_PROCESS)

    # Station level nodes
    box(ax, 0.6, 6.25, 3.4, 1.25,
        "Station SCADA HMI\nweb_station_scada/\nTypeScript + HTML5 + CSS", C_STATION)
    box(ax, 4.8, 6.25, 3.4, 1.25,
        "Phasor Data Concentrator\npython_pdc_analytics/\nPython 3 (PDC analytics)", C_STATION)
    box(ax, 9.0, 6.25, 3.4, 1.25,
        "Grid dynamics model\nmatlab_grid_model/\nMATLAB / GNU Octave", C_STATION)

    # Bay level nodes
    box(ax, 1.2, 3.45, 4.6, 1.5,
        "Bay Protection IED (PTRC/PTOC)\ncpp_ied_protection/\nC++17 - GOOSE pub/sub + PMU (C37.118)",
        C_BAY)
    box(ax, 7.2, 3.45, 4.6, 1.5,
        "Bay Control Unit (CILO/RBRF/ATCC)\nplc_bay_controller/\nIEC 61131-3 Structured Text", C_BAY)

    # Process level nodes
    box(ax, 1.2, 0.5, 4.6, 1.55,
        "Merging Unit MU1 (9-2LE)\nfpga_merging_unit/\nVerilog HDL - 4000 Hz SV + PTP 1588v2", C_PROCESS)
    box(ax, 7.2, 0.5, 4.6, 1.55,
        "Merging Unit MU2 (9-2LE)\nfpga_merging_unit/\nVerilog HDL - 4000 Hz SV + PTP 1588v2", C_PROCESS)

    # Links
    arrow(ax, 3.5, 4.95, 3.5, 6.25, "MMS reports (61850-8-1)", label_off=(-2.05, 0))
    arrow(ax, 9.5, 4.95, 9.5, 6.25, "C37.118 PMU frames", label_off=(2.3, 0))
    arrow(ax, 3.5, 2.05, 3.5, 3.45, "Sampled Values 9-2LE @ 4000 Hz", label_off=(-2.9, 0))
    arrow(ax, 9.5, 2.05, 9.5, 3.45, "Sampled Values 9-2LE @ 4000 Hz", label_off=(2.95, 0))
    arrow(ax, 5.8, 4.2, 7.2, 4.2, "GOOSE peer-to-peer (< 3 ms)", label_off=(0, 0.1))

    # Clock + SCL
    box(ax, 5.05, 5.05, 2.9, 0.72, "PTP Grandmaster\nIEEE 1588v2 (1PPS sync)", "#7030a0", fs=8)
    arrow(ax, 6.5, 5.05, 6.5, 4.95, "", ls="--", color="#7030a0")
    ax.text(6.5, 0.02, "scl/Substation_225kV_IED.icd - IEC 61850-6 SCL configures every IED, dataset and GOOSE/SV control block",
            ha="center", fontsize=9, style="italic", color="#404040")

    ax.set_title("IEC 61850 Digital Substation Twin - 225 kV / 22 kV - 6-language architecture",
                 fontsize=13, fontweight="bold", pad=12)
    fig.tight_layout()
    fig.savefig(os.path.join(ASSETS, "iec61850_digital_substation_architecture.png"), dpi=DPI)
    plt.close(fig)


# ============================================================================
# 2. GOOSE retransmission timing
# ============================================================================
def fig_goose_timing():
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7),
                                   gridspec_kw={"height_ratios": [2.2, 1]})
    fig.subplots_adjust(hspace=0.42)

    # Packet flight times: burst at 0, +2, +6, +14, +30 ms then heartbeat
    tx = [0, 2, 6, 14, 30, 62, 126, 254, 510, 1022]
    wire_ms = 0.25
    for i, t in enumerate(tx):
        color = C_ALARM if i == 0 else C_BAY
        ax1.annotate("", xy=(t + wire_ms, 0.62), xytext=(t, 0.9),
                     arrowprops=dict(arrowstyle="->", color=color, lw=2.2))
        lbl = "T0" if i == 1 else "T1" if i == 2 else "T2" if i == 3 else ""
        ax1.text(t, 0.97, f"stNum=1\nsqNum={i}", ha="center", fontsize=8,
                 color=color, fontweight="bold")
        if lbl:
            ax1.annotate(f"{lbl}", xy=(t, 0.55), xytext=(t + 2.5, 0.34),
                         fontsize=10, fontweight="bold", color=C_PROCESS,
                         arrowprops=dict(arrowstyle="->", color=C_PROCESS))

    # Event marker + Class P1 deadline
    ax1.axvline(0, color=C_ALARM, lw=1.8, ls="--")
    ax1.text(0.4, 1.13, "PTRC.Tr asserts (fault detected)", fontsize=10,
             color=C_ALARM, fontweight="bold")
    ax1.axvline(3.0, color="black", lw=2.2, ls="-.")
    ax1.text(3.15, 0.06, "IEC 61850-5 Class P1 limit = 3 ms", fontsize=10,
             fontweight="bold")
    ax1.fill_betweenx([0.4, 1.0], 0, 3.0, color="#c00000", alpha=0.06)

    ax1.set_xlim(-1.5, 36); ax1.set_ylim(0, 1.25)
    ax1.set_xlabel("time since protection event [ms]")
    ax1.set_yticks([])
    ax1.set_title("GOOSE heartbeat-to-burst transition - trip transfer "
                  "0.25 ms << 3 ms Class P1", fontsize=12, fontweight="bold")
    ax1.grid(axis="x", color=C_GRID, lw=0.6)

    # Lower panel: inter-packet interval doubling toward heartbeat
    gaps = np.diff(tx + [2046])
    ax2.semilogy(tx, gaps, "o-", color=C_BAY, lw=2, ms=7)
    for t, g in zip(tx[:4], gaps[:4]):
        ax2.annotate(f"{g} ms", (t, g), textcoords="offset points",
                     xytext=(0, 9), ha="center", fontsize=9)
    ax2.axhline(1000, color=C_PROCESS, ls="--", lw=1.6)
    ax2.text(620, 1050, "Tmax heartbeat = 1000 ms (steady state)",
             fontsize=9, color=C_PROCESS)
    ax2.set_xlabel("transmission time since event [ms]")
    ax2.set_ylabel("interval to next\nretransmission [ms]")
    ax2.grid(True, which="both", color=C_GRID, lw=0.5)
    ax2.set_title("Exponential retransmission back-off (IEC 61850-8-1 Annex C)",
                  fontsize=11)

    fig.savefig(os.path.join(ASSETS, "goose_retransmission_timing.png"), dpi=DPI)
    plt.close(fig)


# ============================================================================
# 3. PMU dashboard: ddelta, frequency, ROCOF
# ============================================================================
def fig_pmu_dashboard():
    rng = np.random.default_rng(61850)
    t = np.linspace(0, 3.0, 1500)
    fault_on, fault_off = 0.5, 0.65

    # Phase-angle separation: swing after fault, damped
    ddel = np.where(t < fault_on, 12.0,
                    12 + 78 * (1 - np.exp(-(t - fault_on) / 0.9)) *
                    np.exp(-(t - fault_on) / 4.0) *
                    np.cos(2 * np.pi * 0.75 * (t - fault_on)))
    ddel += rng.normal(0, 0.4, t.size)

    # COI frequency dip and recovery
    f = np.where(t < fault_on, 50.0,
                 50.0 - 0.42 * np.exp(-(t - fault_off) / 1.5))
    f[t < fault_off] -= 0.02 * (t[t < fault_off] - fault_on) / 0.15
    f += rng.normal(0, 0.004, t.size)

    # ROCOF (100 ms window)
    win = 50
    rocof = np.zeros_like(f)
    rocof[win:] = (f[win:] - f[:-win]) / (t[win] - t[0])

    fig, axes = plt.subplots(3, 1, figsize=(11, 8.6), sharex=True)
    fig.subplots_adjust(hspace=0.16)

    axes[0].plot(t, ddel, color=C_BAY, lw=1.4)
    axes[0].axhline(90, color="orange", ls="--", lw=1.4)
    axes[0].axhline(180, color=C_ALARM, ls="--", lw=1.6)
    axes[0].text(2.55, 93, "warn 90 deg", color="orange", fontsize=9)
    axes[0].text(2.45, 172, "out-of-step 180 deg", color=C_ALARM, fontsize=9)
    axes[0].set_ylabel("phase angle\nseparation [deg]")
    axes[0].set_ylim(0, 200)

    axes[1].plot(t, f, color=C_PROCESS, lw=1.4)
    axes[1].axhline(49.0, color=C_ALARM, ls="--", lw=1.4)
    axes[1].text(2.62, 49.03, "UFLS 49.0 Hz", color=C_ALARM, fontsize=9)
    axes[1].set_ylabel("COI frequency [Hz]")
    axes[1].set_ylim(49.4, 50.15)

    axes[2].plot(t, rocof, color="#7030a0", lw=1.3)
    axes[2].axhline(0.5, color="orange", ls="--", lw=1.2)
    axes[2].axhline(-0.5, color="orange", ls="--", lw=1.2)
    axes[2].axhline(1.0, color=C_ALARM, ls="--", lw=1.4)
    axes[2].axhline(-1.0, color=C_ALARM, ls="--", lw=1.4)
    axes[2].text(2.5, 0.55, "islanding alarm 0.5 Hz/s", color="orange", fontsize=9)
    axes[2].text(2.6, -1.35, "trip 1.0 Hz/s", color=C_ALARM, fontsize=9)
    axes[2].set_ylabel("ROCOF [Hz/s]")
    axes[2].set_xlabel("time [s]")
    axes[2].set_ylim(-2.2, 2.2)

    for ax in axes:
        ax.axvspan(fault_on, fault_off, color=C_ALARM, alpha=0.10)
        ax.grid(True, color=C_GRID, lw=0.5)
    axes[0].text(0.42, 185, "225 kV busbar fault (150 ms)", fontsize=9,
                 color=C_ALARM, fontweight="bold")

    axes[0].set_title("IEEE C37.118 PMU dashboard - wide-area disturbance "
                      "response (50 frames/s)", fontsize=12, fontweight="bold")
    fig.savefig(os.path.join(ASSETS, "pmu_synchrophasor_rocof_plot.png"), dpi=DPI)
    plt.close(fig)


# ============================================================================
# 4. IEC 61850 logical node hierarchy
# ============================================================================
def fig_ln_hierarchy():
    fig, ax = plt.subplots(figsize=(12.5, 8))
    ax.set_xlim(0, 12.5); ax.set_ylim(0, 8); ax.axis("off")

    box(ax, 4.6, 7.0, 3.3, 0.75, "IED  BAY1_IED\n(IEC 61850-6 ICD)", "#404040", fs=10)
    box(ax, 4.6, 5.85, 3.3, 0.7, "LDevice  LD0", "#595959", fs=10)
    arrow(ax, 6.25, 7.0, 6.25, 6.55)

    lns = [
        (0.35, "LLN0", "Datasets: dsTrip\ndsMeas, dsStatus\nGSEControl gcbTrip", "#7f7f7f"),
        (2.85, "LPHD", "PhyNam\nPhyHealth\nProxy", "#7f7f7f"),
        (5.35, "XCBR1", "Pos (DPC, ctlModel=4)\nOpCnt\nEEHealth", C_BAY),
        (7.85, "PTOC1", "StrVal=1200 A\nTmMult=0.10\nOp -> 50/51", C_BAY),
        (10.35, "PTRC1", "Tr.general\n(GOOSE payload)\nStr", C_ALARM),
    ]
    for x, name, dos, color in lns:
        box(ax, x, 3.7, 2.1, 0.62, name, color, fs=10)
        box(ax, x, 2.15, 2.1, 1.25, dos, "white", fs=8, tc="#202020",
            ec=color, bold=False)
        arrow(ax, x + 1.05, 4.32, x + 1.05, 5.85 - 0.32)
        ax.plot([x + 1.05, x + 1.05], [3.7, 3.4], color="black", lw=1.2)

    # MMXU branch
    box(ax, 5.35, 0.35, 2.1, 0.62, "MMXU1", C_PROCESS, fs=10)
    box(ax, 5.35 - 0.0, 0.0 - 0.0, 2.1, 0.0, "", "white")  # spacer no-op
    arrow(ax, 6.4, 0.97, 6.4, 2.15)
    ax.text(8.2, 0.6, "A, PhV, Hz  (MX) - fed by 9-2LE sampled values\n"
            "from the FPGA merging unit @ 4000 Hz", fontsize=9, style="italic",
            color=C_PROCESS)

    # Mapping annotations
    ax.annotate("physical circuit breaker QA1", xy=(6.4, 4.0), xytext=(9.2, 5.4),
                fontsize=9, style="italic",
                arrowprops=dict(arrowstyle="->", color="#606060", ls="--"))
    ax.annotate("GOOSE dsTrip -> PTRC1.Tr.general\n(Class P1 trip, < 3 ms)",
                xy=(11.4, 4.0), xytext=(8.6, 6.6), fontsize=9, style="italic",
                color=C_ALARM,
                arrowprops=dict(arrowstyle="->", color=C_ALARM, ls="--"))

    ax.set_title("IEC 61850 logical-node hierarchy - physical switchgear to "
                 "data objects", fontsize=13, fontweight="bold", pad=10)
    fig.tight_layout()
    fig.savefig(os.path.join(ASSETS, "iec61850_logical_node_hierarchy.png"), dpi=DPI)
    plt.close(fig)


# ============================================================================
# 5. CAD-style single-line diagram + 110 V DC trip-coil schematic
# ============================================================================
def fig_single_line():
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(14, 8.4),
                                  gridspec_kw={"width_ratios": [1.55, 1]})
    fig.subplots_adjust(wspace=0.18)

    # ----------------------------- SLD -------------------------------------
    ax.set_xlim(0, 14); ax.set_ylim(0, 16); ax.axis("off")
    lw = 1.8
    k = "black"

    # 225 kV busbar
    ax.plot([1.0, 13.0], [14.2, 14.2], color=k, lw=4.5)
    ax.text(6.5, 14.55, "225 kV BUSBAR BB1", ha="center", fontsize=11,
            fontweight="bold")
    ax.text(13.1, 14.0, "U = 225 kV, 50 Hz", fontsize=8, style="italic")

    def breaker(x, y, label):  # XCBR: square symbol
        ax.add_patch(Rectangle((x - 0.35, y - 0.35), 0.7, 0.7, fill=False,
                               ec=k, lw=lw))
        ax.plot([x - 0.35, x + 0.35], [y - 0.35, y + 0.35], color=k, lw=lw)
        ax.plot([x - 0.35, x + 0.35], [y + 0.35, y - 0.35], color=k, lw=lw)
        ax.text(x + 0.55, y, label, fontsize=9, va="center", fontweight="bold")

    def isolator(x, y, label, closed=True):  # XSWI: knife switch
        ax.plot([x, x], [y - 0.32, y + 0.32], color=k, lw=lw)
        if closed:
            ax.plot([x, x + 0.42], [y - 0.3, y + 0.42], color=k, lw=lw)
        else:
            ax.plot([x, x + 0.62], [y - 0.3, y + 0.62], color=k, lw=lw)
        ax.plot([x - 0.1, x + 0.1], [y - 0.32, y - 0.32], color=k, lw=lw)
        ax.plot([x - 0.1, x + 0.1], [y + 0.32, y + 0.32], color=k, lw=lw)
        ax.text(x - 0.7, y, label, fontsize=8.5, va="center", ha="right")

    def ct(x, y, label):  # CT: circle on the line
        ax.add_patch(Circle((x, y), 0.28, fill=False, ec=k, lw=lw))
        ax.text(x + 0.45, y - 0.02, label, fontsize=8, va="center")

    def vt(x, y, label):  # VT: two stacked circles tapped off
        ax.plot([x, x], [y, y + 0.45], color=k, lw=lw)
        ax.add_patch(Circle((x, y + 0.72), 0.27, fill=False, ec=k, lw=lw))
        ax.add_patch(Circle((x, y + 1.26), 0.27, fill=False, ec=k, lw=lw))
        ax.text(x + 0.45, y + 1.0, label, fontsize=8, va="center")

    # Bay feeder drop (x = 7.0)
    x = 7.0
    ax.plot([x, x], [14.2, 13.35], color=k, lw=lw)
    isolator(x, 13.0, "XSWI Q1\n(bus isolator)")
    ax.plot([x, x], [12.68, 12.1], color=k, lw=lw)
    breaker(x, 11.75, "XCBR QA1")
    ax.plot([x, x], [11.4, 10.9], color=k, lw=lw)
    ct(x, 10.6, "CT 1200:1 (P)")
    ax.plot([x, x], [10.32, 9.6], color=k, lw=lw)
    isolator(x, 9.28, "XSWI Q2\n(line isolator)")
    ax.plot([x, x], [8.96, 8.3], color=k, lw=lw)
    vt(x + 0.0, 8.45, "VT 225kV/\u221a3 : 100V/\u221a3")
    ax.plot([x, x], [8.3, 7.6], color=k, lw=lw)
    ct(x, 7.3, "CT 1200:1 (M)")
    ax.plot([x, x], [7.02, 6.4], color=k, lw=lw)

    # Power transformer 225/22 kV (two interleaved circles)
    ax.add_patch(Circle((x, 5.75), 0.62, fill=False, ec=k, lw=lw))
    ax.add_patch(Circle((x, 5.0), 0.62, fill=False, ec=k, lw=lw))
    ax.text(x + 0.85, 5.4, "TTR1\n225/22 kV\n120 MVA\nYnd11", fontsize=9,
            va="center", fontweight="bold")
    ax.plot([x, x], [6.4, 6.37], color=k, lw=lw)
    ax.plot([x, x], [4.38, 3.7], color=k, lw=lw)
    ct(x, 3.4, "CT 3000:1 (LV)")
    ax.plot([x, x], [3.12, 2.6], color=k, lw=lw)
    breaker(x, 2.25, "XCBR QB1 (22 kV)")
    ax.plot([x, x], [1.9, 1.35], color=k, lw=lw)

    # 22 kV busbar
    ax.plot([3.0, 11.0], [1.35, 1.35], color=k, lw=3.6)
    ax.text(7.0, 0.95, "22 kV BUSBAR BB2", ha="center", fontsize=10,
            fontweight="bold")
    for xd in (4.2, 9.8):  # feeders
        ax.plot([xd, xd], [1.35, 0.45], color=k, lw=lw)
        ax.annotate("", xy=(xd, 0.2), xytext=(xd, 0.5),
                    arrowprops=dict(arrowstyle="->", color=k, lw=lw))
        ax.text(xd, 0.02, "22 kV feeder", ha="center", fontsize=8)

    # Secondary-equipment callouts (dashed association lines)
    def assoc(x1, y1, x2, y2, label, color, lx, ly):
        ax.plot([x1, x2], [y1, y2], color=color, lw=1.0, ls=(0, (2, 2)))
        ax.text(lx, ly, label, fontsize=8.5, color=color, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.28", fc="white", ec=color, lw=1.1))

    assoc(x + 0.28, 10.6, 11.2, 12.4,
          "MU1 - FPGA Merging Unit\nIEC 61850-9-2LE, 4000 Hz\nPTP 1588v2 synced",
          C_PROCESS, 9.4, 12.6)
    assoc(x + 0.28, 7.3, 11.2, 8.9, "MU2 (measurement CT)", C_PROCESS, 9.4, 8.7)
    assoc(x + 0.35, 11.75, 12.0, 11.0,
          "Protection IED\nPTOC1/PTRC1 (C++17)\nGOOSE trip < 3 ms",
          C_ALARM, 10.6, 10.5)
    assoc(x + 0.35, 2.25, 4.9, 3.0,
          "Bay PLC - CILO interlocking\nIEC 61131-3 ST", C_BAY, 2.4, 3.4)
    assoc(x + 0.27, 9.0, 3.6, 10.6, "SCADA (MMS) +\nPython PDC (C37.118)",
          C_STATION, 1.2, 10.9)

    ax.set_title("Single-line diagram - 225 kV / 22 kV digital substation bay",
                 fontsize=12.5, fontweight="bold")

    # -------------------- 110 V DC trip-coil schematic ----------------------
    ax2.set_xlim(0, 10); ax2.set_ylim(0, 16); ax2.axis("off")

    # DC rails
    ax2.plot([1.0, 1.0], [2.5, 13.5], color=k, lw=2.2)
    ax2.plot([8.6, 8.6], [2.5, 13.5], color=k, lw=2.2)
    ax2.text(1.0, 13.8, "+ 110 V DC", fontsize=10, fontweight="bold", ha="center")
    ax2.text(8.6, 13.8, "- 110 V DC", fontsize=10, fontweight="bold", ha="center")
    ax2.text(4.8, 15.2, "Breaker trip-coil circuit (110 V DC station battery)",
             fontsize=11, fontweight="bold", ha="center")

    def resistor(x1, y1, x2, y2, label, lx=0.0, ly=0.42):
        n = 6
        xs = np.linspace(x1, x2, 2 * n + 1)
        ys = np.linspace(y1, y2, 2 * n + 1)
        for i in range(1, 2 * n, 2):
            ys[i] += 0.16 if (i // 2) % 2 == 0 else -0.16
        ax2.plot(xs, ys, color=k, lw=lw)
        ax2.text((x1 + x2) / 2 + lx, (y1 + y2) / 2 + ly, label, fontsize=8.5,
                 ha="center")

    def contact(x, y1, y2, label, closed=False):
        ax2.plot([x, x], [y1, y1 + 0.25], color=k, lw=lw)
        ax2.plot([x, x], [y2 - 0.25, y2], color=k, lw=lw)
        ax2.add_patch(Circle((x, y1 + 0.25), 0.07, fc=k))
        ax2.add_patch(Circle((x, y2 - 0.25), 0.07, fc=k))
        if closed:
            ax2.plot([x, x], [y1 + 0.25, y2 - 0.25], color=k, lw=lw)
        else:
            ax2.plot([x, x + 0.55], [y1 + 0.25, y2 - 0.18], color=k, lw=lw)
        ax2.text(x + 0.75, (y1 + y2) / 2, label, fontsize=8.5, va="center")

    # Branch 1: protection trip path
    y = 11.8
    ax2.plot([1.0, 2.6], [y, y], color=k, lw=lw)
    contact(3.6, y, y, "PTRC1 trip\n(GOOSE relay)")
    ax2.plot([4.6, 6.2], [y, y], color=k, lw=lw)
    resistor(6.2, y, 7.6, y, "52a aux\n(breaker closed)", lx=0.0, ly=-0.62)
    ax2.plot([7.6, 8.6], [y, y], color=k, lw=lw)

    # Branch 2: trip coil
    y2 = 8.6
    ax2.plot([1.0, 3.4], [y2, y2], color=k, lw=lw)
    resistor(3.4, y2, 6.0, y2, "TC - trip coil\nXCBR QA1 (110 V DC, 2.5 A)")
    ax2.plot([6.0, 8.6], [y2, y2], color=k, lw=lw)

    # Branch 3: anti-pumping / supervision
    y3 = 5.6
    ax2.plot([1.0, 2.2], [y3, y3], color=k, lw=lw)
    contact(3.0, y3, y3, "RBRF\n(50BF)")
    ax2.plot([3.8, 5.2], [y3, y3], color=k, lw=lw)
    resistor(5.2, y3, 7.0, y3, "TCS coil\n(trip-circuit supervision)", lx=0.0, ly=0.55)
    ax2.plot([7.0, 8.6], [y3, y3], color=k, lw=lw)

    # Branch 4: BCU manual trip
    y4 = 2.9
    ax2.plot([1.0, 3.2], [y4, y4], color=k, lw=lw)
    contact(4.2, y4, y4, "BCU manual trip\n(%QX0.1, CILO released)", )
    ax2.plot([5.2, 8.6], [y4, y4], color=k, lw=lw)

    ax2.text(5.0, 1.4, "Trip latency budget: MU < 40 ns + GOOSE 0.25 ms +\n"
             "output relay ~5 ms  ->  total << 3 ms Class P1 (GOOSE path)",
             fontsize=9, ha="center", style="italic", color=C_ALARM)
    ax2.set_title("110 V DC trip & supervision wiring", fontsize=12.5,
                  fontweight="bold")

    fig.savefig(os.path.join(ASSETS, "substation_single_line_and_trip_wiring.png"),
                dpi=DPI)
    plt.close(fig)


if __name__ == "__main__":
    fig_architecture();     print("[1/5] architecture diagram")
    fig_goose_timing();     print("[2/5] GOOSE retransmission timing")
    fig_pmu_dashboard();    print("[3/5] PMU dashboard")
    fig_ln_hierarchy();     print("[4/5] logical-node hierarchy")
    fig_single_line();      print("[5/5] single-line + trip wiring")
    print("All figures written to", os.path.abspath(ASSETS))
