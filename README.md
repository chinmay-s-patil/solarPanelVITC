# Solar Panel Wind-Load CFD (`solarPanelVITC`)

OpenFOAM v2412 (`pimpleFoam`, LES `WALE`) wind-load study of a ground-mounted solar panel + vertical support assembly.

## Repository Layout

- `geometry/geometry.json` — Baseline panel (`0.8382 m × 1.6764 m × 0.04191 m`) and vertical support (`0.611681 m`) dimensions.
- `les_ddes/level2/` — Converged `level2` LES case (`976,228` cells, `65 m/s`, `12°` tilt, `0°` yaw).
- `les_ddes/validation_chou2019/` — Experimental wind-tunnel validation matching Chou, Chung & Yang (2019) (*Applied Sciences* `9(8):1594`, DOI `10.3390/app9081594`) with `level2` mesh settings (8-core CPU meshing + solve).
- `les_ddes/validation_chou2019_gpu/` — Same Chou et al. (2019) validation case configured for 8-core CPU meshing + 1-GPU SPUMA solve (`PCG`/`PBiCGStab` + `diagonal`).
- `les_ddes/scripts/` — Parametric STL/mesh generation (`prepare_les_ddes_case.py`) and force post-processing (`compare_mesh_convergence.py`).
- `Graph/` — Julia (`CairoMakie`) mesh-convergence script, CSV, and figures (`graph.jl`, `data.csv`, `graph.png`, `graph.pdf`).

## Run Validation Case (`validation_chou2019` / `validation_chou2019_gpu`)

CPU (8 cores):
```bash
openfoam2412
cd les_ddes/validation_chou2019
./Allrun
```

GPU (SPUMA, 8-core CPU meshing + 1-GPU solve):
```bash
spuma
cd les_ddes/validation_chou2019_gpu
./Allrun
```

Override tilt/yaw angles (e.g., `30°` tilt):
```bash
TILT_DEG=30 YAW_DEG=0 ./Allrun
```
