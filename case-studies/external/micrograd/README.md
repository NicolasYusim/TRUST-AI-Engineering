# Verify an installed wheel with micrograd

The example runs a local, fixed-weight classifier in a disposable checkout of Andrej Karpathy's micrograd at revision `7bc720e951fe422b8f8814aa5aa1b64121d26b4c`. The overlay, four labeled input pairs and contract are T.R.U.S.T. example files. Git obtains the upstream source and its MIT copyright and permission notice together. The wheel includes our demo fixtures. The upstream micrograd source is fetched separately. [Upstream revision](https://github.com/karpathy/micrograd/tree/7bc720e951fe422b8f8814aa5aa1b64121d26b4c) · [Upstream license](https://github.com/karpathy/micrograd/blob/7bc720e951fe422b8f8814aa5aa1b64121d26b4c/LICENSE)

From a clean T.R.U.S.T. checkout, with Git and Python 3.10 or later:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip wheel --no-deps --wheel-dir dist .
python -I -m pip install --no-index --no-deps dist/trust_ai_engineering-0.3.3-py3-none-any.whl
python case-studies/external/micrograd/replay.py
```

For an offline replay with the wheel installed, pass `--upstream /path/to/local/micrograd` containing the pinned revision. The replay edits a temporary clone. The checked-in [manifest](trust.yaml) and [result](result.json) preserve the initial evidence.

| Stage | Result |
| --- | --- |
| Run `trust init` and `trust add classifier.py` | The draft fails its first check and lists unresolved controls. |
| Supply the reviewed contract and saved results | The check passes. Two required tests ran. The classifier labeled all four fixtures correctly and the measured maximum was one forward pass per input. |
| Scale the two model weights by the same positive factor | Both ordinary tests still pass. The check exits with status 1 and names `model.json` as a changed input. |
| Run `python -m evaluation` and check again | The new evaluation records the current observations and fingerprint. The check passes. |
| Run `trust eval run` and verify its run ID | A separate input snapshot produces fresh accuracy and forward-pass observations. The independent scorer recomputes accuracy from four reviewed cases. A required test independently counts forward calls and enforces one per case. Strict lint, privacy, inventory and scoring checks pass. |

The result applies to this advisory classifier, these four inputs, and the pinned implementation. It measures integration with an external project. The upstream maintainers have no role in the example.
