"""Verify the README examples, including a clean retest on a temporary copy."""
import csv
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import render_demo
import render_terminal

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "skills/google-search-seo/scripts"


def invoke(script, *args, status=0):
    proc = subprocess.run([sys.executable, str(TOOLS / script), *args],
                          capture_output=True, encoding="utf-8", cwd=ROOT, timeout=30)
    if proc.returncode != status:
        raise SystemExit(f"{script} returned {proc.returncode}, expected {status}. {proc.stderr}")
    return json.loads(proc.stdout)


def audit(target, status):
    return invoke("seo_audit.py", target, "--base-url", "https://example.com/",
                  "--expect-indexable", "pricing/index.html", "--expect-noindex", "preview/index.html",
                  "--summary", status=status)


def check_return_links(site, broken, reported):
    """Remove one language link and expect the warning on the page that still points there."""
    def warnings(matched):
        result = invoke("seo_audit.py", site, "--base-url", "https://example.com/", "--summary")
        assert result["coverage"]["alternate_pages_matched"] == matched
        return result["groups"]

    page = site / broken / "index.html"
    complete = page.read_text(encoding="utf-8")
    link = f'<link rel="alternate" hreflang="{reported}" href="https://example.com/{reported}/">'
    assert complete.count(link) == 1
    assert warnings(matched=4) == []

    page.write_text(complete.replace(link, ""), encoding="utf-8")
    [warning] = warnings(matched=3)
    assert warning["code"] == "HREFLANG_RETURN" and warning["occurrences"] == 1
    assert warning["examples"][0]["file"] == f"{reported}/index.html"
    assert f"{broken}/index.html" in warning["examples"][0]["message"]

    page.write_text(complete, encoding="utf-8")
    assert warnings(matched=4) == []


with tempfile.TemporaryDirectory() as tmp:
    site = Path(tmp) / "site"
    shutil.copytree(ROOT / "examples/site", site)
    before = audit(site, 1)
    assert before["pages_scanned"] == before["pages_found"] == 3
    assert {g["code"] for g in before["groups"]} == {"PUBLIC_NOINDEX", "EXPECTED_NOINDEX"}
    preview = site / "preview/index.html"
    preview_source = preview.read_text(encoding="utf-8")
    tag = '<meta name="robots" content="noindex">'
    preview.write_text(preview_source.replace(tag, ""), encoding="utf-8")
    both_wrong = audit(site, 1)
    assert both_wrong["html_expectations"]["conflicts"] == 2
    assert {"PUBLIC_NOINDEX", "EXPECTED_NOINDEX_MISSING"} <= {g["code"] for g in both_wrong["groups"]}

    file = site / "pricing/index.html"
    file.write_text(file.read_text(encoding="utf-8").replace(tag, ""),
                    encoding="utf-8")
    missing = audit(site, 1)
    assert missing["html_expectations"]["conflicts"] == 1
    assert "EXPECTED_NOINDEX_MISSING" in {g["code"] for g in missing["groups"]}

    preview.write_text(preview_source, encoding="utf-8")
    after = audit(site, 0)
    assert after["html_expectations"] == {"requested": 2, "checked": 2, "conflicts": 0}
    assert [g["code"] for g in after["groups"]] == ["EXPECTED_NOINDEX"]

    paired = Path(tmp) / "language examples"
    shutil.copytree(ROOT / "examples/hreflang", paired)
    check_return_links(paired, broken="en", reported="de")
    check_return_links(paired, broken="de", reported="en")

# The invented site with 24 planted problems and its repaired version.
site_url = "https://example.com/"
planted = json.loads((ROOT / "examples/makeover/problems.json").read_text(encoding="utf-8"))
with tempfile.TemporaryDirectory() as tmp:
    saved = str(Path(tmp) / "before.json")
    review = invoke("site_review.py", "examples/makeover/before", "--base-url", site_url, "--save", saved, "--json")
    repaired = invoke("site_review.py", "examples/makeover/after", "--base-url", site_url, "--compare", saved, "--json")
