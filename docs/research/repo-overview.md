# Repo Overview — Research Notes

Source-verified against the actual code in `C:\Users\Kenne\dev\falkeblikk` (branch
`ms_version`, HEAD `717f336`) on 2026-09-12. Every claim cites `file:line`. This is the
first file under `docs/research/`; keep the convention (heading per topic, short bullets,
citations, no filler) for future notes here.

---

## Top discrepancies (read this first)

1. **QGIS launcher filename/path — README.md, Usage.md, and ~10 in-file docstrings are
   stale.** The resolver (`Utils/paths.py:19-25`) tries `python-qgis.bat` before
   `python-qgis-ltr.bat`, both under `C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\`.
   Both files exist on this machine, so `python-qgis.bat` wins. CLAUDE.md matches this
   exactly. README.md (13 occurrences) and most script docstrings say
   `C:\OSGeo4W\bin\python-qgis-ltr.bat` — a directory that **does not exist** on this
   machine (verified: `C:\OSGeo4W\bin` is missing) and, in most cases, the fallback
   filename rather than the one actually resolved. See "Interpreters and launchers" below
   for the full table.
2. **`Weather/weather.py` is launched under the QGIS interpreter despite importing no
   `qgis.*` module.** `main.py:816` runs it via `run_with_qgis_bat()`, but its own imports
   (`Weather/weather.py:1-11`) are stdlib + `requests`/`psycopg2`/`dotenv` only — no
   `qgis`. README.md:209 shows it invoked as plain `python .\Weather\weather.py`. The
   two do not agree on which interpreter this script needs.
3. **`geopandas` is a real, actively-used dependency that CLAUDE.md's interpreter table
   never mentions**, in either column. `Qgis/webcams_last15.py:203,280,903` does
   `import geopandas as gpd`. Since that script only ever runs via `run_with_qgis_bat`
   (`main.py:970`), it belongs in the QGIS-Python package set.
4. **`pandas` (listed in CLAUDE.md's repo-Python column) is never imported by name
   anywhere in the tree** — only `geopandas` is. `pandas` is presumably pulled in
   transitively as geopandas's dependency, not used directly.
5. **`Tests/test_database.py` can attempt a real network connection**, contradicting the
   Tests section's "the suite must pass offline" framing. `test_repo_database_config_connects`
   (`Tests/test_database.py:47-64`) only skips if `psycopg2` is missing or `database.ini`
   is absent — both are present in this repo — then calls `psycopg2.connect(**config)`
   uncaught. If no Postgres is reachable at the configured host, this test **errors**, it
   does not skip.
6. **`Tests/test_paths.py` requires the external QGIS project file to exist, unconditionally.**
   `test_core_project_paths_exist` (`Tests/test_paths.py:30-50`) asserts
   `paths.QGIS_PROJECT_FILE` exists via a plain `assertTrue`, no skip decorator. On a
   fresh clone without `C:\Users\Kenne\dev\oggeosint\geosint.qgz`, this test fails the
   whole suite — separate from (and not covered by) CLAUDE.md's "gitignored GeoPackages,
   tests must handle absence" claim, which is about repo-local `.gpkg` files, not this
   external project file.
7. **CLAUDE.md's bootstrap-anti-pattern claim is right in conclusion, imprecise in
   mechanism.** `Qgis/sunmask_parallel.py` does *not* actually use a bare top-level
   `import paths` — its `Utils` imports are already namespaced (`Utils/... :53-56`). The
   thing that really breaks package-relative import is an unrelated bare
   `from sunmaskV2 import (...)` at `Qgis/sunmask_parallel.py:38` (and again at line 360).
   `Qgis/sunmask_time_series_processor.py` is the one that has the fuller anti-pattern:
   a bare `from gis_tools import (...)` at line 364, plus six bare `from sunmaskV2 import`
   occurrences. See "Script bootstrap pattern" below.
8. **A dead "copy" file still carries the exact Qt5 break CLAUDE.md warns about.**
   `Qgis/webcams_last15 copy.py:528` has `from PyQt5.QtCore import QVariant` — the one
   remaining `PyQt5` import in the whole tree outside CLAUDE.md's own example. It's not
   wired into `Utils/paths.py` or `main.py` (both reference `webcams_last15.py`, no
   "copy"), so it's inert, but a developer copying from it would hit the DLL-load failure
   CLAUDE.md describes. Same file's docstring (`:11`) also has the stale
   `python-qgis-ltr.bat` path, one more sign it predates the QGIS4/Qt6 fix
   (git log: `7a90ee8 Fix: layer creation silently failed on QGIS 4 (Qt6)`).
9. **`.gitignore` claims a file is ignored that is actually tracked.** `.gitignore:77`
   lists `/kamerakartet/unique_coordinates.csv`, but `git ls-files kamerakartet/` shows
   it committed. (Classic cause: committed before the ignore rule was added; git doesn't
   retroactively drop it.)
10. **DATEX credentials bypass `os.getenv` entirely**, so a grep for `os.getenv|os.environ`
    (as this research brief's own instructions suggested) undercounts the env surface.
    `DATEX/datex_CCTV_links.py:177-204` hand-parses `../.env` itself looking for
    `DATEX_USER=`/`DATEX_PASS=` lines. CLAUDE.md's claim that `.env` holds "DATEX keys" is
    correct, just via a different mechanism than every other module in the repo.

---

## Interpreters and launchers

### QGIS launcher resolution
- Actual resolver: `Utils/paths.py:19-25` — `QGIS_LTR_BAT` is `os.getenv("QGIS_LTR_BAT", ...)`
  falling back to `_first_existing_path()` over two hardcoded candidates, in this order:
  1. `C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\python-qgis.bat`
  2. `C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\python-qgis-ltr.bat`
  If neither exists, `_first_existing_path` (`Utils/paths.py:8-12`) returns candidate 1
  anyway (line 12).
- Verified on this machine: both files exist under
  `C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\`; `C:\OSGeo4W\bin` does **not**
  exist at all. So the live, resolved value is `python-qgis.bat` (no `-ltr`) under the
  `AppData\Local\Programs` path.
- Every place that spells out this path, and whether it matches:

  | Source | Path claimed | Matches resolved value? |
  | --- | --- | --- |
  | `Utils/paths.py:22` (candidate 1, wins) | `...\AppData\Local\Programs\OSGeo4W\bin\python-qgis.bat` | — (this *is* the resolution) |
  | `CLAUDE.md:19,24,34` | `%LOCALAPPDATA%\Programs\OSGeo4W\bin\python-qgis.bat` | Yes, exact |
  | `README.md` (13 places, e.g. `:65,90,154,161,187`) | `C:\OSGeo4W\bin\python-qgis-ltr.bat` | No — wrong dir, fallback filename |
  | `Usage.md:29` | `C:\OSGeo4W\bin\python-qgis.bat` | No — right filename, wrong dir |
  | `Usage.md:36,42` | `C:\OSGeo4W\bin\python-qgis-ltr.bat` | No — wrong dir, fallback filename |
  | `Qgis/add_temporal_props.py:11` | `C:\OSGeo4W\bin\python-qgis.bat` | No — right filename, wrong dir |
  | `Qgis/webcams_last15.py:11` | `C:\OSGeo4W\bin\python-qgis.bat` | No — right filename, wrong dir |
  | `Qgis/convertion.py:13,729`, `sunmask_parallel.py:16`, `sunmaskV2.py:9`, `sunmask_time_series_processor.py:7,3222`, `webcam.py:11`, `Utils/gis_tools.py:194,235`, `Utils/gis_tools2.py:206`, `test_gis_tools2.py:8`, `upgrade_project.py:8` | `C:\OSGeo4W\bin\python-qgis-ltr.bat` | No — wrong dir, fallback filename |
  | `Qgis/webcams_last15 copy.py:11` | `C:\OSGeo4W\bin\python-qgis-ltr.bat` | No (dead file anyway) |
  | `Tests/qgis_scripts/build_layers.py:7`, `netatmo_roundtrip.py:9` | bare `python-qgis.bat` | Yes, filename matches (no dir claimed) |

  Net: only `Utils/paths.py` itself, `CLAUDE.md`, and two test-helper docstrings agree
  with the actual runtime resolution. Nothing else in the repo's own docs/comments does.

### Two-interpreter package sets — verified
- `import qgis`/`from qgis` appears in 17 `.py` files (`Qgis/convertion.py`,
  `add_temporal_props.py`, `sunmask_parallel.py`, `webcam.py`, `sunmaskV2.py`,
  `webcams_last15.py` + its `copy`, `sunmask_time_series_processor.py` + its `copy`,
  `dnt_cabins.py`, `inatur_cabins.py`, `netatmo_precipitation.py`, `single_dem_test.py`,
  `statskog_cabins.py`, `airbnb_cabins.py`, `Utils/gis_tools.py`, `Utils/gis_tools2.py`,
  `Tests/qgis_scripts/build_layers.py`) — all under `Qgis/`, `Utils/`, or `Tests/qgis_scripts/`,
  consistent with CLAUDE.md's claim.
- `flightradar24`/`progress`/`prettytable`/`backoff`/`geopy`/`bs4` confirmed used only
  under `Aircraft/`: `prettytable` and `backoff` and `progress.spinner` in
  `Aircraft/script.py:7,8,16`; `progress.spinner` also in `Aircraft/main.py:6`;
  `geopy.distance.geodesic` in `Aircraft/script.py:770` (indented, inside a function);
  `bs4.BeautifulSoup` in `Aircraft/mikrofly/scraping.py:2`.
- `.venv` package-set claim confirmed exactly: `.venv/pyvenv.cfg` shows
  `home = ...uv\python\cpython-3.14-windows...`, `version = 3.14.4` (matches "uv CPython
  3.14"); `.venv/Lib/site-packages` contains only `dotenv`, `flightradar24` (dist-info
  confirms version `0.3.1`), `requests`, and their `dist-info` folders — no `psycopg2`,
  no `pyairbnb`. Matches CLAUDE.md's claim precisely.
- `C:\Users\Kenne\AppData\Local\Python\pythoncore-3.14-64` exists as a normal CPython
  install tree (verified directory listing) — consistent with CLAUDE.md calling it the
  fully-provisioned interpreter, though package completeness there wasn't individually
  re-verified.
- `Aircraft/fr_api_compat.py` claim confirmed precisely: `_load_flightradar24_api()`
  (`:126-139`) tries `from FlightRadar24 import FlightRadar24API` then
  `from FlightRadarAPI import FlightRadar24API`, else returns the bundled
  `FlightRadar24API` shim class (`:39-123`) which hits the raw feed endpoint via
  `requests` (`:40,81-88`) and whose `get_flight_details()` (`:121-123`) just
  `return {}` — "no flight details," exactly as claimed. Consumed by
  `Aircraft/handle_aircraft.py:5-17` and `Aircraft/script.py:2-67`.

### `FALKEBLIKK_PYTHON` / aircraft workflows — confirmed
- `main.py:600-612` (`aircraft_python()`): reads `os.getenv("FALKEBLIKK_PYTHON", "")`,
  warns and falls back to `sys.executable` if the path is set but not a file. Matches
  CLAUDE.md exactly, including the fallback-with-warning behavior.
- `run_aircraft_surveillance()` (`main.py:635-636`) and `run_aircraft_snapshot()`
  (`main.py:639-640`) both go through `run_aircraft_script()` (`main.py:615-632`),
  confirmed.
- `launch_aircraft_snapshot()` (`main.py:683-691`) comment confirms the "subprocess, not
  in-process import" rationale CLAUDE.md gives, verbatim in spirit.
- `run_test_suite()` (`main.py:643-650`) uses `sys.executable` (not `FALKEBLIKK_PYTHON`),
  confirming "the CLI inherits whichever interpreter started it — including its 'Run
  tests' item."

### Undocumented: `PYTHONPATH` injection at the launcher level
CLAUDE.md's "Script bootstrap" section only describes the in-script
`sys.path.append(...)` pattern. It doesn't mention that `main.py` *also* injects the repo
root via `PYTHONPATH` for every subprocess it launches:
`environment_with_repo_on_pythonpath()` (`main.py:563-573`) prepends `repo_root()` to
`PYTHONPATH` and is used by `run_with_qgis_bat` (`:593`), `run_aircraft_script` (`:628`),
and `run_python_script` (`:665`). `Tests/qgis_runtime.py:42-46` does the same thing
independently for the QGIS round-trip tests. This is a second, complementary bootstrap
mechanism worth knowing about alongside the per-script `sys.path.append`.

---

## Utils/paths.py — path conventions

- `BASE_DIR` (`:16`): `os.path.abspath(os.getenv("FALKEBLIKK_BASE_DIR", <repo root>))` —
  confirmed overrideable, and exercised by `Tests/test_paths.py:52-64`.
- `QGIS_PROJECT_FILE` (`:86`): `os.getenv("GEOSINT_PROJECT_FILE", r"C:\Users\Kenne\dev\oggeosint\geosint.qgz")`
  — confirmed external-to-repo, overrideable.
- `repo_path()` (`:4-5`) and `_first_existing_path()` (`:8-12`) are the only two helpers;
  everything else in the file is a flat constant built from one of them.
- Constants cover: aircraft/weather/cabins/qgis script paths (`:28-46`), data files
  (`:48-51`), log files (`:56-71`), weather working files (`:74-77`), kamerakartet CSV
  with a fallback location (`:80-81`), QGIS preview/webcam/sunmask working dirs
  (`:83-90`), and radar working paths (`:92-99`). `FYLKER_GEOJSON_FILE` (`:102`) is
  defined last, separately from the other "Data files" block — minor organizational
  oddity, not a correctness issue.
- `database/config.py:18` independently re-derives a repo-root-like path
  (`REPO_ROOT = Path(os.getenv("FALKEBLIKK_BASE_DIR", ...)).resolve()`) rather than
  importing `Utils.paths.BASE_DIR` — deliberate, per its own docstring (`:1-5`): "kept
  free of first-party imports so it stays importable both as `database.config` and from
  scripts that only put `database/` on `sys.path`." Same env var, two independent
  implementations — worth knowing if `FALKEBLIKK_BASE_DIR` semantics ever need to change.

---

## Qgis/*_cabins.py layer convention — confirmed

`Qgis/dnt_cabins.py:17-21` matches CLAUDE.md's example verbatim:
```python
DNT_LAYER_NAME = "dnt_cabins"
UNAVAILABLE_DNT_LAYER_NAME = "unavailable_dnt"
DNT_GROUP_PATH = ("Prod", "Fritidsboliger")
DNT_LAYER_GPKG = paths.repo_path("Qgis", f"{DNT_LAYER_NAME}.gpkg")
UNAVAILABLE_DNT_LAYER_GPKG = paths.repo_path("Qgis", f"{UNAVAILABLE_DNT_LAYER_NAME}.gpkg")
```
- Group paths, verified by grep across all layer modules:
  - `("Prod", "Fritidsboliger")` — `Qgis/airbnb_cabins.py:17`, `dnt_cabins.py:19`,
    `inatur_cabins.py:19`, `statskog_cabins.py:19` (all four cabin modules share the
    identical tuple).
  - `("Prod", "Weather", "Netatmo")` — `Qgis/netatmo_precipitation.py:18`.
  - `"Prod/Weather/Radar/Radar-last-3-hours"` — `Qgis/add_temporal_props.py:35`. Note
    this one is a plain slash-joined **string**, not a tuple like the other four — a
    small inconsistency in the codebase's own convention that CLAUDE.md's tuple-style
    snippet doesn't surface.
  - `"Webcams last 15"` under a runtime-created `"Prod"` group, then further nested by
    HHMM/county — `Qgis/webcams_last15.py:1194,1210-1220` (dynamic, not a module-level
    constant like the others). Matches the latest commit `717f336 "group each webcam run
    under an HHMM layer group"`.
