from __future__ import annotations

import os
import shutil
import subprocess
import sys
import textwrap
from dataclasses import dataclass
from typing import Callable, Sequence

# Reconfigure rather than rewrap: a new TextIOWrapper is block-buffered, so the
# menu would sit unflushed while getch() blocks and the screen would stay blank.
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

from Themes import DEFAULT_THEME_ID, THEMES, get_theme
from Utils import paths, utils

# Should serve as startingpoint for FALKE+BLIKK
#
# Usage: python main.py

TITLE = "falke+blikk"
TAGLINE = "copilot-style command center for Falke+Blikk workflows"
RESET = "\033[0m"
TAB_WORKFLOWS = "workflows"
TAB_THEMES = "themes"
CURRENT_THEME_ID = DEFAULT_THEME_ID


def apply_theme(theme_id: str) -> None:
    """Apply a named CLI theme to the current process."""
    global CURRENT_THEME_ID
    global THEME_BG, THEME_PANEL, THEME_PANEL_ALT, THEME_SELECTED
    global THEME_BORDER, THEME_TEXT, THEME_MUTED, THEME_ACCENT
    global THEME_ACCENT_ALT, THEME_SUCCESS, THEME_WARNING, THEME_ERROR

    palette = get_theme(theme_id)
    CURRENT_THEME_ID = palette.theme_id
    THEME_BG = palette.bg
    THEME_PANEL = palette.panel
    THEME_PANEL_ALT = palette.panel_alt
    THEME_SELECTED = palette.selected
    THEME_BORDER = palette.border
    THEME_TEXT = palette.text
    THEME_MUTED = palette.muted
    THEME_ACCENT = palette.accent
    THEME_ACCENT_ALT = palette.accent_alt
    THEME_SUCCESS = palette.success
    THEME_WARNING = palette.warning
    THEME_ERROR = palette.error


def current_theme_index() -> int:
    for index, theme in enumerate(THEMES):
        if theme.theme_id == CURRENT_THEME_ID:
            return index
    return 0


apply_theme(CURRENT_THEME_ID)


@dataclass(frozen=True)
class MenuItem:
    key: str
    label: str
    description: str
    target: str
    hint: str = ""


@dataclass(frozen=True)
class MenuDefinition:
    title: str
    subtitle: str
    items: tuple[MenuItem, ...]
    allow_back: bool = True


def supports_ansi() -> bool:
    return sys.stdout.isatty()


def _color_code(prefix: str, color: tuple[int, int, int] | None) -> str:
    if color is None:
        return ""
    r, g, b = color
    return f"{prefix};2;{r};{g};{b}"


def paint(
    text: str,
    *,
    fg: tuple[int, int, int] | None = None,
    bg: tuple[int, int, int] | None = None,
    bold: bool = False,
    dim: bool = False,
) -> str:
    if not supports_ansi():
        return text
    codes: list[str] = []
    if bold:
        codes.append("1")
    if dim:
        codes.append("2")
    fg_code = _color_code("38", fg)
    bg_code = _color_code("48", bg)
    if fg_code:
        codes.append(fg_code)
    if bg_code:
        codes.append(bg_code)
    if not codes:
        return text
    return f"\033[{';'.join(codes)}m{text}{RESET}"


def chip(text: str, tone: str = "neutral") -> str:
    palette = {
        "accent": {"fg": THEME_TEXT, "bg": THEME_ACCENT_ALT, "bold": True},
        "neutral": {"fg": THEME_TEXT, "bg": THEME_PANEL_ALT},
        "muted": {"fg": THEME_MUTED, "bg": THEME_PANEL_ALT},
        "success": {"fg": THEME_TEXT, "bg": THEME_SUCCESS, "bold": True},
        "warning": {"fg": THEME_TEXT, "bg": THEME_WARNING, "bold": True},
        "error": {"fg": THEME_TEXT, "bg": THEME_ERROR, "bold": True},
    }
    config = palette.get(tone, palette["neutral"])
    return paint(
        f" {text} ",
        fg=config["fg"],
        bg=config["bg"],
        bold=config.get("bold", False),
    )


def clear_screen() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def enable_ansi_on_windows() -> None:
    if os.name == "nt":
        os.system("")


def terminal_size() -> tuple[int, int]:
    size = shutil.get_terminal_size(fallback=(110, 34))
    return max(size.columns, 90), max(size.lines, 28)


def fit_text(text: str, width: int) -> str:
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    if width <= 3:
        return "." * width
    return text[: width - 3] + "..."


def wrap_text(text: str, width: int) -> list[str]:
    if width <= 0:
        return [""]
    return textwrap.wrap(text, width=width) or [""]