files_only = invoke("seo_audit.py", "examples/makeover/before", "--base-url", site_url, "--json", "--no-fail")


def seen_by_review(item):
    page = site_url + item["page"]
    if "link_to" in item:
        return any(link["source"] == page and link["target"] == site_url + item["link_to"] for link in review["link_suggestions"])
    return any(found["code"] in item["codes"] and (page in found["where"] or found["code"].startswith("SITEMAP")) for found in review["plan"])


def seen_by_audit(item):
    file = item["page"] + "index.html"
    return any(found["code"] in item.get("codes", []) and (file in found["file"].split(", ") or found["code"].startswith("SITEMAP"))
               for found in files_only["findings"])


assert len(planted) == 24
assert [item["problem"] for item in planted if not seen_by_review(item)] == []
assert sum(map(seen_by_audit, planted)) == 7
assert repaired["plan"] == [] and repaired["link_suggestions"] == [] and repaired["comparison"]["new"] == {}

# The claim check. The draft invents, the checked version does not, and the finished site has a source for every fact.
with tempfile.TemporaryDirectory() as tmp:
    for draft, status in (("examples/claims/draft.md", 1), ("examples/claims/checked.md", 0), ("examples/makeover/after", 0)):
        proof = Path(tmp) / "proof.html"
        found = invoke("claim_check.py", draft, "--source", "examples/makeover/before", "--facts", "examples/makeover/facts.md", "--json", "--proof", str(proof), status=status)
        if status:
            assert (found["unproven"], found["proven"]) == (13, 5)
            assert proof.read_text(encoding="utf-8") == (ROOT / "examples/claims/proof.html").read_text(encoding="utf-8"), "Save the new proof page as examples/claims/proof.html"
        else:
            assert found["findings"] == []

# The guard example. Its saved output is what the README shows as a picture.
guard = [sys.executable, str(TOOLS / "seo_guard.py")]
example = ROOT / "examples/guard"
done = subprocess.run([*guard, "build", "--base-url", site_url, "--against", "seo.lock.json"], capture_output=True, encoding="utf-8",
                      cwd=example, timeout=30, env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
assert done.returncode == 1, done.stderr
assert done.stdout == (example / "output.txt").read_text(encoding="utf-8"), "Save the new output as examples/guard/output.txt"
assert render_demo.draw() == (ROOT / "docs/index.html").read_text(encoding="utf-8"), "Run tools/render_demo.py"
with tempfile.TemporaryDirectory() as tmp:
    fresh = Path(tmp) / "lock.json"
    clean = subprocess.run([*guard, "examples/makeover/after", "--base-url", site_url, "--against", "examples/guard/seo.lock.json", "--save", str(fresh)],
                           capture_output=True, encoding="utf-8", cwd=ROOT, timeout=30)
    assert clean.returncode == 0, clean.stderr
    assert fresh.read_bytes() == (example / "seo.lock.json").read_bytes(), "The saved lock is outdated"

report = invoke("gsc_compare.py", "examples/traffic/before.csv", "examples/traffic/after.csv")
assert report["exported"]["click_change"] == -85 and report["matched"]["click_change"] == 4
translated = invoke("gsc_compare.py", "examples/traffic/before.fr.csv", "examples/traffic/after.csv")
assert {**translated, "tables": report["tables"]} == report
assert report["opposite_click_directions"]
assert report["scope_review"]["interpretation"] == "descriptive_only"
# Keep the tiny browser demo in sync with the actual sample data.
demo = (ROOT / "docs/index.html").read_text(encoding="utf-8")
periods = json.loads(re.search(r"const exportsByPeriod = (.+?);", demo)[1])
assert len(periods) == 2
for name, data in zip(("before", "after"), periods):
    with (ROOT / f"examples/traffic/{name}.csv").open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
        assert len(rows) == len(data)
        assert data == {row["Top queries"]: int(row["Clicks"]) for row in rows}
print("PASS: all examples matched the expected results")
