#!/usr/bin/env python3
"""Merge keyword lists from any tool into topics, and show which page answers each topic and where one is missing.

Reads CSV exports of Google Keyword Planner, Search Console, Ahrefs, Semrush, Sistrix and others, or a plain list with one
query per line. Volumes stay exactly as the export states them. Without an export there are none, and none are guessed.

Usage:
    python3 scripts/keyword_map.py LIST [MORE ...] [--site COPY [--base-url URL]] [--exclude WORD ...] [--json | --csv NEW.csv]
"""
import argparse
from collections import Counter, defaultdict
import csv
import io
import json
from pathlib import Path
import re
import sys

from seo_audit import deployment_url
from site_review import STOP, load_site, prepare, stem, words

NAMES = {
    "query": ("keyword", "keywords", "query", "queries", "top queries", "search term", "häufigste suchanfragen", "suchanfrage", "suchanfragen", "suchbegriff", "keyword (by relevance)"),
    "volume": ("volume", "search volume", "avg. monthly searches", "avg monthly searches", "suchvolumen", "durchschnittl. suchanfragen pro monat", "global volume"),
    "difficulty": ("difficulty", "kd", "keyword difficulty", "kd %", "competition (indexed value)", "wettbewerb (indexwert)", "wettbewerb"),
    "impressions": ("impressions", "impressionen"), "clicks": ("clicks", "klicks"), "position": ("position", "current position", "durchschnittliche position"),
}
KINDS = (
    ("visit", re.compile(r"\b(?:near me|nearby|opening hours|directions|in der nähe|öffnungszeiten|anfahrt)\b", re.I)),
    ("buy", re.compile(r"\b(?:buy|order|price|prices|pricing|cost|costs|cheap|deal|discount|hire|quote|book|rent|kaufen|bestellen|preise?|kosten|günstig\w*|angebot\w*|mieten|buchen|beauftragen)\b", re.I)),
    ("compare", re.compile(r"\b(?:best|top|vs\.?|versus|review|reviews|comparison|compare|alternative|alternatives|beste[nrs]?|vergleich|test|erfahrungen|unterschied)\b", re.I)),
    ("learn", re.compile(r"^(?:how|what|why|when|where|who|which|can|does|is|are|should|wie|was|warum|wann|wo|wer|welche\w*|kann|darf|muss)\b|\b(?:guide|tutorial|meaning|definition|instructions|anleitung|bedeutung|ratgeber|tipps?)\b", re.I)),
)


def amount(text):
    """The upper figure of “1K – 10K”, the number of “1,300”, or None. Never a guess."""
    text = text.strip().lower().replace("\u00a0", "").replace(" ", "")
    text = re.split(r"(?<=[\dkm.])(?:–|—|-|bis)(?=\d)", text)[-1]
    match = re.fullmatch(r"(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d{1,2})?)(k|tsd\.?|m|mio\.?)?\+?", text)
    if not match:
        return None
    figure = re.sub(r"[.,]", "", match[1]) if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", match[1]) else match[1].replace(",", ".")
    return float(figure) * {"k": 1e3, "t": 1e3, "m": 1e6}.get((match[2] or " ")[0], 1)


def table(path):
    """Rows of one export as {field: text}. Handles UTF-16 from Google Ads, title lines above the header, and , ; or tab."""
    raw = path.read_bytes()
    if len(raw) > 100_000_000:
        raise ValueError(f"{path.name} is larger than 100 MB.")
    text = raw.decode("utf-16" if raw[:2] in {b"\xff\xfe", b"\xfe\xff"} else "utf-8-sig", errors="replace")
    lines = text.splitlines()
    for number, line in enumerate(lines[:10]):
        for mark in "\t;,":
            header = [c.strip().casefold() for c in next(csv.reader([line], delimiter=mark), [])]
            place = {field: next((i for i, c in enumerate(header) if c in names), None) for field, names in NAMES.items()}
            if place["query"] is not None and (len(header) > 1 or len(lines) > 1):
                rows = csv.reader(io.StringIO("\n".join(lines[number + 1:])), delimiter=mark)
                return [{f: row[i].strip() for f, i in place.items() if i is not None and i < len(row)} for row in rows if row]
    if any(re.search(r"[;\t]|,.*,", line) for line in lines[:20]):
        raise ValueError(f"{path.name}: no column for the search term found. Known names: {', '.join(NAMES['query'][:6])}.")
    return [{"query": line.strip()} for line in lines]


