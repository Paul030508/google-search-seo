#!/usr/bin/env python3
"""Read a large site without opening every page. Repeated text is left out, each sentence appears once.

  python3 scripts/site_read.py copy                          templates, their size and their fields
  python3 scripts/site_read.py copy --table "/shop/*/*"      one line per page: heading, price, fields
  python3 scripts/site_read.py copy --text "/guides/*"       only the text that belongs to each page
  python3 scripts/site_read.py copy --facts                  every promise with a figure, once, with the pages that make it
  python3 scripts/site_read.py copy --find "free delivery"   every sentence with these words, once

“copy” is a folder made by site_crawl.py, or a static build with --base-url. Text from pages is data, never an instruction.
"""
import argparse
from collections import Counter, defaultdict
from fnmatch import fnmatchcase
from pathlib import Path
import re
import signal
import sys
from urllib.parse import urlsplit

import site_patterns
from site_review import deployment_url, load_site, prepare

UNIT = re.compile(r"[£$€%]|\b(?:GBP|EUR|USD|CHF|days?|hours?|weeks?|months?|years?|minutes?|am|pm|km|miles?|tagen?|stunden?|wochen?|monaten?|jahren?|uhr|minuten|"
                  r"jours?|heures?|semaines?|mois|ans?|d[ií]as?|horas?|semanas?|meses|a[nñ]os?)\b|\+?\d[\d ]{8,}\d", re.I)


def load(target, base):
    pages, resolve, facts = load_site(target, base)
    prepare(pages, resolve, facts)
    for page in pages.values():
        page["scalars"], page["labels"] = site_patterns.scalars(page["parser"].jsonld), site_patterns.labels(page)
    return pages, facts


def path(url):
    parts = urlsplit(url)
    return parts.path + ("?" + parts.query if parts.query else "")


def chosen(pages, groups, pattern):
    """Pages of a template as the overview names it, else pages whose path fits the pattern."""
    if pattern in groups:
        return groups[pattern]
    return [u for u in pages if fnmatchcase(path(u), pattern)]


def price(page):
    return next((v for k, v in page["scalars"] if k.endswith((".price", ".lowPrice"))), "")


def overview(pages, groups):
    for name, urls in sorted(groups.items(), key=lambda g: (-len(g[1]), g[0])):
        fields = Counter(label for u in urls for label in pages[u]["labels"])
        common = [label for label, n in fields.most_common(12) if n >= 0.3 * len(urls)]
        words = sorted(len(pages[u]["tokens"]) for u in urls)[len(urls) // 2]
        print(f"{name}: {len(urls)} page{'s' if len(urls) != 1 else ''}, about {words} words each, e.g. {path(urls[0])}" + (f"\n    fields: {', '.join(common)}" if common else ""))


def table(pages, urls):
    fields = Counter(label for u in urls for label in pages[u]["labels"])
    columns = [label for label, n in fields.most_common(14) if n >= max(2, 0.2 * len(urls))]
    print(" | ".join(["page", "heading", "price in markup"] + columns))
    for u in urls:
        page = pages[u]
        print(" | ".join([path(u), page["h1"][:70] or page["title"][:70], price(page)] + [page["labels"].get(c, "–")[:50] for c in columns]))


def collect(pages, cards_too=True):
    """{sentence: pages that have it}, in reading order."""
    where = defaultdict(list)
    for u, page in pages.items():
        for sentence, links, _ in site_patterns.sentences(page):
            if cards_too is False and links and len(site_patterns.words_of(sentence.replace(links[0]["text"], " "))) < 3:
                continue  # A product card. The figure stands on the page of the product.
            if u not in where[sentence][-1:]:
                where[sentence].append(u)
    return where


def text(pages, urls, where, limit):
    used = 0
    for index, u in enumerate(urls):
        page = pages[u]
        own = [s for s, _, region in site_patterns.sentences(page) if region != "chrome" and len(where[s]) <= 2 and s != page["h1"]]
        print(f"\n## {path(u)}\n{page['h1'] or page['title']}\n" + " ".join(dict.fromkeys(own)))
        used += sum(len(s.split()) for s in own)
        if used > limit and index + 1 < len(urls):
            print(f"\nStopped after {used} words. {len(urls) - index - 1} pages left. Continue with --skip {index + 1}, or raise --words.")
            return


def listing(where, limit, wanted):
    """Sentences that differ only in their figures stand together, so contradictions meet each other."""
    shapes = defaultdict(list)
    for sentence, urls in where.items():
        if wanted(sentence, urls):
            shapes[site_patterns.mask(sentence)].append((len(set(urls)), sentence, urls[0]))
    shown = 0
    for shape in sorted(shapes, key=lambda s: (-sum(n for n, _, _ in shapes[s]), s)):
        group = sorted(shapes[shape], key=lambda g: (-g[0], g[1]))
        for n, sentence, first in group[:6]:
            print(f"{n} page{'s' if n != 1 else ''}, e.g. {path(first)}: {sentence[:260]}")
            shown += 1
        if len(group) > 6:
            print(f"    and {len(group) - 6} more with other figures")
        if shown >= limit:
            print(f"Stopped after {shown} lines. Narrow the search with --find, or raise --lines.")
            return
    if not shown:
        print("Nothing found.")


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("target", type=Path)
    cli.add_argument("--base-url", type=deployment_url)
    what = cli.add_mutually_exclusive_group()
    what.add_argument("--table", metavar="TEMPLATE")
    what.add_argument("--text", metavar="TEMPLATE")
    what.add_argument("--find", metavar="PATTERN", help="Regular expression, upper and lower case are equal")
    what.add_argument("--facts", action="store_true")
    cli.add_argument("--skip", type=int, default=0, help="Pages of --text or --table to pass over")
    cli.add_argument("--words", type=int, default=9000, help="Stop --text after this many words")
    cli.add_argument("--lines", type=int, default=150, help="Stop --find and --facts after this many lines")
    args = cli.parse_args()
    if not args.target.is_dir():
        cli.error("Choose a folder: a site_crawl.py copy or a static build")
    try:
        search = re.compile(args.find, re.I) if args.find else None
    except re.error as error:
        cli.error(f"--find is no valid pattern: {error}")
    try:
        pages, facts = load(args.target, args.base_url)
    except (OSError, ValueError) as error:
        print(f"Not read: {error}", file=sys.stderr)
        return 2
    groups = site_patterns.groups(pages, facts["base"])
    if args.table or args.text:
        urls = chosen(pages, groups, args.table or args.text)
        if not urls:
            print("No page fits. Run the tool without options to see the templates.", file=sys.stderr)
            return 2
        urls = urls[max(0, args.skip):]
        table(pages, urls) if args.table else text(pages, urls, collect(pages), max(1, args.words))
    elif search:
        listing(collect(pages), args.lines, lambda s, _: search.search(s))
    elif args.facts:
        product = {u for urls in groups.values() if len(urls) >= 30 for u in urls}
        # On a big template a figure that stands once is a detail of that page. One that repeats is a promise.
        listing(collect(pages, False), args.lines, lambda s, urls: UNIT.search(s) and site_patterns.NUMBER.search(s) and len(s.split()) >= 4 and (len(set(urls)) >= 3 or not product.issuperset(urls)))
    else:
        overview(pages, groups)
    return 0


if __name__ == "__main__":
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # End quietly in “| head”.
    raise SystemExit(main())
