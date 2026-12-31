#!/usr/bin/env python3
"""Find the queries or pages worth working on first in one Search Console export.

Every expectation comes from the site's own click-through rates, never from an industry curve.
Reads a CSV or the ZIP download, or a CSV with a query and a page column from the API. Runs offline.

Usage:
    python3 scripts/gsc_opportunities.py EXPORT [--dimension query|page] [--brand NAME ...] [--site COPY [--base-url URL]]
"""
import argparse
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path
import re
import signal
import sys
import zipfile
import zlib

from gsc_compare import COUNTS, KEYS, OPTIONAL, csv_header, read_export
from seo_audit import deployment_url
from site_review import STOP, load_site, prepare, stem, terms, words

COLUMNS = {**KEYS, **COUNTS, **OPTIONAL}
COLUMNS["position"] = OPTIONAL["position"] + ("position moyenne", "posición")
BANDS = ((1, 1.5, "1"), (1.5, 2.5, "2"), (2.5, 3.5, "3"), (3.5, 5.5, "4 to 5"), (5.5, 10.5, "6 to 10"),
         (10.5, 20.5, "11 to 20"), (20.5, float("inf"), "over 20"))
MIN_ROWS, MIN_IMPRESSIONS = 5, 1000  # A band needs both before its average is used as a yardstick.
QUESTION = re.compile(r"^(?:how|what|why|when|where|who|which|can|does|is|are|should|wie|was|warum|wann|wo|wer|welche\w*|kann|"
                      r"comment|pourquoi|quand|quel\w*|cómo|qué|cuándo|cuánto)\b", re.I)


def number(text, name, line):
    """Accept 3.4 and 3,4. Refuse anything that could mean two different values."""
    text = text.strip()
    if not re.fullmatch(r"\d+(?:[.,]\d+)?", text):
        raise ValueError(f"Unclear {name} {text!r} in row {line}.")
    return float(text.replace(",", "."))


def load(path, dimension):
    """Return rows with query and/or page, clicks, impressions and position."""
    if zipfile.is_zipfile(path) and not dimension:
        dimension = "query"
    source, text, (scope, _) = read_export(path, dimension)
    header, reader = csv_header(text)
    place = {}
    for field, names in COLUMNS.items():
        hits = [i for i, column in enumerate(header) if column in names]
        if len(hits) > 1:
            raise ValueError(f"{source}: repeated {field} column. Export one period without a comparison.")
        if hits:
            place[field] = hits[0]
    missing = {"clicks", "impressions", "position"} - place.keys()
    if missing or not {"query", "page"} & place.keys():
        raise ValueError(f"{source}: needs query or page, clicks, impressions and position. Missing: {', '.join(sorted(missing)) or 'query or page'}.")
    if {"device", "country"} & place.keys():
        raise ValueError(f"{source}: remove the device or country column, otherwise rows repeat.")
    rows, seen = [], set()
    for cells in reader:
        if not cells:
            continue
        if len(cells) != len(header):
            raise ValueError(f"{source}: inconsistent width at row {reader.line_num}")
        row = {k: cells[place[k]].strip() for k in ("query", "page") if k in place}
        key = tuple(row.values())
        if key in seen or not all(key):
            raise ValueError(f"{source}: empty or repeated key at row {reader.line_num}")
        seen.add(key)
        for k in ("clicks", "impressions"):
            if not re.fullmatch(r"\d+", cells[place[k]].strip()):
                raise ValueError(f"{source}: use plain integer {k} at row {reader.line_num}")
            row[k] = int(cells[place[k]])
        if row["clicks"] > row["impressions"]:
            raise ValueError(f"{source}: more clicks than impressions at row {reader.line_num}")
        if row["impressions"]:
            row["position"] = number(cells[place["position"]], "position", reader.line_num)
            rows.append(row)
    if not rows:
        raise ValueError(f"{source}: no rows with impressions.")
    return rows, source, scope


def band(position):
    return next(name for low, high, name in BANDS if low <= max(position, 1) < high)


def curve(rows):
    """The site's own click-through rate per position band, or None where the data is too thin."""
    groups = defaultdict(list)
    for row in rows:
        groups[band(row["position"])].append(row)
    result = {}
    for _, _, name in BANDS:
        items = groups[name]
        shown, clicked = sum(r["impressions"] for r in items), sum(r["clicks"] for r in items)
        usable = len(items) >= MIN_ROWS and shown >= MIN_IMPRESSIONS
        result[name] = dict(rows=len(items), impressions=shown, clicks=clicked,
                            ctr_percent=round(100 * clicked / shown, 2) if usable else None)
    return result