def build_panel(title: str, lines: Sequence[str], width: int) -> list[str]:
    inner_width = max(width - 2, 10)
    title_text = fit_text(f" {title} ", inner_width)
    top = f"┌{title_text}{'─' * max(inner_width - len(title_text), 0)}┐"
    body = [f"│{fit_text(line, inner_width).ljust(inner_width)}│" for line in lines] or [
        f"│{' '.ljust(inner_width)}│"
    ]
    bottom = f"└{'─' * inner_width}┘"
    return [top, *body, bottom]


def style_panel_line(
    line: str,
    *,
    background: tuple[int, int, int],
    selected: bool = False,
    accent: bool = False,
    accent_color: tuple[int, int, int] | None = None,
) -> str:
    highlight = accent_color or THEME_ACCENT
    if line.startswith(("┌", "└")):
        return paint(line, fg=THEME_BORDER, bg=background)
    if selected:
        return paint(line, fg=THEME_TEXT, bg=THEME_SELECTED, bold=True)
    if accent:
        return paint(line, fg=highlight, bg=background, bold=True)
    if line.strip("│ ").strip() == "":
        return paint(line, fg=THEME_MUTED, bg=background)
    return paint(line, fg=THEME_TEXT, bg=background)


def render_tabs(active_tab: str) -> None:
    tabs = []
    for tab_id, label in ((TAB_WORKFLOWS, "Workflows"), (TAB_THEMES, "Themes")):
        is_active = tab_id == active_tab
        tabs.append(
            paint(
                f" {label} ",
                fg=THEME_TEXT if is_active else THEME_MUTED,
                bg=THEME_SELECTED if is_active else THEME_PANEL_ALT,
                bold=is_active,
            )
        )
    tabs.append(chip(f"active theme {CURRENT_THEME_ID}", "neutral"))
    print(" ".join(tabs))
    print()


def format_color(color: tuple[int, int, int]) -> str:
    return f"rgb({color[0]}, {color[1]}, {color[2]})"


def render_two_panel_layout(
    left_panel: Sequence[str],
    right_panel: Sequence[str],
    *,
    gap: int,
    left_background: tuple[int, int, int],
    right_background: tuple[int, int, int],
    selected_panel_lines: set[int],
    right_accent_titles: set[str],
) -> None:
    left_width_plain = max(len(line) for line in left_panel)
    right_width_plain = max(len(line) for line in right_panel)
    rows = max(len(left_panel), len(right_panel))

    for row in range(rows):
        left_line = left_panel[row] if row < len(left_panel) else " " * left_width_plain
        right_line = right_panel[row] if row < len(right_panel) else " " * right_width_plain
        right_label = right_line.strip("│ ").strip()
        left_styled = style_panel_line(
            left_line,
            background=left_background,
            selected=row in selected_panel_lines,
        )
        right_styled = style_panel_line(
            right_line,
            background=right_background,
            accent=right_label in right_accent_titles or right_label.startswith("Selected  "),
        )
        print(f"{left_styled}{' ' * gap}{right_styled}")


def build_workflow_panels(
    menu: MenuDefinition,
    selected_index: int,
    *,
    left_width: int,
    right_width: int,
) -> tuple[list[str], list[str], set[int], set[str]]:
    left_inner = max(left_width - 2, 12)
    right_inner = max(right_width - 2, 12)
    selected_item = menu.items[selected_index]

    menu_lines: list[str] = []
    selected_body_lines: set[int] = set()
    for index, item in enumerate(menu.items):
        is_selected = index == selected_index
        start_line = len(menu_lines)
        marker = "›" if is_selected else " "
        label = fit_text(f"[{item.key}] {item.label}", left_inner - 2)
        detail_width = max(left_inner - 4, 10)
        menu_lines.append(f"{marker} {label}")
        for line in wrap_text(item.description, detail_width):
            menu_lines.append(f"  {line}")
        if item.hint:
            menu_lines.append(f"  {fit_text(item.hint, detail_width)}")
        if is_selected:
            selected_body_lines.update(range(start_line, len(menu_lines)))
        if index != len(menu.items) - 1:
            menu_lines.append("")

    detail_lines = [
        f"Selected  {selected_item.label}",
        "",
        *wrap_text(selected_item.description, right_inner),
        "",
        "Launch target",
        *wrap_text(selected_item.target, right_inner),
    ]
    if selected_item.hint:
        detail_lines.extend(["", "Notes", *wrap_text(selected_item.hint, right_inner)])

    left_panel = build_panel("Workflows", menu_lines, left_width)
    right_panel = build_panel("Details", detail_lines, right_width)
    selected_panel_lines = {line_index + 1 for line_index in selected_body_lines}
    return left_panel, right_panel, selected_panel_lines, {"Selected", "Launch target", "Notes"}


