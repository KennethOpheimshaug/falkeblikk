import os
import sys
import subprocess
import shutil

# Should serve as startingpoint for FALKE+BLIKK

# Usage: python main.py


TITLE = "💻 FALKE+BLIKK 🛠️"

TAGLINE1 = "Forsamling av Alskens Lure Knep samt Etterretning"
TAGLINE2 = "Besynderlige Løsninger for Integrering og Kreasjoner til Kart"

def print_header(center_vert: bool = True) -> None:
	"""Print a centered title with bars and a centered '+' between taglines."""
	cols, rows = shutil.get_terminal_size(fallback=(80, 24))
	bar_width = max(len(TITLE), len(TAGLINE1), len(TAGLINE2))
	lines = [
		"=" * bar_width,
		TITLE.center(bar_width),
		"=" * bar_width,
		TAGLINE1.center(bar_width),
		"+".center(bar_width),
		TAGLINE2.center(bar_width),
	]

	block_height = len(lines)
	top_pad = 0
	if center_vert and rows > block_height:
		top_pad = max(0, (rows // 2) - (block_height // 2) - 1)
	if top_pad:
		print("\n" * top_pad, end="")
	for ln in lines:
		print(ln.center(cols))
	print()




def clear_screen() -> None:
	os.system("cls" if os.name == "nt" else "clear")


def wait_key(prompt: str = "Press any key to return to menu...") -> None:
	print("\n" + prompt)
	if os.name == "nt":
		try:
			import msvcrt  # Windows-only

			msvcrt.getch()
			return
		except Exception:
			pass
	# Fallback: require Enter
	input()


def get_single_key() -> str:
	"""Get a single keypress without Enter on Windows; fallback to input()."""
	if os.name == "nt":
		try:
			import msvcrt

			ch = msvcrt.getch()
			# Handle arrow/function keys that begin with b'\xe0' or b'\x00'
			if ch in (b"\xe0", b"\x00"):
				_ = msvcrt.getch()
				return ""
			try:
				return ch.decode("utf-8").lower()
			except Exception:
				return ""
		except Exception:
			pass
	# Fallback: read first non-empty char from input
	try:
		s = input("Select option: ")
		return (s.strip()[:1] or "").lower()
	except EOFError:
		return "q"


def run_with_qgis_bat(script_path: str) -> int:
	"""Run a Python script using OSGeo4W's python-qgis-ltr.bat."""
	# bat_path = r"C:\OSGeo4W\bin\python-qgis-ltr.bat"
	bat_path = r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\python-qgis-ltr.bat"
	script_abs = os.path.abspath(script_path)
	if not os.path.isfile(script_abs):
		print(f"Script not found: {script_abs}")
		return 1
	if not os.path.isfile(bat_path):
		print(f"Required launcher not found: {bat_path}")
		print("Install OSGeo4W or adjust the path in main.py -> run_with_qgis_bat().")
		return 1
	command = f'"{bat_path}" "{script_abs}"'
	try:
		return subprocess.call(command, shell=True, cwd=os.path.abspath(os.path.dirname(__file__)))
	except Exception as e:
		print(f"Failed to start script via QGIS: {e}")
		return 1


def run_aircraft_surveillance() -> int:
	"""Run Aircraft/main.py with the requested Python 3.13 interpreter.

	Uses the absolute Python 3.13 path if available, otherwise falls back to
	the current interpreter. Streams output directly to this console.
	"""
	preferred_python = r"C:\Users\KennethOpheimshaug\AppData\Local\Programs\Python\Python313\python.exe"
	script_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "Aircraft", "main.py"))

	if not os.path.isfile(script_path):
		print(f"Aircraft surveillance script not found: {script_path}")
		return 1

	python_exe = preferred_python if os.path.isfile(preferred_python) else sys.executable
	if python_exe != preferred_python:
		print("Preferred Python 3.13 not found; using current interpreter instead.")

	cmd = [python_exe, "-u", script_path]
	try:
		# Run from repo root so relative paths inside Aircraft work as expected
		cwd = os.path.abspath(os.path.dirname(__file__))
		return subprocess.run(cmd, cwd=cwd).returncode
	except Exception as e:
		print(f"Failed to run Aircraft surveillance: {e}")
		return 1


def weather_menu() -> None:
	"""Show Weather sub-menu and launch selected tasks via QGIS Python."""
	while True:
		clear_screen()
		print_header(center_vert=True)
		print("\n\n\nWeather menu (press key):")
		print("  1) Percipitation (weather.py)")
		print("  2) Radar (convertion.py)")
		print("  3) Add temporal props (add_temporal_props.py)")
		print("")
		print("----------------------------------------")
		print("  b) Back    |    q) Quit")
		key = get_single_key()
		if key == "1":
			print("\nLaunching Percipitation (weather.py) …\n")
			rc = run_with_qgis_bat(os.path.join(os.path.dirname(__file__), "Weather", "weather.py"))
			print(f"\nPercipitation exited with code {rc}.")
			wait_key()
		elif key == "2":
			print("\nLaunching Radar (convertion.py) …\n")
			rc = run_with_qgis_bat(os.path.join(os.path.dirname(__file__), "Qgis", "convertion.py"))
			print(f"\nRadar exited with code {rc}.")
			wait_key()
		elif key == "3":
			print("\nLaunching Add temporal props (add_temporal_props.py) …\n")
			rc = run_with_qgis_bat(os.path.join(os.path.dirname(__file__), "Qgis", "add_temporal_props.py"))
			print(f"\nAdd temporal props exited with code {rc}.")
			wait_key()
		elif key == "b":
			return
		elif key == "q":
			sys.exit(0)