- Cross-module reuse: `Qgis/dnt_cabins.py:14` imports `ensure_group_path` and
  `remove_existing_layers_from_group` from `Qgis.airbnb_cabins` — the cabin-layer helper
  functions live in `airbnb_cabins.py` and are shared, not duplicated per module.
- `Tests/test_qgis_project.py:18-36` cross-checks all five `GROUP_PATH`/`*_GPKG`
  constants against the modules themselves (not hardcoded in the test), so a rename shows
  up as a test diff rather than a silent split — confirms CLAUDE.md's implicit claim that
  the convention is test-enforced.

---

## QGIS 4 / Qt 6 — confirmed, with one live loose end

- `qgis.PyQt` import confirmed as the live pattern: 10 `Qgis/*.py` files import via
  `qgis.PyQt` (grep count: 13 occurrences across `dnt_cabins.py`, `airbnb_cabins.py`,
  `statskog_cabins.py` (x2), `add_temporal_props.py`, `inatur_cabins.py`,
  `netatmo_precipitation.py`, `webcam.py`, `webcams_last15.py`, plus the dead
  `webcams_last15 copy.py`).
- Exactly one stray `PyQt5` import remains anywhere in the tree outside CLAUDE.md's own
  example text: `Qgis/webcams_last15 copy.py:528` (`from PyQt5.QtCore import QVariant`).
  That file isn't referenced by `Utils/paths.py` or any `main.py` menu target, so it's
  dead code, not a live break — but see discrepancy #8 above.