def chance_of_so_few(clicks, expected):
    """Poisson probability of seeing at most this many clicks if the expectation were right."""
    if expected > 700:  # exp() would underflow. The normal approximation is accurate here.
        return 0.5 * math.erfc((expected - clicks - 0.5) / math.sqrt(2 * expected))
    term = total = math.exp(-expected)
    for k in range(1, clicks + 1):
        term *= expected / k
        total += term
    return total


def label(row):
    return {k: row[k] for k in ("query", "page") if k in row}


def low_click_rates(rows, limit):
    """Rows clearly below the average of the other rows in their own band."""
    groups, result = defaultdict(lambda: [0, 0, 0]), []
    for row in rows:
        group = groups[band(row["position"])]
        group[0] += 1
        group[1] += row["impressions"]
        group[2] += row["clicks"]
    for row in rows:
        count, shown, clicked = groups[band(row["position"])]
        others = shown - row["impressions"]
        if row["position"] > 10.5 or count - 1 < MIN_ROWS or others < MIN_IMPRESSIONS:
            continue
        expected = row["impressions"] * (clicked - row["clicks"]) / others
        # Many rows are tested, so demand strong evidence and a gap that matters.
        if row["clicks"] < 0.5 * expected and expected - row["clicks"] >= 5 and chance_of_so_few(row["clicks"], expected) < 0.001:
            result.append(dict(label(row), position=row["position"], impressions=row["impressions"], clicks=row["clicks"],
                               clicks_at_own_average=round(expected)))
    return sorted(result, key=lambda r: r["clicks"] - r["clicks_at_own_average"])[:limit]


def close_to_top(rows, own, limit):
    """Rows Google already shows on the first two pages, ordered by how often they are seen."""
    result = []
    for row in rows:
        if 3.5 <= row["position"] <= 20.5 and row["impressions"] >= 50:
            item = dict(label(row), position=row["position"], impressions=row["impressions"], clicks=row["clicks"])
            goal = own["3"]["ctr_percent"]
            if goal is not None:
                item["clicks_at_own_position_3_rate"] = round(row["impressions"] * goal / 100)
            result.append(item)
    return sorted(result, key=lambda r: (-r["impressions"] / (1 if r["position"] <= 10.5 else 2), r["position"]))[:limit]


def topics(rows, limit):
    """Group queries that share their defining words, so one page can answer the whole group."""
    counts = Counter()
    keyed = []
    for row in rows:
        key = frozenset(terms(row["query"]))
        if key:
            keyed.append((key, row))
            counts.update(key)
    groups = defaultdict(list)
    for key, row in keyed:
        # A word in most queries describes the whole site. The two most widespread others name the topic.
        special = [t for t in key if counts[t] <= 0.5 * len(keyed)] or list(key)
        core = sorted(special, key=lambda t: (-counts[t], t))[:2]
        groups[tuple(sorted(core))].append(row)
    result = []
    for core, items in groups.items():
        items.sort(key=lambda r: -r["impressions"])
        shown = sum(r["impressions"] for r in items)
        result.append(dict(topic=items[0]["query"], queries=len({r["query"] for r in items}), impressions=shown, clicks=sum(r["clicks"] for r in items),
                           average_position=round(sum(r["position"] * r["impressions"] for r in items) / shown, 1),
                           examples=list(dict.fromkeys(r["query"] for r in items))[:4]))
    return sorted((g for g in result if g["queries"] > 1), key=lambda g: -g["impressions"])[:limit]


def split_pages(rows, limit):
    """Queries for which Google shows several pages. Needs an export with both columns."""
    groups = defaultdict(list)
    for row in rows:
        groups[row["query"]].append(row)
    result = []
    for query, items in groups.items():
        shown = sum(r["impressions"] for r in items)
        items.sort(key=lambda r: -r["impressions"])
        if len(items) > 1 and shown >= 100 and items[1]["impressions"] >= 0.2 * shown:
            result.append(dict(query=query, impressions=shown, pages=[
                dict(page=r["page"], impressions=r["impressions"], clicks=r["clicks"], position=r["position"]) for r in items[:4]]))
    return sorted(result, key=lambda r: -r["impressions"])[:limit]


