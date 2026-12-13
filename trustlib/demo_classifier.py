"""The offline demo uses a linear score with the same tie rule as the external replay."""

import json
from pathlib import Path


def load_model():
    model = json.loads(Path(__file__).with_name("model.json").read_text(encoding="utf-8"))

    def forward(features):
        return sum(x * w for x, w in zip(features, model["weights"], strict=True)) + model["bias"]

    return forward


def predict(features, forward):
    score = forward(features)
    if score == 0:
        return "review"
    return "positive" if score > 0 else "negative"
