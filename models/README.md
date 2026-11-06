# Models and offline analysis / Modelos y análisis offline

## English
Reusable calculation and simulation code. Result dumps, large data and third-party code are not included.

**`python/`**
- `compensator-design/` geophone compensator and MFB low-pass design scripts (analytic, optimal and GPU variants), line-noise analysis, band-pass simulation.
- `pi-calibration/` analog-chain model and exact firmware model used to compare PI calibration strategies and tau robustness.
- `hammer-cam/` 2D mechanical model of the cam-driven hammer and spreadsheet updater.
- `masw_analysis.py`, `masw-bench/`, `masw-cwt/` offline MASW processing (phase-shift transform, picking, inversion, uncertainty, CWT evaluation); tests in `tests/`.

**`matlab/`** (Simulink models; run `init_project` first)
- `sm24-geophone/` SM-24 geophone model and compensators; `analog-chain-analysis/` sweep identification of the analog chain; `controller-simulations/` stage controller and decoupling models; `vref-step-simulation/` reference-step models; `hammer-cam-multibody/` Simscape Multibody cam hammer; `quick-calcs/` filters, notch coefficients, sweep protocol; `wave-theory-studies/` body/Rayleigh/Love wave and dispersion experiments; `block-diagram/`.
- `init_project.m` adds this folder and `third-party/MASW-Matlab-code` (https://github.com/nikhil2211/MASW-Matlab-code, clone it separately) to the MATLAB path.

Documentation inside the folders is mostly in Spanish.

## Español
Código reutilizable de cálculo y simulación: diseño del compensador y del filtro MFB, calibración PI, modelo del martillo de leva, procesamiento MASW offline y modelos Simulink del geófono SM-24 y la cadena analógica. `init_project.m` agrega al path el código externo MASW-Matlab-code, que debe clonarse aparte. No se incluyen resultados ni datos grandes.