def place_on_site(items, target, base):
    """Name the page that fits each query best and the query words its title, heading and text lack."""
    pages, resolve, facts = load_site(target, base)
    prepare(pages, resolve, facts)
    usable = {u: p for u, p in pages.items() if p["public"] and not p["utility"]}
    for item in items:
        need = list(dict.fromkeys(terms(item["query"])))
        if not need or not usable:
            continue
        own = resolve(item["page"], None, item["page"])[1] if "page" in item else None

        def fit(url):
            page = usable[url]
            title, heading = set(terms(page["title"])), set(terms(page["h1"]))
            return sum(3 * (t in title) + 3 * (t in heading) + min(page["terms"][t], 3) for t in need)
        best = own if own in usable else max(usable, key=lambda u: (fit(u), u))
        if not fit(best):
            item["best_page"] = None
            continue
        page, spelled = usable[best], {stem(w): w for w in words(item["query"]) if w not in STOP}
        where = {"title": set(terms(page["title"])), "heading": set(terms(page["h1"])), "text": set(page["terms"])}
        item["best_page"] = best
        item["match"] = "from the export" if best == own else "guessed from shared words"
        gaps = {name: [spelled.get(t, t) for t in need if t not in present] for name, present in where.items()}
        item["words_missing"] = {name: gap for name, gap in gaps.items() if gap}


def analyse(path, dimension=None, brands=(), site=None, base=None, limit=10):
    return rank(*load(path, dimension), brands, site, base, limit)


def rank(rows, source, scope, brands=(), site=None, base=None, limit=10):
    """The same report for rows from a file or straight from Search Console."""
    by_query, by_page = "query" in rows[0], "page" in rows[0]
    brand_terms = [b.casefold() for b in brands]
    branded = [r for r in rows if by_query and any(b in r["query"].casefold() for b in brand_terms)]
    apart = {id(r) for r in branded}
    rest = [r for r in rows if id(r) not in apart]
    if not rest:
        raise ValueError("Every row contains the brand name. Nothing else to rank.")
    own = curve(rest)
    result = dict(table=source, filters=scope, rows=len(rows), clicks=sum(r["clicks"] for r in rows),
                  impressions=sum(r["impressions"] for r in rows),
                  brand=dict(names=list(brands), rows=len(branded), clicks=sum(r["clicks"] for r in branded)) if by_query else None,
                  own_click_rate_by_position=own,
                  protect=[dict(label(r), clicks=r["clicks"], position=r["position"]) for r in sorted(rest, key=lambda r: -r["clicks"])[:5] if r["clicks"]],
                  close_to_top=close_to_top(rest, own, limit), low_click_rate=low_click_rates(rest, limit))
    if by_query:
        result["topics"] = topics(rest, limit)
        result["questions"] = [dict(label(r), impressions=r["impressions"], position=r["position"]) for r in
                               sorted((r for r in rest if QUESTION.search(r["query"])), key=lambda r: -r["impressions"])[:limit]]
        if by_page:
            result["several_pages"] = split_pages(rest, limit)
        if site:
            place_on_site(result["close_to_top"] + result["low_click_rate"], site, base)
    elif site:
        raise ValueError("--site needs a query export.")
    result["limits"] = ("Search Console hides rare queries, so rows do not add up to the property total. Average position mixes devices, places and days. "
                        "The clicks_at_own values describe this site's own averages and are no forecast.")
    return result


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8" if stream is sys.stdout else stream.encoding, errors="backslashreplace")
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("export", type=Path)
    cli.add_argument("--dimension", choices=("query", "page"), help="Table to read from the ZIP, default query")
    cli.add_argument("--brand", action="append", default=[], help="Company or product name. Such queries are kept apart (repeatable)")
    cli.add_argument("--site", type=Path, help="site_crawl.py folder or build, to name the page and the missing words")
    cli.add_argument("--base-url", type=deployment_url)
    cli.add_argument("--limit", type=int, default=10)
    args = cli.parse_args()
    if args.limit < 1:
        cli.error("--limit must be positive")
    if any(not b.strip() for b in args.brand):
        cli.error("--brand must not be empty")
    try:
        print(json.dumps(analyse(args.export, args.dimension, args.brand, args.site, args.base_url, args.limit), indent=1, ensure_ascii=False))
    except UnicodeDecodeError:
        cli.error("Use a UTF-8 CSV or a ZIP of UTF-8 tables.")
    except (OSError, ValueError, csv.Error, RuntimeError, zipfile.BadZipFile, EOFError, zlib.error, OverflowError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # End quietly in “| head”.
    main()
