"""Check links, anchors and quoted numbers in the repository documentation. Runs offline."""
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/google-search-seo"
REPO = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["repository"]
PAGES = "https://paul030508.github.io/google-search-seo/"
# The skill folder has its own link check in validate_skill.py.
SUFFIXES = {".md", ".html", ".yml", ".json"}
errors = []


def tracked():
    names = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT)
    return {name for name in names.decode("utf-8").split("\0") if name and (ROOT / name).is_file()}


def anchors(path):
    """Heading anchors as GitHub builds them, including the suffix for repeated headings."""
    text = re.sub(r"^```.*?^```", "", path.read_text(encoding="utf-8"), flags=re.S | re.M)
    seen, result = {}, set()
    for heading in re.findall(r"^#{1,6} +(.+?) *#*$", text, re.M):
        heading = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)
        slug = re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        result.add(f"{slug}-{count}" if count else slug)
    return result


def check_target(source, href, path, fragment, files):
    """path is relative to the repository root, without a leading slash."""
    path = path.rstrip("/")
    is_folder = any(name.startswith(path + "/") for name in files) or not path
    if path not in files and not is_folder:
        errors.append(f"{source}: missing target {href}")
    elif fragment and not fragment.startswith("L"):
        page = path if path in files else f"{path}/README.md".lstrip("/")
        if page.endswith(".md") and fragment not in anchors(ROOT / page):
            errors.append(f"{source}: missing anchor {href}")


def check_links(files):
    links = 0
    for source in sorted(files):
        if Path(source).suffix not in SUFFIXES or source.startswith(("skills/", "examples/hreflang/", "examples/site/", "examples/guard/build/", "examples/guard/seo.lock.json")):
            continue
        text = (ROOT / source).read_text(encoding="utf-8")
        found = set(re.findall(r"https?://[^\s\"'<>)`]+", text))
        if source.endswith(".md"):
            prose = re.sub(r"^ *```.*?^ *```", "", text, flags=re.S | re.M)
            found |= set(re.findall(r"\]\(([^)\s]+)\)", prose))
        for href in sorted(found):
            links += 1
            parts = urlsplit(href)
            fragment = unquote(parts.fragment)
            if not parts.scheme:
                target = (ROOT / source).parent / unquote(parts.path) if parts.path else ROOT / source
                try:
                    path = target.resolve().relative_to(ROOT).as_posix()
                except ValueError:
                    errors.append(f"{source}: link leaves the repository {href}")
                    continue
                check_target(source, href, "" if path == "." else path, fragment, files)
            elif href.split("#")[0].rstrip("/") == REPO:
                check_target(source, href, "README.md", fragment, files)
            elif match := re.match(re.escape(REPO) + r"/(?:blob|tree|raw)/main/([^?#]+)", href):
                check_target(source, href, unquote(match[1]), fragment, files)
            elif match := re.match(r"https://raw\.githubusercontent\.com/Paul030508/google-search-seo/main/([^?#]+)", href):
                check_target(source, href, unquote(match[1]), "", files)
            elif match := re.match(re.escape(REPO) + r"/issues/new\?template=([\w.-]+)", href):
                check_target(source, href, ".github/ISSUE_TEMPLATE/" + match[1], "", files)
            elif match := re.match(re.escape(REPO) + r"/actions/workflows/([\w.-]+)", href):
                check_target(source, href, ".github/workflows/" + match[1], "", files)
            elif href.startswith(PAGES):
                check_target(source, href, "docs/" + (parts.path.split("/google-search-seo/")[1] or "index.html"), "", files)
    return links


def check_numbers():
    """Every quoted number must match what the test suite reports right now."""
    run = subprocess.run([sys.executable, str(SKILL / "scripts/validate_skill.py"), "--working-copy"],
                         capture_output=True, encoding="utf-8")
    if run.returncode:
        raise SystemExit(run.stdout + run.stderr)
    cases = re.search(r"(\d+) offline cases", run.stdout)[1]
    codes = re.search(r"All (\d+) finding codes triggered", run.stdout)[1]
    archived = str((SKILL / "references/attribution.md").read_text(encoding="utf-8").count("\n- G"))
    per_tool = dict(re.findall(r"(\w+\.py) (\d+)", run.stdout))
    facts = [  # pattern, expected value, files that must quote it
        (r"(\d+) offline cases", cases, ("docs/testing.md",)),
        (r"(\d+) of (?:\d+) pass", cases, ("README.md",)),
        (r"(?:\d+) of (\d+) pass", cases, ("README.md",)),
        (r"(\d+) finding codes", codes, ("docs/testing.md",)),
        (r"triggered by a test \| (\d+) of \d+ \|", codes, ("README.md",)),
        (r"triggered by a test \| \d+ of (\d+) \|", codes, ("README.md",)),
        (r"(\d+) archived Google", archived, ("README.md", "docs/how-it-works.md")),
        *((rf"`{re.escape(name)}` \| (\d+) \|", count, ("docs/testing.md",)) for name, count in per_tool.items()),
    ]
    for pattern, expected, names in facts:
        for name in names:
            quoted = re.findall(pattern, (ROOT / name).read_text(encoding="utf-8").replace("**", ""))
            if not quoted:
                errors.append(f"{name}: expected to quote {expected} as /{pattern}/")
            errors.extend(f"{name}: quotes {value}, measured {expected} for /{pattern}/"
                          for value in quoted if value != expected)


