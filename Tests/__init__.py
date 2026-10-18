from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Modules under test print emoji. On Windows a redirected stdout defaults to cp1252,
# which turns those prints into UnicodeEncodeError, so pin UTF-8 for the whole run
# instead of depending on which module happened to reconfigure it first.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):  # pragma: no cover - non-reconfigurable stream
        pass
