#!/usr/bin/env python3
"""Validate the google-search-seo skill package integrity."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import xml.etree.ElementTree as ET
from pathlib import Path

from connection_cases import run_connection_cases
from claim_cases import run_claim_cases
from claim_check import KINDS
from growth_cases import run_cases
from check_cases import run_check_cases
from guard_cases import run_guard_cases
from seo_guard import CHECKS
from site_review import RULES

SKILL_ROOT = Path(__file__).resolve().parent.parent
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def frontmatter_errors(text, folder):
    """Validate this package's deliberately small, single-line YAML profile."""
    match = re.match(r"^---\n(.*?)\n---(?:\n|$)", text, re.S)
    if not match:
        return ["Missing or incomplete SKILL.md frontmatter"]
    head = match[1]
    result = []
    if "<" in head or ">" in head:
        result.append("Remove angle brackets from frontmatter")
    name = re.findall(r"^name: +([a-z0-9]+(?:-[a-z0-9]+)*) *$", head, re.M)
    if name != [folder] or folder != "google-search-seo":
        result.append("Skill name must match the google-search-seo directory")
    desc = re.findall(r"^description: +'((?:[^'\n]|'')*)' *$", head, re.M)
    if len(desc) != 1 or not desc[0].strip() or len(desc[0].replace("''", "'")) >= 1024:
        result.append("Use a nonempty single-quoted description shorter than 1024 characters")
    if not re.search(r'^metadata:\n  version: "[0-9]+\.[0-9]+\.[0-9]+" *$', head, re.M):
        result.append("Add a quoted version in metadata")
    if not re.search(r'^  author: "[^"\n]+" *$', head, re.M):
        result.append("Add a quoted author in metadata")
    compat = re.findall(r"^compatibility: +'((?:[^'\n]|'')*)' *$", head, re.M)
    if len(compat) > 1 or any(not v.strip() or len(v.replace("''", "'")) > 500 for v in compat):
        result.append("Optional compatibility must contain 1 to 500 characters")
    license_field = re.findall(r"^license: +'[^'\n]+' *$", head, re.M)
    if len(license_field) > 1 or len(head.splitlines()) != 5 + len(compat) + len(license_field):
        result.append("Unexpected or duplicate frontmatter fields for this release profile")
    if not text[match.end():].strip():
        result.append("Empty skill instructions")
    return result


