"""Measure seo_guard.py on three real documentation sites. Downloads about 45 MB once, then runs offline.

    python3 tools/benchmark.py                 needs dpkg-deb, so Debian or Ubuntu
    python3 tools/benchmark.py --check         also fail if a result differs from docs/benchmark.json

Part 1 compares real, consecutive releases that this project had no hand in.
Part 2 breaks a copy the way a bad deployment does, and part 3 applies harmless edits that must not block.
Parts 4 and 5 measure mistakes that only bring a note, and mistakes the guard is not built for.
Pages are drawn at random with a fixed seed. The sites are unpacked into a temporary folder and never changed in place.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import urljoin, urlsplit
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/google-search-seo/scripts"))
import seo_guard  # noqa: E402
import site_review  # noqa: E402

POOL = "https://archive.ubuntu.com/ubuntu/pool/main/"
SITES = {  # name: (public address, folder inside the package, [(version, file, SHA-256)])
    "PostgreSQL 14": ("https://www.postgresql.org/docs/14/", "usr/share/doc/postgresql-doc-14/html", [
        ("14.2", "p/postgresql-14/postgresql-doc-14_14.2-1ubuntu1_all.deb", "a63df5332e02fd47a79630b4a85fb8bbd6c802175b965227a12b76f5b6afac82"),
        ("14.25", "p/postgresql-14/postgresql-doc-14_14.25-0ubuntu0.22.04.2_all.deb", "86f0c75edfde09db57918822257b4bf60753a612ab9d257c569ccc67899c7644")]),
    "Python 3.12": ("https://docs.python.org/3.12/", "usr/share/doc/python3.12/html", [
        ("3.12.3-1", "p/python3.12/python3.12-doc_3.12.3-1_all.deb", "17028cef12f0527f170394ad25f9813457e63ee933642dc8d24bfd3ad4c52196"),
        ("3.12.3-1ubuntu0.19", "p/python3.12/python3.12-doc_3.12.3-1ubuntu0.19_all.deb", "6162dbce72285b6a99f66ea785367215d41126a9b226c31ede5cf405c58751c5")]),
    "SQLite": ("https://www.sqlite.org/", "usr/share/doc/sqlite3", [
        ("3.46.1", "s/sqlite3/sqlite3-doc_3.46.1-9_all.deb", "21c754397db591cca8a7bc2647c4b62f91993dec9bcee56acc2ef2981773c620"),
        ("3.53.4", "s/sqlite3/sqlite3-doc_3.53.4-2_all.deb", "bac6aa6d6e90b8fec4887877743a0ee97542a227220340d7d36205c372b042e8"),
        ("3.55.0", "s/sqlite3/sqlite3-doc_3.55.0-1_all.deb", "fe073fc626109c417ffcc1cd00d879f2a8339cedb991eb48da669e5bd4618531")]),
}
SEED = 20261231
SAMPLE = 25  # Pages touched by one experiment.


def fetch(cache, name, digest):
    path = cache / Path(name).name
    if not path.is_file():
        with urllib.request.urlopen(POOL + name, timeout=300) as answer:
            data = answer.read()
        path.write_bytes(data)
    found = hashlib.sha256(path.read_bytes()).hexdigest()
    if found != digest:
        path.unlink()
        raise SystemExit(f"{name}: expected SHA-256 {digest}, got {found}. The file was removed.")
    return path


def unpack(package, folder, into):
    with tempfile.TemporaryDirectory(dir=into.parent) as raw:
        subprocess.run(["dpkg-deb", "-x", package, raw], check=True)
        shutil.copytree(Path(raw) / folder, into, ignore=lambda d, names: [n for n in names if (Path(d) / n).is_symlink()])


def page_file(site, base, path):
    name = path[len(urlsplit(base).path):].replace("%20", " ")
    return site / (name + "index.html" if not name or name.endswith("/") else name)


def edit(file, change):
    text = file.read_text(encoding="utf-8", errors="surrogateescape")
    fresh = change(text)
    assert fresh != text, f"{file} was not changed"
    file.write_text(fresh, encoding="utf-8", errors="surrogateescape")


def at_end(text):
    """Before the closing body tag. SQLite leaves that tag out, which is valid."""
    return lambda html: re.sub(r"(</body>)", lambda m: text + m[1], html, count=1, flags=re.I) if re.search("</body>", html, re.I) else html + text


def in_head(text):
    return lambda html: re.sub(r"(<head[^>]*>)", lambda m: m[1] + text, html, count=1, flags=re.I)


def enrich(site, base, paths):
    """These sites have no canonical, hreflang, structured data or prices and hardly any images. Give the sample some, so that losing them can be tested."""
    for number, path in enumerate(paths):
        price = f"{149 + 10 * number}.90"
        url = f"https://{urlsplit(base).netloc}{path}"
        head = (f'<link rel="canonical" href="{url}"><link rel="alternate" hreflang="en" href="{url}"><link rel="alternate" hreflang="de" href="{url}?de">'
                '<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"x","offers":{"@type":"Offer","price":"PRICE","priceCurrency":"EUR"}}</script>'.replace("PRICE", price))
        file = page_file(site, base, path)
        image = file.with_name(f"guard-{number}.png")
        image.write_bytes(b"x")
        text = f'<p>The printed handbook costs €{price} plus postage. <img src="{image.name}" alt="Handbook"></p>'
        edit(file, lambda html: into_text(html, text))
        edit(page_file(site, base, path), lambda html: in_head(head)(re.sub(r"<link[^>]+rel=.?canonical[^>]*>", "", html, flags=re.I)))


def into_text(html, addition):
    """After a paragraph near the middle of the content, not in a menu or footer."""
    ends = [m.end() for m in re.finditer(r"</p>|</h\d>|</li>|(?=<p\b)", html, re.I)]
    for at in sorted(ends, key=lambda e: abs(e - ends[len(ends) // 2])):
        fresh = html[:at] + addition + html[at:]
        parser = site_review.PageParser()
        parser.feed(fresh)
        parser.flush()
        region = "main" if any(b["region"] == "main" for b in parser.blocks) else "content"
        if any("printed handbook costs" in b["text"] and b["region"] == region for b in parser.blocks) and any("guard-" in i["src"] and i["region"] == region for i in parser.images):
            return fresh
    raise AssertionError("No place in the content found")


# Each defect returns the code that must be reported for every sampled page.
def noindex(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), in_head('<meta name="robots" content="noindex, nofollow">'))
    return "NOINDEX_ADDED"


def header(site, base, paths):
    (site / "_headers").write_text("".join(f"{p}\n  X-Robots-Tag: noindex\n" for p in paths))
    return "NOINDEX_ADDED"


def staging(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), lambda html: re.sub(r'(rel="canonical" href="https://)[^/"]+', r"\1staging.example.net", html))
    return "CANONICAL_AWAY"


def deleted(site, base, paths):
    for p in paths:
        page_file(site, base, p).unlink()
    return "PAGE_LOST"


def bad_redirect(site, base, paths):
    for p in paths:
        page_file(site, base, p).unlink()
    (site / "_redirects").write_text("".join(f"{p} /new-home-that-does-not-exist/ 301\n" for p in paths))
    return "REDIRECT_DEAD"


def shell(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), lambda html: re.sub(r"<body.*", '<body><div id="root"></div><script src="/app.js"></script></body></html>', html, flags=re.S | re.I))
    return "CONTENT_LOST"


def empty_title(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), lambda html: re.sub(r"<title[^>]*>.*?</title>", "<title></title>", html, count=1, flags=re.S | re.I))
    return "TITLE_LOST"


def one_title(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), lambda html: re.sub(r"<title[^>]*>.*?</title>", "<title>Documentation</title>", html, count=1, flags=re.S | re.I))
    return "TITLES_COLLAPSED"


def broken_title(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), lambda html: re.sub(r"<title[^>]*>.*?</title>", "<title>undefined - Documentation</title>", html, count=1, flags=re.S | re.I))
    return "BROKEN_TEXT"


def wrong_language_target(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), lambda html: re.sub(r'(hreflang="de" href=")[^"]+', r"\1https://staging.example.net/de/", html))
    return "HREFLANG_AWAY"


def lost_markup(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), lambda html: re.sub(r'<script type="application/ld\+json">.*?</script>', "", html, flags=re.S))
    return "SCHEMA_LOST"


def lost_language(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), lambda html: re.sub(r'<link rel="alternate" hreflang="de"[^>]*>', "", html))
    return "HREFLANG_LOST"


def unlinked(site, base, paths):
    """Remove every link to the sampled pages, as a broken menu or listing does."""
    names = set(paths)
    for file in site.rglob("*.htm*"):
        text = file.read_text(encoding="utf-8", errors="surrogateescape")
        own = base + file.relative_to(site).as_posix()

        def drop(match):
            href = match[2].split("#")[0].split("?")[0]
            return match[1] + "#" + match[3] if href and urlsplit(urljoin(own, href)).path in names else match[0]
        fresh = re.sub(r"""(<a\b[^>]*?\bhref=["']?)([^"'\s>]+)(["']?)""", drop, text, flags=re.I)
        if fresh != text:
            file.write_text(fresh, encoding="utf-8", errors="surrogateescape")
    return "LINKS_LOST"


def retitle(site, base, paths, titles):
    for p, title in zip(paths, titles):
        edit(page_file(site, base, p), lambda html: re.sub(r"(<title[^>]*>).*?(</title>)", lambda m: m[1] + title + m[2], html, count=1, flags=re.S | re.I))


def numbered_titles(site, base, paths):
    retitle(site, base, paths, [f"Entry {number}" for number in range(len(paths))])
    return "TITLES_COLLAPSED"


def swapped_titles(site, base, paths):
    """Every page gets the title of the next one, as after a list was sorted differently."""
    titles = [re.search(r"<title[^>]*>(.*?)</title>", page_file(site, base, p).read_text(encoding="utf-8", errors="surrogateescape"), re.S | re.I)[1] for p in paths]
    retitle(site, base, paths, titles[1:] + titles[:1])
    return "TITLES_MIXED"


def cents(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), lambda html: re.sub(r"€(\d+)\.(\d\d)", r"€\1\2", html))
    return "PRICE_BROKEN"


def no_price(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), lambda html: re.sub(r"€\d+\.\d\d", "€0.00", html))
    return "PRICE_BROKEN"


def old_markup(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), lambda html: re.sub(r"€(\d+)\.90", r"€\1.50", html))
    return "PRICE_CONFLICT"


def lost_files(site, base, paths):
    for file in site.rglob("guard-*.png"):
        file.unlink()
    return "IMAGE_BROKEN"


DEFECTS = {
    "titles numbered instead of named": numbered_titles, "titles assigned to the wrong pages": swapped_titles, "price a hundred times too high": cents, "price zero": no_price,
    "structured data keeps the old price": old_markup, "image files missing from the build": lost_files,
    "noindex left in the layout": noindex, "noindex sent by a _headers file": header, "canonical points to staging": staging,
    "pages deleted without a redirect": deleted, "redirect to a missing page": bad_redirect, "text only after JavaScript": shell,
    "empty title": empty_title, "same title on every page": one_title, "structured data dropped": lost_markup,
    "language version dropped": lost_language, "language link to the wrong address": wrong_language_target, "broken variable in the title": broken_title, "links to the pages removed": unlinked}


# Harmless edits. None of them may block.
def wording(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), at_end("<p>Reviewed in December. Two sentences are new here.</p>"))


def new_titles(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), lambda html: re.sub(r"(<title[^>]*>)", r"\1Guide: ", html, count=1, flags=re.I))


def assets(site, base, paths):
    for file in site.rglob("*.htm*"):
        text = file.read_text(encoding="utf-8", errors="surrogateescape")
        file.write_text(re.sub(r"\.(css|js)([\"'])", r".\1?v=8f3a1c\2", re.sub(r'class="', 'class="x1 ', text)), encoding="utf-8", errors="surrogateescape")


def whitespace(site, base, paths):
    for file in site.rglob("*.htm*"):
        text = file.read_text(encoding="utf-8", errors="surrogateescape")
        file.write_text(re.sub(r">\n+<", "><", text), encoding="utf-8", errors="surrogateescape")


def moved(site, base, paths):
    rules = []
    for p in paths:
        old = page_file(site, base, p)
        fresh = old.with_name("moved-" + old.name)
        html = old.read_text(encoding="utf-8", errors="surrogateescape")
        fresh.write_text(html.replace(f'{p}"', f'{p[:len(p) - len(old.name)]}{fresh.name}"'), encoding="utf-8", errors="surrogateescape")
        old.unlink()
        rules.append(f"{p} {p[:len(p) - len(old.name)]}{fresh.name} 301\n")
    (site / "_redirects").write_text("".join(rules))


def private_rule(site, base, paths):
    with open(site / "robots.txt", "a", encoding="utf-8") as stream:
        stream.write("\nUser-agent: *\nDisallow: /cart/\nDisallow: /*?sort=\n")


def new_pages(site, base, paths):
    for number, p in enumerate(paths):
        source = page_file(site, base, p)
        source.with_name(f"extra-{number}.html").write_text(f"<!doctype html><html lang=en><title>Extra topic {number}</title><h1>Extra topic {number}</h1><p>New text.</p></html>")
        edit(source, at_end(f'<p><a href="extra-{number}.html">Extra topic {number}</a></p>'))


def without_ending(site, base, paths):
    """Links to page instead of page.html, as after switching on clean addresses. The files stay the same."""
    for file in site.rglob("*.htm*"):
        text = file.read_text(encoding="utf-8", errors="surrogateescape")
        file.write_text(re.sub(r"""(<a\b[^>]*?\bhref=["']?(?![\w+.-]*:|//)[^"'\s>#?]+?)\.html(?=["'#?\s>])""", r"\1", text, flags=re.I), encoding="utf-8", errors="surrogateescape")


def new_prices(site, base, paths):
    """Four percent more, in the text and in the markup."""
    for p in paths:
        edit(page_file(site, base, p), lambda html: re.sub(r'(?<=€)\d+\.90|(?<="price":")\d+\.90', lambda m: f"{float(m[0]) * 1.04:.2f}", html))


HARMLESS = {"prices raised by four percent": new_prices, "links written without .html": without_ending, "sentences added": wording, "titles reworded": new_titles, "new class names and asset versions": assets, "whitespace removed": whitespace,
            "pages moved with working redirects": moved, "cart and sorting blocked in robots.txt": private_rule, "new linked pages": new_pages}


# Real mistakes that also happen on purpose. The guard mentions them without blocking.
def wrong_fields(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), lambda html: html.replace('"name":"x"', '"name":""'))
    return "SCHEMA_FIELD_LOST"


MEANINGLESS = "Overview Welcome Untitled Information Details Content Article Document Start Main Default Sample Draft Placeholder Item Entry Record Element Node Post Section Chapter Topic Subject Text".split()


def wrong_name(site, base, paths):
    retitle(site, base, paths, MEANINGLESS)
    return "TITLE_OFF_TOPIC"


def wrong_numbers(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), lambda html: re.sub(r">[^<>]*<", lambda m: re.sub(r"&#\w+;|\d", lambda d: d[0] if len(d[0]) > 1 else "7" if d[0] != "7" else "3", m[0]), html))
    return "NUMBERS_CHANGED"


