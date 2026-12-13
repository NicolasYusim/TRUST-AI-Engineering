"""Produce fresh measurements for the installed T.R.U.S.T. run protocol."""

import json
from evaluation import measure

rows = []
accuracy, calls = measure(rows)
print(json.dumps({"cases": rows, "values": {"metrics.accuracy": accuracy, "metrics.max_attempts": calls}}))
