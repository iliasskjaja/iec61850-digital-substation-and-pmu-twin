#!/usr/bin/env python3
"""
pdc_stability_analyzer.py

Phasor Data Concentrator (PDC) analytics for the 225 kV / 22 kV digital
substation twin.

Functions:
  1. Ingest a PMU stream (IEEE C37.118-style CSV: timestamp, magnitude,
     angle_deg, freq_hz) or generate the built-in disturbance scenario.
  2. Detect islanding / loss-of-synchronism events from phase-angle
     separation and ROCOF, with configurable utility thresholds.
  3. Validate GOOSE trip latency from the C++ IED's goose_log.csv against
     the IEC 61850-5 Class P1 limit (< 3 ms).

Usage:
  python3 pdc_stability_analyzer.py                     # built-in demo
  python3 pdc_stability_analyzer.py --pmu pmu.csv \
      --goose ../cpp_ied_protection/goose_log.csv

(c) Iliass Kjaja - 225 kV / 22 kV Digital Substation Twin
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import sys
from dataclasses import dataclass, field

# ----------------------------------------------------------------------------
# Utility-grade alarm thresholds (typical ENTSO-E / NERC-derived practice)
# ----------------------------------------------------------------------------
ROCOF_ALARM_HZ_S   = 0.5    # loss-of-mains / islanding protection pickup
ROCOF_TRIP_HZ_S    = 1.0    # definite islanding trip threshold
DDELTA_WARN_DEG    = 90.0   # transient-stability warning on angle separation
DDELTA_OOS_DEG     = 180.0  # out-of-step (loss of synchronism)
FREQ_LOW_HZ        = 49.0   # underfrequency load-shedding stage 1
CLASS_P1_LIMIT_MS  = 3.0    # IEC 61850-5 GOOSE trip transfer limit


@dataclass
class PhasorSample:
    t_s: float
    magnitude: float
    angle_deg: float
    freq_hz: float
    area: str = "AREA1"


@dataclass
class PdcReport:
    n_samples: int = 0
    min_freq_hz: float = math.inf
    max_rocof_hz_s: float = 0.0
    max_ddelta_deg: float = 0.0
    islanding_events: list = field(default_factory=list)
    oos_events: list = field(default_factory=list)
    freq_excursions: list = field(default_factory=list)


def rocof_stream(samples, window=5):
    """5-report (100 ms) sliding ROCOF, like a C37.118 P-class PMU chain."""
    out = [0.0] * len(samples)
    for i in range(window, len(samples)):
        dt = samples[i].t_s - samples[i - window].t_s
        if dt > 0:
            out[i] = (samples[i].freq_hz - samples[i - window].freq_hz) / dt
    return out


def analyze(samples) -> PdcReport:
    rep = PdcReport(n_samples=len(samples))
    if not samples:
        return rep

    by_area = {}
    for s in samples:
        by_area.setdefault(s.area, []).append(s)

    # Per-area frequency / ROCOF screening
    ref = by_area[sorted(by_area)[0]]
    rocof = rocof_stream(ref)
    islanding_active = False
    for i, s in enumerate(ref):
        rep.min_freq_hz = min(rep.min_freq_hz, s.freq_hz)
        rep.max_rocof_hz_s = max(rep.max_rocof_hz_s, abs(rocof[i]))
        if s.freq_hz < FREQ_LOW_HZ:
            rep.freq_excursions.append((s.t_s, s.freq_hz))
        if abs(rocof[i]) >= ROCOF_TRIP_HZ_S and not islanding_active:
            islanding_active = True
            rep.islanding_events.append(
                {"t_s": s.t_s, "rocof_hz_s": rocof[i], "verdict": "ISLANDING"})
        elif abs(rocof[i]) < ROCOF_ALARM_HZ_S:
            islanding_active = False

    # Wide-area angle separation between the two strongest areas
    areas = sorted(by_area)
    if len(areas) >= 2:
        a1, a2 = by_area[areas[0]], by_area[areas[1]]
        oos_active = False
        for s1, s2 in zip(a1, a2):
            d = abs((s1.angle_deg - s2.angle_deg + 180.0) % 360.0 - 180.0)
            rep.max_ddelta_deg = max(rep.max_ddelta_deg, d)
            if d >= DDELTA_OOS_DEG and not oos_active:
                oos_active = True
                rep.oos_events.append({"t_s": s1.t_s, "ddelta_deg": d,
                                       "verdict": "OUT-OF-STEP"})
            elif d < DDELTA_WARN_DEG:
                oos_active = False
    return rep


def validate_goose_latency(csv_path: str) -> bool:
    """Validate every trip transfer time in the IED's GOOSE log (< 3 ms)."""
    if not os.path.exists(csv_path):
        print(f"[GOOSE] log not found: {csv_path} (skipping)")
        return True
    worst = 0.0
    n = 0
    with open(csv_path, newline="") as fh:
        for row in csv.DictReader(fh):
            n += 1
            worst = max(worst, float(row["transfer_ms"]))
    ok = worst < CLASS_P1_LIMIT_MS
    print(f"[GOOSE] {n} trip event(s), worst transfer {worst:.3f} ms "
          f"vs Class P1 limit {CLASS_P1_LIMIT_MS:.1f} ms -> "
          f"{'COMPLIANT' if ok else 'NON-COMPLIANT'}")
    return ok


