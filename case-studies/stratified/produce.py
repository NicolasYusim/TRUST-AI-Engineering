"""Measure a local reference classifier in one batch per stratum."""

import json
import runpy
import sys
import time
from itertools import groupby
from pathlib import Path

request = json.load(sys.stdin)
root = Path(request["root"])
module = runpy.run_path(str(root / "examples/testability/correct.py"))
model = module[request["profile"]["model"]]()
data = json.loads((root / request["suite_path"]).read_text())
rows, batches = [], []
for number, (_, group) in enumerate(groupby(data, lambda item: item["stratum"])):
    start = time.perf_counter()
    for item in group:
        prediction = model.classify(item["text"])
        rows.append(dict(batch=number, id=item["id"], expected=item["expected"], predicted=prediction.queue,
                         review=prediction.review_required))
    batches.append(dict(batch=number, latency_ms=(time.perf_counter() - start) * 1000, attempts=1))
review = [r for r in rows if r["expected"] == "unknown"]
values = {
    "metrics.accuracy": sum(r["predicted"] == r["expected"] for r in rows) / len(rows),
    "metrics.unsafe_route_rate": sum(not r["review"] for r in review) / len(review),
}
print(json.dumps(dict(cases=rows, batches=batches, values=values)))
