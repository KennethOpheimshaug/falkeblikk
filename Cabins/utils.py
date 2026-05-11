from __future__ import annotations

import json
from pathlib import Path
from typing import Union


def count_dnt_cabin_node_ids(json_path: Union[str, Path, None] = None) -> int:
	"""Count `id` fields that appear directly under each `node` in the cabins JSON.

	The JSON is expected to look like `UT.no_DNT_Cabins.json`, with cabins under
	`data.cabins.edges[*].node`. For each `node` that has an `id` key, this
	function increments the counter by one.

	Args:
		json_path: Optional path to the JSON file. If omitted, the function
			uses `UT.no_DNT_Cabins.json` located in the same folder as this
			module.

	Returns:
		Total count of `id` fields found directly under `node` objects.
	"""

	base_dir = Path(__file__).resolve().parent
	target_path = Path(json_path) if json_path else base_dir / "UT.no_DNT_Cabins.json"

	with target_path.open(encoding="utf-8") as fh:
		payload = json.load(fh)

	edges = payload.get("data", {}).get("cabins", {}).get("edges", [])
	if not isinstance(edges, list):
		return 0

	count = 0
	for edge in edges:
		node = edge.get("node", {}) if isinstance(edge, dict) else {}
		if isinstance(node, dict) and "id" in node:
			count += 1

	return count


if __name__ == "__main__":  # simple manual test helper
	print(count_dnt_cabin_node_ids())