def missing_images(site, base, paths):
    for p in paths:
        edit(page_file(site, base, p), lambda html: re.sub(r"<img\b[^>]*>", "", html, flags=re.I))
    return "IMAGES_LOST TEMPLATE_GAP"  # The second one if nearly all pages of the folder are hit.


NOTED = {"field emptied inside structured data": wrong_fields, "title replaced by a meaningless word": wrong_name, "every digit in the text changed": wrong_numbers, "all images removed": missing_images}


# What the guard is not built for. Measured as well, so that nobody has to guess.
def third_gone(site, base, paths):
    for p in paths:
        def cut(html):
            parts = re.split(r"(?=<p\b)", html, flags=re.I)
            return "".join(parts[:1] + [x for n, x in enumerate(parts[1:]) if n % 4])
        file = page_file(site, base, p)
        text = file.read_text(encoding="utf-8", errors="surrogateescape")
        file.write_text(cut(text), encoding="utf-8", errors="surrogateescape")


BLIND = {"every fourth paragraph removed": third_gone}


def experiment(job):
    kind, label, site_name, original, base, paths, before = job
    action = {"defects": DEFECTS, "harmless": HARMLESS, "noted": NOTED, "not_covered": BLIND}[kind][label]
    with tempfile.TemporaryDirectory(dir=original.parent) as folder:
        copy = Path(folder) / "site"
        shutil.copytree(original, copy)
        code = action(copy, base, paths)
        now = seo_guard.snapshot(copy, base)[0]
        rules = seo_guard.Redirects()
        if (copy / "_redirects").is_file():
            rules.read(copy / "_redirects")
        found = seo_guard.compare(before, now, rules)
    blocked = {p for c, p, _ in found if seo_guard.CHECKS[c][0]}
    if kind == "not_covered":
        return kind, label, site_name, dict(pages=len(paths), found=len(set(paths) & {p for _, p, _ in found}))
    if kind in ("defects", "noted"):
        return kind, label, site_name, dict(pages=len(paths), found=len(set(paths) & {p for c, p, _ in found if c in code.split()}))
    return kind, label, site_name, dict(pages=len(before["pages"]), blocked=len(blocked), noted=len({p for _, p, _ in found} - blocked), examples=sorted(blocked)[:3])