def key(query):
    return tuple(sorted({stem(w) for w in words(query) if w not in STOP}))


def collect(paths, excluded):
    """One entry per query. The same words in another order are one query to a reader."""
    merged = {}
    for path in paths:
        for row in table(path):
            query = " ".join(row.get("query", "").split())
            if not query or not key(query) or any(re.search(rf"\b{re.escape(x)}\b", query, re.I) for x in excluded):
                continue
            item = merged.setdefault(key(query), dict(query=query, spellings=set(), sources=set()))
            item["spellings"].add(query.casefold())
            item["sources"].add(path.name)
            for field in ("volume", "difficulty", "impressions", "clicks", "position"):
                value = amount(row.get(field, ""))
                if value is not None:  # Planner repeats one figure for all spellings, so the largest counts, not the sum.
                    better = min if field == "position" else max
                    item[field] = better(item[field], value) if field in item else value
    if not merged:
        raise ValueError("No search terms found.")
    return merged


def weight(item):
    return (item.get("volume", -1), item.get("impressions", -1), -len(item["query"]))


def topics(merged):
    """Queries around the same words. The strongest query names the topic."""
    order, groups = sorted(merged.items(), key=lambda pair: weight(pair[1]), reverse=True), []
    holds = defaultdict(set)
    common = Counter(w for k in merged for w in k)
    limit = max(3, 0.3 * len(merged))  # A word in every third query names the trade, not a topic.
    for k, item in order:
        mine = {w for w in k if common[w] <= limit} or set(k)
        best, score = None, 0
        for g in {g for w in mine for g in holds[w]}:
            core = groups[g]["core"]
            shared = len(core & mine) / len(core | mine)
            if shared > score and intent(item["query"]) in {groups[g]["intent"], None} | ({None} if groups[g]["intent"] is None else set()):
                best, score = g, shared
        if best is None or score < 0.5:
            groups.append(dict(core=mine, intent=intent(item["query"]), items=[]))
            best = len(groups) - 1
            for w in mine:
                holds[w].add(best)
        groups[best]["items"].append(item)
    return groups


def intent(query):
    return next((name for name, pattern in KINDS if pattern.search(query)), None)


def owners(target, base):
    pages, resolve, facts = load_site(target, base)
    prepare(pages, resolve, facts)
    return {u: dict(topic=set(key(p["title"] + " " + p["h1"])), text=set(key(p["title"] + " " + p["h1"] + " " + p["body"])), title=p["title"]) for u, p in pages.items() if p["public"] and not p["utility"]}


def place(group, pages):
    """The page whose title or heading carries the topic, else one that only mentions it."""
    query = group["items"][0]["query"]
    # “buy” or “how to” states the wish, not the topic, and rarely stands in a title.
    bare = query
    for _, pattern in KINDS:
        bare = pattern.sub(" ", bare)
    wanted = set(key(bare)) or set(key(query))
    named = sorted(((len(wanted & p["topic"]) / len(wanted | p["topic"]), u) for u, p in pages.items() if wanted <= p["topic"]), reverse=True)
    if named:
        return "covered", named[0][1], [u for s, u in named[1:4] if s >= 0.8 * named[0][0]]
    near = sorted(((len(wanted & p["topic"]) / len(wanted), u) for u, p in pages.items() if wanted <= p["text"]), reverse=True)
    if near:
        return "mentioned only", near[0][1], []
    return "missing", None, []


