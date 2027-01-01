#!/usr/bin/env python3
"""Read an export of links from other sites and find the ones that lead nowhere.

Accepts CSV exports with a target address: Search Console (top linked pages), Bing Webmaster Tools, Ahrefs, Semrush, Majestic
and others. Compares them with a copy of the site from site_crawl.py. Runs offline and never rates a link as “toxic”.

Usage:
    python3 scripts/link_profile.py EXPORT [MORE ...] --site COPY [--base-url URL] [--json]
"""
import argparse
from collections import Counter, defaultdict
import csv
import io
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin, urlsplit

from seo_audit import deployment_url
from site_review import load_site

NAMES = {
    "target": ("target url", "target page", "target", "link url", "targeturl", "zielseite", "ziel-url", "destination", "destination url"),
    "source": ("referring page url", "source url", "source page", "source", "linking page", "sourceurl", "referring page", "url from", "quell-url"),
    "anchor": ("anchor", "anchor text", "anchortext", "left context", "ankertext"),
    "sites": ("linking sites", "verweisende websites", "referring domains", "ref. domains"),
    "nofollow": ("nofollow",),
}


def table(path):
    raw = path.read_bytes()
    if len(raw) > 200_000_000:
        raise ValueError(f"{path.name} is larger than 200 MB.")
    text = raw.decode("utf-16" if raw[:2] in {b"\xff\xfe", b"\xfe\xff"} else "utf-8-sig", errors="replace")
    lines = text.splitlines()
    for number, line in enumerate(lines[:10]):
        for mark in "\t;,":
            header = [c.strip().casefold() for c in next(csv.reader([line], delimiter=mark), [])]
            place = {field: next((header.index(n) for n in names if n in header), None) for field, names in NAMES.items()}
            if place["target"] is not None:
                rows = csv.reader(io.StringIO("\n".join(lines[number + 1:])), delimiter=mark)
                return [{f: row[i].strip() for f, i in place.items() if i is not None and i < len(row)} for row in rows if row]
    raise ValueError(f"{path.name}: no column with the linked address found. Known names: {', '.join(NAMES['target'][:5])}.")


def run(paths, target, base=None):
    pages, resolve, facts = load_site(target, base)
    host = re.sub(r"^www\.", "", urlsplit(facts["base"]).netloc)
    into, anchors, domains, foreign = defaultdict(lambda: dict(links=0, domains=set(), sites=0, examples=[])), Counter(), Counter(), 0
    for path in paths:
        for row in table(path):
            try:
                address = urljoin(facts["base"], row.get("target", ""))
                parts, source = urlsplit(address), urlsplit(row.get("source", ""))
            except ValueError:
                continue
            if not row.get("target") or re.sub(r"^www\.", "", parts.netloc) != host:
                foreign += 1
                continue
            site = urlsplit(facts["base"])
            item = into[parts._replace(scheme=site.scheme, netloc=site.netloc, fragment="").geturl()]
            item["links"] += 1
            item["sites"] = max(item["sites"], int(re.sub(r"\D", "", row.get("sites", "")) or 0))
            if source.netloc:
                name = re.sub(r"^www\.", "", source.netloc.lower())
                item["domains"].add(name)
                domains[name] += 1
                if len(item["examples"]) < 3:
                    item["examples"].append(row["source"])
            if row.get("anchor"):
                anchors[row["anchor"][:80].casefold()] += 1
    if not into:
        raise ValueError(f"No link in these files leads to {host}.")
    groups = defaultdict(list)
    for address, item in into.items():
        final, page, _ = resolve(facts["base"], None, address)
        final = final or address
        if final in facts["errors"]:
            state = "dead"
        elif page is None:
            state = "dead" if facts["kind"] == "build" else "not in the copy"
        elif not pages[page]["public"]:
            state = "noindex"
        elif final != address and address in facts["redirects"]:
            state = "home page" if page == facts["home"] and urlsplit(address).path.strip("/") else "redirect"
        else:
            state = "works"
        groups[state].append(dict(page=address, leads_to=page if state in {"redirect", "home page"} else None, answers=facts["errors"].get(final),
                                  linking_sites=max(len(item["domains"]), item["sites"]), links=item["links"], examples=item["examples"]))
    for items in groups.values():
        items.sort(key=lambda i: (-i["linking_sites"], -i["links"], i["page"]))
    return dict(site=facts["base"], links=sum(i["links"] for i in into.values()), linking_sites=len(domains), other_hosts=foreign,
                states=dict(groups), sites=domains.most_common(15), anchors=anchors.most_common(15))


ADVICE = (("dead", "LINKS INTO NOTHING", "Bring the page back, or redirect it with 301 to the page that answers the same question. These recommendations are lost today."),
          ("home page", "REDIRECTED TO THE HOME PAGE", "Redirect to the closest matching page instead. Google may treat this as a missing page."),
          ("noindex", "LINKS TO PAGES CLOSED TO GOOGLE", "Decide whether the page should be found."),
          ("not in the copy", "NOT IN THE COPY, SO UNKNOWN", "Open these addresses, or crawl more pages."),
          ("redirect", "WORKING THROUGH A REDIRECT", "Keep these redirects for good."),
          ("works", "MOST LINKED PAGES", "Link from these pages to the pages that earn money."))


def show(result):
    print(f"{result['links']} links to {result['site']}" + (f" from {result['linking_sites']} sites" if result["linking_sites"] else "") + ", as far as this export goes. No export holds all links.")
    for state, title, advice in ADVICE:
        items = result["states"].get(state)
        if items:
            print(f"\n{title}: {len(items)}. {advice}")
            for i in items[:10]:
                print(f"  {i['page']}" + (f" answers {i['answers']}" if i["answers"] else "") + f": {i['linking_sites']} sites, {i['links']} rows" + (f" → {i['leads_to']}" if i["leads_to"] else "") + (f"\n      from {i['examples'][0]}" if i["examples"] else ""))
    if result["anchors"]:
        print("\nWORDS OTHERS USE: " + ", ".join(f"“{a}” {n}" for a, n in result["anchors"][:10]))
    print("\nDo not disavow links because a tool calls them toxic. Google advises it only for a manual action, or one that is likely.")


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("exports", nargs="+", type=Path)
    cli.add_argument("--site", type=Path, required=True)
    cli.add_argument("--base-url", type=deployment_url)
    cli.add_argument("--json", action="store_true")
    args = cli.parse_args()
    try:
        result = run(args.exports, args.site, args.base_url)
    except (OSError, ValueError, csv.Error) as error:
        print(f"Not completed: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=1, ensure_ascii=False)) if args.json else show(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
