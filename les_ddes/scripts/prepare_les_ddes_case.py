#!/usr/bin/env python3
"""Generate STL surfaces, compact LES/DDES mesh dictionaries, and case settings."""

import argparse
import json
import math
from pathlib import Path


def read_json(path):
    with Path(path).open(encoding="utf-8") as stream:
        return json.load(stream)


def triangle_normal(triangle):
    a, b, c = triangle
    u = tuple(b[i] - a[i] for i in range(3))
    v = tuple(c[i] - a[i] for i in range(3))
    n = (
        u[1] * v[2] - u[2] * v[1],
        u[2] * v[0] - u[0] * v[2],
        u[0] * v[1] - u[1] * v[0],
    )
    length = math.sqrt(sum(x * x for x in n))
    return (0.0, 0.0, 0.0) if length == 0 else tuple(x / length for x in n)


def write_ascii_stl(path, name, triangles):
    with Path(path).open("w", encoding="ascii", newline="\n") as stream:
        stream.write(f"solid {name}\n")
        for tri in triangles:
            nx, ny, nz = triangle_normal(tri)
            stream.write(f"  facet normal {nx:.10e} {ny:.10e} {nz:.10e}\n")
            stream.write("    outer loop\n")
            for x, y, z in tri:
                stream.write(f"      vertex {x:.10e} {y:.10e} {z:.10e}\n")
            stream.write("    endloop\n  endfacet\n")
        stream.write(f"endsolid {name}\n")


def panel_triangles(geometry, tilt_deg, yaw_deg):
    chord = geometry["panel_chord_m"]
    span = geometry["panel_span_m"]
    thick = geometry["panel_thickness_m"]
    pivot_y = geometry["support_height_m"] - geometry["panel_support_overlap_m"]
    theta = math.radians(tilt_deg)
    psi = math.radians(yaw_deg)
    ct, st = math.cos(theta), math.sin(theta)
    cy, sy = math.cos(psi), math.sin(psi)

    def transform(s, n, z):
        x = ct * s + st * n
        y = pivot_y - st * s + ct * n
        return (cy * x + sy * z, y, -sy * x + cy * z)

    hs, hz = chord / 2.0, span / 2.0
    vertices = [
        transform(-hs, 0.0, -hz), transform(hs, 0.0, -hz),
        transform(hs, 0.0, hz), transform(-hs, 0.0, hz),
        transform(-hs, thick, -hz), transform(hs, thick, -hz),
        transform(hs, thick, hz), transform(-hs, thick, hz),
    ]
    faces = [
        (0, 1, 2, 3),
        (4, 7, 6, 5),
        (0, 4, 5, 1),
        (3, 2, 6, 7),
        (1, 5, 6, 2),
        (0, 3, 7, 4),
    ]
    tris = []
    for f in faces:
        pts = [vertices[i] for i in f]
        tris.append((pts[0], pts[1], pts[2]))
        tris.append((pts[0], pts[2], pts[3]))
    return tris


def cylinder_triangles(radius, height, segments=48):
    triangles = []
    lower = []
    upper = []
    for i in range(segments):
        angle = 2.0 * math.pi * i / segments
        x, z = radius * math.cos(angle), radius * math.sin(angle)
        lower.append((x, 0.0, z))
        upper.append((x, height, z))
    for i in range(segments):
        j = (i + 1) % segments
        triangles.extend([(lower[i], upper[i], upper[j]), (lower[i], upper[j], lower[j])])
        triangles.append(((0.0, 0.0, 0.0), lower[i], lower[j]))
        triangles.append(((0.0, height, 0.0), upper[j], upper[i]))
    return triangles