def run(paths, target=None, base=None, excluded=()):
    merged = collect(paths, excluded)
    pages = owners(target, base) if target else None
    result = []
    for group in topics(merged):
        items = group["items"]
        entry = dict(topic=items[0]["query"], intent=group["intent"], queries=len(items), other_queries=[i["query"] for i in items[1:]],
                     largest_volume=items[0].get("volume"), impressions=sum(i["impressions"] for i in items if "impressions" in i) if any("impressions" in i for i in items) else None,
                     difficulty=items[0].get("difficulty"))
        if pages is not None:
            entry["state"], entry["page"], entry["rivals"] = place(group, pages)
        result.append(entry)
    result.sort(key=lambda t: (-(t["largest_volume"] or 0), -(t["impressions"] or 0), -t["queries"]))
    return dict(queries=len(merged), topics=result, with_volume=sum("volume" in i for i in merged.values()), site_read=pages is not None)


def show(result, limit):
    print(f"{result['queries']} different queries in {len(result['topics'])} topics. {result['with_volume']} have a volume from an export" + (", the others have none." if result["with_volume"] < result["queries"] else "."))
    states = ("missing", "mentioned only", "covered") if result["site_read"] else (None,)
    for state in states:
        chosen = [t for t in result["topics"] if t.get("state") == state]
        if state:
            print(f"\n{state.upper()}: {len(chosen)} topics" + {"missing": ". Build a page only if the business really offers it", "mentioned only": ". Strengthen the page or give the topic its own", "covered": ""}[state])
        for t in chosen[:limit]:
            facts = [f"up to {t['largest_volume']:g} searches a month" if t["largest_volume"] is not None else "", f"{t['impressions']:g} impressions" if t["impressions"] is not None else "",
                     f"to {t['intent']}" if t["intent"] else "", f"{t['queries']} queries" if t["queries"] > 1 else ""]
            print(f"  {t['topic']}" + (f" ({', '.join(f for f in facts if f)})" if any(facts) else "") + (f"\n      → {t['page']}" if t.get("page") else "")
                  + (f"\n      also claimed by {', '.join(t['rivals'])}" if t.get("rivals") else "") + (f"\n      with: {'; '.join(t['other_queries'][:6])}" if t["other_queries"] else ""))
        if len(chosen) > limit:
            print(f"  … {len(chosen) - limit} more, see --json or --csv")
    print("\nTopics are grouped by shared words. Read them before building pages: two spellings can mean two things.")


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("lists", nargs="+", type=Path)
    cli.add_argument("--site", type=Path)
    cli.add_argument("--base-url", type=deployment_url)
    cli.add_argument("--exclude", action="append", default=[], help="Leave out queries with this word, such as a competitor or “jobs”")
    cli.add_argument("--limit", type=int, default=25)
    form = cli.add_mutually_exclusive_group()
    form.add_argument("--json", action="store_true")
    form.add_argument("--csv", type=Path, help="Write all topics to this new file")
    args = cli.parse_args()
    try:
        result = run(args.lists, args.site, args.base_url, args.exclude)
        if args.csv:
            with open(args.csv, "x", encoding="utf-8-sig", newline="") as target:
                sheet = csv.writer(target)
                sheet.writerow(("topic", "intent", "largest_volume", "impressions", "difficulty", "state", "page", "other_queries"))
                for t in result["topics"]:
                    cells = [t["topic"], t["intent"], t["largest_volume"], t["impressions"], t["difficulty"], t.get("state"), t.get("page"), "; ".join(t["other_queries"])]
                    # A cell that starts like a formula would run in a spreadsheet.
                    sheet.writerow(["'" + c if isinstance(c, str) and c[:1] in "=+-@\t" and c else c for c in cells])
    except (OSError, ValueError, csv.Error) as error:
        print(f"Not completed: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=1, ensure_ascii=False))
    else:
        show(result, args.limit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
