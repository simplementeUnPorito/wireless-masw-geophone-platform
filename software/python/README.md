# Host software (Python) / Software de PC (Python)

## English
- `geophone_scope/` PyQt6 acquisition and field-review GUI (serial worker, filter chain, Kalman deconvolution in `kalman_deconv/`, MASW dispersion/inversion backends). Run: `cd geophone_scope && pip install -r requirements.txt && python main.py`. Docs: `README_python.md`, `MASW_INTEGRATIONS.md`, `REFERENCIAS_KALMAN.md` (Spanish).
- `server/` FastAPI field server and web UI (campaigns, filtering, MASW picking, exports). Run: `pip install -r server/requirements-core.txt`, then `python -m server --data-root <DATA_ROOT>`; `python server/smoke_test.py` runs the smoke tests.
- `sink/` minimal receiver for data posted by the ESP32 master. The URL is entered in the master web UI; use your own host, for example `http://<SERVER_IP>:8000/ingest`.
- `testbench/` serial bench tool for node boards (automatic autotest with JSON evidence, manual IDAC/AMux control, live scope). Run from this folder: `python -m testbench ...`.
- `tests/` capture export and time-mark tests.

Data location: set `TESIS_DATA_ROOT` (raw captures in `raw/`, results in `processed/`). No datasets are included.

**External dependencies (not redistributed; clone or install separately)**
- Geopsy: https://www.geopsy.org
- ADsurf: https://github.com/liufeng2317/ADsurf
- maswavespy: https://github.com/Mazvel/maswavespy
- MASW-Matlab-code (used by the MATLAB models): https://github.com/nikhil2211/MASW-Matlab-code
- Optional Python packages: disba, evodcinv, swprepost, torch (see `geophone_scope/requirements.txt`).

## Español
Aplicaciones de PC: GUI de adquisición y revisión de campo (`geophone_scope/`), servidor FastAPI con UI web (`server/`), receptor de datos (`sink/`) y banco de pruebas por serie (`testbench/`). Las dependencias externas (Geopsy, ADsurf, maswavespy, MASW-Matlab-code) no se redistribuyen: ver enlaces arriba. No se incluyen datos de campo; definir `TESIS_DATA_ROOT`.
