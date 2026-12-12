"""Produce fresh measurements for the installed T.R.U.S.T. run protocol."""

import json
from evaluation import measure

accuracy, calls = measure()
print(json.dumps({"values": {"metrics.accuracy": accuracy, "metrics.max_attempts": calls}}))