- `Utils/gis_tools.py` and `Utils/gis_tools2.py` import `qgis.core` (per the earlier
  `import qgis` grep) but did not show up in the `qgis.PyQt` grep — they apparently don't
  need Qt-specific types, only `qgis.core`. Not a gap, just a note that not every
  QGIS-importing file needs the Qt5/Qt6 distinction.

---

## Script bootstrap pattern — confirmed, refined

CLAUDE.md's recommended form (`from Utils import paths`) vs. the discouraged form
(`sys.path.append(".../Utils"); import paths`), and where each actually appears:

- **`Qgis/sunmask_parallel.py`**: `Utils`-related imports are already namespaced —
  `from Utils import utils` / `from Utils.gis_tools import ...` / `from Utils.email_sender
  import send_email` / `from Utils.paths import ...` (`:53-56`). There *is* a vestigial
  `sys.path.append(utils_path)` (`:50-52`, `utils_path` = the `Utils/` dir) that adds
  nothing the repo-root insert on line 47-49 doesn't already cover — dead weight, not
  currently harmful. The actual reason this file can't be imported as `Qgis.sunmask_parallel`
  is a **bare sibling import**: `from sunmaskV2 import (...)` at `:38` (module level) and
  again at `:360` (inside a function) — this only resolves because `sys.path[0]` is
  `Qgis/` when the script is run as a file.
