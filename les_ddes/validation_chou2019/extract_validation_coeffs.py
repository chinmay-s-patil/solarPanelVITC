#!/usr/bin/env python3
"""Compute dimensionless CD, CL, CN from Chou (2019) validation run."""

import argparse
import csv
import json
import math
import sys
from pathlib import Path

CASE_DIR = Path(__file__).resolve().parent
LES_DDES_ROOT = CASE_DIR.parent
sys.path.insert(0, str(LES_DDES_ROOT / "scripts"))

from compare_mesh_convergence import read_cell_count, read_force_series, summarize_series  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-dir", default=".")
    parser.add_argument("--rho", type=float, default=1.225)
    parser.add_argument("--discard-fraction", type=float, default=0.4)
    args = parser.parse_args()

    cdir = Path(args.case_dir).resolve()
    params = json.loads((cdir / "run_params.json").read_text(encoding="utf-8"))
    u = float(params["velocity_m_s"])
    tilt_rad = math.radians(float(params["tilt_deg"]))
    area = float(params["panel_chord_m"]) * float(params["panel_span_m"])
    q_dyn = 0.5 * args.rho * u * u
    q_area = q_dyn * area

    p_series = read_force_series(cdir, "panelForces")
    if not p_series:
        raise SystemExit("No postProcessing/panelForces/*/force.dat found.")

    stat = summarize_series(p_series, args.discard_fraction)
    # Signed lift (Fy) to match Chou et al. (2019) Figure 15 sign convention
    t_min, t_max = p_series[0][0], p_series[-1][0]
    t_cut = t_min + args.discard_fraction * (t_max - t_min)
    steady = [r for r in p_series if r[0] >= t_cut] or p_series
    fy_signed_mean = sum(r[2] for r in steady) / len(steady)

    cd_mean = stat["drag_mean_N"] / q_area
    cl_mean = stat["lift_mean_N"] / q_area
    cl_signed = fy_signed_mean / q_area
    cd_rms = stat["drag_rms_N"] / q_area
    cl_rms = stat["lift_rms_N"] / q_area
    cn_mean = cl_mean * math.cos(tilt_rad) + cd_mean * math.sin(tilt_rad)
    cells = read_cell_count(cdir)

    row = {
        "reference": params["reference"],
        "cells": cells,
        "velocity_m_s": u,
        "tilt_deg": params["tilt_deg"],
        "yaw_deg": params["yaw_deg"],
        "area_m2": f"{area:.4f}",
        "q_Pa": f"{q_dyn:.4f}",
        "panel_drag_mean_N": f"{stat['drag_mean_N']:.4f}",
        "panel_lift_mean_N": f"{stat['lift_mean_N']:.4f}",
        "CD_mean": f"{cd_mean:.4f}",
        "CD_rms": f"{cd_rms:.4f}",
        "CL_mean": f"{cl_mean:.4f}",
        "CL_signed": f"{cl_signed:.4f}",
        "CL_rms": f"{cl_rms:.4f}",
        "CN_mean": f"{cn_mean:.4f}",
    }

    out_csv = cdir / "validation_summary.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row.keys()))
        writer.writeheader()
        writer.writerow(row)

    print(f"Wrote {out_csv}")
    print(
        f"cells={cells} | U={u} m/s, tilt={params['tilt_deg']} deg, yaw={params['yaw_deg']} deg | "
        f"FD={stat['drag_mean_N']:.2f} N (CD={cd_mean:.4f} +/- {cd_rms:.4f}) | "
        f"FL={stat['lift_mean_N']:.2f} N (CL={cl_mean:.4f} +/- {cl_rms:.4f}) | "
        f"CN={cn_mean:.4f}"
    )


if __name__ == "__main__":
    main()
