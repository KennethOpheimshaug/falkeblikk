import sys
import time
import itertools
import signal
import os

# ---------- Configuration ----------
TEXT = "Thinking…"
INTERVAL = 0.08
FRAMES = ["⠋","⠙","⠹","⠸","⠼","⠴","⠦","⠧","⠇","⠏"]
# -----------------------------------

is_tty = sys.stdout.isatty()

def enable_ansi_on_windows():
    """Enable ANSI escape codes on Windows."""
    if os.name == "nt":
        os.system("")

def hide_cursor():
    if is_tty:
        sys.stdout.write("\033[?25l")
        sys.stdout.flush()

def show_cursor():
    if is_tty:
        sys.stdout.write("\033[?25h")
        sys.stdout.flush()

def clear_line():
    if is_tty:
        sys.stdout.write("\r\033[2K")
        sys.stdout.flush()

def cleanup():
    clear_line()
    show_cursor()

def sigint_handler(sig, frame):
    cleanup()
    sys.exit(1)

signal.signal(signal.SIGINT, sigint_handler)

def spinner(duration=3):
    if not is_tty:
        print(TEXT)
        time.sleep(duration)
        return

    hide_cursor()
    frames = itertools.cycle(FRAMES)
    end_time = time.time() + duration

    try:
        while time.time() < end_time:
            frame = next(frames)
            sys.stdout.write(f"\r\033[2K{frame} {TEXT}")
            sys.stdout.flush()
            time.sleep(INTERVAL)
    finally:
        cleanup()

# ---------- Example usage ----------
if __name__ == "__main__":
    enable_ansi_on_windows()
    spinner(3)
    print("Done.")
