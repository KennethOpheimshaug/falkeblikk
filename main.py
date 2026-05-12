from __future__ import annotations

import os
import shutil
import subprocess
import sys
import textwrap
from dataclasses import dataclass
from typing import Callable, Sequence

from Utils import paths

# Should serve as startingpoint for FALKE+BLIKK
#
# Usage: python main.py

TITLE = "falke+blikk"
TAGLINE = "copilot-style command center for Falke+Blikk workflows"
THEME_BG = (13, 17, 23)
THEME_PANEL = (22, 27, 34)
THEME_PANEL_ALT = (16, 20, 26)
THEME_SELECTED = (29, 49, 97)
THEME_BORDER = (48, 54, 61)
THEME_TEXT = (230, 237, 243)
THEME_MUTED = (139, 148, 158)
THEME_ACCENT = (88, 166, 255)
THEME_ACCENT_ALT = (31, 111, 235)
THEME_SUCCESS = (63, 185, 80)
THEME_WARNING = (210, 153, 34)
THEME_ERROR = (248, 81, 73)
RESET = "\033[0m"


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


def combine_columns(left: Sequence[str], right: Sequence[str], gap: int = 2) -> list[str]:
    left_width = max(len(line) for line in left)
    right_width = max(len(line) for line in right)
    rows = max(len(left), len(right))
    combined: list[str] = []
    for index in range(rows):
        left_line = left[index] if index < len(left) else " " * left_width
        right_line = right[index] if index < len(right) else " " * right_width
        combined.append(f"{left_line.ljust(left_width)}{' ' * gap}{right_line.ljust(right_width)}")
    return combined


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


def render_header(menu: MenuDefinition) -> None:
    cols, _ = terminal_size()
    content_width = min(max(cols - 1, 40), 100)
    qgis_ready = os.path.isfile(paths.QGIS_LTR_BAT)
    python_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    repo_line = f"repo  {paths.BASE_DIR}"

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
    print(paint(f"> {menu.subtitle}", fg=THEME_ACCENT, bold=True))
    print(paint(fit_text(repo_line, content_width), fg=THEME_MUTED))
    print()


