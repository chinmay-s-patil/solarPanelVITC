#!/usr/bin/env python3
"""Compare LES and DDES mesh-convergence runs (mean, pressure, RMS, peak forces, GCI)."""

import argparse
import csv
import math
import re
from pathlib import Path


NUMBER = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?")
CELLS_RE = re.compile(r"cells:\s+(\d+)")
LEVELS = ("coarse", "medium", "fine")


def read_cell_count(case_dir):
    log = Path(case_dir) / "log.checkMesh"
    if not log.exists():
        return ""
    match = CELLS_RE.search(log.read_text(encoding="utf-8", errors="replace"))
    return int(match.group(1)) if match else ""


def read_force_series(case_dir, func_name):
    files = list(Path(case_dir).glob(f"postProcessing/{func_name}/*/force.dat"))
    if not files:
        return None
    # Concatenate all time segments sorted by start time
    def _key(p):
        try:
            return float(p.parent.name)
        except ValueError:
            return -math.inf

    rows = []
    for fpath in sorted(files, key=_key):
        for line in fpath.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            vals = [float(x) for x in NUMBER.findall(line)]
            # Columns: time, total(x,y,z), pressure(x,y,z), viscous(x,y,z) [, porous(x,y,z)]
            if len(vals) >= 7:
                rows.append(vals)
    return rows if rows else None


def summarize_series(rows, discard_fraction=0.4):
    t_min = rows[0][0]
    t_max = rows[-1][0]
    t_cut = t_min + discard_fraction * (t_max - t_min)
    steady = [r for r in rows if r[0] >= t_cut]
    if len(steady) < 2:
        steady = rows

    drag_tot = [abs(r[1]) for r in steady]
    lift_tot = [abs(r[2]) for r in steady]
    drag_p = [abs(r[4]) for r in steady]
    lift_p = [abs(r[5]) for r in steady]

    def stats(xs):
        n = len(xs)
        mean = sum(xs) / n
        var = sum((x - mean) ** 2 for x in xs) / max(n - 1, 1)
        return mean, math.sqrt(var), max(xs)

    dm, dr, dpk = stats(drag_tot)
    lm, lr, lpk = stats(lift_tot)
    dpm, _, _ = stats(drag_p)
    lpm, _, _ = stats(lift_p)
    return {
        "samples": len(steady),
        "t_start": steady[0][0],
        "t_end": steady[-1][0],
        "drag_mean_N": dm,
        "drag_rms_N": dr,
        "drag_peak_N": dpk,
        "drag_pressure_mean_N": dpm,
        "lift_mean_N": lm,
        "lift_rms_N": lr,
        "lift_peak_N": lpk,
        "lift_pressure_mean_N": lpm,
    }


def pct_change(prev, curr):
    if prev is None or curr is None or prev == 0:
        return None
    return 100.0 * abs(curr - prev) / abs(prev)


