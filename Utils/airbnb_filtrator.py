import json
from pathlib import Path


def get_filtered_cabins(
	source_path: str | Path = "details_data.json",
	target_path: str | Path = "filtered_airbnb_cabins.json",
):
	"""Read Airbnb listing details and keep only cabin-like entries.

	A listing is kept when its description or title contains one of the
	Norwegian cabin keywords (e.g. "hytte" or "fritidsbolig"). The function
	expects ``source_path`` to point to a JSON array of objects with at least
	``description`` and ``title`` fields (such as those produced by
	Cabins/airbnb.get_details_for_listing).

	The filtered list is written to ``target_path`` as JSON.
	"""

	source = Path(source_path)
	target = Path(target_path)

	if not source.exists():
		raise FileNotFoundError(f"Source JSON file not found: {source}")

	with source.open("r", encoding="utf-8") as f:
		try:
			data = json.load(f)
		except json.JSONDecodeError as e:
			raise ValueError(f"Invalid JSON in {source}: {e}") from e

	if not isinstance(data, list):
		raise ValueError(f"Expected a JSON array in {source}, got {type(data).__name__}")

	# Keywords that indicate a cabin / holiday home in Norwegian
	cabin_keywords = ["hytte", "hytter", "fritidsboliger","fritidsbolig"]

	def is_cabin(entry: dict) -> bool:
		if not isinstance(entry, dict):
			return False

		desc = str(entry.get("description", "")).lower()
		title = str(entry.get("title", "")).lower()

		return any(kw in desc for kw in cabin_keywords) or any(
			kw in title for kw in cabin_keywords
		)

	filtered = [e for e in data if is_cabin(e)]

	with target.open("w", encoding="utf-8") as f:
		json.dump(filtered, f, ensure_ascii=False, indent=2)

	return filtered


if __name__ == "__main__":
	# Simple CLI-style usage when running this module directly
	result = get_filtered_cabins()
	print(f"Wrote {len(result)} filtered cabins to filtered_airbnb_cabins.json")