def first_snapshot(job):
    path, base = job
    begin = time.time()
    return seo_guard.snapshot(path, base)[0], round(time.time() - begin, 1)


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--cache", type=Path, default=Path(tempfile.gettempdir()) / "seo-guard-benchmark")
    cli.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    cli.add_argument("--check", action="store_true", help="Compare with docs/benchmark.json")
    cli.add_argument("--write", action="store_true", help="Replace docs/benchmark.json")
    args = cli.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    result = dict(seed=SEED, pages_per_experiment=SAMPLE, releases=[], defects={}, noted={}, harmless={}, not_covered={})
    with tempfile.TemporaryDirectory(dir=args.cache) as folder, ProcessPoolExecutor(args.jobs) as pool:
        work, sites = Path(folder), []
        for number, (name, (base, inside, versions)) in enumerate(SITES.items()):
            for version, file, digest in versions:
                into = work / f"{number}-{version}"
                unpack(fetch(args.cache, file, digest), inside, into)
                sites.append((name, base, version, into))
        taken = dict(zip([s[3] for s in sites], pool.map(first_snapshot, [(s[3], s[1]) for s in sites])))
        for left, right in zip(sites, sites[1:]):
            if left[0] != right[0]:
                continue
            old, new = taken[left[3]][0], taken[right[3]][0]
            found = seo_guard.compare(old, new, seo_guard.Redirects())
            result["releases"].append(dict(site=left[0], before=left[2], after=right[2], pages_before=len(old["pages"]), pages_after=len(new["pages"]),
                                           blocking=[[c, p] for c, p, _ in found if seo_guard.CHECKS[c][0]], warnings=len([1 for c, _, _ in found if not seo_guard.CHECKS[c][0]])))
        jobs, last = [], {s[0]: s for s in sites}
        for name, base, _, path in last.values():
            draw = random.Random(SEED)
            pages = taken[path][0]["pages"]
            # Pages in the root folder with a real text, so that every experiment can apply to each of them.
            usable = sorted(p for p, r in pages.items() if r["index"] and r["crawl"] and r["words"] >= 60 and r["title"] and r["linked_from"]
                            and p.endswith(".html") and page_file(path, base, p).is_file() and "/index" not in p)
            sample = draw.sample(usable, SAMPLE)
            enrich(path, base, sample)
            before = seo_guard.snapshot(path, base)[0]
            for p in sample:
                assert before["pages"][p].get("prices") and before["pages"][p].get("images_found"), f"{p}: the added price is not in the content"
            jobs += [("not_covered", label, name, path, base, sample, before) for label in BLIND]
            jobs += [("noted", label, name, path, base, sample, before) for label in NOTED]
            jobs += [("defects", label, name, path, base, sample, before) for label in DEFECTS]
            jobs += [("harmless", label, name, path, base, sample, before) for label in HARMLESS]
        for kind, label, name, numbers in pool.map(experiment, jobs):
            result[kind].setdefault(label, {})[name] = numbers
        speed = {f"{s[0]} {s[2]}": [len(taken[s[3]][0]["pages"]), taken[s[3]][1]] for s in sites}
    print("Real releases")
    for r in result["releases"]:
        print(f"  {r['site']} {r['before']} → {r['after']}: {r['pages_before']} pages, {len(r['blocking'])} blocking, {r['warnings']} to check")
        for code, page in r["blocking"]:
            print(f"      {code} {page}")
    print("Injected defects, pages reported with the right code")
    for label, by_site in result["defects"].items():
        print(f"  {label}: {sum(n['found'] for n in by_site.values())} of {sum(n['pages'] for n in by_site.values())}")
    print("Harmless edits, pages blocked by mistake")
    for label, by_site in result["harmless"].items():
        print(f"  {label}: {sum(n['blocked'] for n in by_site.values())} of {sum(n['pages'] for n in by_site.values())}", *[e for n in by_site.values() for e in n["examples"]])
    print("  mentioned without blocking: " + str(sum(n["noted"] for case in result["harmless"].values() for n in case.values())))
    print("Mentioned without blocking, pages with the right code")
    for label, by_site in result["noted"].items():
        print(f"  {label}: {sum(n['found'] for n in by_site.values())} of {sum(n['pages'] for n in by_site.values())}")
    print("Not covered by design, pages mentioned at all")
    for label, by_site in result["not_covered"].items():
        print(f"  {label}: {sum(n['found'] for n in by_site.values())} of {sum(n['pages'] for n in by_site.values())}")
    print("Seconds for one snapshot: " + ", ".join(f"{k} {v[0]} pages {v[1]}s" for k, v in speed.items()))
    stored = ROOT / "docs/benchmark.json"
    if args.write:
        stored.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.check and json.loads(stored.read_text(encoding="utf-8")) != json.loads(json.dumps(result)):
        raise SystemExit("The results differ from docs/benchmark.json")


if __name__ == "__main__":
    main()