- **`Qgis/sunmask_time_series_processor.py`**: has the fuller version of the anti-pattern
  — a bare `from gis_tools import (...)` at `:364`, plus six bare `from sunmaskV2 import`
  occurrences (`:940,972,1017,1308,2753`, one more commented out at `:355`). `Utils.paths`
  itself is imported cleanly (`from Utils import paths` at `:34`).
- **Test fakery, exact list**: `Tests/test_sunmask_parallel.py:17-62`
  (`load_sunmask_parallel_module()`) registers **five** fake modules in `sys.modules`
  before `exec_module`-ing `sunmask_parallel.py` directly: `sunmaskV2`, `gis_tools`,
  `email_sender`, `paths`, and `dotenv` (`:18-40`). CLAUDE.md names only three
  ("paths/gis_tools/sunmaskV2"). Of those five, only the `sunmaskV2` fake is load-bearing
  for `sunmask_parallel.py` as it exists today (per the point above, `gis_tools`/`paths`
  are never imported bare by this file) — the `gis_tools`/`paths` fakes look like leftover
  defensive scaffolding from before the namespaced-import cleanup; `email_sender` and
  `dotenv` are faked to avoid real SMTP/`.env` side effects, unrelated to the
  package-import issue.

---

## Cabins/ (barely covered by CLAUDE.md)

All files below are git-tracked (`git ls-files Cabins/` matches the on-disk listing
exactly — nothing currently in the folder is gitignored except the not-yet-generated
`dnt_cabins.meta.json` / `unavailable_dnt*.json` / `calendar/` per `.gitignore:43-45,71-72`).

- **`dnt.py`** (26KB) — DNT cabin booking + availability, against
  `https://hyttebestilling.dnt.no` (`DNT_BOOKING_BASE_URL`, `:20-22`). Key functions:
  `extract_bootstrap_cabins_from_html`, `extract_current_cabin_from_page_html`,
  `fetch_verified_dnt_cabins` (`:378`), `fetch_unavailable_dnt_cabins` (`:502`), CLI
  `main(argv)` (`:651`). Writes `Cabins/dnt_cabins.json` + `.meta.json` and
  `Cabins/unavailable_dnt.json` + `.meta.json` (constants at `:23-26`). Consumed by
  `Qgis/dnt_cabins.py` (see layer convention above).
- **`statskog.py`** (25KB) — scrapes statskog.no's map payload plus per-cabin
  "kort"/"tilbud" IDs and availability (direct-site and Inatur cross-check), including
  driftstatus text. Functions: `fetch_statskog_page_html`, `extract_statskog_feature_rows`
  (`:211`), `fetch_kort_ids` (`:326`), `fetch_cabin_availability_for_date` (`:331`),
  `fetch_unavailable_statskog_rows` (`:570`), CLI `main(argv)` (`:668`). Matches
  `main.py:804`'s menu hint ("Scrapes 247 cabin features and checks direct/inatur
  availability").
- **`inatur.py`** (15KB) — inatur.no cabin availability (`fetch_inatur_cabins_vacant`,
  `_booked`, `_difference`, `:333-402`) plus a separate coordinate-lookup path via
  Inatur's map service (`fetch_inatur_map_coordinates_by_offer_ids`, `:158`). CLI
  `main()` (`:414`) prompts a start date via the shared date picker.