def finding_codes(source):
    """Collect the finding codes written in the auditor, including the two built from a field name."""
    codes = set(re.findall(r'"([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)"', source))
    if '"DUPLICATE_" + field.upper()' in source:
        codes |= {"DUPLICATE_TITLE", "DUPLICATE_DESCRIPTION"}
    return codes


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--working-copy", action="store_true", help="Ignore OS metadata during development only")
    args = cli.parse_args()
    errors: list[str] = []
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")

    names = {path.name for path in SKILL_ROOT.iterdir()}
    if "SKILL.md" not in names:
        errors.append("Entry file must be named exactly SKILL.md")
    if any(n.lower() == "readme.md" for n in names):
        errors.append("Keep release notes outside the skill directory")

    # Check for OS junk files
    for item in SKILL_ROOT.rglob("*"):
        if item.is_symlink():
            errors.append(f"Unexpected symlink in package: {item.relative_to(SKILL_ROOT)}")
        if not args.working_copy and (item.name in {".DS_Store", "Thumbs.db", "__MACOSX"} or item.name.startswith("._")):
            errors.append(f"Junk file present: {item.relative_to(SKILL_ROOT)}")
    for item in ("SKILL.md", "references/index.md", "resources/head-seo-minimal.html",
                 "resources/jsonld-software.json", "scripts/seo_audit.py", "scripts/inspect_preview.cjs",
                 "scripts/check_updates.py", "scripts/gsc_compare.py", "scripts/site_crawl.py", "scripts/site_review.py",
                 "scripts/gsc_opportunities.py", "scripts/growth_cases.py", "references/evidence.md",
                 "references/connect.md", "scripts/search_console_server.py", "scripts/search_console.py",
                 "scripts/google_client.py", "scripts/measure_effect.py", "scripts/connection_cases.py",
                 "scripts/seo_guard.py", "scripts/log_review.py", "scripts/guard_cases.py", "references/scale.md", "references/guard.md",
                 "scripts/claim_check.py", "scripts/claim_cases.py", "references/proof.md", "scripts/site_checks.py", "scripts/site_patterns.py", "scripts/site_read.py", "scripts/check_cases.py",
                 "scripts/seo_report.py", "scripts/keyword_map.py", "scripts/link_profile.py"):
        if not (SKILL_ROOT / item).is_file():
            errors.append(f"Missing file: {item}")
    if errors:
        print("VALIDATION FAILED")
        print("\n".join(errors))
        return 1

    # Check SKILL.md frontmatter
    skill_md = SKILL_ROOT / "SKILL.md"
    text = skill_md.read_text(encoding="utf-8")
    errors.extend(frontmatter_errors(text, SKILL_ROOT.name))

    # Check all internal relative Markdown links in SKILL.md and references/*.md
    authored_md = [skill_md] + sorted((SKILL_ROOT / "references").glob("*.md"))
    link_count = 0
    graph = {}
    for md in authored_md:
        graph[md] = set()
        content = md.read_text(encoding="utf-8")
        for m in LINK_RE.finditer(content):
            href = m.group(1).strip()
            if href.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target_part = href.split("#", 1)[0]
            resolved = (md.parent / target_part).resolve()
            graph[md].add(resolved)
            link_count += 1
            if not resolved.is_relative_to(SKILL_ROOT) or not resolved.is_file():
                errors.append(f"Broken link in {md.relative_to(SKILL_ROOT)}: {href}")

    reached, pending = set(), [skill_md]
    while pending:
        item = pending.pop()
        if item not in reached:
            reached.add(item)
            pending.extend(graph.get(item, set()))
    for item in SKILL_ROOT.rglob("*"):
        if item.suffix in {".md", ".py", ".cjs", ".json", ".html", ".xml", ".txt"} and item not in reached:
            errors.append(f"Unreachable asset, guide or tool: {item.relative_to(SKILL_ROOT)}")

    # Validate JSON and XML templates in resources/
    for jf in sorted((SKILL_ROOT / "resources").glob("*.json")):
        try:
            json.loads(jf.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON template {jf.name}: {exc}")
    for xf in sorted((SKILL_ROOT / "resources").glob("*.xml")):
        try:
            ET.parse(xf)
        except ET.ParseError as exc:
            errors.append(f"Invalid XML template {xf.name}: {exc}")

    sources = sorted((SKILL_ROOT / "references/sources").glob("G*.md"))
    attribution = (SKILL_ROOT / "references/attribution.md").read_text(encoding="utf-8")
    index = (SKILL_ROOT / "references/index.md").read_text(encoding="utf-8")
    if len(sources) != 173 or len({p.name[:4] for p in sources}) != len(sources):
        errors.append("Unexpected source count or duplicate source IDs")
    source_lines: dict[str, int] = {}
    for source in sources:
        if source.name[:4] < "G184" and f"- {source.name[:4]} · [" not in attribution:
            errors.append(f"Missing attribution for {source.name}")
        if f"(sources/{source.name})" not in index:
            errors.append(f"Unmapped source {source.name}")
        raw_src = source.read_bytes().decode("utf-8")
        if "\r" in raw_src:
            errors.append(f"CRLF line endings in {source.name}")
        source_lines[source.name[:4]] = len(raw_src.splitlines())

    # Verify LF line endings and in-range Gnnn Lx-y line citations across authored docs
    cite_re = re.compile(r"(G\d{3})\s+L(\d+)(?:[–-](\d+))?")
    citations = 0
    for md in authored_md:
        raw_md = md.read_bytes().decode("utf-8")
        if "\r" in raw_md:
            errors.append(f"CRLF line endings in {md.relative_to(SKILL_ROOT)}")
        for cm in cite_re.finditer(raw_md):
            gid, start, end = cm.group(1), int(cm.group(2)), int(cm.group(3) or cm.group(2))
            citations += 1
            limit = source_lines.get(gid, 0)
            target = re.match(r"[^\]\n]*\]\((?:references/)?sources/(G\d{3})-", raw_md[cm.end():])
            if target and target[1] != gid:
                errors.append(f"{gid} points to {target[1]} in {md.relative_to(SKILL_ROOT)}")
            if start < 1 or end > limit or start > end:
                errors.append(f"Out-of-range citation {gid} L{start}-{end} (max {limit}) in {md.relative_to(SKILL_ROOT)}")

    if errors:
        print("VALIDATION FAILED")
        print("\n".join(errors))
        return 1

    audit = SKILL_ROOT / "scripts/seo_audit.py"
    base = "https://example.com/"
    namespace = "http://www.sitemaps.org/schemas/sitemap/0.9"
    page = (SKILL_ROOT / "resources/head-seo-minimal.html").read_text(encoding="utf-8")
    tests = 0
    tally = Counter()  # Offline cases per script, printed so documentation can quote them.
    triggered = set()  # Finding codes the auditor actually reported during the run.

    # Page cases use separate folders and processes, so a few can run side by side.
    pool = ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 1))
    pending_cases = []

    def case(*args, **kwargs):
        nonlocal tests
        tests += 1
        tally["seo_audit.py"] += 1
        pending_cases.append(pool.submit(run_case, *args, **kwargs))

    def run_case(name, files, status, required=(), absent=(), options=(), expected_pages=None, clean=False,
                 located=None, levels=None, coverage=None, io_encoding="utf-8"):
        with tempfile.TemporaryDirectory() as td:
            for path, data in files.items():
                target = Path(td, path)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(data, encoding="utf-8")
            cmd = [sys.executable, str(audit), td, "--json", *options]
            env = dict(os.environ, PYTHONIOENCODING=io_encoding)
            res = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=20, env=env)
            try:
                payload = json.loads(res.stdout)
                codes = {f["code"] for f in payload["findings"]}
                triggered.update(codes)
                for code, filename in (located or {}).items():
                    if not any(f["code"] == code and f["file"] == filename for f in payload["findings"]):
                        errors.append(f"{name} missing {code} at {filename}")
                for code, severity in (levels or {}).items():
                    if not any(f["code"] == code and f["severity"] == severity for f in payload["findings"]):
                        errors.append(f"{name} expected {severity} for {code}")
                for field, value in (coverage or {}).items():
                    if payload["coverage"].get(field) != value:
                        errors.append(f"{name} expected {field}={value}, observed {payload['coverage']}")
                if (res.returncode != status or set(required) - codes or set(absent) & codes
                        or (clean and codes)
                        or (expected_pages is not None and payload["pages_scanned"] != expected_pages)):
                    errors.append(f"{name} returned {res.returncode} with {codes} on {payload['pages_scanned']} pages")
            except (ValueError, KeyError, TypeError):
                errors.append(f"{name} invalid audit response {res.stderr[-250:]}")

    case("documented invocation", {"index.html": page, "robots.txt": "User-agent: *\nAllow: /"},
         0, options=["--base-url", base], expected_pages=1, clean=True)
    bad = ("<html><head><img src='x.png'><link rel='canonical' href='/bad'></head>"
           "<body><p>+5 min&lt;i&gt; Fahrt&lt;/i&gt;</p><img src=''><a href=''></a><button></button>"
           "<script type='application/ld+json'>{bad json</script></body></html>")
    case("bad markup", {"bad.html": bad, "robots.txt": "User-agent: *\nNoindex: /secret/\n"}, 1,
         ["INVALID_HEAD_ELEMENT", "MISSING_TITLE", "RELATIVE_CANONICAL", "EMPTY_IMG_SRC",
          "RAW_HTML_IN_TEXT", "INVALID_JSONLD", "UNSUPPORTED_ROBOTS_NOINDEX"])
    case("no output", {"node_modules/dummy.html": page}, 2, ["NO_HTML"], options=["--no-fail"], expected_pages=0)
    case("no-fail", {"index.html": bad}, 0, ["INVALID_JSONLD"], options=["--no-fail"])
    case("relative", {"index.html": page.replace("https://example.com/sample-page/", "/")}, 0, ["RELATIVE_CANONICAL"])
    case("bad type", {"index.html": '<script type="application/ld+json">{"@type":42}</script>'}, 1, ["JSONLD_INVALID_TYPE"])
    case("linked graph", {"index.html": '<script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@id":"#a"},{"@type":"SoftwareApplication","name":"A","offers":{"price":0}}]}</script>'},
         0, ["SOFTWARE_REVIEW"], ["JSONLD_NO_TYPE", "SOFTWARE_FIELDS"])
    case("retired display", {"index.html": '<script type="application/ld+json">{"@type":"FAQPage"}</script>'},
         0, ["FAQ_RETIRED"], ["FAQPAGE_EMPTY"])
    case("external and base", {"index.html": '<head><base href="/de/"></head><a href="//other.org/x">X</a><a href="gr%C3%BCn/">Y</a>',
         "de/grün/index.html": page}, 0, absent=["BROKEN_LOCAL_LINK"], expected_pages=2)
    case("same origin", {"index.html": '<a href="https://example.com/fehlt">X</a>'},
         0, ["BROKEN_LOCAL_LINK"], options=["--base-url", base])
    case("prefix", {"index.html": '<a href="/blog/post">Y</a>', "post.html": page},
         0, ["SUBPATH_BUILD"], ["BROKEN_LOCAL_LINK"], ["--base-url", base + "blog"])
    sitemap = f'<urlset xmlns="{namespace}" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1"><url><loc>{base}</loc><image:image><image:loc>img.png</image:loc></image:image></url></urlset>'
    case("excluded sitemap entry", {"index.html": '<body><meta name="robots" content="NONE"></body>', "sitemap.xml": sitemap},
         0, ["NOINDEX_PRESENT", "SITEMAP_NOINDEX", "ROBOTS_IN_BODY"], ["SITEMAP_RELATIVE_LOC"], ["--base-url", base])
    case("news scope", {"index.html": '<meta name="googlebot-news" content="noindex">', "sitemap.xml": sitemap},
         0, ["NOINDEX_PRESENT"], ["SITEMAP_NOINDEX"], ["--base-url", base])
    case("image robots", {"index.html": '<meta name="robots" content="max-image-preview: none">'}, 0, absent=["NOINDEX_PRESENT"])
    case("sitemap index", {"index.html": page, "sitemap.xml": f'<sitemapindex xmlns="{namespace}"><sitemap><loc>{base}catalog.xml</loc></sitemap></sitemapindex>'},
         0, ["SITEMAP_INDEX"], ["SITEMAP_EMPTY"])
    case("bad sitemap", {"index.html": page, "sitemap.xml": "<urlset><url/></urlset>"}, 1, ["SITEMAP_LOC"])
    case("duplicate content", {"a.html": page, "b.html": page}, 0, ["DUPLICATE_TITLE", "DUPLICATE_DESCRIPTION"])
    case("malformed canonical", {"index.html": '<link rel="canonical" href="http://[">'}, 1, ["INVALID_CANONICAL"])
    case("inert markup", {"index.html": '<template><meta name="robots" content="noindex"></template><body><code>&lt;b&gt;</code></body>'},
         0, absent=["NOINDEX_PRESENT", "RAW_HTML_IN_TEXT"])
    sw_tpl = (SKILL_ROOT / "resources/jsonld-software.json").read_text(encoding="utf-8")
    case("unfilled placeholder", {"index.html": f'<head><title>App</title><script type="application/ld+json">{sw_tpl}</script></head>'},
         1, ["TEMPLATE_PLACEHOLDER"])
    # Relationship tests include both healthy and intentionally incomplete builds.
    origin = ["--base-url", base]
    root_html = page.replace("https://example.com/sample-page/", base)
    new = page.replace("sample-page/", "neu/")
    old = new.replace("Specific page title", "Altes Produkt")
    blocked = new.replace("</head>", '<meta name="googlebot" content="noindex"></head>')
    case("excluded canonical destination", {"index.html": old, "neu/index.html": blocked},
         0, ["CANONICAL_NOINDEX"], options=origin, located={"CANONICAL_NOINDEX": "index.html"})
    case("different sitemap canonical", {"index.html": old, "sitemap.xml": sitemap}, 0,
         ["SITEMAP_CANONICAL"], options=origin,
         located={"SITEMAP_CANONICAL": "sitemap.xml"}, coverage={"sitemap_pages_matched": 1})
    case("matched sitemap canonical", {"index.html": root_html.replace("https://example.com/", "https://EXAMPLE.com:443/"),
         "sitemap.xml": sitemap}, 0, absent=["SITEMAP_CANONICAL", "CANONICAL_OTHER_ORIGIN"],
         options=origin, coverage={"sitemap_pages_matched": 1, "canonical_pages_matched": 1})
    case("base element", {"index.html": root_html.replace('<link rel="canonical" href="https://example.com/"',
         '<base href="/neu/"><link rel="canonical" href="./"'), "neu/index.html": blocked},
         0, ["CANONICAL_NOINDEX", "RELATIVE_CANONICAL"], options=origin)
    case("unknown deployment", {"index.html": old, "sitemap.xml": sitemap, "neu/index.html": blocked},
         0, absent=["SITEMAP_CANONICAL", "CANONICAL_NOINDEX"], coverage={"sitemap_pages_matched": 0})
    case("other origin", {"index.html": page.replace(base, "https://staging.example/")},
         0, ["CANONICAL_OTHER_ORIGIN"], options=origin, levels={"CANONICAL_OTHER_ORIGIN": "INFO"})
    case("ambiguous route", {"index.html": old.replace("neu/", "neu"), "neu/index.html": new, "neu.html": blocked},
         0, absent=["CANONICAL_NOINDEX"], options=origin, coverage={"canonical_pages_matched": 2})
    case("query-specific page", {"index.html": old.replace("neu/", "neu/?ref=2"), "neu/index.html": blocked},
         0, absent=["CANONICAL_NOINDEX"], options=origin)

    de = '<link rel="alternate" hreflang="de" href="https://example.com/de/">'
    en = '<link rel="alternate" hreflang="en" href="https://example.com/en/">'
    pair = {"de/index.html": de + en, "en/index.html": en + de}
    case("paired alternates", pair, 0, absent=["HREFLANG_SELF", "HREFLANG_RETURN", "HREFLANG_CONFLICT"],
         options=origin, coverage={"alternate_pages_matched": 4})
    case("one way alternate", {**pair, "en/index.html": en}, 0, ["HREFLANG_RETURN"],
         ["HREFLANG_SELF"], origin, located={"HREFLANG_RETURN": "de/index.html"})
    case("alternate missing self", {**pair, "en/index.html": de}, 0, ["HREFLANG_SELF"],
         ["HREFLANG_RETURN"], origin, located={"HREFLANG_SELF": "en/index.html"})
    case("alternate on another domain", {"de/index.html": de + en.replace("example.com", "example.org")},
         0, absent=["HREFLANG_RETURN", "HREFLANG_SELF"], options=origin,
         coverage={"alternate_urls": 2, "alternate_pages_matched": 1})
    case("invalid and conflicting alternates", {"de/index.html": de + en.replace('"en"', '"de"') + en.replace(base, "/")},
         0, ["HREFLANG_CONFLICT", "HREFLANG_INVALID"], options=origin)
    case("body alternate", {"index.html": "<body>" + en + "</body>"}, 0, ["HREFLANG_IN_BODY"], options=origin)
    case("separate rules", {"index.html": '<meta name="robots" content="all"><meta name="googlebot" content="none">'},
         0, ["CONFLICTING_ROBOTS", "NOINDEX_PRESENT"])
    case("news-only rule", {"index.html": '<meta name="robots" content="all"><meta name="googlebot-news" content="none">'},
         0, ["NOINDEX_PRESENT"], ["CONFLICTING_ROBOTS"])
    case("escaped visible", {"index.html": '<body><p>+5 min&lt;i&gt; Fahrt&lt;/i&gt;</p></body>'},
         0, ["RAW_HTML_IN_TEXT"], levels={"RAW_HTML_IN_TEXT": "WARN"})
    case("escaped hidden", {"index.html": '<body><div hidden><div>&lt;i&gt;</div>&lt;b&gt;</div></body>'},
         0, absent=["RAW_HTML_IN_TEXT"])
    case("editor value", {"index.html": '<textarea><meta name="robots" content="noindex"></textarea>'},
         0, absent=["ROBOTS_IN_BODY", "NOINDEX_PRESENT"])
    case("JSON-LD media parameters", {"index.html": '<script type="application/ld+json; charset=UTF-8">{bad}</script>'},
         1, ["INVALID_JSONLD"])
    case("Unicode in a legacy pipe", {"日本/index.html": '<a href="/日本/fehlt">Test</a>'},
         0, ["BROKEN_LOCAL_LINK"], located={"BROKEN_LOCAL_LINK": "日本/index.html"}, io_encoding="cp1252")
    case("malformed hreflang syntax", {"index.html": '<head><link rel="alternate" hreflang="de_DE" href="https://example.com/de/"><link rel="alternate" hreflang="x-default" href="https://example.com/"></head>'},
         0, ["HREFLANG_INVALID"], options=origin)
    case("hreflang fragment", {"index.html": '<head><link rel="alternate" hreflang="de" href="https://example.com/de/#top"></head>'},
         0, ["HREFLANG_INVALID"], options=origin)
    case("unclosed nested hidden", {"index.html": '<body><div hidden><section hidden>ok</div><p>+5 min&lt;i&gt; Fahrt&lt;/i&gt;</p></body>'},
         0, ["RAW_HTML_IN_TEXT"], levels={"RAW_HTML_IN_TEXT": "WARN"})
    case("nested hidden same tag", {"index.html": '<body><div hidden><span hidden><div>inner</div></span>&lt;b&gt;</div></body>'},
         0, absent=["RAW_HTML_IN_TEXT"])
    case("orphan robots rule", {"index.html": page, "robots.txt": "Disallow: /admin/\nUser-agent: *\nAllow: /\n"},
         0, ["ROBOTS_ORPHAN_RULE"], located={"ROBOTS_ORPHAN_RULE": "robots.txt"})
    case("empty robots agent", {"index.html": page, "robots.txt": "User-agent:\nDisallow: /admin/\n"},
         0, ["ROBOTS_EMPTY_AGENT", "ROBOTS_ORPHAN_RULE"], located={"ROBOTS_EMPTY_AGENT": "robots.txt"})
    robots_tpl = (SKILL_ROOT / "resources/robots.txt").read_text(encoding="utf-8")
    sitemap_tpl = (SKILL_ROOT / "resources/sitemap.xml").read_text(encoding="utf-8")
    org_tpl = (SKILL_ROOT / "resources/jsonld-organization.json").read_text(encoding="utf-8")
    bc_tpl = (SKILL_ROOT / "resources/jsonld-breadcrumb.json").read_text(encoding="utf-8")
    lb_tpl = (SKILL_ROOT / "resources/jsonld-localbusiness.json").read_text(encoding="utf-8")
    bundled_head = (
        f'<script type="application/ld+json">{org_tpl}</script>'
        f'<script type="application/ld+json">{bc_tpl}</script>'
        f'<script type="application/ld+json">{lb_tpl}</script></head>'
    )
    case("bundled templates clean", {
        "index.html": root_html.replace("</head>", bundled_head).replace("</main>", '<a href="/pricing/">Pricing</a></main>'),
        "pricing/index.html": page.replace("sample-page/", "pricing/").replace("Specific page title", "Pricing").replace("A unique", "A clear"),
        "robots.txt": robots_tpl,
        "sitemap.xml": sitemap_tpl,
    }, 0, options=origin, expected_pages=2, clean=True)
    for label in ("es-419", "en-UK", "de-EU", "zz-ZZ", "eng"):
        case("unsupported locale " + label, {"index.html": en.replace('"en"', f'"{label}"')},
             0, ["HREFLANG_INVALID"])
    for label in ("zh-Hans-US", "zh-Hant", "en-GB", "x-default", "de", "uk"):
        case("supported locale " + label, {"index.html": en.replace('"en"', f'"{label}"')},
             0, absent=["HREFLANG_INVALID"])

    def robots_case(name, robots, path, blocked):
        case(name, {"index.html": root_html, "robots.txt": robots,
                    "sitemap.xml": sitemap.replace("<loc>" + base, "<loc>" + base + path)},
             0, ["SITEMAP_ROBOTS"] if blocked else [], [] if blocked else ["SITEMAP_ROBOTS"], origin)

    robots_case("blocked root", "User-agent: *\nDisallow: /", "", True)
    robots_case("agent over wildcard", "User-agent: *\nDisallow: /\nUser-agent: Googlebot\nAllow: /", "de/", False)
    robots_case("other crawler", "User-agent: Googlebot-News\nDisallow: /", "story", False)
    robots_case("merged groups", "User-agent: Googlebot\nAllow: /\nUser-agent: GOOGLEBOT\nDisallow: /de/", "de/shop", True)
    robots_case("adjacent groups", "User-agent: googlebot\nSitemap: https://example.com/sitemap.xml\nUser-agent: news\nDisallow: /", "de/", True)
    robots_case("tie", "User-agent: *\nAllow: /de/\nDisallow: /de/", "de/shop", False)
    robots_case("longer path", "User-agent: *\nDisallow: /\nAllow: /de/", "de/shop", False)
    robots_case("case sensitive", "User-agent: *\nDisallow: /shop/", "Shop/a", False)
    robots_case("extension anchor", "User-agent: *\nDisallow: /*.php$", "a.php", True)
    robots_case("anchor with query", "User-agent: *\nDisallow: /*.php$", "a.php?v=1", False)
    robots_case("UTF8 path", "User-agent: *\nDisallow: /grün/", "gr%C3%BCn/1", True)
    robots_case("empty directive", "User-agent: *\nDisallow:", "admin/", False)
    robots_case("empty googlebot overrides wildcard", "User-agent: *\nDisallow: /\nUser-agent: Googlebot\nDisallow:", "de/", False)
    case("lowercase sitemap doctype", {"index.html": root_html, "sitemap.xml": "<!doctype urlset><urlset/>"},
         2, ["SITEMAP_DTD"], options=origin)

    # Silent failures that once produced a clean report. Each check has a healthy counterpart.
    shell = root_html.split("<body>")[0] + '<body><noscript>Bitte aktivieren Sie JavaScript in Ihrem Browser, um fortzufahren.</noscript><div id="root"></div><script src="/app.js"></script></body></html>'
    case("empty app shell", {"index.html": shell, "app.js": "", "neu/index.html": new}, 0,
         ["EMPTY_INITIAL_HTML"], ["NO_INCOMING_LINK"], origin, located={"EMPTY_INITIAL_HTML": "index.html"})
    case("rendered text is no shell", {"index.html": shell.replace('id="root">', 'id="root">' + "Leistungen und Preise. " * 5)},
         0, absent=["EMPTY_INITIAL_HTML"], options=origin)
    case("short page with heading is no shell", {"index.html": shell.replace('id="root">', 'id="root"><h1>Kontakt</h1>')},
         0, absent=["EMPTY_INITIAL_HTML"], options=origin)

    def titled(name, canonical="", heading=None):
        return (f'<title>{name}</title><link rel="canonical" href="{base}{canonical}"><body><h1>{heading or name}</h1>'
                '<a href="/">Start</a><a href="/a/">A</a><a href="/b/#x">B</a></body>')
    trio = {"index.html": titled("Start"), "a/index.html": titled("A"), "b/index.html": titled("B")}
    case("distinct pages share home canonical", trio, 0, ["CANONICAL_SHARED"], ["NO_INCOMING_LINK"], origin)
    case("self canonicals", {**trio, "a/index.html": titled("A", "a/"), "b/index.html": titled("B", "b/")},
         0, absent=["CANONICAL_SHARED", "NO_INCOMING_LINK"], options=origin)
    case("variants share a heading", {"index.html": titled("Mantel"), "a/index.html": titled("Mantel rot", "", "Mantel"),
         "b/index.html": titled("Mantel blau", "", "Mantel")}, 0, absent=["CANONICAL_SHARED"], options=origin)
    lonely = {**trio, "c/index.html": titled("C", "c/"), "404.html": titled("Fehler", "404"),
              "d/index.html": titled("D", "d/") + '<meta name="robots" content="noindex">'}
    case("unlinked public page", lonely, 0, ["NO_INCOMING_LINK"], options=origin,
         located={"NO_INCOMING_LINK": "c/index.html"}, levels={"NO_INCOMING_LINK": "INFO"})
    case("links need a deployment URL", lonely, 0, absent=["NO_INCOMING_LINK"])
    case("script-only links", {"index.html": '<body><a onclick="go()">Shop</a><a href="javascript:go()">X</a></body>'},
         0, ["UNCRAWLABLE_LINK"])
    case("anchor targets and buttons", {"index.html": '<body><a name="top"></a><a href="#top">Hoch</a><button onclick="go()">Los</button></body>'},
         0, absent=["UNCRAWLABLE_LINK"])
    case("snippet block and refresh", {"index.html": '<head><meta name="robots" content="max-snippet: 0"><meta http-equiv="Refresh" content="0; URL=/neu/"></head>'},
         0, ["SNIPPET_BLOCKED", "META_REFRESH"])
    case("generous snippet and timed reload", {"index.html": '<head><meta name="robots" content="max-snippet:-1"><meta http-equiv="refresh" content="300"><noscript><meta http-equiv="refresh" content="0;url=/nojs"></noscript></head>'},
         0, absent=["SNIPPET_BLOCKED", "META_REFRESH"])

    def markup_case(name, node, required=(), absent=()):
        body = json.dumps({"@context": "https://schema.org", **node}, ensure_ascii=False)
        case(name, {"index.html": f'<script type="application/ld+json">{body}</script>'}, 0, required, absent)
    feature_codes = ["PRODUCT_FIELDS", "OFFER_PRICE", "OFFER_PRICE_FORMAT", "OFFER_CURRENCY", "OFFER_EXPIRED",
                     "RATING_FIELDS", "FEATURE_FIELDS", "JOB_EXPIRED", "SELF_SERVING_RATING", "LOCALBUSINESS_FIELDS"]
    offer = {"@type": "Offer", "price": "49.99", "priceCurrency": "EUR", "priceValidUntil": "2999-12-31"}
    rating = {"@type": "AggregateRating", "ratingValue": 4.5, "reviewCount": 12}
    markup_case("complete product", {"@type": "Product", "name": "Schuh", "offers": [offer], "aggregateRating": rating}, absent=feature_codes)
    markup_case("nested price specification", {"@type": "Product", "name": "Schuh", "offers": {"@type": "Offer",
                "priceSpecification": {"price": 9, "priceCurrency": "EUR"}}}, absent=feature_codes)
    markup_case("aggregate offer", {"@type": "Product", "name": "Schuh", "offers": {"@type": "AggregateOffer",
                "lowPrice": 9.5, "priceCurrency": "EUR"}}, absent=feature_codes)
    markup_case("offer by reference", {"@type": "Product", "name": "Schuh", "offers": {"@id": "#offer"}}, absent=feature_codes)
    markup_case("typed reference", {"@graph": [{"@type": "Product", "@id": "#p"}, {"@type": "Restaurant", "@id": "#r"}]}, absent=feature_codes)
    markup_case("variant on another page", {"@type": "Product", "isVariantOf": {"@id": "#g"}, "url": "https://example.com/m"}, absent=feature_codes)
    markup_case("incomplete variant", {"@type": "Product", "isVariantOf": {"@id": "#g"}, "color": "blau"}, ["PRODUCT_FIELDS"])
    markup_case("localized price", {"@type": "Product", "name": "Schuh", "offers": {"@type": "Offer", "price": "49,99 €",
                "priceValidUntil": "2020-01-01"}}, ["OFFER_PRICE_FORMAT", "OFFER_CURRENCY", "OFFER_EXPIRED"])
    markup_case("empty product and rating", {"@graph": [{"@type": "Product", "name": "A"},
                {"@type": "Product", "name": "B", "offers": {"@type": "Offer", "url": "/b"}, "aggregateRating": {"ratingValue": 5}}]},
                ["PRODUCT_FIELDS", "OFFER_PRICE", "RATING_FIELDS"])
    markup_case("business subtype with own stars", {"@type": "Restaurant", "name": "X", "aggregateRating": rating},
                ["LOCALBUSINESS_FIELDS", "SELF_SERVING_RATING"])
    markup_case("incomplete video", {"@type": "VideoObject", "name": "X"}, ["FEATURE_FIELDS"])
    markup_case("complete event", {"@type": "MusicEvent", "name": "X", "startDate": "2027-01-01",
                "location": {"@type": "Place", "address": "Weg 1, Coburg"}, "offers": {"@type": "Offer", "url": "/tickets"}}, absent=feature_codes)
    job = {"@type": "JobPosting", "title": "Technik", "description": "<p>Text</p>", "datePosted": "2026-12-01",
           "hiringOrganization": {"@type": "Organization", "name": "X"}}
    markup_case("remote job", {**job, "jobLocationType": "TELECOMMUTE", "applicantLocationRequirements": {"@type": "Country", "name": "DE"}},
                absent=feature_codes)
    markup_case("expired job without place", {**job, "validThrough": "2020-01-01"}, ["FEATURE_FIELDS", "JOB_EXPIRED"])
    markup_case("web application", {"@type": "WebApplication", "name": "X"}, ["SOFTWARE_FIELDS", "SOFTWARE_REVIEW"])
    product_tpl = (SKILL_ROOT / "resources/jsonld-product.json").read_text(encoding="utf-8")
    case("unfilled product template", {"index.html": f'<script type="application/ld+json">{product_tpl}</script>'},
         1, ["TEMPLATE_PLACEHOLDER"], ["PRODUCT_FIELDS", "OFFER_CURRENCY"])

    # Keep data scripts distinct from JavaScript and inline objects distinct from references.
    for mime in ("application/json", "importmap", "text/plain", "speculationrules"):
        case("inert " + mime, {"index.html": f'<body>OK<script type="{mime}">{{}}</script></body>'},
             0, absent=["EMPTY_INITIAL_HTML"])
    case("module with fallback heading", {"index.html": '<body><noscript><h1>Enable scripts</h1></noscript>'
         '<script type="module" src="app.js"></script></body>'}, 0, ["EMPTY_INITIAL_HTML"])
    case("legacy HTML extension", {"index.htm": titled("Start"), "shop/index.htm": titled("Shop", "shop/")},
         0, ["NO_INCOMING_LINK"], options=origin, located={"NO_INCOMING_LINK": "shop/index.htm"})
    linked = {"@type": "Product", "name": "Pen", "offers": {"@type": "Offer", "@id": "#sale"},
              "aggregateRating": {"@type": "AggregateRating", "@id": "#rating"}}
    markup_case("typed graph references", {"@graph": [linked, {**offer, "@id": "#sale"},
                {**rating, "@id": "#rating"}]}, absent=["OFFER_PRICE", "RATING_FIELDS", "PRODUCT_FIELDS"])
    markup_case("empty offer list item", {**linked, "offers": [{}], "aggregateRating": []}, ["PRODUCT_FIELDS"])
    markup_case("currency symbol", {**linked, "offers": {**offer, "priceCurrency": "€"}}, ["OFFER_CURRENCY_FORMAT"])
    markup_case("valid ISO shape", {**linked, "offers": offer}, absent=["OFFER_CURRENCY_FORMAT", "OFFER_CURRENCY"])
    markup_case("bad date suffix", {**linked, "offers": {**offer, "priceValidUntil": "2020-01-01oops"}},
                absent=["OFFER_EXPIRED"])
    markup_case("past timestamp", {**job, "validThrough": "2020-01-01T22:30:00Z"}, ["JOB_EXPIRED"])

    # Different page roles deliberately use the same filename and source.
    noindex = '<meta name="robots" content="noindex">'
    expected = ["--expect-noindex", "404.html"]
    public = ["--expect-indexable", "404.html"]
    case("unknown intent groups dependent metadata", {"404.html": noindex}, 0, ["NOINDEX_PRESENT"],
         ["MISSING_CANONICAL", "MISSING_DESCRIPTION", "EXPECTED_NOINDEX"])
    case("confirmed HTML exclusion", {"404.html": noindex}, 0, ["EXPECTED_NOINDEX"],
         ["NOINDEX_PRESENT", "MISSING_CANONICAL", "MISSING_DESCRIPTION"], expected,
         levels={"EXPECTED_NOINDEX": "INFO"})
    case("filename never decides intent", {"404.html": noindex}, 1, ["PUBLIC_NOINDEX"],
         ["EXPECTED_NOINDEX"], public, levels={"PUBLIC_NOINDEX": "ERROR"})
    case("expected exclusion absent", {"404.html": root_html}, 1, ["EXPECTED_NOINDEX_MISSING"],
         options=expected)
    case("omitted file cannot pass", {"index.html": root_html}, 2, ["INTENT_UNMATCHED"],
         options=[*expected, "--no-fail"])
    case("news is not web exclusion", {"404.html": '<meta name="googlebot-news" content="none">'}, 0,
         ["MISSING_CANONICAL", "MISSING_DESCRIPTION", "NOINDEX_PRESENT"], ["PUBLIC_NOINDEX"], public,
         levels={"NOINDEX_PRESENT":"INFO"})
    case("news cannot satisfy web exclusion", {"404.html": '<meta name="googlebot-news" content="noindex">'}, 1,
         ["EXPECTED_NOINDEX_MISSING"], options=expected)
    case("expected exclusion retains unrelated errors", {"404.html": noindex + bad}, 1,
         ["EXPECTED_NOINDEX", "INVALID_JSONLD"], options=expected)
    case("keep sitemap contradiction", {"index.html": noindex, "sitemap.xml": sitemap}, 0,
         ["EXPECTED_NOINDEX", "SITEMAP_NOINDEX"], options=[*origin,"--expect-noindex","index.html"])
    case("explicit noindex control and public target", {"404.html": noindex, "offers/index.html": noindex},
         1, ["EXPECTED_NOINDEX", "PUBLIC_NOINDEX"], options=[*expected, "--expect-indexable", "offers/index.html"],
         located={"EXPECTED_NOINDEX":"404.html", "PUBLIC_NOINDEX":"offers/index.html"})
    case("missing metadata on indexable page", {"404.html": "<title>Help</title>"}, 0,
         ["MISSING_DESCRIPTION", "MISSING_CANONICAL"], options=public)
    case("multiple web directives collapse", {"404.html": noindex + '<meta name="googlebot" content="none">'},
         0, ["EXPECTED_NOINDEX"], options=expected)
    case("targeting one file never exempts others", {"404.html": noindex, "unrelated/index.html": noindex}, 0,
         ["EXPECTED_NOINDEX", "NOINDEX_PRESENT"], options=expected, located={"NOINDEX_PRESENT":"unrelated/index.html"})

    # Document structure. Every defect below has the clean page above as its healthy counterpart,
    # and "single elements" repeats the checks on a page that uses each element once.
    head = '<html lang="en"><head><meta name="viewport" content="width=device-width">'
    case("bare document", {"index.html": "<p>Text</p>"}, 0,
         ["MISSING_LANG", "MISSING_VIEWPORT", "MISSING_H1", "NO_ROBOTS_TXT"])
    case("repeated elements", {"index.html": head + '<title>A</title><title>B</title>'
         '<meta name="description" content="A"><meta name="description" content="B">'
         '<link rel="canonical" href="https://example.com/"><link rel="canonical" href="https://example.com/b/">'
         '</head><body><h1>A</h1><h1>B</h1></body></html>'}, 0,
         ["MULTIPLE_TITLES", "MULTIPLE_DESCRIPTIONS", "MULTIPLE_CANONICALS", "MULTIPLE_H1"])
    case("single elements", {"index.html": root_html, "robots.txt": "User-agent: *\nAllow: /"}, 0, clean=True,
         options=origin)
    case("canonical fragment", {"index.html": root_html.replace(f'href="{base}"', f'href="{base}#top"')},
         0, ["CANONICAL_FRAGMENT"])
    case("canonical in body", {"index.html": f'<body><link rel="canonical" href="{base}"></body>'},
         1, ["CANONICAL_IN_BODY"])
    case("annotated canonical", {"index.html": f'<head><link rel="canonical" hreflang="en" href="{base}"></head>'},
         0, ["ANNOTATED_CANONICAL"])
    case("unnamed controls", {"index.html": '<body><a href="">X</a><button></button><img src="a.png"></body>'}, 0,
         ["EMPTY_A_HREF", "EMPTY_BUTTON", "MISSING_IMG_ALT"])
    case("named controls", {"index.html": '<body><a href="#x">X</a><button aria-label="Close"></button>'
         '<img src="a.png" alt=""></body>'}, 0, absent=["EMPTY_A_HREF", "EMPTY_BUTTON", "MISSING_IMG_ALT"])
    case("malformed link", {"index.html": '<a href="http://[">X</a>'}, 0, ["INVALID_LINK"])
    case("robots token without effect", {"index.html": '<meta name="robots" content="noarchive">'}, 0,
         ["UNUSED_ROBOTS_TOKEN"], ["NOINDEX_PRESENT"])

    def script(body):
        return f'<body><script type="application/ld+json">{body}</script></body>'
    case("unclosed JSON-LD", {"index.html": '<body><script type="application/ld+json">{"@type":"Thing"}'}, 1,
         ["UNCLOSED_JSONLD"])
    case("scalar JSON-LD without context", {"a.html": script("42"), "b.html": script('{"@type":"Thing"}')}, 0,
         ["JSONLD_NODE", "JSONLD_NO_CONTEXT"], located={"JSONLD_NODE": "a.html", "JSONLD_NO_CONTEXT": "b.html"})
    markup_case("short breadcrumb", {"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "name": "A"}]},
                ["BREADCRUMB_TOO_SHORT"])
    markup_case("breadcrumb without positions", {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "name": "A"}, {"@type": "ListItem", "name": "B"}]}, ["BREADCRUMB_POSITION"])
    markup_case("node without type", {"name": "X"}, ["JSONLD_NO_TYPE"])
    markup_case("complete breadcrumb", {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "A", "item": base},
                {"@type": "ListItem", "position": 2, "name": "B"}]}, absent=["BREADCRUMB_TOO_SHORT", "BREADCRUMB_POSITION"])
    markup_case("additional business type", {"@type": "LocalBusiness", "name": "X", "address": "Main St 1",
                "additionalType": "Bakery"}, ["LOCALBUSINESS_ADDITIONAL_TYPE"])

    # Root files, including the documented size and entry limits.
    case("robots without effect", {"index.html": page, "sitemap.xml": sitemap,
         "robots.txt": "User-agent: *\nCrawl-delay: 5\n"}, 0, ["UNSUPPORTED_CRAWL_DELAY", "NO_SITEMAP_DIRECTIVE"])
    case("relative sitemap directive", {"index.html": page, "robots.txt": "User-agent: *\nSitemap: /sitemap.xml\n"}, 1,
         ["INVALID_SITEMAP_URL"], ["NO_SITEMAP_DIRECTIVE"])
    case("oversized robots", {"index.html": page, "robots.txt": "User-agent: *\n" + "# padding\n" * 52000}, 1,
         ["ROBOTS_TOO_LARGE"])
    case("broken sitemap XML", {"index.html": page, "sitemap.xml": "<urlset>"}, 1, ["SITEMAP_INVALID_XML"])
    case("unexpected sitemap root", {"index.html": page, "sitemap.xml": "<feed/>"}, 1, ["SITEMAP_ROOT"])
    case("sitemap without namespace", {"index.html": page, "sitemap.xml": f"<urlset><url><loc>{base}</loc></url></urlset>"},
         0, ["SITEMAP_NAMESPACE"])
    case("empty sitemap", {"index.html": page, "sitemap.xml": f'<urlset xmlns="{namespace}"/>'}, 0, ["SITEMAP_EMPTY"])
    case("relative sitemap entry", {"index.html": page, "sitemap.xml": f'<urlset xmlns="{namespace}"><url><loc>/a</loc></url></urlset>'},
         1, ["SITEMAP_RELATIVE_LOC"])
    entry = f"<url><loc>{base}</loc></url>"
    case("sitemap entry limit", {"index.html": page, "sitemap.xml": f'<urlset xmlns="{namespace}">{entry * 50001}</urlset>'},
         1, ["SITEMAP_URL_LIMIT"], ["SITEMAP_TOO_LARGE"])
    case("sitemap size limit", {"index.html": page, "sitemap.xml": " " * (50 * 1024 ** 2 + 1)}, 1, ["SITEMAP_TOO_LARGE"])

    # Exercise optional evidence tools offline, without account access or network.
    def evidence_case(name, script, args, expected, check):
        nonlocal tests
        tests += 1
        tally[script] += 1
        cmd = [sys.executable, str(SKILL_ROOT / "scripts" / script)] + [str(a) for a in args]
        run = subprocess.run(cmd, capture_output=True, encoding="utf-8", timeout=20)
        try:
            if script == "seo_audit.py" and run.stdout.startswith("{"):
                report = json.loads(run.stdout)
                triggered.update(f["code"] for f in report.get("findings", report.get("groups", ())))
            if run.returncode != expected or "Traceback" in run.stderr or not check(run):
                errors.append(f"{name} returned {run.returncode}: {run.stderr[-150:]}")
        except (ValueError, KeyError, TypeError, IndexError):
            errors.append(f"{name} failed to return the expected evidence")

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        a, b = tmp / "alt.csv", tmp / "neu.csv"
        header = "Häufigste Seiten;Klicks;Impressionen;CTR;Position\n"
        a.write_text(header + "/a;5;10;50%;4\n/b;5;90;5,56%;2\n/c;90;100;90%;1\n", encoding="utf-8-sig")
        b.write_text("Top pages,Clicks,Impressions\n/a,2,20\n/b,7,80\n/d,15,20\n", encoding="utf-8")
        def weighted(run):
            result = json.loads(run.stdout)
            return (result["matched"]["before"]["ctr_percent"] == 10 and result["matched"]["ctr_points"] == -1
                    and result["matched"]["click_change"] == -1 and result["before_only"] == result["after_only"] == 1
                    and result["losses"][0]["key"] == "/a" and result["gains"][0]["key"] == "/b")
        evidence_case("weighted CTR and unmatched rows", "gsc_compare.py", [a,b], 0, weighted)
        # Match by header, including nested files, and preserve one-sided rows.
        pack_a, pack_b = tmp / "a.zip", tmp / "b.zip"
        def make_export(path, page_table, second=False):
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("source/Seiten.csv", page_table.read_bytes())
                archive.writestr("Queries.csv", "Top queries,Clicks,Impressions\nq,10,20\n")
                archive.writestr("Filters.csv", "Filter,Value\nType,Web\n")
                archive.writestr("__MACOSX/._Seiten.csv", b"\\xff")
                if second:
                    archive.writestr("duplicate.csv", page_table.read_bytes())
        make_export(pack_a, a)
        make_export(pack_b, b)
        pages_arg = [pack_a, pack_b, "--dimension", "page"]
        def split_scope(run):
            report = json.loads(run.stdout)
            return (weighted(run) and report["tables"] == ["source/Seiten.csv"]*2
                    and report["exported"]["click_change"] == -76
                    and report["one_sided"]["before"]["observed"]["clicks"] == 90
                    and report["one_sided"]["after"]["sample"][0]["key"] == "/d"
                    and not report["opposite_click_directions"])
        evidence_case("nested zipped exports", "gsc_compare.py", pages_arg, 0, split_scope)
        evidence_case("dimension selection", "gsc_compare.py", [pack_a, pack_b, "--dimension", "query"],
                      0, lambda r: json.loads(r.stdout)["matched"]["before"]["ctr_percent"] == 50)
        evidence_case("mixed CSV ZIP", "gsc_compare.py", [a,pack_b,"--dimension","page"], 0, weighted)
        evidence_case("ambiguous ZIP", "gsc_compare.py", [pack_a,pack_b], 2, lambda r: "--dimension" in r.stderr)
        evidence_case("missing table", "gsc_compare.py", [pack_a,pack_b,"--dimension","country"], 2,
                      lambda r: "none" in r.stderr)
        evidence_case("wrong CSV dimension", "gsc_compare.py", [a,b,"--dimension","device"], 2,
                      lambda r: "expected device" in r.stderr)
        make_export(pack_b, b, True)
        evidence_case("multiple tables of same type", "gsc_compare.py", pages_arg, 2,
                      lambda r: "page, page" in r.stderr)
        pack_b.write_bytes(b"not a zip")
        evidence_case("broken ZIP", "gsc_compare.py", pages_arg, 2, lambda r: "incomplete ZIP" in r.stderr)
        def filtered(dest, field, value):
            with zipfile.ZipFile(dest, "w") as archive:
                archive.writestr("data.csv", "Top queries,Clicks,Impressions\nq,10,20\n")
                archive.writestr("filters.csv", f"Filter,Wert\n{field},{value}\n")
        filtered(pack_a, "Suchtyp", "Web")
        filtered(pack_b, "Search type", "Image")
        evidence_case("surface conflict", "gsc_compare.py", [pack_a, pack_b], 2,
                      lambda r: "surface" in r.stderr)
        filtered(pack_b, "Search type", "web")
        evidence_case("equivalent filters", "gsc_compare.py", [pack_a, pack_b], 0,
                      lambda r: json.loads(r.stdout)["shared_filter_fields"] == ["surface"])
        filtered(pack_a, "Land", "Deutschland")
        filtered(pack_b, "Country", "Schweiz")
        evidence_case("country conflict", "gsc_compare.py", [pack_a, pack_b], 2,
                      lambda r: "country" in r.stderr)
        filtered(pack_b, "Device", "Mobile")
        evidence_case("incomplete scope", "gsc_compare.py", [pack_a, pack_b], 0,
                      lambda r: json.loads(r.stdout)["unpaired_filter_fields"] == ["country", "device"])
        # The same exported key can describe a different slice of the site.
        def scoped_zip(dest, metadata, clicks, key="Query", header="Filter,Value"):
            with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr("Export/data.csv", f"{key},Clicks,Impressions\nA,{clicks},1000\n")
                z.writestr("Export/filters.csv", f"{header}\n{metadata}\n")
        def scoped_pair(left, right, key="Query"):
            scoped_zip(pack_a, left, 100, key)
            scoped_zip(pack_b, right, 10, key)
        def stopped(run):
            return not run.stdout.strip() and "filter" in run.stderr.lower()
        for label, left, right, key in [
            ("different pages", "Seite,/tea/", "Page,/coffee/", "Query"),
            ("path case matters", "Page,/ABC/", "Seite,/abc/", "Query"),
            ("different queries", "Suchanfrage,rote schuhe", "Query,blaue schuhe", "Page"),
            ("search appearance", "Darstellung in der Suche,Product", "Search appearance,AMP", "Query"),
            ("short surface alias", "Type,Web", "Suchtyp,Bilder", "Query"),
            ("different URL prefixes", "Website,https://a.example/", "Property,https://b.example/", "Query"),
            ("multiple query filters", "Query,tea\nQuery,coffee", "Query,tea", "Page"),
            ("invalid filter width", "Country,FR,IT", "Land,DE", "Page"),
            ("incomplete filter", "Country,", "Country,DE", "Query"),
        ]:
            scoped_pair(left, right, key)
            evidence_case(label, "gsc_compare.py", [pack_a,pack_b], 2, stopped)
        scoped_pair("Type,Web\nSeite,/tea/", "Search type,Web")
        evidence_case("one-sided page filter", "gsc_compare.py", [pack_a,pack_b], 0,
                      lambda r: "unpaired_filters" in json.loads(r.stdout)["scope_review"]["reasons"]
                      and json.loads(r.stdout)["unpaired_filter_fields"] == ["page"])
        scoped_pair("Segment,private-A", "Segment,private-B")
        evidence_case("unknown fields are visible without values", "gsc_compare.py", [pack_a,pack_b], 0,
                      lambda r: "unknown_filters" in json.loads(r.stdout)["scope_review"]["reasons"]
                      and json.loads(r.stdout)["scope_review"]["after"]["unknown_rows"] == 1
                      and "private-" not in r.stdout)
        scoped_pair('Type,Image\nProperty,sc-domain:example.com\nPage,"/a,b/"\nDate,May',
                    'Suchtyp,Bilder\nWebsite,sc-domain:example.com\nSeite,"/a,b/"\nZeitraum,Juni')
        def same_scope(run):
            d = json.loads(run.stdout)
            return (d["shared_filter_fields"] == ["page","property","surface"] and not d["scope_review"]["reasons"]
                    and d["scope_review"]["check_periods"] and d["scope_review"]["before"]["period_label"]
                    and d["scope_review"]["after"]["period_label"] and d["matched"]["click_change"] == -90)
        evidence_case("matching page different periods", "gsc_compare.py", [pack_a,pack_b], 0, same_scope)
        evidence_case("plain CSV stays descriptive", "gsc_compare.py", [a,b], 0,
                      lambda r: "missing_filter_table" in json.loads(r.stdout)["scope_review"]["reasons"]
                      and json.loads(r.stdout)["scope_review"]["interpretation"] == "descriptive_only")
        scoped_zip(pack_a, "Country,DE", 100, header="Filter,Value,Other")
        evidence_case("unknown filter header", "gsc_compare.py", [pack_a,pack_b], 2, stopped)
        b.write_text("Page,Clicks,Impressions\n/a,15,150\n/b,5,50\n", encoding="utf-8")
        evidence_case("opposite click movements", "gsc_compare.py", [a,b], 0,
                      lambda r: json.loads(r.stdout)["opposite_click_directions"] is True)
        a.write_text("Page,Clicks,Impressions\n/a,10,100\n/b,10,100\n", encoding="utf-8")
        b.write_text("Page,Clicks,Impressions\n/a,20,100\n/b,20,100\n", encoding="utf-8")
        evidence_case("alphabetical gains tie-break", "gsc_compare.py", [a, b, "--limit", "1"], 0,
                      lambda r: json.loads(r.stdout)["gains"][0]["key"] == "/a")
        a.write_text(header + "/a;5;10;50%;4\n/b;5;90;5,56%;2\n/c;90;100;90%;1\n", encoding="utf-8-sig")
        b.write_bytes(bytes([255,254,1]))
        evidence_case("invalid encoding", "gsc_compare.py", [a,b], 2, lambda r: "UTF-8" in r.stderr)
        b.write_text("Page,Clicks,Impressions\n/a,0,0\n", encoding="utf-8")
        evidence_case("zero denominator", "gsc_compare.py", [a,b], 0,
                      lambda r: json.loads(r.stdout)["matched"]["ctr_points"] is None)
        for label, content in [
            ("overlap", "Page,Clicks,Impressions\n/a,1,3\n/a,2,7"),
            ("unknown", "Page,Clicks,Impressions\n/a,-,5"),
            ("wrong dimension", "Query,Clicks,Impressions\n/a,1,5"),
            ("no match", "Page,Clicks,Impressions\n/z,1,5"),
            ("no data", "Page,Clicks,Impressions\n"),
            ("extra filter", "Page,Device,Clicks,Impressions\n/a,mobile,1,5"),
        ]:
            b.write_text(content, encoding="utf-8")
            evidence_case(label, "gsc_compare.py", [a,b], 2, lambda r: "error:" in r.stderr)
        # Identical samples with different header languages must compare exactly.
        fr_header = "Requêtes les plus fréquentes;Clics;Impressions;CTR;Position"
        fr_rows = "\nthé;8;80;10%;4,2\ncafé;92;920;10%;2,7\n"
        a.write_text("Top queries,Clicks,Impressions\nthé,8,80\ncafé,92,920\n", encoding="utf-8")
        b.write_text(fr_header + fr_rows, encoding="utf-8-sig")

        def equal_queries(run):
            report = json.loads(run.stdout)
            same = report["matched"]
            return (report["dimension"] == "query" and same["before"] == same["after"]
                    and same["after"]["rows"] == 2 and same["after"]["clicks"] == 100
                    and same["after"]["impressions"] == 1000 and not report["gains"] and not report["losses"])

        evidence_case("French query CSV", "gsc_compare.py", [a,b], 0, equal_queries)
        with zipfile.ZipFile(pack_b, "w") as archive:
            archive.writestr("Requêtes.csv", b.read_bytes())
            archive.writestr("Filtres.csv", "Filtre,Valeur\nPage,/tea/\n")
        evidence_case("French query ZIP", "gsc_compare.py", [a,pack_b,"--dimension","query"], 0,
                      lambda r: equal_queries(r) and json.loads(r.stdout)["unpaired_filter_fields"] == ["page"])
        scoped_zip(pack_a, "Page,/coffee/", 100)
        evidence_case("French query ZIP conflicting page", "gsc_compare.py", [pack_a,pack_b], 2, stopped)
        b.write_text(fr_header.replace("ê", "e\u0302") + fr_rows, encoding="utf-8")
        evidence_case("decomposed French header", "gsc_compare.py", [a,b], 0, equal_queries)
        for label, bad_header, error in (
            ("unknown column", fr_header.replace("CTR", "Inconnu"), "extra columns"),
            ("unknown query header", fr_header.replace("Requêtes les plus fréquentes", "Texte"), "one dimension"),
            ("repeated click count", fr_header.replace("CTR", "Clicks"), "clicks/impressions pair"),
            ("multiple query labels", fr_header.replace("CTR", "Top queries"), "one dimension"),
            ("repeated optional column", fr_header.replace("CTR", "Average position"), "repeated CTR or position"),
        ):
            b.write_text(bad_header + fr_rows, encoding="utf-8")
            evidence_case("French CSV rejects " + label, "gsc_compare.py", [a,b], 2,
                          lambda r, expected=error: not r.stdout.strip() and expected in r.stderr)
        build = tmp / "Website März.zip"

        def website_zip(members):
            with zipfile.ZipFile(build, "w", compression=zipfile.ZIP_DEFLATED) as z:
                for name, body in members.items():
                    z.writestr(name, body)

        def website_case(label, args, status, check):
            evidence_case(label, "seo_audit.py", [build, *origin, *args], status,
                          lambda r: check(json.loads(r.stdout)))

        def rejected(doc):
            return (doc["counts"]["SKIP"] == 1 and not doc["pages_scanned"]
                    and doc["findings"][0]["code"] == "ZIP_INPUT")

        website_zip({"Site/dist/index.html": old, "Site/dist/neu/index.html": blocked,
                     "Site/dist/sitemap.xml": sitemap, "Site/dist/robots.txt": "User-agent: *\nDisallow: /",
                     "Site/dist/node_modules/test.html": bad, "Site/draft.html": bad,
                     "__MACOSX/._index.html": bad})
        website_case("nested website requires root", ["--json"], 2,
                     lambda d: rejected(d) and "--zip-root" in d["findings"][0]["message"])
        select = ["--zip-root", "Site/dist"]
        website_case("website ZIP relationships", [*select, "--json"], 0,
                     lambda d: d["zip_root"] == "Site/dist" and d["pages_scanned"] == d["pages_found"] == 2
                     and d["coverage"]["sitemap_pages_matched"] == 1
                     and {"CANONICAL_NOINDEX", "SITEMAP_CANONICAL", "ROBOTS_ROOT_BLOCKED"}
                     <= {f["code"] for f in d["findings"]})
        website_case("ZIP intent applies relative to selected root", [*select, "--summary", "--expect-indexable",
                     "index.html", "--expect-noindex", "neu/index.html"], 0,
                     lambda d: d["html_expectations"] == {"requested":2,"checked":2,"conflicts":0}
                     and {"EXPECTED_NOINDEX","CANONICAL_NOINDEX"} <= {g["code"] for g in d["groups"]})
        website_case("failed ZIP intent survives no-fail", [*select, "--summary", "--expect-indexable",
                     "neu/index.html", "--no-fail"], 0,
                     lambda d: d["html_expectations"]["conflicts"] == 1 and d["counts"]["ERROR"] == 1)
        evidence_case("conflicting intent", "seo_audit.py", [build,*expected,*public], 2,
                      lambda r: "Conflicting HTML expectations" in r.stderr)
        website_zip({"404.html": noindex + '<meta name="googlebot" content="none">'})
        website_case("single decision keeps the missing fields", ["--json",*expected], 0,
                     lambda d: len([f for f in d["findings"] if f["code"]=="EXPECTED_NOINDEX"
                                   and "canonical, description" in f["message"]]) == 1)
        website_zip({"x/index.html": "<meta name='robots' content='noindex'>", "y/index.html": root_html})
        website_case("matched and unknown expectations", ["--zip-root",".","--summary","--expect-indexable",
                     "x/index.html","--expect-indexable","y/index.html","--expect-noindex","z/index.html"], 2,
                     lambda d: d["html_expectations"] == {"requested":3,"checked":2,"conflicts":1})
        website_zip({"Site/dist/index.html": root_html})
        website_case("unknown deployment folder", ["--zip-root", "dist", "--json"], 2, rejected)
        website_zip({"de/index.html": root_html})
        website_case("keep language prefix", ["--zip-root", ".", "--json"], 0,
                     lambda d: d["zip_root"] == "." and d["coverage"]["canonical_pages_matched"] == 0)
        website_zip({f"seite-{i}.html": bad for i in range(6)})
        def grouped(doc):
            totals = {level: 0 for level in doc["counts"]}
            for group in doc["groups"]:
                totals[group["severity"]] += group["occurrences"]
                if len(group["examples"]) != min(2, group["occurrences"]):
                    return False
            return ("findings" not in doc and totals == doc["counts"] and doc["pages_scanned"] == 6
                    and any(g["code"] == "INVALID_JSONLD" and g["occurrences"] == 6 for g in doc["groups"]))
        website_case("summary preserves errors", ["--summary"], 1, grouped)
        website_case("summary no-fail", ["--summary", "--no-fail"], 0, grouped)
        website_zip({"index.html": root_html, "broken.html": b"\xff"})
        website_case("partial website ZIP", ["--summary", "--no-fail"], 2,
                     lambda d: d["pages_scanned"] == 1 and d["pages_found"] == 2 and d["counts"]["SKIP"] == 1)
        website_zip({"Pages.csv": "Top pages,Clicks,Impressions"})
        website_case("Search Console ZIP is not a build", ["--json"], 2, rejected)
        for unsafe in ("../escape.html", "/root.html", "dir\\escape.html", "C:/file.html"):
            website_zip({"index.html": root_html, unsafe: bad})
            website_case("unsafe ZIP path " + unsafe, ["--json"], 2, rejected)
        symlink = zipfile.ZipInfo("link.html")
        symlink.external_attr = 0o120777 << 16
        website_zip({"index.html": root_html, symlink: "index.html"})
        website_case("linked member", ["--json"], 2, rejected)
        website_zip({"index.html": b"x" * (16 * 1024**2 + 1)})
        website_case("oversized compressed HTML", ["--json"], 2, rejected)
        with zipfile.ZipFile(build, "w", compression=zipfile.ZIP_BZIP2) as z:
            z.writestr("index.html", page)
        website_case("unsupported website compression", ["--summary"], 2,
                     lambda d: d["pages_found"] == 1 and d["counts"]["SKIP"] == 1
                     and any(g["code"] == "READ_ERROR" for g in d["groups"]))
        build.write_bytes(b"not a zip")
        website_case("broken website ZIP", ["--json"], 2, rejected)

        for dest, key in [(a,"search/updates"),(b,"crawling/docs/changelog")]:
            dest.write_text(f"<rss><channel><link>https://developers.google.com/{key}</link>"
                            f"<item><title>Test</title><link>https://developers.google.com/{key}/#may-2026</link>"
                            "<pubDate>Tue, 01 Dec 2026 00:00:00 +0000</pubDate></item>"
                            "</channel></rss>", encoding="utf-8")
        feed_args = ["--files",a,b,"--since","2026-12-01"]
        evidence_case("feed date inclusive and anchor", "check_updates.py", feed_args, 0,
                      lambda r: json.loads(r.stdout)["feeds"]["search"]["notices"][0]["url"].endswith("#may-2026"))
        evidence_case("history gap", "check_updates.py", feed_args[:-1]+["2025-01-01"], 2,
                      lambda r: json.loads(r.stdout)["feeds"]["crawl"]["possible_history_gap"])
        (tmp/"G001.md").write_text("different", encoding="utf-8")
        evidence_case("incomplete archive", "check_updates.py", feed_args + ["--snapshots",tmp], 2,
                      lambda r: json.loads(r.stdout)["comparison"]["changed"] == ["G001"])
        a.write_text(a.read_text(encoding="utf-8").replace("<title>Test</title>",
                     "<title>Generative AI reporting in Search Console</title>"), encoding="utf-8")
        b.write_text(b.read_text(encoding="utf-8").replace("<title>Test</title>",
                     "<title>Handling errors for robots.txt</title>"), encoding="utf-8")
        evidence_case("feed routes across topics", "check_updates.py", feed_args, 0,
                      lambda r: {"G036","G065","G178"} <= set(json.loads(r.stdout)["review"]["candidate_ids"])
                      and json.loads(r.stdout)["review"]["notices"] == 2)
        b.write_text(b.read_text(encoding="utf-8").replace("Handling errors for robots.txt","Unclassified notice"),
                     encoding="utf-8")
        evidence_case("unknown notice remains visible", "check_updates.py", feed_args, 0,
                      lambda r: json.loads(r.stdout)["review"]["unclassified"] == 1
                      and json.loads(r.stdout)["feeds"]["crawl"]["notices"][0]["review_ids"] == [])
        b.write_text(b.read_text(encoding="utf-8").replace("Unclassified notice","AI features and googsrc"),
                     encoding="utf-8")
        evidence_case("analytics and AI references", "check_updates.py", feed_args, 0,
                      lambda r: {"G036","G135"} <= set(json.loads(r.stdout)["feeds"]["crawl"]["notices"][0]["review_ids"]))
        for title, ids in (("Expanded guidance on handling 404 errors", {"G056", "G078"}), ("Added guidance on allowing Google-Agent", {"G062"}),
                           ("Added an FAQ to the spam policy", {"G163"}), ("Removed FAQ rich results", {"G026", "G186"})):
            b.write_text(re.sub(r"<title>.*?</title>", f"<title>{title}</title>", b.read_text(encoding="utf-8")), encoding="utf-8")
            evidence_case("feed route " + title, "check_updates.py", feed_args, 0,
                          lambda r: set(json.loads(r.stdout)["feeds"]["crawl"]["notices"][0]["review_ids"]) == ids)
        evidence_case("reports incomplete feed coverage", "check_updates.py", feed_args[:-1]+["2025-01-01"], 2,
                      lambda r: json.loads(r.stdout)["review"]["incomplete_feeds"])
        for file in (a,b):
            file.write_text(file.read_text(encoding="utf-8").replace("01 Dec 2026", "01 Dec 2000"), encoding="utf-8")
        evidence_case("rolling UTC day", "check_updates.py", [*feed_args[:3],"--days","1"], 0,
                      lambda r: json.loads(r.stdout)["since_inclusive"] == dt.datetime.now(dt.timezone.utc).date().isoformat())
        for days in ("0","3651"):
            evidence_case("invalid lookback " + days, "check_updates.py", [*feed_args[:3],"--days",days], 2,
                          lambda r: "between 1 and 3650" in r.stderr)
        a.write_text("<!doctype rss><rss><channel/></rss>", encoding="utf-8")
        evidence_case("lowercase doctype feed", "check_updates.py", feed_args, 2,
                      lambda r: "unavailable" in json.loads(r.stdout)["feeds"]["search"])
        a.write_text("not XML", encoding="utf-8")
        evidence_case("unsupported target", "seo_audit.py", [a, "--json"], 2,
                      lambda r: json.loads(r.stdout)["findings"][0]["code"] == "INVALID_TARGET")
        broken_root = tmp / "legacy encoding"
        broken_root.mkdir()
        (broken_root / "index.html").write_text(page, encoding="utf-8")
        (broken_root / "robots.txt").write_bytes(b"User-agent: *\n# caf\xe9\n")
        evidence_case("undecodable robots", "seo_audit.py", [broken_root, "--json"], 2,
                      lambda r: any(f["code"] == "ROOT_READ_ERROR" for f in json.loads(r.stdout)["findings"]))
        evidence_case("bad feed", "check_updates.py", feed_args, 2,
                      lambda r: "unavailable" in json.loads(r.stdout)["feeds"]["search"])
    with pool:
        for item in pending_cases:
            item.result()  # Surface timeouts and unexpected exceptions.
    # A finding nobody has ever triggered is untested. Require one case for every code in the auditor.
    declared = finding_codes(audit.read_text(encoding="utf-8"))
    for code in sorted(declared - triggered):
        errors.append(f"No offline case triggers {code}")
    for code in sorted(triggered - declared):
        errors.append(f"Finding code {code} is missing from the source scan")
    # The site review, the crawler and the opportunity finder have their own cases and the same rule.
    # The Search Console connection reports no finding codes, so only its cases count.
    before = sum(tally.values())
    reviewed = run_cases(errors, tally) | run_check_cases(errors, tally)
    run_connection_cases(errors, tally)
    guarded = run_guard_cases(errors, tally)
    claimed = run_claim_cases(errors, tally)
    tests += sum(tally.values()) - before
    for code in sorted(set(RULES) - reviewed):
        errors.append(f"No offline case triggers {code} in site_review.py")
    for code in sorted(set(CHECKS) - guarded):
        errors.append(f"No offline case triggers {code} in seo_guard.py")
    for code in sorted(set(KINDS) - claimed):
        errors.append(f"No offline case triggers {code} in claim_check.py")
    evidence = (SKILL_ROOT / "references/evidence.md").read_text(encoding="utf-8")
    for grade in sorted({rule[1] for rule in RULES.values()} - {"Google", "Practice"}):
        if f"## {grade} " not in evidence:
            errors.append(f"references/evidence.md does not explain {grade}")
    if errors:
        print("VALIDATION FAILED")
        print("\n".join(errors))
        return 1
    print(f"PASS — {len(authored_md)} guides, {len(sources)} sources, {link_count} local links, {citations} line citations, templates and {tests} offline cases")
    print("Cases " + ", ".join(f"{name} {count}" for name, count in sorted(tally.items()))
          + f". All {len(declared) + len(RULES) + len(CHECKS) + len(KINDS)} finding codes triggered")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, UnicodeError, subprocess.TimeoutExpired) as exc:
        print(f"VALIDATION FAILED — {exc}")
        raise SystemExit(1)