def write_block_mesh(case_dir, domain, resolution):
    xmin, xmax = domain["xmin"], domain["xmax"]
    ymin, ymax = domain["ymin"], domain["ymax"]
    zmin, zmax = domain["zmin"], domain["zmax"]
    nx, ny, nz = resolution
    contents = f'''/*--------------------------------*- C++ -*----------------------------------*\\
| =========                 |                                                 |
| \\\\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox           |
|  \\\\    /   O peration     | Version:  v2412                                 |
|   \\\\  /    A nd           | Website:  www.openfoam.com                      |
|    \\\\/     M anipulation  |                                                 |
\\*---------------------------------------------------------------------------*/
FoamFile
{{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      blockMeshDict;
}}
// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //

scale   1;

vertices
(
    ({xmin:.6f} {ymin:.6f} {zmin:.6f})
    ({xmax:.6f} {ymin:.6f} {zmin:.6f})
    ({xmax:.6f} {ymax:.6f} {zmin:.6f})
    ({xmin:.6f} {ymax:.6f} {zmin:.6f})
    ({xmin:.6f} {ymin:.6f} {zmax:.6f})
    ({xmax:.6f} {ymin:.6f} {zmax:.6f})
    ({xmax:.6f} {ymax:.6f} {zmax:.6f})
    ({xmin:.6f} {ymax:.6f} {zmax:.6f})
);

blocks
(
    hex (0 1 2 3 4 5 6 7) ({nx} {ny} {nz}) simpleGrading (1 1 1)
);

edges ();

boundary
(
    inlet
    {{
        type patch;
        faces ((1 5 6 2));
    }}
    outlet
    {{
        type patch;
        faces ((0 3 7 4));
    }}
    ground
    {{
        type wall;
        faces ((0 4 5 1));
    }}
    farfield
    {{
        type symmetry;
        faces ((0 1 2 3) (4 7 6 5) (3 2 6 7));
    }}
);

mergePatchPairs
(
);


// ************************************************************************* //
'''
    (case_dir / "system" / "blockMeshDict").write_text(contents, encoding="utf-8")


def _box_entry(name, box):
    mn = box["min"]
    mx = box["max"]
    return f'''    {name}
    {{
        type searchableBox;
        min ({mn[0]:.6f} {mn[1]:.6f} {mn[2]:.6f});
        max ({mx[0]:.6f} {mx[1]:.6f} {mx[2]:.6f});
    }}'''


