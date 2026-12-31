"""Write real output into docs/index.html: the guard for all 16 combinations of four changes, and the proof page of examples/claims.
check_examples.py repeats this.

    python3 tools/render_demo.py                write docs/index.html
"""
import contextlib
from html import escape
import io
from itertools import product
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/google-search-seo/scripts"))
import seo_guard  # noqa: E402

PAGE, BASE = ROOT / "docs/index.html", "https://example.com/"
BEFORE, AFTER = ROOT / "examples/makeover/after", ROOT / "examples/guard/build"
CHANGES = ("noindex", "rename", "canonical", "title")
SLOT = re.compile(r'(<script type="application/json" id="outputs">)(.*?)(</script>)', re.S)


def swap(file, before, after):
    text = file.read_text(encoding="utf-8")
    assert before in text, f"{file} does not hold {before}"
    file.write_bytes(text.replace(before, after).encode("utf-8"))


def build(folder, noindex, rename, canonical, title):
    """The repaired example site with some of the changes that examples/guard/build has all at once."""
    shutil.copytree(BEFORE, folder)
    if noindex:
        shutil.copy(AFTER / "_headers", folder)
    if rename:
        shutil.move(folder / "compressor-rental", folder / "compressor-hire")
        for file in [*folder.rglob("*.html"), folder / "sitemap.xml"]:
            if "/compressor-rental/" in file.read_text(encoding="utf-8"):
                swap(file, "/compressor-rental/", "/compressor-hire/")
    if canonical:
        swap(folder / "services/index.html", 'canonical" href="https://example.com', 'canonical" href="https://staging.example.com')
    if title:
        line = re.search("<title>.*</title>", (AFTER / "index.html").read_text(encoding="utf-8"))[0]
        swap(folder / "index.html", re.search("<title>.*</title>", (BEFORE / "index.html").read_text(encoding="utf-8"))[0], line)


def outputs():
    """{"1010": output}, one digit per change in the order of CHANGES."""
    lock, result = seo_guard.read_lock(ROOT / "examples/guard/seo.lock.json"), {}
    with tempfile.TemporaryDirectory() as tmp:
        for state in product((0, 1), repeat=len(CHANGES)):
            key = "".join(map(str, state))
            build(Path(tmp) / key, *state)
            now = seo_guard.snapshot(Path(tmp) / key, BASE)[0]
            text = io.StringIO()
            with contextlib.redirect_stdout(text):
                seo_guard.show(seo_guard.report(seo_guard.compare(lock, now, seo_guard.Redirects()), lock, now, []), "seo.lock.json")
            result[key] = text.getvalue().rstrip()
    assert result["1111"] == (ROOT / "examples/guard/output.txt").read_text(encoding="utf-8").rstrip(), "The demo differs from examples/guard/output.txt"
    return result


def draw():
    data = json.dumps(outputs(), ensure_ascii=False, indent=0).replace("<", "\\u003c")
    text = PAGE.read_text(encoding="utf-8")
    assert len(SLOT.findall(text)) == 1
    text = SLOT.sub(lambda m: m[1] + data + m[3], text)
    proof = escape((ROOT / "examples/claims/proof.html").read_text(encoding="utf-8"))
    text, slots = re.subn(r'(<iframe id="proof" [^>]*srcdoc=")[^"]*', lambda m: m[1] + proof, text)
    assert slots == 1
    return text


if __name__ == "__main__":
    PAGE.write_bytes(draw().encode("utf-8"))
    print(f"Wrote {PAGE.relative_to(ROOT)}")