- **`airbnb.py`** (112KB, by far the largest module in the repo) — Airbnb search +
  calendar fetching, county-grouped by `AIRBNB_AREA_CHOICES` (`:95-108`), with extensive
  env-var-tunable rate limiting (see the config catalog below), point-in-polygon county
  filtering (`_polygon_contains_point` and helpers, `:297-370`+), and a `calendar` CLI
  subcommand (invoked as `Cabins\airbnb.py calendar` from `main.py:902`).
- **`utils.py`** (1.3KB) — single helper, `count_dnt_cabin_node_ids()` (`:8`).
- **`all_ids.py`** — not a script; a generated data file. Its own header says so:
  `# Auto-generated by extract_all_ids() in airbnb.py` (`:1-2`), holding an `ALL_IDS` list
  of Airbnb room-id strings.
- **`test.py`** — misleadingly named: it is **not** part of the `unittest` suite (lives in
  `Cabins/`, not `Tests/`, and `python -m unittest discover -s Tests` never looks here).
  It's a standalone script that opens a direct `psycopg2` connection via
  `database.config.load_config()` (`:9-20`) to count `fritidsboliger` rows. `Cabins/test.json`
  and `Cabins/test.txt` are its adjacent data/output files, also git-tracked.
- Large result blobs (`dnt_cabins.json` 195KB, `search_results_all.json` 364KB,
  `search_results_all_entries.json` 834KB, etc.) are committed to git, not gitignored —
  worth knowing if repo size becomes a concern.

---

## DATEX/ (barely covered by CLAUDE.md)

Single module, `datex_CCTV_links.py` (15KB) — the only file in `DATEX/` that's git-tracked
(`git ls-files DATEX/`); the two large XML snapshots on disk
(`GetCCTVSiteTable.xml` 2.0MB, `GetMeasuredWeatherData.xml` 1.4MB) are excluded by
`.gitignore:73` (`/DATEX/*.xml`).

- Two independent pipelines inside the one file:
  1. **`download_datex_images()`** (`:207+`) — parses the **local, already-fetched**
     `GetCCTVSiteTable.xml` (via `load_root_from_source`, `:31-39`) for camera metadata
     south of `LATITUDE_THRESHOLD = 64.0` (`:18`) and downloads still images. No
     credentials used at all.
  2. **`update_data()`** (`:400-434`) — refreshes those two XML snapshots from the live
     DATEX II API at `DATEX_BASE_URL = "https://datex-server-get-v3-1.atlas.vegvesen.no/datexapi"`
     (`:19`), authenticated with HTTP Basic Auth (`auth = (user, password)`, `:413,419`).
- Credentials for pipeline 2 come from `_load_datex_credentials()` (`:177-204`), which
  **manually parses** `../.env` line-by-line looking for `DATEX_USER=`/`DATEX_PASS=` —
  it does not use `os.getenv`, `os.environ`, or `python-dotenv`'s `load_dotenv`. This is
  why a plain grep for `os.getenv|os.environ` (as this brief's instructions suggested)
  misses these two keys entirely.
- Both `DATEX_USER` and `DATEX_PASS` are present in the repo's actual `.env` (key names
  only; values are live credentials and are not reproduced here per CLAUDE.md's Secrets
  section).
- Wired into the CLI indirectly: `Qgis/webcams_last15.py:29` does
  `from DATEX.datex_CCTV_links import percipitation, update_data, download_datex_images`,
  and calls `download_datex_images()` around `:1045`. This is the "DATEX" in
  `main.py:717`'s menu hint ("Windy + DATEX + Kamerakartet").

---

## kamerakartet/ (barely covered by CLAUDE.md)

- **`download_all_images.py`** (59KB, largest file here) — downloads webcam stills from
  three sources: Vegvesen's kamera API (constants now commented out, `:20-23`),
  kamerakartet.no-hosted links (`KAMERAKARTET_SUBSTR`, `:26`), and a manual
  `broken_links` denylist (`:32-49`) to skip known-bad URLs. Exposes
  `vegvesen_images`, `collect_kamerakartet_links`, `kamerakartet_images`, `jpg_images` —
  all four imported directly into `Qgis/webcams_last15.py:28`.
- **`extract.py`** (1.5KB) and **`handle_coords.py`** (11KB) — smaller coordinate-handling
  helpers (not individually traced in depth here).