def render_menu(menu: MenuDefinition, selected_index: int) -> None:
    clear_screen()
    render_header(menu)

    cols, _ = terminal_size()
    content_width = max(cols - 1, 90)
    gap = 2
    left_width = max(44, min(58, (content_width - gap) // 2))
    right_width = max(32, content_width - left_width - gap)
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
    left_width_plain = max(len(line) for line in left_panel)
    right_width_plain = max(len(line) for line in right_panel)
    right_accent_titles = {"Selected", "Launch target", "Notes"}
    selected_panel_lines = {line_index + 1 for line_index in selected_body_lines}
    rows = max(len(left_panel), len(right_panel))

    for row in range(rows):
        left_line = left_panel[row] if row < len(left_panel) else " " * left_width_plain
        right_line = right_panel[row] if row < len(right_panel) else " " * right_width_plain
        right_label = right_line.strip("│ ").strip()
        left_styled = style_panel_line(
            left_line,
            background=THEME_PANEL,
            selected=row in selected_panel_lines,
        )
        right_styled = style_panel_line(
            right_line,
            background=THEME_PANEL_ALT,
            accent=right_label in right_accent_titles or right_label.startswith("Selected  "),
        )
        print(f"{left_styled}{' ' * gap}{right_styled}")

    footer_parts = [chip("↑/↓ move"), chip("enter open", "accent"), chip("1-9 jump")]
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


def read_menu_input(menu: MenuDefinition) -> str:
    valid_keys = {item.key.lower() for item in menu.items}
    if os.name == "nt":
        try:
            import msvcrt

            ch = msvcrt.getch()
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
            if key in valid_keys or key in {"b", "q"}:
                return key
            return ""
        except Exception:
            pass

    prompt = "falke+blikk > select option"
    if menu.allow_back:
        prompt += " (or b to go back, q to quit)"
    else:
        prompt += " (or q to quit)"
    choice = input(f"{prompt}: ").strip().lower()
    return choice[:1] if choice else ""


def select_menu_item(menu: MenuDefinition) -> str | None:
    selected_index = 0
    key_to_index = {item.key.lower(): index for index, item in enumerate(menu.items)}

    while True:
        render_menu(menu, selected_index)
        key = read_menu_input(menu)
        if key == "up":
            selected_index = (selected_index - 1) % len(menu.items)
        elif key == "down":
            selected_index = (selected_index + 1) % len(menu.items)
        elif key == "enter":
            return menu.items[selected_index].key
        elif key == "b" and menu.allow_back:
            return None
        elif key == "q":
            raise SystemExit(0)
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


def run_with_qgis_bat(script_path: str) -> int:
    """Run a Python script using OSGeo4W's python-qgis-ltr.bat."""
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
        return subprocess.call(command, shell=True, cwd=os.path.abspath(os.path.dirname(__file__)))
    except Exception as error:
        print(f"Failed to start script via QGIS: {error}")
        return 1


def run_aircraft_surveillance() -> int:
    """Run Aircraft/main.py with the requested Python 3.13 interpreter."""
    preferred_python = r"C:\Users\KennethOpheimshaug\AppData\Local\Programs\Python\Python313\python.exe"
    script_path = os.path.abspath(paths.AIRCRAFT_MAIN_SCRIPT)

    if not os.path.isfile(script_path):
        print(f"Aircraft surveillance script not found: {script_path}")
        return 1

    python_exe = preferred_python if os.path.isfile(preferred_python) else sys.executable
    if python_exe != preferred_python:
        print("Preferred Python 3.13 not found; using current interpreter instead.")

    cmd = [python_exe, "-u", script_path]
    try:
        cwd = os.path.abspath(os.path.dirname(__file__))
        return subprocess.run(cmd, cwd=cwd).returncode
    except Exception as error:
        print(f"Failed to run Aircraft surveillance: {error}")
        return 1


def run_test_suite() -> int:
    """Run the dedicated regression suite from the repository root."""
    cmd = [sys.executable, "-m", "unittest", "discover", "-s", "Tests"]
    try:
        cwd = os.path.abspath(os.path.dirname(__file__))
        return subprocess.run(cmd, cwd=cwd).returncode
    except Exception as error:
        print(f"Failed to run test suite: {error}")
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
    clear_screen()
    print(chip("launch", "accent"), paint("Aircraft snapshot", fg=THEME_TEXT, bold=True))
    print(paint("target  Aircraft\\handle_aircraft.py:snap_aircrafts", fg=THEME_MUTED))
    print()
    try:
        from Aircraft.handle_aircraft import snap_aircrafts

        snap_aircrafts()
        show_result("Run completed", "Aircraft snapshot completed successfully.", tone="success")
    except Exception as error:
        show_result("Run failed", f"Failed to snap aircraft: {error}", tone="error")
    wait_key()


def show_cabins_placeholder() -> None:
    clear_screen()
    show_result(
        "Cabins",
        "Cabins is still under construction. The workflow is intentionally left disabled for now.",
        tone="warning",
    )
    wait_key()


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
        MenuItem("6", "Cabins", "Reserved entry point for the cabins workflow.", "Not yet wired", "Currently unavailable"),
        MenuItem("7", "Run tests", "Execute the dedicated regression test suite.", "python -m unittest discover -s Tests", "Runs in the current Python environment"),
    ),
)

AIRCRAFT_MENU = MenuDefinition(
    title="Aircraft",
    subtitle="Flight tracking tools",
    items=(
        MenuItem("1", "Aircraft surveillance", "Launch the live aircraft tracking workflow.", "Aircraft\\main.py", "Uses the preferred Python 3.13 interpreter when available"),
        MenuItem("2", "Snap aircrafts", "Save the current aircraft state to the database.", "Aircraft\\handle_aircraft.py:snap_aircrafts", "Fast snapshot without opening the tracker UI"),
    ),
)

WEATHER_MENU = MenuDefinition(
    title="Weather",
    subtitle="Weather and radar workflows",
    items=(
        MenuItem("1", "Precipitation", "Run the weather ingestion workflow.", "Weather\\weather.py", "Collects Frost observations"),
        MenuItem("2", "Radar conversion", "Download and convert the latest radar imagery.", "Qgis\\convertion.py", "Creates fresh GeoTIFF radar outputs"),
        MenuItem("3", "Add temporal properties", "Attach temporal metadata to radar layers in QGIS.", "Qgis\\add_temporal_props.py", "Updates raster layers inside the project"),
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
            show_cabins_placeholder()
        elif choice == "7":
            launch_task("Run tests", "python -m unittest discover -s Tests", run_test_suite)


def main() -> None:
    enable_ansi_on_windows()
    try:
        menu()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
