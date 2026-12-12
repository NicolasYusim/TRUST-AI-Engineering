"""A local advisory classifier over two numeric features."""

import json
from pathlib import Path

from micrograd.engine import Value
from micrograd.nn import Neuron


def load_model():
    config = json.loads(Path(__file__).with_name("model.json").read_text())
    neuron = Neuron(2, nonlin=False)
    neuron.w = [Value(weight) for weight in config["weights"]]
    neuron.b = Value(config["bias"])
    return neuron


def predict(features, forward):
    if len(features) != 2:
        raise ValueError("expected two features")
    score = forward(features).data
    if score == 0:
        return "review"
    return "positive" if score > 0 else "negative"