- Tracked vs. ignored (per `.gitignore:62-68` and `git ls-files kamerakartet/`):
  `download_all_images.py`, `extract.py`, `handle_coords.py`, `kamerakartet.csv`,
  `vegvesen_cam_id.txt`, `vegvesen_neg_cache.json`, `vegvesen_suffix_cache.json`, and
  (see discrepancy #9) `unique_coordinates.csv` are tracked; the `jpg_images/`,
  `kamerakartet_images/`, `nedbørsbilder_datex/`, `vegvesen_images/` image directories are
  gitignored and correctly absent from git.
- Not mentioned anywhere in CLAUDE.md's Layout section at all — only reachable indirectly
  via the Webcams menu item's hint text (`main.py:717`).

---

## Stars/ and Turruter/ — not wired into the CLI at all

Neither directory is mentioned in CLAUDE.md's Layout section, and neither is reachable
from `main.py`: grepping `main.py` for `Stars|celestial|Turruter` returns no matches.
Both are standalone scripts a developer runs by hand.

- **`Stars/celestial_geolocate.py`** (15KB) — plate-solves a night-sky photo (via a local
  `solve-field` / Astrometry.net binary on `PATH`), detects stars with OpenCV, then
  brute-force searches a lat/lon/time grid scoring Alt/Az fit to guess where the photo was
  taken (`:1-31` docstring lays out the full pipeline). Depends on `astropy`, `numpy`,
  `opencv-python`, `Pillow`, optionally `exifread` — none of these appear in CLAUDE.md's
  interpreter tables at all.
- **`Turruter/turruter.py`** (9KB) — tiny: one live function,
  `get_turruter_below_64()` (`:21-34`), querying a `turogfriluftsruter.fotrute` PostGIS
  table (hiking-trail centerlines) directly via `psycopg2` + `database.config.load_config()`
  (`:8,18-19`, same `config['sslmode'] = 'disable'` pattern as `database/create_tables.py:133`).
  That table is **not** created by `database/create_tables.py` — it must come from an
  external Kartverket/GIS import this repo doesn't script. A second function
  (`get_cabins_below_64`) is commented out (`:36+`).

---

## Data/ (barely covered by CLAUDE.md)

- Everything currently on disk in `Data/` is git-tracked — `git ls-files Data/` matches
  `ls Data/` 1:1 (aside from `__pycache__`). Notable contents: `aircraft_codes.json` (65KB),
  `cabin_coordinates/simple_all_cabin_coordinates.json`, `cabins_all_coordinates_wgs84.csv`
  (17MB — the single largest tracked data file in the repo), `fylker.geojson` (7.0MB,
  Norwegian county boundaries — this is the file `Usage.md:24` says is "auto-fetched if
  missing" by the webcams-last-15 workflow), the aircraft-category SVG/XML icon pairs
  (`helicopter`, `jet`, `propeller`), `luftfartoyregister.json`/`mikroflyregister*.json`
  (Norwegian aircraft/microlight registries), and large wordlist/synonym text files
  (`ordliste.txt` 7.6MB, `synonymer.txt` 2.9MB) that back `Utils/anagram.py`.
- Only one `.py` file: **`fylkeslister_dem_oversikt.py`** — not really a script, just
  static Python lists of DTM10 DEM filenames per Norwegian county (e.g. `vestland = [...]`,
  `:2-25`), matching the region lists `sunmaskV2.py`/README describe.
- `.gitignore` rules specific to `Data/` (`:74-76`, plus the blanket `*.gpkg` at `:78`)
  target `alle_fritidsboliger__matrikkelen.gpkg`, `Basisdata_0000_Norge_25833_Stedsnavn_GML.gml`,
  `Stedsvnavn.gml` — none of which currently exist on disk, so the ignore rules are
  forward-looking / for regenerated files, not hiding anything present right now.

---

## database/ (barely covered by CLAUDE.md)

- **`config.py`** (see also "Utils/paths.py" section above) — `load_config(filename=None,
  section="postgresql")` (`:21-41`) reads `database.ini`, defaulting to
  `REPO_ROOT / "database.ini"`. Normalizes an ini key named `database` to `dbname`
  (`:38-39`) "so either spelling works." The repo's actual `database.ini` uses `database=`
  (not `dbname=`), so this normalization path is live, not just defensive.
- **`database.ini`** actual shape (repo root; values withheld per Secrets policy):
  ```ini
  [postgresql]
  host=...
  database=...
  user=...
  password=...
  port=...
  ```
  Section name `[postgresql]` matches `DEFAULT_SECTION` (`database/config.py:14`) and
  README's claim (`README.md:74`).
- **`create_tables.py`** (`:11-138`) — creates, via one `psycopg2` connection with
  `sslmode` forced to `disable` (`:133`): tables `jets`, `propellers`, `helicopters`
  (identical schema: `flight_id PK`, `aircraft_code`, `model`, `coordinates GEOGRAPHY`,
  `heading`, `altitude`, `groundspeed`, `registration`, `timestamp`, `formatted_time`),
  `trail` (composite PK `flight_id, ts`, plus `coordinates`/`alt`/`spd`/`hd`), `tracking`
  (PK `flight_id`, `coordinates`, `current_coordinates`, `aircraft_type` default `'ufo'`,
  `heading`), and `trackingv2` (adds a `timestamp` column vs. `tracking`). Also creates a
  trigger function `enforce_flight_id_constraint()` + trigger `check_flight_id` on `trail`
  that rejects inserts whose `flight_id` isn't already in `jets`/`propellers`/`helicopters`
  (`:87-113`). A commented-out `notify_qgis()` trigger (`:115-129`) is dead/aspirational.
  Confirms README's "writes to tracking, trackingv2, and category tables" claim with exact
  column shapes it never gave.
- **`insert.py`** — `insert_or_update_many_flights()` (`:9`), `process_flight()` (`:58`);
  matches README's "upserts flights to category tables" claim.
- **`db_tracking.py`** — `create_tables()` (`:15`, a *second*, narrower table-creation
  entry point distinct from `create_tables.py`'s), `fetch_existing_trail()` (`:41`),
  `insert_or_update_tracking_data()` (`:49`).
- **`insert_bases_db.py`** — its own `create_tables()` (`:41`) and
  `insert_or_update_bases()` (`:71`) — a *third* independent `create_tables` definition in
  this folder (precipitation/sunshine/temperature "bases" tables, not the flight tables).
  Three same-named-but-different `create_tables()` functions across `create_tables.py`,
  `db_tracking.py`, and `insert_bases_db.py` is worth knowing if you go looking for "the"
  schema entry point.
- **`insert_tidligere_funnsted.py`** — `create_tidligere_funnsted_table()` (`:25`),
  `insert_or_update_locations()` (`:50`) — a "previously found location" table not
  mentioned anywhere in README/CLAUDE.md.

---

## Tests/ (barely covered by CLAUDE.md beyond one line)

`Tests/__init__.py` (`:1-17`) puts the repo root on `sys.path` and forces UTF-8 on
stdout/stderr for the whole run (Windows cp1252 default would otherwise crash on the
emoji the modules under test print) — confirms CLAUDE.md's one-line claim.

`Tests/qgis_runtime.py` (`:1-71`) is the shared QGIS-integration harness: shells out to
`paths.QGIS_LTR_BAT` with a helper script, parses a `<<<QGIS_JSON_START>>>`/`_END>>>`
-delimited JSON payload out of stdout (`PAYLOAD_START`/`END`, `:19-20`), 300s default
timeout (`:26`). Exposes `HAS_QGIS_LAUNCHER = bool(paths.QGIS_LTR_BAT) and
Path(paths.QGIS_LTR_BAT).is_file()` (`:23`) — the flag most QGIS-dependent tests skip on.
Helper scripts under `Tests/qgis_scripts/` (`build_layers.py`, `netatmo_roundtrip.py`) are
what actually get run inside QGIS's Python.

Per-file coverage (25 files):

| File | Covers | Mocks / skips |
| --- | --- | --- |
| `test_paths.py` | `BASE_DIR`, `repo_path()`, existence of every path constant, `FALKEBLIKK_BASE_DIR` override | No skip — see discrepancy #6 |
| `test_workflows.py` | Menu structure (`MAIN_MENU` etc.), `run_with_qgis_bat`, `aircraft_python`/`run_aircraft_script`, `run_test_suite`, full menu dispatch tree | Mocks `subprocess.call`/`.run`, `os.environ` via `patch.dict` |
| `test_database.py` | `load_config()` normalization/errors | `DatabaseConnectionTests` — real `psycopg2.connect` if `database.ini` present; see discrepancy #5 |
| `test_aircraft_imports.py` | `FlightRadar24API` compat shim resolves and instantiates | none needed (pure import test) |
| `test_aircraft_pipeline.py` | Flight-detail throttling, transient-error retry, output files, trail savepoints | Fakes FlightRadar24 client + `psycopg2` cursor (`:1-5` docstring: "Everything here is offline") |
| `test_qgis_project.py` | Structural integrity of the **live external** `geosint.qgz` (CRS, group scaffolding, no dangling sources) | `@unittest.skipUnless(PROJECT_EXISTS, ...)` (`:100`) |
| `test_qgis_integration.py` | Round-trip writes for cabins/netatmo layers, real write path | `@unittest.skipUnless(HAS_QGIS_LAUNCHER, ...)` (`:38,159`) |
| `test_add_temporal_props.py` | Radar temporal-props workflow | `@unittest.skipUnless(HAS_QGIS_LAUNCHER, ...)` (`:57,68`) |
| `test_gis_tools.py` | `setup_layer_group()` | Fake `QgsProject`/`QgsLayerTreeGroup` classes (`_FakeGroup`, `_FakeProject`) |
| `test_sunmask_parallel.py` | Sunmask time/area picker logic | Fakes 5 modules in `sys.modules` before `exec_module` (see "Script bootstrap pattern") |
| `test_dnt.py` / `test_dnt_qgis.py` | DNT extraction / DNT QGIS layer write | HTTP mocked (extraction side); QGIS layer test follows the `*_qgis.py` pattern below |
| `test_statskog.py` | Extraction, tilbud/kort IDs, availability (direct + inatur), driftstatus, unavailable-cabins, `main()` CLI | HTTP mocked throughout (7 test classes) |
| `test_inatur.py` / `test_inatur_qgis.py` | Inatur extraction / QGIS layer | Same pattern |
| `test_airbnb.py` / `test_airbnb_qgis.py` | Airbnb parallelism/search / QGIS layer | Same pattern |
| `test_netatmo_precipitation.py` | State isolation, OAuth-style authorization flow, discovery, measurement, area selection (5 classes) | HTTP mocked; largest test file (25KB) after `test_airbnb.py` |
| `test_netatmo_qgis_layer.py` | Netatmo QGIS layer write | — |
| `test_weather.py` | Date-picker/rain-table SRID logic | — |
| `test_webcams_last15.py` | Webcam artifact naming/handling | — |
| `test_shared_datepicker.py` | Shared date picker, radar timing, radar conversion workflow (3 classes) | Fake radar group (`_FakeRadarGroup`) |
| `test_county_picker.py` | `Utils/county_picker.py` | — |
| `test_themes.py` | Theme catalog + application (`Themes.py`) | — |

General HTTP-mocking convention (CLAUDE.md's claim) is consistent with what's here —
every extraction test file mocks `requests`/`urlopen` rather than hitting the real sites —
though the exact mock call style varies per file (not individually re-verified line by
line beyond the samples above).

---

## Config and secrets — full catalog

### `.env` (repo root, gitignored per `.gitignore:6`)
Key **names** only (values are live credentials, withheld per CLAUDE.md's Secrets
section): `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USER`, `EMAIL_PASS`, `WINDY_KEY`,
`FROST_API_KEY`, `DATEX_USER`, `DATEX_PASS`.

### `database.ini` (repo root, gitignored per `.gitignore:8`)
Section `[postgresql]`, keys `host`, `database` (normalized to `dbname` by
`database/config.py:38-39`), `user`, `password`, `port` — see "database/" section above.

### Every `os.getenv`/`os.environ` key found by module (grep across all `.py`, `.env`-style
manual parsers excluded — see DATEX note above)

| Module | Keys |
| --- | --- |
| `Utils/paths.py` | `FALKEBLIKK_BASE_DIR` (`:16`), `QGIS_LTR_BAT` (`:19`), `GEOSINT_PROJECT_FILE` (`:86`) |
| `database/config.py` | `FALKEBLIKK_BASE_DIR` (`:18`) |
| `main.py` | `FALKEBLIKK_PYTHON` (`:607`) |
| `Weather/weather.py` | `FROST_API_KEY` (`:74`) |
| `Weather/sun_times_places.py` | `CABINS_VERBOSE` (`:140`, gates verbose logging, not a credential) |
| `Weather/netatmo_precipitation.py` | `NETATMO_PUBLIC_REQUEST_MAX_ATTEMPTS`, `NETATMO_PUBLIC_TILE_MAX_ATTEMPTS`, `NETATMO_PUBLIC_TILE_RETRY_BACKOFF_SECONDS`, `NETATMO_PUBLIC_TILE_MAX_RETRY_DELAY_SECONDS`, `NETATMO_PUBLIC_RATE_LIMIT_BLOCK_SECONDS`, `NETATMO_PUBLIC_CANDIDATE_CACHE_SECONDS` (`:44-70`), `NETATMO_CLIENT_ID`, `NETATMO_CLIENT_SECRET`, `NETATMO_SCOPE`, `NETATMO_REFRESH_TOKEN`, `NETATMO_AUTHORIZATION_CODE`, `NETATMO_REDIRECT_URI`, `NETATMO_ACCESS_TOKEN` (`:850-973`) — a full OAuth-style credential surface **not mentioned anywhere** in CLAUDE.md, README.md, or Usage.md |
| `Qgis/webcam.py`, `webcams_last15.py` (+ `copy`) | `WINDY_KEY` (`:43`/`:53`/`:51`) |
| `Cabins/airbnb.py` | `AIRBNB_SUBTILE_SEARCH_WORKERS`, `AIRBNB_SEARCH_REQUEST_CONCURRENCY`, `AIRBNB_SEARCH_RATE_LIMIT_RETRIES`, `AIRBNB_SEARCH_RATE_LIMIT_BACKOFF_SECONDS`, `AIRBNB_SEARCH_RATE_LIMIT_BACKOFF_CAP_SECONDS`, `AIRBNB_SEARCH_MIN_REQUEST_INTERVAL_SECONDS`, `AIRBNB_SEARCH_HTTP_TIMEOUT_SECONDS`, `AIRBNB_CALENDAR_WORKERS`, `AIRBNB_CALENDAR_REQUEST_CONCURRENCY`, `AIRBNB_CALENDAR_RATE_LIMIT_RETRIES`, `AIRBNB_CALENDAR_RATE_LIMIT_BACKOFF_SECONDS`, `AIRBNB_CALENDAR_RATE_LIMIT_BACKOFF_CAP_SECONDS` (`:111-148`, all with defaults); `AIRBNB_REGION` referenced only in a comment (`:2919`), not live |
| `Qgis/sunmask_parallel.py`, `Utils/email_sender.py` | `EMAIL_USER`, `EMAIL_PASS` (`sunmask_parallel.py:300-338`, `email_sender.py:45,51`) — also reads `COMPUTERNAME` for notification text (`sunmask_parallel.py:419`, and `sunmaskV2.py:1610,2047`) |
| `Qgis/sunmaskV2.py`, `sunmask_time_series_processor.py` | Probe a list of candidate env vars for QGIS/GRASS setup (`sunmaskV2.py:54,58`; `sunmask_time_series_processor.py:86,90,117`), plus `LOCALAPPDATA`, `PROJ_LIB` (`sunmaskV2.py:595`), `QGIS_PREFIX_PATH` (`sunmask_time_series_processor.py:248`) |
| `Aircraft/script.py` | `FALKEBLIKK_FR24_DETAIL_INTERVAL` (`:126`) |
| `DATEX/datex_CCTV_links.py` | `DATEX_USER`, `DATEX_PASS` — read via a hand-rolled parser, **not** `os.getenv` (see DATEX section above) |

None of the `NETATMO_*`, `AIRBNB_*` (rate-limit tuning), `FALKEBLIKK_FR24_DETAIL_INTERVAL`,
or `CABINS_VERBOSE` variables appear in CLAUDE.md, README.md, or Usage.md.

---

## Git-history context (brief, supports findings above)

Recent log (`git log --oneline -15`):
```
717f336 Feat: group each webcam run under an HHMM layer group
7a90ee8 Fix: layer creation silently failed on QGIS 4 (Qt6)
065919d Fix: restore paths.py rewrite dropped by the merge
76f70ee Fix: blank CLI menu on startup
1bd1234 Fix: main.py startup errors
3328e0b Merge: resolve conflicts by accepting current changes
...
```
- `7a90ee8` is almost certainly the commit that migrated live `Qgis/*.py` files off
  `PyQt5` onto `qgis.PyQt` — consistent with the dead `webcams_last15 copy.py` (predates
  the fix, still has both the `PyQt5` import and the stale launcher docstring) versus the
  live `webcams_last15.py` (has neither).
- `065919d "restore paths.py rewrite dropped by the merge"` following `3328e0b "Merge:
  resolve conflicts by accepting current changes"` is direct evidence that `Utils/paths.py`
  has already had at least one merge-induced regression — worth keeping in mind as "things
  drift" isn't hypothetical here, it's recent history.