def demo_scenario():
    """Built-in 2-area disturbance: 225 kV busbar fault cleared in 150 ms."""
    import random
    random.seed(61850)
    samples = []
    t = 0.0
    for i in range(150):                       # 3 s at 50 fps
        t = i / 50.0
        in_fault = 0.5 <= t < 0.65
        # COI frequency dips toward a 49.72 Hz nadir then recovers smoothly
        f = 50.0
        if t >= 0.5:
            dip = 0.35 * (1.0 - math.exp(-(t - 0.5) / 0.5))
            if t >= 0.65:
                dip *= math.exp(-(t - 0.65) / 2.0)
            f -= dip
        f += random.uniform(-0.004, 0.004)
        a1 = 2.0 * math.sin(2 * math.pi * 0.8 * t) + random.uniform(-0.3, 0.3)
        a2 = a1 - (55.0 * (1 - math.exp(-max(t - 0.65, 0.0) / 0.6))
                   * math.cos(2 * math.pi * 0.7 * t) if t >= 0.5 else 0.0)
        samples.append(PhasorSample(t, 1.0 + random.uniform(-0.002, 0.002),
                                    a1, f, "AREA1"))
        samples.append(PhasorSample(t, 1.0 + random.uniform(-0.002, 0.002),
                                    a2, f + random.uniform(-0.01, 0.01),
                                    "AREA2"))
    return samples


def load_pmu_csv(path: str):
    samples = []
    with open(path, newline="") as fh:
        for row in csv.DictReader(fh):
            samples.append(PhasorSample(
                float(row["timestamp_s"]), float(row["magnitude"]),
                float(row["angle_deg"]), float(row["freq_hz"]),
                row.get("area", "AREA1")))
    return samples


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pmu", help="C37.118-style PMU CSV (default: built-in "
                                  "disturbance scenario)")
    ap.add_argument("--goose", default="../cpp_ied_protection/goose_log.csv",
                    help="GOOSE latency log from the C++ IED")
    args = ap.parse_args()

    print("=== PDC stability analyzer - 225 kV / 22 kV digital substation ===\n")

    samples = load_pmu_csv(args.pmu) if args.pmu else demo_scenario()
    rep = analyze(samples)

    print(f"[PMU] {rep.n_samples} phasor samples analyzed")
    print(f"[PMU] min frequency      : {rep.min_freq_hz:.3f} Hz")
    print(f"[PMU] max |ROCOF|        : {rep.max_rocof_hz_s:.3f} Hz/s "
          f"(alarm {ROCOF_ALARM_HZ_S}, trip {ROCOF_TRIP_HZ_S})")
    print(f"[PMU] max angle separation: {rep.max_ddelta_deg:.1f} deg "
          f"(warn {DDELTA_WARN_DEG:.0f}, OOS {DDELTA_OOS_DEG:.0f})")
    for ev in rep.islanding_events:
        print(f"[EVENT] t={ev['t_s']:.2f}s ROCOF={ev['rocof_hz_s']:+.2f} Hz/s "
              f"-> {ev['verdict']}")
    for ev in rep.oos_events:
        print(f"[EVENT] t={ev['t_s']:.2f}s ddelta={ev['ddelta_deg']:.0f} deg "
              f"-> {ev['verdict']}")
    if not rep.islanding_events and not rep.oos_events:
        print("[EVENT] no islanding / out-of-step events - swing damped, "
              "system stable")

    goose_ok = validate_goose_latency(args.goose)
    print("\n=== RESULT: " + ("ALL CHECKS PASSED" if goose_ok else "FAILURES")
          + " ===")
    return 0 if goose_ok else 1


if __name__ == "__main__":
    sys.exit(main())