def check_benchmark():
    """The figures on real sites come from docs/benchmark.json."""
    data = json.loads((ROOT / "docs/benchmark.json").read_text(encoding="utf-8"))

    def total(kind, field):
        return sum(site[field] for case in data[kind].values() for site in case.values())
    pages, blocked = sum(r["pages_before"] for r in data["releases"]), sum(len(r["blocking"]) for r in data["releases"])
    edits = next(iter(data["harmless"].values()))
    expected = {"README.md": [
        f"{pages:,} pages compared | {blocked} pages blocked",
        f"| {len(data['defects'])} kinds of deployment mistakes, built into {3 * data['pages_per_experiment']} pages each | {total('defects', 'found')} of {total('defects', 'pages')} reported",
        f"| {len(data['harmless'])} kinds of harmless edits, {sum(s['pages'] for s in edits.values()):,} pages each | {total('harmless', 'blocked')} pages blocked",
        f"| {len(data['noted'])} kinds of mistakes that also happen on purpose | {total('noted', 'found')} of {total('noted', 'pages')} mentioned, without blocking",
        f"| Every fourth paragraph removed, which it is not built for | {total('not_covered', 'found')} of {total('not_covered', 'pages')} noticed"],
        "docs/testing.md": [f"| {r['before']} → {r['after']} | {r['pages_before']:,} | {len(r['blocking'])} " for r in data["releases"]]}
    text = (ROOT / "docs/testing.md").read_text(encoding="utf-8")
    for kind, start, end in (("defects", "**2. Mistakes", "**3."), ("noted", "**4. Mistakes that only", "**5."), ("not_covered", "**5. Known gap", "**Tried once")):
        rows = [f"{sum(s['found'] for s in case.values())} of {sum(s['pages'] for s in case.values())}" for case in data[kind].values()]
        quoted = re.findall(r"^\| .+? \| (\d+ of \d+) \|$", text.split(start)[1].split(end)[0], re.M)
        if quoted != rows:
            errors.append(f"docs/testing.md: quotes {quoted}, benchmark.json says {rows}")
    for name, lines in expected.items():
        content = (ROOT / name).read_text(encoding="utf-8")
        errors.extend(f"{name}: expected “{line}”" for line in lines if line.rstrip() not in content)


def check_claims():
    """The figures of the claim check come from docs/benchmark-claims.json."""
    data = json.loads((ROOT / "docs/benchmark-claims.json").read_text(encoding="utf-8"))

    def total(case, field):
        return sum(site[field] for site in case.values())
    section = (ROOT / "docs/testing.md").read_text(encoding="utf-8").split("## Claim check on real")[1].split("\n## ")[0]
    rows = [f"{total(case, 'reported')} of {total(case, 'pages')}" for case in data["invented"].values()]
    quoted = re.findall(r"^\| .+? \| (\d+ of \d+) \|$", section, re.M)
    if quoted != rows:
        errors.append(f"docs/testing.md: quotes {quoted}, benchmark-claims.json says {rows}")
    new, advice = data["unseen"]["invented"], data["unseen"]["harmless"]
    texts = data["unseen"]["rewrites"]
    mistakes = f"{sum(total(case, 'reported') for case in data['harmless'].values())} of {sum(total(case, 'pages') for case in data['harmless'].values())}"
    expected = {"docs/testing.md": [f"{texts['facts']} facts checked, {texts['reported']} reported by mistake, {texts['noted']} more listed", f"Another {total(data['invented']['number changed and the sentence cut in half'], 'noted')} of those", f"{mistakes} reported by mistake", *(f"| {item['sentences']} | {item['stopped']} | {item['listed']} | {item['unnoticed']} |" for item in (new, advice))],
                "README.md": [f"{texts['facts']} facts checked, {texts['reported']} reported by mistake", f"{new['sentences']} invented sentences the rules had never met | {new['stopped']} stop the check, {new['listed']} go to a reading list, {new['unnoticed']} pass unnoticed", f"rewritten without changing a fact | {mistakes} reported"],
                "skills/google-search-seo/references/proof.md": [f"{new['sentences']} invented sentences it had never met, {new['stopped']} stopped the check, {new['listed']} went to the reading list and {new['unnoticed']} passed unnoticed"]}
    for name, lines in expected.items():
        content = (ROOT / name).read_text(encoding="utf-8")
        errors.extend(f"{name}: expected “{line}”" for line in lines if line not in content)


def check_action():
    """The version in the action example must be the one being released."""
    version = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
    for name in ("README.md", "skills/google-search-seo/references/guard.md"):
        if re.findall(r"uses: Paul030508/google-search-seo@(\S+)", (ROOT / name).read_text(encoding="utf-8")) != [f"v{version}"]:
            errors.append(f"{name}: the action example should use v{version}")


def check_release_notes():
    version = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
    latest = re.search(r"^## (\S+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)[1]
    if latest != version:
        errors.append(f"CHANGELOG.md starts with {latest}, but the plugin version is {version}")


if __name__ == "__main__":
    checked = check_links(tracked())
    check_numbers()
    check_benchmark()
    check_claims()
    check_action()
    check_release_notes()
    if errors:
        raise SystemExit("DOCUMENTATION CHECK FAILED\n" + "\n".join(errors))
    print(f"PASS: {checked} links and all quoted numbers in the documentation match the repository")
