"""The 17 configurations, read from the TLC results file so both use one list."""
import json, os
CONFIGS = [tuple(c) for c in json.load(open(os.path.join(os.path.dirname(__file__), "..", "tla", "results_matrix.json")))["meta"]["configs"]]