def build_theme_panels(
    selected_theme_index: int,
    *,
    left_width: int,
    right_width: int,
) -> tuple[list[str], list[str], set[int], set[str]]:
    left_inner = max(left_width - 2, 12)
    right_inner = max(right_width - 2, 12)
    selected_theme = THEMES[selected_theme_index]

    theme_lines: list[str] = []
    selected_body_lines: set[int] = set()
    for index, theme in enumerate(THEMES):
        is_selected = index == selected_theme_index
        start_line = len(theme_lines)
        marker = "›" if is_selected else " "
        detail_width = max(left_inner - 4, 10)
        theme_lines.append(f"{marker} {fit_text(f'[{index + 1}] {theme.label}', left_inner - 2)}")
        theme_lines.append(f"  {fit_text(theme.theme_id, detail_width)}")
        for line in wrap_text(theme.description, detail_width):
            theme_lines.append(f"  {line}")
        theme_lines.append(f"  {'active' if theme.theme_id == CURRENT_THEME_ID else 'available'}")
        if is_selected:
            selected_body_lines.update(range(start_line, len(theme_lines)))
        if index != len(THEMES) - 1:
            theme_lines.append("")

    status_text = "This theme is currently active." if selected_theme.theme_id == CURRENT_THEME_ID else "Press Enter to apply this theme."
    detail_lines = [
        f"Selected  {selected_theme.label}",
        "",
        *wrap_text(selected_theme.description, right_inner),
        "",
        "Theme id",
        selected_theme.theme_id,
        "",
        "Palette",
        f"text    {format_color(selected_theme.text)}",
        f"accent  {format_color(selected_theme.accent)}",
        f"panel   {format_color(selected_theme.panel)}",
        "",
        "Status",
        status_text,
        "",
        "Controls",
        "Tab switches back to workflows.",
        "Up/Down browse themes.",
    ]

    left_panel = build_panel("Themes", theme_lines, left_width)
    right_panel = build_panel("Theme details", detail_lines, right_width)
    selected_panel_lines = {line_index + 1 for line_index in selected_body_lines}
    return left_panel, right_panel, selected_panel_lines, {"Selected", "Theme id", "Palette", "Status", "Controls"}


def render_header(menu: MenuDefinition, *, active_tab: str) -> None:
    cols, _ = terminal_size()
    content_width = min(max(cols - 1, 40), 100)
    qgis_ready = os.path.isfile(paths.QGIS_LTR_BAT)
    python_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    repo_line = f"repo  {paths.BASE_DIR}"
    subtitle = menu.subtitle if active_tab == TAB_WORKFLOWS else "Choose a CLI theme"

    print(paint(TITLE, fg=THEME_TEXT, bold=True))
    print(paint(TAGLINE, fg=THEME_MUTED))
    print(
        " ".join(
            [
                chip(menu.title.lower(), "accent"),
                chip(f"python {python_version}", "neutral"),
                chip(f"qgis {'ready' if qgis_ready else 'missing'}", "success" if qgis_ready else "warning"),
            ]
        )
    )
    print(paint("─" * min(content_width, 110), fg=THEME_BORDER))
    print(paint(f"> {subtitle}", fg=THEME_ACCENT, bold=True))
    print(paint(fit_text(repo_line, content_width), fg=THEME_MUTED))
    print()


