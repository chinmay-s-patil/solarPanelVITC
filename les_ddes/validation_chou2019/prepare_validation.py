#!/usr/bin/env python3
"""Prepare Chou et al. (2019) validation case using level2 LES mesh settings."""

import argparse
import json
import math
import re
import sys
from pathlib import Path

CASE_DIR = Path(__file__).resolve().parent
LES_DDES_ROOT = CASE_DIR.parent

sys.path.insert(0, str(LES_DDES_ROOT / "scripts"))

from prepare_les_ddes_case import (  # noqa: E402
    cylinder_triangles,
    panel_triangles,
    read_json,
    write_ascii_stl,
    write_block_mesh,
    write_snappy,
)


LEVEL2_DOMAIN = {
    "xmin": -8.0,
    "xmax": 2.5,
    "ymin": 0.0,
    "ymax": 2.5,
    "zmin": -2.5,
    "zmax": 2.5,
}

LEVEL2_BOXES = {
    "outerWakeBox": {"min": [-6.5, 0.0, -1.6], "max": [1.5, 1.8, 1.6]},
    "wakeBox": {"min": [-3.5, 0.0, -1.2], "max": [1.1, 1.4, 1.2]},
    "nearBodyBox": {"min": [-1.15, 0.0, -1.15], "max": [1.15, 1.15, 1.15]},
}

LEVEL2_SETTINGS = {
    "background_cells": [59, 14, 28],
    "panel_surface_level": [4, 5],
    "support_surface_level": [4, 5],
    "near_body_level": 3,
    "wake_level": 2,
    "outer_wake_level": 1,
    "n_layers_panel": 2,
    "n_layers_support": 2,
}


def update_velocity_field(path, velocity):
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"uniform\s+\(-[0-9.]+\s+0\s+0\)", f"uniform (-{velocity:.12g} 0 0)", text)
    path.write_text(text, encoding="utf-8")


def update_control_dict(path, end_time, delta_t, write_interval, avg_start):
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"(startFrom\s+)\S+;", r"\1startTime;", text)
    text = re.sub(r"(endTime\s+)[0-9.eE+-]+;", rf"\g<1>{end_time:.12g};", text)
    text = re.sub(r"(deltaT\s+)[0-9.eE+-]+;", rf"\g<1>{delta_t:.12g};", text)
    text = re.sub(r"(writeInterval\s+)[0-9.eE+-]+;", rf"\g<1>{write_interval:.12g};", text, count=1)
    text = re.sub(r"(purgeWrite\s+)[0-9]+;", r"\g<1>2;", text)
    text = re.sub(r"(timeStart\s+)[0-9.eE+-]+;", rf"\g<1>{avg_start:.12g};", text)
    if "adjustTimeStep" not in text:
        text = re.sub(
            r"(deltaT\s+[0-9.eE+-]+;)",
            rf"\1\nadjustTimeStep  yes;\nmaxCo           2.0;\nmaxDeltaT       {delta_t:.12g};",
            text,
        )
    path.write_text(text, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-dir", default=".")
    parser.add_argument("--velocity", type=float, default=14.5)
    parser.add_argument("--tilt", type=float, default=20.0)
    parser.add_argument("--yaw", type=float, default=0.0)
    parser.add_argument("--end-time", type=float)
    parser.add_argument("--delta-t", type=float)
    args = parser.parse_args()

    cdir = Path(args.case_dir).resolve()
    ref_geom = read_json(CASE_DIR / "geometry_chou2019.json")

    chord = float(ref_geom["panel_chord_m"])
    clearance = float(ref_geom["lower_edge_clearance_m"])
    overlap = float(ref_geom["panel_support_overlap_m"])
    pivot_y = clearance + 0.5 * chord * math.sin(math.radians(args.tilt))
    support_height = pivot_y + overlap

    geom = {
        "panel_chord_m": chord,
        "panel_span_m": float(ref_geom["panel_span_m"]),
        "panel_thickness_m": float(ref_geom["panel_thickness_m"]),
        "support_diameter_m": float(ref_geom["support_diameter_m"]),
        "support_height_m": support_height,
        "panel_support_overlap_m": overlap,
    }

    tri_dir = cdir / "constant" / "triSurface"
    tri_dir.mkdir(parents=True, exist_ok=True)
    write_ascii_stl(tri_dir / "panel.stl", "panel", panel_triangles(geom, args.tilt, args.yaw))
    write_ascii_stl(
        tri_dir / "support.stl",
        "support",
        cylinder_triangles(geom["support_diameter_m"] / 2.0, support_height + 1e-8),
    )

    write_block_mesh(cdir, LEVEL2_DOMAIN, LEVEL2_SETTINGS["background_cells"])
    write_snappy(cdir, LEVEL2_BOXES, LEVEL2_SETTINGS)

    t_conv = chord / args.velocity
    end_time = args.end_time if args.end_time is not None else round(25.0 * t_conv, 6)
    delta_t = args.delta_t if args.delta_t is not None else round(0.0003 * (65.0 / args.velocity), 6)
    write_interval = round(end_time / 5.0, 6)
    avg_start = round(0.4 * end_time, 6)

    update_velocity_field(cdir / "0" / "U", args.velocity)
    update_control_dict(cdir / "system" / "controlDict", end_time, delta_t, write_interval, avg_start)

    (cdir / "run_params.json").write_text(
        json.dumps(
            {
                "reference": ref_geom["reference"],
                "velocity_m_s": args.velocity,
                "tilt_deg": args.tilt,
                "yaw_deg": args.yaw,
                "panel_chord_m": chord,
                "panel_span_m": geom["panel_span_m"],
                "lower_edge_clearance_m": clearance,
                "support_height_m": round(support_height, 6),
                "deltaT_s": delta_t,
                "endTime_s": end_time,
                "mesh_level": "level2",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        f"Prepared Chou (2019) validation (level2 mesh): U={args.velocity:g} m/s, "
        f"tilt={args.tilt:g} deg, yaw={args.yaw:g} deg, support_h={support_height:.4f} m, "
        f"dt={delta_t:g} s, endTime={end_time:g} s"
    )


if __name__ == "__main__":
    main()