def write_snappy(case_dir, boxes, level):
    pb = level["panel_surface_level"]
    sb = level["support_surface_level"]
    near = int(level["near_body_level"])
    wake = int(level["wake_level"])
    outer = int(level["outer_wake_level"])
    n_panel = int(level.get("n_layers_panel", 0))
    n_support = int(level.get("n_layers_support", 0))
    add_layers = "true" if (n_panel > 0 or n_support > 0) else "false"

    box_blocks = "\n".join(_box_entry(name, boxes[name]) for name in ("outerWakeBox", "wakeBox", "nearBodyBox"))
    contents = f'''/*--------------------------------*- C++ -*----------------------------------*\\
| =========                 |                                                 |
| \\\\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox           |
|  \\\\    /   O peration     | Version:  v2412                                 |
|   \\\\  /    A nd           | Website:  www.openfoam.com                      |
|    \\\\/     M anipulation  |                                                 |
\\*---------------------------------------------------------------------------*/
FoamFile
{{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      snappyHexMeshDict;
}}
// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //

castellatedMesh true;
snap            true;
addLayers       {add_layers};

geometry
{{
    panel.stl
    {{
        type            triSurfaceMesh;
        name            panel;
    }}

    support.stl
    {{
        type            triSurfaceMesh;
        name            support;
    }}
{box_blocks}
}}

castellatedMeshControls
{{
    maxLocalCells       1000000;
    maxGlobalCells      6000000;
    minRefinementCells  0;
    maxLoadUnbalance    0.10;
    nCellsBetweenLevels 3;
    features ();
    refinementSurfaces
    {{
        panel
        {{
            level ({pb[0]} {pb[1]});
            patchInfo {{ type wall; }}
        }}
        support
        {{
            level ({sb[0]} {sb[1]});
            patchInfo {{ type wall; }}
        }}
    }}
    resolveFeatureAngle 30;
    refinementRegions
    {{
        outerWakeBox
        {{
            mode            inside;
            levels          ((1E15 {outer}));
        }}

        wakeBox
        {{
            mode            inside;
            levels          ((1E15 {wake}));
        }}

        nearBodyBox
        {{
            mode            inside;
            levels          ((1E15 {near}));
        }}
    }}
    locationInMesh (0.1 2.0 0.1);
    allowFreeStandingZoneFaces false;
}}

snapControls
{{
    nSmoothPatch 5;
    tolerance 1.5;
    nSolveIter 100;
    nRelaxIter 5;
    nFeatureSnapIter 10;
    implicitFeatureSnap true;
    explicitFeatureSnap false;
    multiRegionFeatureSnap false;
}}

addLayersControls
{{
    relativeSizes true;
    layers
    {{
        panel
        {{
            nSurfaceLayers  {n_panel};
        }}

        support
        {{
            nSurfaceLayers  {n_support};
        }}
    }}
    expansionRatio 1.25;
    finalLayerThickness 0.4;
    minThickness 0.1;
    nGrow 0;
    featureAngle 60;
    slipFeatureAngle 30;
    nRelaxIter 3;
    nSmoothSurfaceNormals 1;
    nSmoothNormals 3;
    nSmoothThickness 10;
    maxFaceThicknessRatio 0.5;
    maxThicknessToMedialRatio 0.3;
    minMedialAxisAngle 90;
    nBufferCellsNoExtrude 0;
    nLayerIter 50;
}}

meshQualityControls
{{
    maxNonOrtho 65;
    maxBoundarySkewness 20;
    maxInternalSkewness 4;
    maxConcave 80;
    minVol 1e-13;
    minTetQuality 1e-9;
    minArea -1;
    minTwist 0.02;
    minDeterminant 0.001;
    minFaceWeight 0.02;
    minVolRatio 0.01;
    minTriangleTwist -1;
    nSmoothScale 4;
    errorReduction 0.75;
}}

debug           0;

mergeTolerance  1e-6;


// ************************************************************************* //
'''
    (case_dir / "system" / "snappyHexMeshDict").write_text(contents, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-dir", default=".")
    parser.add_argument("--geometry-json", required=True)
    parser.add_argument("--mesh-levels-json", required=True)
    parser.add_argument("--mesh-level", default="medium")
    parser.add_argument("--velocity", type=float, default=65.0)
    parser.add_argument("--tilt", type=float, default=12.0)
    parser.add_argument("--yaw", type=float, default=0.0)
    parser.add_argument("--end-time", type=float)
    parser.add_argument("--delta-t", type=float)
    args = parser.parse_args()

    case_dir = Path(args.case_dir).resolve()
    geometry = read_json(args.geometry_json)
    mesh_cfg = read_json(args.mesh_levels_json)
    levels = mesh_cfg["levels"]
    if args.mesh_level not in levels:
        raise SystemExit(f"Unknown mesh level {args.mesh_level!r}; choose from {', '.join(levels)}")
    level = levels[args.mesh_level]
    if args.velocity <= 0:
        raise SystemExit("Wind speed must be positive.")

    tri_dir = case_dir / "constant" / "triSurface"
    tri_dir.mkdir(parents=True, exist_ok=True)
    write_ascii_stl(tri_dir / "panel.stl", "panel", panel_triangles(geometry, args.tilt, args.yaw))
    radius = geometry["support_diameter_m"] / 2.0
    write_ascii_stl(
        tri_dir / "support.stl",
        "support",
        cylinder_triangles(radius, geometry["support_height_m"] + 1e-8),
    )

    write_block_mesh(case_dir, mesh_cfg["domain"], level["background_cells"])
    write_snappy(case_dir, mesh_cfg["boxes"], level)

    # Time-step and physical averaging window scaled to velocity.
    # Characteristic convective time T_conv = chord / U.
    # Default end_time = 25 * (chord / U) if not explicitly given.
    chord = geometry["panel_chord_m"]
    t_conv = chord / args.velocity
    end_time = args.end_time if args.end_time is not None else round(25.0 * t_conv, 6)
    if args.delta_t is not None:
        delta_t = args.delta_t
    elif abs(args.velocity - 5.0) < 1e-6:
        delta_t = level["deltaT_5"]
    elif abs(args.velocity - 65.0) < 1e-6:
        delta_t = level["deltaT_65"]
    else:
        delta_t = round(level["deltaT_65"] * (65.0 / args.velocity), 7)
    write_interval = round(end_time / 5.0, 6)
    avg_start = round(0.4 * end_time, 6)

    intensity = 0.05
    mix_len = 0.058
    k = 1.5 * (intensity * args.velocity) ** 2
    omega = math.sqrt(k) / ((0.09 ** 0.25) * mix_len)
    replacements = {
        "__WIND_SPEED__": f"{args.velocity:.12g}",
        "__TURBULENT_K__": f"{k:.12g}",
        "__OMEGA__": f"{omega:.12g}",
        "__TURBULENCE_INTENSITY__": f"{intensity:.12g}",
        "__MIXING_LENGTH__": f"{mix_len:.12g}",
        "__END_TIME__": f"{end_time:.12g}",
        "__DELTA_T__": f"{delta_t:.12g}",
        "__WRITE_INTERVAL__": f"{write_interval:.12g}",
        "__AVG_START__": f"{avg_start:.12g}",
    }

    for rel in ("0/U", "0/k", "0/omega", "system/controlDict"):
        path = case_dir / rel
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for token, value in replacements.items():
            text = text.replace(token, value)
        path.write_text(text, encoding="utf-8")

    print(
        f"Prepared LES/DDES case: U={args.velocity:g} m/s, tilt={args.tilt:g} deg, "
        f"yaw={args.yaw:g} deg, mesh={args.mesh_level}, dt={delta_t:g} s, endTime={end_time:g} s"
    )


if __name__ == "__main__":
    main()