def gci_fine(f_coarse, f_med, f_fine, r21=1.3333, r32=1.5):
    """Roache's conservative GCI (%) between medium and fine meshes."""
    if None in (f_coarse, f_med, f_fine) or f_fine == 0:
        return None
    e21 = abs(f_fine - f_med)
    e32 = abs(f_med - f_coarse)
    if e21 == 0 or e32 == 0:
        return 0.0
    # Approximate apparent order p (clamped to [0.5, 4.0] for noisy transient data)
    p = abs(math.log(e32 / e21) / math.log(r21))
    p = max(0.5, min(p, 4.0))
    return 100.0 * 1.25 * (e21 / abs(f_fine)) / (r21 ** p - 1.0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study_root", nargs="?", default=".")
    parser.add_argument("--discard-fraction", type=float, default=0.4)
    parser.add_argument("--output", default="mesh_convergence_comparison.csv")
    args = parser.parse_args()

    root = Path(args.study_root).resolve()
    headers = [
        "model", "level", "cells", "samples", "t_start_s", "t_end_s",
        "panel_drag_mean_N", "panel_drag_pressure_mean_N", "panel_drag_rms_N", "panel_drag_peak_N",
        "panel_lift_mean_N", "panel_lift_pressure_mean_N", "panel_lift_rms_N", "panel_lift_peak_N",
        "assembly_drag_mean_N", "assembly_lift_mean_N",
        "panel_drag_pct_change", "panel_lift_pct_change",
        "gci_panel_drag_pct", "gci_panel_lift_pct",
    ]

    all_rows = []
    for model in ("LES", "DDES"):
        model_dir = root / model
        if not model_dir.exists():
            continue
        prev_drag = prev_lift = None
        level_stats = {}
        for level in LEVELS:
            cdir = model_dir / level
            if not cdir.exists():
                continue
            p_series = read_force_series(cdir, "panelForces")
            a_series = read_force_series(cdir, "assemblyForces")
            if not p_series and not a_series:
                print(f"[{model}/{level}] No force.dat found yet (skipping)")
                continue
            p_stat = summarize_series(p_series or a_series, args.discard_fraction)
            a_stat = summarize_series(a_series or p_series, args.discard_fraction)
            cells = read_cell_count(cdir)
            d_pct = pct_change(prev_drag, p_stat["drag_mean_N"])
            l_pct = pct_change(prev_lift, p_stat["lift_mean_N"])
            prev_drag = p_stat["drag_mean_N"]
            prev_lift = p_stat["lift_mean_N"]
            level_stats[level] = p_stat
            all_rows.append({
                "model": model,
                "level": level,
                "cells": cells,
                "samples": p_stat["samples"],
                "t_start_s": f"{p_stat['t_start']:.6g}",
                "t_end_s": f"{p_stat['t_end']:.6g}",
                "panel_drag_mean_N": f"{p_stat['drag_mean_N']:.6f}",
                "panel_drag_pressure_mean_N": f"{p_stat['drag_pressure_mean_N']:.6f}",
                "panel_drag_rms_N": f"{p_stat['drag_rms_N']:.6f}",
                "panel_drag_peak_N": f"{p_stat['drag_peak_N']:.6f}",
                "panel_lift_mean_N": f"{p_stat['lift_mean_N']:.6f}",
                "panel_lift_pressure_mean_N": f"{p_stat['lift_pressure_mean_N']:.6f}",
                "panel_lift_rms_N": f"{p_stat['lift_rms_N']:.6f}",
                "panel_lift_peak_N": f"{p_stat['lift_peak_N']:.6f}",
                "assembly_drag_mean_N": f"{a_stat['drag_mean_N']:.6f}",
                "assembly_lift_mean_N": f"{a_stat['lift_mean_N']:.6f}",
                "panel_drag_pct_change": f"{d_pct:.3f}" if d_pct is not None else "",
                "panel_lift_pct_change": f"{l_pct:.3f}" if l_pct is not None else "",
                "gci_panel_drag_pct": "",
                "gci_panel_lift_pct": "",
            })

        if all(lvl in level_stats for lvl in LEVELS):
            gd = gci_fine(
                level_stats["coarse"]["drag_mean_N"],
                level_stats["medium"]["drag_mean_N"],
                level_stats["fine"]["drag_mean_N"],
            )
            gl = gci_fine(
                level_stats["coarse"]["lift_mean_N"],
                level_stats["medium"]["lift_mean_N"],
                level_stats["fine"]["lift_mean_N"],
            )
            for row in all_rows:
                if row["model"] == model and row["level"] == "fine":
                    row["gci_panel_drag_pct"] = f"{gd:.3f}" if gd is not None else ""
                    row["gci_panel_lift_pct"] = f"{gl:.3f}" if gl is not None else ""

    out_path = root / args.output
    with out_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=headers)
        writer.writeheader()
        writer.writerows(all_rows)

    print(f"Wrote {out_path} ({len(all_rows)} rows)")
    for row in all_rows:
        print(
            f"{row['model']:4s} {row['level']:6s} | cells={str(row['cells']):>9s} | "
            f"panel_drag={row['panel_drag_mean_N']} N (p={row['panel_drag_pressure_mean_N']} N, rms={row['panel_drag_rms_N']}) | "
            f"panel_lift={row['panel_lift_mean_N']} N (p={row['panel_lift_pressure_mean_N']} N, rms={row['panel_lift_rms_N']}) | "
            f"d%={row['panel_drag_pct_change'] or '-':>6s} l%={row['panel_lift_pct_change'] or '-':>6s}"
        )


if __name__ == "__main__":
    main()
