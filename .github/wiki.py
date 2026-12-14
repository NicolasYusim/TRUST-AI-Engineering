"""Render the release wiki from the same Markdown as Pages, without accessing the network."""
import argparse
import re
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("destination", type=Path)
parser.add_argument("--check", action="store_true")
args = parser.parse_args()
base = "https://github.com/NicolasYusim/TRUST-AI-Engineering"
site = "https://nicolasyusim.github.io/TRUST-AI-Engineering/"
docs = Path("docs/site")
pages = {p.stem: p.read_text(encoding="utf-8") for p in sorted(docs.glob("*.md"))}
pages["Home"] = pages["Home"].replace(pages["Home"].splitlines()[0],
    f"# T.R.U.S.T.\n\n[Try the demo]({site}) · [Read the source]({base}) · [Install from PyPI](https://pypi.org/project/trust-ai-engineering/)")
order = ["Quickstart", "Full", "CLI", "Actions", "Integrations", "Metrics", "Experiments",
         "Boundary", "Privacy", "Troubleshooting", "Media", "Changes"]
assert set(order) | {"Home"} == set(pages)
pages["_Sidebar"] = "**[T.R.U.S.T.](Home)**\n\n" + "".join(
    f"- [{pages[key].splitlines()[0][2:]}]({key})\n" for key in order)
pages["_Footer"] = f"[Interactive replay]({site}) · [Package](https://pypi.org/project/trust-ai-engineering/) · [Source]({base})\n"
for key, text in pages.items():
    target = args.destination / (key + ".md")
    if target.is_symlink():
        raise ValueError("unexpected linked wiki file")
    def link(match):
        if match[1] not in pages:
            raise ValueError("unknown page")
        return f"]({base}/wiki/{match[1]})"
    text = re.sub(r"\]\((\w+)\.md\)", link, text)
    if args.check:
        if target.read_text(encoding="utf-8") != text:
            raise SystemExit("Wiki drift in " + key)
    else:
        target.write_text(text, encoding="utf-8")
print("Verified" if args.check else "Prepared", len(pages), "wiki files")