def aircraft_menu() -> None:
	"""Show Aircraft sub-menu with surveillance and snapshot options."""
	while True:
		clear_screen()
		print_header(center_vert=True)
		print("\n\n\nAircraft menu (press key):")
		print("  1) Launch Aircraft surveillance")
		print("  2) Snap aircrafts")
		print("")
		print("----------------------------------------")
		print("  b) Back    |    q) Quit")
		key = get_single_key()
		if key == "1":
			print("\nLaunching Aircraft surveillance …\n")
			rc = run_aircraft_surveillance()
			print(f"\nAircraft surveillance exited with code {rc}.")
			wait_key()
		elif key == "2":
			print("\nSnapping current aircraft to database …\n")
			try:
				from Aircraft.handle_aircraft import snap_aircrafts
				snap_aircrafts()
				print("\nSnap completed.")
			except Exception as e:
				print(f"Failed to snap aircraft: {e}")
			wait_key()
		elif key == "b":
			return
		elif key == "q":
			sys.exit(0)

def sun_analysis_menu() -> None:
	"""Show Sun analysis sub-menu and launch selected tasks via QGIS Python."""
	while True:
		clear_screen()
		print_header(center_vert=True)
		print("\n\n\nSun analysis menu (press key):")
		print("  1) County sunrise and sunset (sunmask_parallel.py)")
		print("  2) Time series processor (sunmask_time_series_processor.py)")
		print("")
		print("----------------------------------------")
		print("  b) Back    |    q) Quit")
		key = get_single_key()
		if key == "1":
			print("\nLaunching County sunrise and sunset (sunmask_parallel.py) …\n")
			rc = run_with_qgis_bat(os.path.join(os.path.dirname(__file__), "Qgis", "sunmask_parallel.py"))
			print(f"\nCounty sunrise and sunset exited with code {rc}.")
			wait_key()
		elif key == "2":
			print("\nLaunching Time series processor (sunmask_time_series_processor.py) …\n")
			rc = run_with_qgis_bat(os.path.join(os.path.dirname(__file__), "Qgis", "sunmask_time_series_processor.py"))
			print(f"\nTime series processor exited with code {rc}.")
			wait_key()
		elif key == "b":
			return
		elif key == "q":
			sys.exit(0)


def launch_sun_analysis() -> int:
	"""Run Qgis/sunmaskV2.py using OSGeo4W python-qgis-ltr.bat as requested."""
	# bat_path = r"C:\OSGeo4W\bin\python-qgis-ltr.bat"
	bat_path = r"C:\Users\Kenne\AppData\Local\Programs\OSGeo4W\bin\python-qgis-ltr.bat"
	script_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "Qgis", "sunmask_parallel.py"))

	if not os.path.isfile(script_path):
		print(f"Sun analysis script not found: {script_path}")
		return 1
	if not os.path.isfile(bat_path):
		print(f"Required launcher not found: {bat_path}")
		print("Install OSGeo4W or adjust the path in main.py -> launch_sun_analysis().")
		return 1

	print("\nLaunching Sun analysis (QGIS Python) …\n")
	# On Windows, .bat files run reliably via shell=True with a command string
	command = f'"{bat_path}" "{script_path}"'
	try:
		return subprocess.call(command, shell=True, cwd=os.path.abspath(os.path.dirname(__file__)))
	except Exception as e:
		print(f"Failed to start sun analysis: {e}")
		return 1


def booster_menu() -> None:
	"""Display placeholder Booster options until the feature is implemented."""
	while True:
		clear_screen()
		print_header(center_vert=True)
		print("\n\n\nBooster menu (press key):")
		print("  1) Booster prototype (coming soon)")
		print("")
		print("----------------------------------------")
		print("  b) Back    |    q) Quit")
		key = get_single_key()
		if key == "1":
			print("\nBooster features are under construction. Stay tuned!\n")
			wait_key()
		elif key == "b":
			return
		elif key == "q":
			sys.exit(0)


def menu() -> None:
	while True:
		clear_screen()
		print_header(center_vert=True)
		print("\n\n\nChoose an option (press key):")
		print("  1) ✈️ Aircraft surveillance")
		print("  2) 🌧️ Weather")
		print("  3) ☀️ Shadow analysis")
		print("  4) 🌦️ Webcams") 
		print("  5) 🧩 Anagram solver")
		print("  6) 🏠 Cabins (Under construction...)")
		print("  7) 🚀 Booster (Demo)")
		print("")
		print("----------------------------------------")
		print("  q) Quit")
		key = get_single_key()
		if key == "1":
			aircraft_menu()
		elif key == "2":
			weather_menu()
		elif key == "3":
			sun_analysis_menu()
		elif key == "4":
			print("\nLaunching Webcams extractor (webcams_last15.py) …\n")
			rc = run_with_qgis_bat(os.path.join(os.path.dirname(__file__), "Qgis", "webcams_last15.py"))
			print(f"\nWebcams extractor exited with code {rc}.")
			wait_key()
		elif key == "5":
			print("\nLaunching Anagram (Utils/anagram.py) …\n")
			cmd = [sys.executable, "-m", "Utils.anagram"]
			try:
				rc = subprocess.call(cmd, cwd=os.path.abspath(os.path.dirname(__file__)))
				print(f"\nAnagram exited with code {rc}.")
			except Exception as e:
				print(f"Failed to run Anagram: {e}")
			wait_key()
		elif key == "6":
			print("\nCabins are still under construction. Check back later!\n")
			wait_key()
		elif key == "7":
			booster_menu()
		elif key == "q":
			break


def main() -> None:
	try:
		menu()
	except KeyboardInterrupt:
		pass


if __name__ == "__main__":
	main()

