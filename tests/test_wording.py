"""T35: the wording rule for text that researchers read (decided 18 Nov 2026): plain statements without an actor, no 'the developer', no method asides
such as 'text layer' or 'page images', and no first-person ownership such as 'our split'. Checked over the program text, the web interface and the guides."""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANNED = [r"the developer", r"text layer", r"page images", r"\bour (split|choice|version|template|model|value)\b", r"\bis ours\b", r"\bare ours\b", r"\bby us\b", r"adaptation by us"]


def files():
    out = glob.glob(os.path.join(ROOT, "epimodelstudio", "*.py")) + glob.glob(os.path.join(ROOT, "epimodelstudio_api", "*.py")) + [os.path.join(ROOT, f) for f in ("START_HERE.md", "start.py")]
    for ext in ("jsx", "js"):
        out += [p for p in glob.glob(os.path.join(ROOT, "web", "src", "**", f"*.{ext}"), recursive=True) if not p.endswith(".test.js")]
    return out


def test_no_banned_wording_in_text_researchers_read():
    hits = []
    for p in files():
        for n, line in enumerate(open(p, encoding="utf-8"), 1):
            for pat in BANNED:
                if re.search(pat, line, re.IGNORECASE):
                    hits.append(f"{os.path.relpath(p, ROOT)}:{n}: {line.strip()[:100]}")
    assert not hits, "\n".join(hits)
