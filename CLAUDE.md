# CLAUDE.md

Guidance for Claude Code (claude.ai/code) when working in this repository.

FALKE+BLIKK is a Windows + QGIS geospatial intelligence toolkit: Norwegian weather
(Frost/Netatmo), webcams (Windy/Vegvesen/Kamerakartet/DATEX), radar overlays,
cabin availability (Airbnb/DNT/Inatur/Statskog), aircraft tracking (FlightRadar24)
and terrain shadow analysis (GRASS `r.sunmask`), all feeding a shared QGIS project.

---

## Two interpreters — pick the right one

This is the single most important thing to get right. Every script runs under
**exactly one** of these, and they have different package sets:

| | Repo Python | QGIS Python |
| --- | --- | --- |
| Launcher | `python` (3.14) | `%LOCALAPPDATA%\Programs\OSGeo4W\bin\python-qgis.bat` (3.12) |
| Resolved by | — | `Utils.paths.QGIS_LTR_BAT` |
| Has | `prettytable`, `backoff`, `geopy`, `flightradar24`, `progress`, `bs4`, `pandas` | `qgis.core`, `qgis.PyQt`, GDAL |
| Both have | `requests`, `psycopg2`, `python-dotenv`, `numpy`, `Pillow` | |

Anything importing `qgis.*` **must** run under `python-qgis.bat`. Anything importing
`flightradar24`/`progress`/`prettytable` **must** run under the repo Python.
`main.py` encodes this: `run_python_script()` vs `run_with_qgis_bat()`.

```powershell
# Repo Python
python .\main.py
python .\Weather\netatmo_precipitation.py

# QGIS Python
& "$env:LOCALAPPDATA\Programs\OSGeo4W\bin\python-qgis.bat" .\Qgis\dnt_cabins.py
```

There is **no `requirements.txt`** in the repo (it is gitignored); dependencies are
installed ad hoc into each interpreter — so *which* repo Python you use matters. Two
exist on this machine and they are **not** equivalent:

- `C:\Users\Kenne\AppData\Local\Python\pythoncore-3.14-64` — fully provisioned; the
  whole suite passes here.
- `.venv` (base: uv CPython 3.14) — has only `requests`, `python-dotenv` and
  `flightradar24`. `Tests/test_airbnb` and `Tests/test_weather` fail to import there
  (`pyairbnb`, `psycopg2`), and the Aircraft/Weather workflows cannot run.

Note `flightradar24` (0.3.1) is **not** the client this repo uses. `Aircraft/fr_api_compat.py`
wants `FlightRadar24` or `FlightRadarAPI` (dist: `flightradarapi`); with neither installed it
silently falls back to its own bundled `requests` shim, which returns feed data but no
flight details.

Top up the venv with:
`.venv\Scripts\python.exe -m pip install flightradarapi pyairbnb psycopg2-binary prettytable backoff geopy progress python-dateutil beautifulsoup4 pandas numpy`

`main.py` launches sub-workflows with `sys.executable`, so the CLI inherits whichever
interpreter started it — including its "Run tests" item.

**`FALKEBLIKK_PYTHON`** overrides that for the Aircraft workflows only: `main.aircraft_python()`
resolves it, and both `run_aircraft_surveillance()` and `run_aircraft_snapshot()` go through
`run_aircraft_script()`. Point it at the provisioned interpreter and a `.venv`-launched CLI
still runs the tracker and the snapshot correctly. A path that does not exist falls back to
`sys.executable` with a warning. Note the snapshot runs as a subprocess (`handle_aircraft.py
--snap`) rather than an in-process import precisely so it obeys this override too — if you
change it back to an import, it breaks under any interpreter lacking `dateutil`/`psycopg2`.

## Commands

```powershell
python .\main.py                                   # interactive CLI (also: falkeblikk.bat)
python -m unittest discover -s Tests               # full suite
python -m unittest Tests.test_qgis_project         # one module
python -m unittest Tests.test_weather.WeatherDatePickerTests.test_rain_table_uses_project_srid
python -m compileall -q Qgis Utils Weather Cabins  # syntax sweep
```

The CLI's "Run tests" item shells out to the same `unittest discover -s Tests`.

## Layout

- `main.py` — the CLI. Menus are `MenuDefinition`/`MenuItem` dataclasses rendered by
  `select_menu_item()`; each submenu is a `while True` loop dispatching on the returned
  key. Add a workflow by adding a `MenuItem`, a `paths.py` constant and a `launch_task()`
  call — never by hardcoding a script path.
- `Utils/paths.py` — **the only place absolute paths belong.** `BASE_DIR` is the repo root
  (override: `FALKEBLIKK_BASE_DIR`); `QGIS_PROJECT_FILE` is the live project (override:
  `GEOSINT_PROJECT_FILE`); `QGIS_LTR_BAT` probes for the OSGeo4W launcher.
- `Utils/gis_tools.py` — PyQGIS helpers: `initialize_qgis_application()`, `load_project()`,
  `setup_layer_group()` (accepts `"A/B/C"` or a tuple, creates missing levels),
  `load_raster_layer()`, `add_layer_to_project()`.