def render_menu(
    menu: MenuDefinition,
    selected_index: int,
    *,
    active_tab: str = TAB_WORKFLOWS,
    selected_theme_index: int = 0,
) -> None:
    clear_screen()
    render_header(menu, active_tab=active_tab)
    render_tabs(active_tab)

    cols, _ = terminal_size()
    content_width = max(cols - 1, 90)
    gap = 2
    left_width = max(44, min(58, (content_width - gap) // 2))
    right_width = max(32, content_width - left_width - gap)

    if active_tab == TAB_THEMES:
        left_panel, right_panel, selected_panel_lines, right_accent_titles = build_theme_panels(
            selected_theme_index,
            left_width=left_width,
            right_width=right_width,
        )
    else:
        left_panel, right_panel, selected_panel_lines, right_accent_titles = build_workflow_panels(
            menu,
            selected_index,
            left_width=left_width,
            right_width=right_width,
        )

    render_two_panel_layout(
        left_panel,
        right_panel,
        gap=gap,
        left_background=THEME_PANEL,
        right_background=THEME_PANEL_ALT,
        selected_panel_lines=selected_panel_lines,
        right_accent_titles=right_accent_titles,
    )

    if active_tab == TAB_THEMES:
        footer_parts = [chip("↑/↓ move"), chip("enter apply", "accent"), chip("1-3 quick apply"), chip("tab workflows")]
    else:
        footer_parts = [chip("↑/↓ move"), chip("enter open", "accent"), chip("1-9 jump"), chip("tab themes")]
    if menu.allow_back:
        footer_parts.append(chip("b back"))
    footer_parts.append(chip("q quit", "muted"))
    print()
    print(" ".join(footer_parts))


def wait_key(prompt: str = "Press any key to return to the menu...") -> None:
    print()
    print(paint(prompt, fg=THEME_MUTED))
    if os.name == "nt":
        try:
            import msvcrt

            msvcrt.getch()
            return
        except Exception:
            pass
    input()


def read_menu_input(
    menu: MenuDefinition,
    *,
    valid_keys: set[str] | None = None,
    active_tab: str = TAB_WORKFLOWS,
) -> str:
    accepted_keys = valid_keys if valid_keys is not None else {item.key.lower() for item in menu.items}
    # getch() bypasses stdin, so nothing else will drain the buffer while it blocks.
    sys.stdout.flush()
    if os.name == "nt":
        try:
            import msvcrt

            ch = msvcrt.getch()
            if ch == b"\t":
                return "tab"
            if ch in (b"\x00", b"\xe0"):
                arrow = msvcrt.getch()
                if arrow == b"H":
                    return "up"
                if arrow == b"P":
                    return "down"
                return ""
            if ch in (b"\r", b"\n"):
                return "enter"
            if ch == b"\x1b":
                return "back" if menu.allow_back else "quit"
            try:
                key = ch.decode("utf-8").lower()
            except UnicodeDecodeError:
                return ""
            if key in accepted_keys or key in {"b", "q"}:
                return key
            return ""
        except Exception:
            pass

    prompt = "falke+blikk > select option"
    prompt += f" ({'themes' if active_tab == TAB_THEMES else 'workflows'} tab, type 'tab' to switch"
    if menu.allow_back:
        prompt += ", b to go back, q to quit)"
    else:
        prompt += ", q to quit)"
    choice = input(f"{prompt}: ").strip().lower()
    if choice == "tab":
        return "tab"
    return choice[:1] if choice else ""


def select_menu_item(menu: MenuDefinition) -> str | None:
    selected_index = 0
    selected_theme_index = current_theme_index()
    active_tab = TAB_WORKFLOWS
    key_to_index = {item.key.lower(): index for index, item in enumerate(menu.items)}
    theme_key_to_index = {str(index + 1): index for index in range(len(THEMES))}

    while True:
        render_menu(
            menu,
            selected_index,
            active_tab=active_tab,
            selected_theme_index=selected_theme_index,
        )
        active_keys = set(theme_key_to_index) if active_tab == TAB_THEMES else set(key_to_index)
        key = read_menu_input(menu, valid_keys=active_keys, active_tab=active_tab)
        if key == "tab":
            if active_tab == TAB_WORKFLOWS:
                active_tab = TAB_THEMES
                selected_theme_index = current_theme_index()
            else:
                active_tab = TAB_WORKFLOWS
            continue
        if key == "b" and menu.allow_back:
            return None
        if key == "q":
            raise SystemExit(0)
        if active_tab == TAB_THEMES:
            if key == "up":
                selected_theme_index = (selected_theme_index - 1) % len(THEMES)
            elif key == "down":
                selected_theme_index = (selected_theme_index + 1) % len(THEMES)
            elif key == "enter":
                apply_theme(THEMES[selected_theme_index].theme_id)
            elif key in theme_key_to_index:
                selected_theme_index = theme_key_to_index[key]
                apply_theme(THEMES[selected_theme_index].theme_id)
            continue

        if key == "up":
            selected_index = (selected_index - 1) % len(menu.items)
        elif key == "down":
            selected_index = (selected_index + 1) % len(menu.items)
        elif key == "enter":
            return menu.items[selected_index].key
        elif key in key_to_index:
            return menu.items[key_to_index[key]].key


def show_result(title: str, message: str, *, tone: str = "info") -> None:
    color = {
        "info": THEME_ACCENT,
        "success": THEME_SUCCESS,
        "warning": THEME_WARNING,
        "error": THEME_ERROR,
    }.get(tone, THEME_ACCENT)
    width = min(max(terminal_size()[0] - 1, 60), 110)
    lines = [title, "", *wrap_text(message, width - 4)]
    for row, line in enumerate(build_panel("Status", lines, width)):
        print(
            style_panel_line(
                line,
                background=THEME_PANEL_ALT,
                accent=row == 1,
                accent_color=color,
            )
        )


def repo_root() -> str:
    return os.path.abspath(os.path.dirname(__file__))


def environment_with_repo_on_pythonpath() -> dict[str, str]:
    """Copy the environment with the repo root prepended to PYTHONPATH.

    Scripts under Qgis/ are launched as files, so sys.path[0] is Qgis/ rather than
    the repo root; without this they can only import first-party packages by
    accident of the launcher leaving cwd on the path.
    """
    env = os.environ.copy()
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = repo_root() if not existing_pythonpath else os.pathsep.join((repo_root(), existing_pythonpath))
    return env


def run_with_qgis_bat(script_path: str) -> int:
    """Run a Python script using the configured OSGeo4W QGIS Python launcher."""
    bat_path = paths.QGIS_LTR_BAT
    script_abs = os.path.abspath(script_path)
    if not os.path.isfile(script_abs):
        print(f"Script not found: {script_abs}")
        return 1
    if not os.path.isfile(bat_path):
        print(f"Required launcher not found: {bat_path}")
        print("Install OSGeo4W or adjust Utils\\paths.py -> QGIS_LTR_BAT.")
        return 1
    command = f'"{bat_path}" "{script_abs}"'
    try:
        return subprocess.call(
            command,
            shell=True,
            cwd=repo_root(),
            env=environment_with_repo_on_pythonpath(),
        )
    except Exception as error:
        print(f"Failed to start script via QGIS: {error}")
        return 1


def aircraft_python() -> str:
    """Interpreter for the Aircraft workflows.

    They need the flightradar24/progress/prettytable stack, which neither the QGIS
    Python nor a bare .venv carries. FALKEBLIKK_PYTHON points at an interpreter that
    has it; without the override we fall back to whichever Python started the CLI.
    """
    preferred_python = os.getenv("FALKEBLIKK_PYTHON", "")
    if preferred_python and not os.path.isfile(preferred_python):
        print(f"FALKEBLIKK_PYTHON is set but not found: {preferred_python}")
        print("Using the current interpreter instead.")
        return sys.executable
    return preferred_python or sys.executable


def run_aircraft_script(label: str, script_path: str, *script_args: str) -> int:
    """Run one of the Aircraft entry points under aircraft_python()."""
    script_abs = os.path.abspath(script_path)

    if not os.path.isfile(script_abs):
        print(f"{label} script not found: {script_abs}")
        return 1

    cmd = [aircraft_python(), "-u", script_abs, *script_args]
    try:
        return subprocess.run(
            cmd,
            cwd=repo_root(),
            env=environment_with_repo_on_pythonpath(),
        ).returncode
    except Exception as error:
        print(f"Failed to run {label}: {error}")
        return 1


def run_aircraft_surveillance() -> int:
    return run_aircraft_script("Aircraft surveillance", paths.AIRCRAFT_MAIN_SCRIPT)


def run_aircraft_snapshot() -> int:
    return run_aircraft_script("Aircraft snapshot", paths.AIRCRAFT_SNAPSHOT_SCRIPT, "--snap")


def run_test_suite() -> int:
    """Run the dedicated regression suite from the repository root."""
    cmd = [sys.executable, "-m", "unittest", "discover", "-s", "Tests"]
    try:
        return subprocess.run(cmd, cwd=repo_root()).returncode
    except Exception as error:
        print(f"Failed to run test suite: {error}")
        return 1


def run_python_script(script_path: str, *script_args: str) -> int:
    """Run a repository Python script with the current interpreter."""
    script_abs = os.path.abspath(script_path)
    if not os.path.isfile(script_abs):
        print(f"Script not found: {script_abs}")
        return 1

    cmd = [sys.executable, "-u", script_abs, *script_args]
    try:
        return subprocess.run(
            cmd,
            cwd=repo_root(),
            env=environment_with_repo_on_pythonpath(),
        ).returncode
    except Exception as error:
        print(f"Failed to run Python script: {error}")
        return 1


def launch_task(label: str, target: str, runner: Callable[[], int]) -> None:
    clear_screen()
    print(chip("launch", "accent"), paint(label, fg=THEME_TEXT, bold=True))
    print(paint(f"target  {target}", fg=THEME_MUTED))
    print()
    rc = runner()
    tone = "success" if rc == 0 else "warning"
    show_result("Run completed", f"{label} exited with code {rc}.", tone=tone)
    wait_key()


def launch_aircraft_snapshot() -> None:
    # Runs as a subprocess rather than an in-process import: the snapshot needs the same
    # dateutil/psycopg2/flightradar stack as the surveillance workflow, so it has to obey
    # FALKEBLIKK_PYTHON too instead of inheriting whichever interpreter started the CLI.
    launch_task(
        "Aircraft snapshot",
        "Aircraft\\handle_aircraft.py --snap",
        run_aircraft_snapshot,
    )


def launch_anagram() -> None:
    clear_screen()
    print(chip("launch", "accent"), paint("Anagram solver", fg=THEME_TEXT, bold=True))
    print(paint("target  Utils.anagram", fg=THEME_MUTED))
    print()
    cmd = [sys.executable, "-m", "Utils.anagram"]
    try:
        rc = subprocess.call(cmd, cwd=os.path.abspath(os.path.dirname(__file__)))
        tone = "success" if rc == 0 else "warning"
        show_result("Run completed", f"Anagram exited with code {rc}.", tone=tone)
    except Exception as error:
        show_result("Run failed", f"Failed to run Anagram: {error}", tone="error")
    wait_key()


MAIN_MENU = MenuDefinition(
    title="Home",
    subtitle="Choose a workflow",
    allow_back=False,
    items=(
        MenuItem("1", "Aircraft", "Track flights live or create a quick aircraft snapshot.", "Aircraft\\main.py", "FlightRadar24-driven workflows"),
        MenuItem("2", "Weather", "Fetch precipitation, radar, and temporal overlay workflows.", "Weather\\weather.py + Qgis\\*", "Frost API and radar pipelines"),
        MenuItem("3", "Shadow analysis", "Run terrain shadow workflows for county batches and time series.", "Qgis\\sunmask_parallel.py", "GRASS + PyQGIS sunmask tooling"),
        MenuItem("4", "Webcams", "Generate the last-15-minutes webcam workflow and update QGIS layers.", "Qgis\\webcams_last15.py", "Windy + DATEX + Kamerakartet"),
        MenuItem("5", "Anagram solver", "Open the text-based anagram and synonym helper.", "Utils\\anagram.py", "Runs in the current Python environment"),
        MenuItem("6", "Cabins", "Browse cabin data collection workflows.", "Cabins\\*.py", "Airbnb + DNT + Inatur + Statskog + QGIS layers"),
        MenuItem("7", "Run tests", "Execute the dedicated regression test suite.", "python -m unittest discover -s Tests", "Runs in the current Python environment"),
    ),
)

AIRCRAFT_MENU = MenuDefinition(
    title="Aircraft",
    subtitle="Flight tracking tools",
    items=(
        MenuItem("1", "Aircraft surveillance", "Launch the live aircraft tracking workflow.", "Aircraft\\main.py", "Uses the preferred Python 3.13 interpreter when available"),
        MenuItem("2", "Snap aircrafts", "Save the current aircraft state to the database.", "Aircraft\\handle_aircraft.py --snap", "Fast snapshot without opening the tracker UI"),
    ),
)

WEATHER_MENU = MenuDefinition(
    title="Weather",
    subtitle="Weather and radar workflows",
    items=(
        MenuItem("1", "Precipitation", "Run the weather ingestion workflow.", "Weather\\weather.py", "Collects Frost observations"),
        MenuItem("2", "Radar conversion", "Download and convert the latest radar imagery.", "Qgis\\convertion.py", "Creates fresh GeoTIFF radar outputs"),
        MenuItem("3", "Add temporal properties", "Attach temporal metadata to radar layers in QGIS.", "Qgis\\add_temporal_props.py", "Updates raster layers inside the project"),
        MenuItem("4", "Netatmo", "Open the dedicated Netatmo extractor and QGIS workflow submenu.", "Netatmo submenu", "County-based precipitation extraction and QGIS integration"),
    ),
)

NETATMO_MENU = MenuDefinition(
    title="Netatmo",
    subtitle="Netatmo precipitation extraction and QGIS workflows",
    items=(
        MenuItem("1", "Netatmo extractor", "Pick a county area, fetch Netatmo precipitation data.", "Weather\\netatmo_precipitation.py", "Uses county-picker for regional selection"),
        MenuItem("2", "Netatmo QGIS layer", "Add the current Netatmo precipitation export as a QGIS point layer.", "Qgis\\netatmo_precipitation.py", "Writes a persistent layer under Prod/Weather"),
    ),
)

SUN_MENU = MenuDefinition(
    title="Shadow analysis",
    subtitle="Sunmask and time-series workflows",
    items=(
        MenuItem("1", "County sunrise and sunset", "Run the parallel county shadow workflow.", "Qgis\\sunmask_parallel.py", "Batch-oriented GRASS processing"),
        MenuItem("2", "Time series processor", "Generate the time-series shadow analysis workflow.", "Qgis\\sunmask_time_series_processor.py", "Creates consecutive shadow intervals"),
    ),
)

CABINS_MENU = MenuDefinition(
    title="Cabins",
    subtitle="Cabin discovery workflows",
    items=(
        MenuItem("1", "Airbnb", "Open the dedicated Airbnb extractor and QGIS workflow submenu.", "Airbnb submenu", "Shows the Airbnb extractor and Airbnb QGIS layer"),
        MenuItem("2", "DNT", "Open the dedicated DNT extractor and QGIS workflow submenu.", "DNT submenu", "Shows the DNT extractor and DNT QGIS layer"),
        MenuItem("3", "Inatur", "Open the dedicated Inatur extractor and QGIS workflow submenu.", "Inatur submenu", "Shows the Inatur extractor and Inatur QGIS layer"),
        MenuItem("4", "Statskog", "Open the dedicated Statskog extractor and QGIS workflow submenu.", "Statskog submenu", "Shows the Statskog extractor and Statskog QGIS layer"),
    ),
)

AIRBNB_CABINS_MENU = MenuDefinition(
    title="Airbnb",
    subtitle="Airbnb extraction and QGIS workflows",
    items=(
        MenuItem("1", "Airbnb extractor", "Search Airbnb cabins and fetch listing calendars.", "Cabins\\airbnb.py calendar", "Uses the shared date picker for calendar runs"),
        MenuItem("2", "Airbnb QGIS layer", "Add the current Airbnb search results as a QGIS project layer.", "Qgis\\airbnb_cabins.py", "Writes a persistent layer under Prod/Fritidsboliger"),
    ),
)

INATUR_MENU = MenuDefinition(
    title="Inatur",
    subtitle="Inatur extraction and QGIS workflows",
    items=(
        MenuItem("1", "Inatur extractor", "Search Inatur cabin availability for a chosen date.", "Cabins\\inatur.py", "Uses the shared date picker at launch"),
        MenuItem("2", "Inatur QGIS layer", "Add all current Inatur cabin coordinates as a QGIS project layer.", "Qgis\\inatur_cabins.py", "Writes the inatur-cabins layer under Prod/Fritidsboliger"),
    ),
)

DNT_MENU = MenuDefinition(
    title="DNT",
    subtitle="DNT extraction and QGIS workflows",
    items=(
        MenuItem("1", "DNT extractor", "Fetch verified DNT cabins and their booking availability signals.", "Cabins\\dnt.py", "Writes DNT cabin JSON and can build unavailable JSON"),
        MenuItem("2", "DNT QGIS layer", "Add the DNT cabins and unavailable DNT cabins as QGIS project layers.", "Qgis\\dnt_cabins.py", "Writes dnt_cabins and unavailable_dnt under Prod/Fritidsboliger"),
    ),
)

STATSKOG_MENU = MenuDefinition(
    title="Statskog",
    subtitle="Statskog extraction and QGIS workflows",
    items=(
        MenuItem("1", "Statskog extractor", "Extract Statskog cabin locations and availability from statskog.no.", "Cabins\\statskog.py", "Scrapes 247 cabin features and checks direct/inatur availability"),
        MenuItem("2", "Statskog QGIS layer", "Add Statskog cabins and unavailable Statskog cabins as QGIS project layers.", "Qgis\\statskog_cabins.py", "Writes statskog_cabins and unavailable_statskog_cabins under Prod/Fritidsboliger"),
    ),
)


def weather_menu() -> None:
    while True:
        choice = select_menu_item(WEATHER_MENU)
        if choice is None:
            return
        if choice == "1":
            launch_task("Precipitation", "Weather\\weather.py", lambda: run_with_qgis_bat(paths.WEATHER_SCRIPT))
        elif choice == "2":
            launch_task("Radar conversion", "Qgis\\convertion.py", lambda: run_with_qgis_bat(paths.QGIS_CONVERTION_SCRIPT))
        elif choice == "3":
            launch_task(
                "Add temporal properties",
                "Qgis\\add_temporal_props.py",
                lambda: run_with_qgis_bat(paths.QGIS_ADD_TEMPORAL_PROPS_SCRIPT),
            )
        elif choice == "4":
            netatmo_menu()


def netatmo_menu() -> None:
    while True:
        choice = select_menu_item(NETATMO_MENU)
        if choice is None:
            return
        if choice == "1":
            launch_task(
                "Netatmo extractor",
                "Weather\\netatmo_precipitation.py",
                lambda: run_python_script(paths.WEATHER_NETATMO_PRECIPITATION_SCRIPT),
            )
        elif choice == "2":
            launch_task(
                "Netatmo QGIS layer",
                "Qgis\\netatmo_precipitation.py",
                lambda: run_with_qgis_bat(paths.QGIS_NETATMO_PRECIPITATION_SCRIPT),
            )


def aircraft_menu() -> None:
    while True:
        choice = select_menu_item(AIRCRAFT_MENU)
        if choice is None:
            return
        if choice == "1":
            launch_task("Aircraft surveillance", "Aircraft\\main.py", run_aircraft_surveillance)
        elif choice == "2":
            launch_aircraft_snapshot()


def sun_analysis_menu() -> None:
    while True:
        choice = select_menu_item(SUN_MENU)
        if choice is None:
            return
        if choice == "1":
            launch_task(
                "County sunrise and sunset",
                "Qgis\\sunmask_parallel.py",
                lambda: run_with_qgis_bat(paths.QGIS_SUNMASK_PARALLEL_SCRIPT),
            )
        elif choice == "2":
            launch_task(
                "Time series processor",
                "Qgis\\sunmask_time_series_processor.py",
                lambda: run_with_qgis_bat(paths.QGIS_SUNMASK_TIME_SERIES_SCRIPT),
            )


def cabins_menu() -> None:
    while True:
        choice = select_menu_item(CABINS_MENU)
        if choice is None:
            return
        if choice == "1":
            airbnb_cabins_menu()
        elif choice == "2":
            dnt_menu()
        elif choice == "3":
            inatur_menu()
        elif choice == "4":
            statskog_menu()


def airbnb_cabins_menu() -> None:
    while True:
        choice = select_menu_item(AIRBNB_CABINS_MENU)
        if choice is None:
            return
        if choice == "1":
            launch_task(
                "Airbnb extractor",
                "Cabins\\airbnb.py calendar",
                lambda: run_python_script(paths.CABINS_AIRBNB_SCRIPT, "calendar"),
            )
        elif choice == "2":
            launch_task(
                "Airbnb QGIS layer",
                "Qgis\\airbnb_cabins.py",
                lambda: run_with_qgis_bat(paths.QGIS_AIRBNB_CABINS_SCRIPT),
            )


def inatur_menu() -> None:
    while True:
        choice = select_menu_item(INATUR_MENU)
        if choice is None:
            return
        if choice == "1":
            launch_task("Inatur extractor", "Cabins\\inatur.py", lambda: run_python_script(paths.CABINS_INATUR_SCRIPT))
        elif choice == "2":
            launch_task(
                "Inatur QGIS layer",
                "Qgis\\inatur_cabins.py",
                lambda: run_with_qgis_bat(paths.QGIS_INATUR_CABINS_SCRIPT),
            )


def dnt_menu() -> None:
    while True:
        choice = select_menu_item(DNT_MENU)
        if choice is None:
            return
        if choice == "1":
            launch_task("DNT extractor", "Cabins\\dnt.py", lambda: run_python_script(paths.CABINS_DNT_SCRIPT))
        elif choice == "2":
            launch_task(
                "DNT QGIS layer",
                "Qgis\\dnt_cabins.py",
                lambda: run_with_qgis_bat(paths.QGIS_DNT_CABINS_SCRIPT),
            )


def statskog_menu() -> None:
    while True:
        choice = select_menu_item(STATSKOG_MENU)
        if choice is None:
            return
        if choice == "1":
            launch_task("Statskog extractor", "Cabins\\statskog.py", lambda: run_python_script(paths.CABINS_STATSKOG_SCRIPT))
        elif choice == "2":
            launch_task(
                "Statskog QGIS layer",
                "Qgis\\statskog_cabins.py",
                lambda: run_with_qgis_bat(paths.QGIS_STATSKOG_CABINS_SCRIPT),
            )


def menu() -> None:
    while True:
        choice = select_menu_item(MAIN_MENU)
        if choice == "1":
            aircraft_menu()
        elif choice == "2":
            weather_menu()
        elif choice == "3":
            sun_analysis_menu()
        elif choice == "4":
            launch_task(
                "Webcams extractor",
                "Qgis\\webcams_last15.py",
                lambda: run_with_qgis_bat(paths.QGIS_WEBCAMS_LAST15_SCRIPT),
            )
        elif choice == "5":
            launch_anagram()
        elif choice == "6":
            cabins_menu()
        elif choice == "7":
            launch_task("Run tests", "python -m unittest discover -s Tests", run_test_suite)


def main() -> None:
    enable_ansi_on_windows()
    # In-process workflows (the aircraft snapshot among them) log non-cp1252 characters.
    utils.enable_utf8_console()
    try:
        menu()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