- `Utils/utils.py`, `Utils/county_picker.py` — shared CLI date picker, county selection.
- `Qgis/` — PyQGIS scripts that write layers into the project.
- `Cabins/`, `Weather/`, `Aircraft/`, `kamerakartet/`, `DATEX/` — data acquisition.
- `database/` — PostGIS schema and inserts; `config.py` reads `database.ini` at the repo root.
- `Tests/` — `unittest`. `Tests/__init__.py` puts the repo root on `sys.path`.

## The QGIS project is external

`Utils.paths.QGIS_PROJECT_FILE` points **outside this repo** (default
`C:\Users\Kenne\dev\oggeosint\geosint.qgz`). The repo's own `geosint.qgz` is a gitignored
leftover — do not assume `REPO_ROOT / "geosint.qgz"` is the live project.

Generated GeoPackages *are* repo-local: `paths.repo_path("Qgis", f"{LAYER_NAME}.gpkg")`.
Both are gitignored, so they may be absent on a fresh clone — code and tests must handle that.

## Layer conventions

Every `Qgis/*_cabins.py`-style module follows the same shape, and tests key off these constants:

```python
DNT_LAYER_NAME  = "dnt_cabins"
DNT_GROUP_PATH  = ("Prod", "Fritidsboliger")
DNT_LAYER_GPKG  = paths.repo_path("Qgis", f"{DNT_LAYER_NAME}.gpkg")

def update_dnt_qgis_layer(*, source_path=..., project_path=paths.QGIS_PROJECT_FILE,
                          gpkg_path=DNT_LAYER_GPKG) -> int: ...
```

Keep `project_path` / `gpkg_path` / `source_path` as keyword arguments with defaults —
the round-trip tests in `Tests/test_qgis_integration.py` drive these against a throwaway
project in a temp directory, and they cannot do that if the paths are inlined.

Group paths in use: `Prod/Fritidsboliger` (cabins), `Prod/Weather/Netatmo`,
`Prod/Weather/Radar/Radar-last-3-hours`, `Prod/Webcams last 15/<HHMM>/<County>`.

Row extraction is deliberately split from layer writing (`extract_*_feature_rows()` returns
`(rows, stats)` and is pure Python). Put logic there so it can be tested without QGIS.

## QGIS 4 / Qt 6

The installed QGIS is **4.0.1 with Qt 6.11**. Two Qt5-era patterns are hard breaks:

```python
from PyQt5.QtCore import QVariant     # DLL load failure — use qgis.PyQt.QtCore
QDateTime.fromString(s, Qt.ISODate)   # AttributeError — use Qt.DateFormat.ISODate
```

Always import Qt through `qgis.PyQt.*`. Beware that these modules wrap large blocks in
`try/except Exception` and print an error instead of raising, so an import-level Qt break
shows up as a silent no-op run, not a traceback.

## Script bootstrap

Scripts under `Qgis/` are launched as files, so `sys.path[0]` is `Qgis/`, not the repo root.
Put the bootstrap **before** any first-party import:

```python
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Utils import paths
from kamerakartet.download_all_images import ...   # only after the line above
```

Prefer `from Utils import paths` over `sys.path.append(".../Utils"); import paths` — the
latter (still present in `sunmask_parallel.py` and `sunmask_time_series_processor.py`)
makes the module un-importable as `Qgis.sunmask_parallel`, which is why its test has to
fabricate fake `paths`/`gis_tools`/`sunmaskV2` modules.

## Tests

- `unittest` only. Mock all outbound HTTP — the suite must pass offline. Existing tests
  patch `requests.get` / `urlopen` and simulate 429s; follow that.
- Never write outside `tempfile.TemporaryDirectory()`.
- Skip, don't fail, when the environment is missing:
  `@unittest.skipUnless(HAS_QGIS_LAUNCHER, "QGIS launcher not available")`.
- QGIS round-trip tests go through `Tests/qgis_runtime.py`, which runs a helper script
  under `paths.QGIS_LTR_BAT` and parses a JSON payload from stdout.
- `Tests/test_workflows.py` guards the CLI wiring (menu keys, targets, dispatch). Update it
  whenever you touch a menu.

## Secrets

`.env` (Windy/Frost/DATEX keys, email password) and `database.ini` (Postgres password) are
gitignored and hold live credentials. Never echo their values, commit them, or paste them
into test fixtures. `.gitignore` also carries a blanket `config.py` rule — `database/config.py`
is explicitly re-included via `!database/config.py`.

## Research notes

Source-verified deep dives too long for this file live in `docs/research/`. Reach for one
when the summary above isn't enough — keep this list to one line per file, topic first:

- [repo-overview.md](docs/research/repo-overview.md) — module map for the areas above barely
  covers (Cabins/DATEX/kamerakartet/Stars/Turruter/database), config file formats read from
  `.env`/`database.ini`, and discrepancies found between docs and actual source, each claim
  cited file:line
- [hordekassen.md](docs/research/hordekassen.md) — Hordejakten 2026: beregnede mål på
  pengeboksen (ca. 28×28×28 cm) og glasskassen, med metode og kilder

## Committing

Ask before committing. Never push unless told to in that same message.
