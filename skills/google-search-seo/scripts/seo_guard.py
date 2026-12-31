#!/usr/bin/env python3
"""Snapshot tests for SEO. Save what Google can see on every page, then fail a build that silently changes it.

Works on a static build or on a folder made by site_crawl.py. Runs offline and never changes the site.

Usage:
    python3 scripts/seo_guard.py BUILD --base-url https://example.com/ --save seo.lock.json
    python3 scripts/seo_guard.py BUILD --base-url https://example.com/ --against seo.lock.json
    python3 scripts/seo_guard.py BUILD --base-url https://example.com/ --against PREVIOUS_BUILD --redirects redirects.csv

Exit codes: 0 nothing blocking, 1 at least one blocking change, 2 not completed.
"""
import argparse
from collections import Counter, defaultdict, deque
import csv
import json
import os
from pathlib import Path
import re
import signal
import sys
from urllib.parse import unquote, urljoin, urlsplit

from seo_audit import blocked_by, deployment_url, web_rules
from site_crawl import sitemap_urls
from site_review import load_site, terms, words

FORMAT = 2  # Format 1 had no addresses in hreflang and no fields in schema. It can still be compared.
MOST_PAGES = 50_000
# Types behind Google's rich results (references/features.md). Losing a nested helper type is no event.
RICH = set("""Article BlogPosting NewsArticle BreadcrumbList Product ProductGroup Offer AggregateOffer AggregateRating Review Event JobPosting
Recipe VideoObject Organization LocalBusiness WebSite SoftwareApplication WebApplication MobileApplication Dataset QAPage DiscussionForumPosting
ProfilePage ItemList Course Book Movie""".split())

# What a template prints when a value is missing. A page about “null” may exist, so only a change to it counts.
BROKEN = re.compile(r"\[object \w+\]|\{\{[^{}]*\}\}|\$\{[^{}]*\}|<%.*?%>|(?:^|(?<=[\s|:–—-]))(?:undefined|null|NaN)(?=$|[\s|:,.–—-])")

# code: (blocks the build, what it means, what to do)
CHECKS = {
    "PAGE_LOST": (True, "The page is gone and nothing redirects its address.", "Restore the page, or redirect it to its real successor."),
    "ADDRESS_CHANGED": (True, "The page is still there, but its address ends differently.", "Check that the old address redirects. Many hosts do that for a slash, few for .html. Then save a new lock."),
    "REDIRECT_DEAD": (True, "The old address redirects to a missing or excluded page.", "Point the redirect at a page that exists and may be indexed."),
    "NOINDEX_ADDED": (True, "The page was open to Google and now carries noindex.", "Remove the noindex. It often comes from a staging setting or a shared layout."),
    "ROBOTS_BLOCKED": (True, "robots.txt now keeps Googlebot out.", "Remove the rule. Google cannot read a page it may not request."),
    "CANONICAL_AWAY": (True, "The canonical now names another address.", "Point it back at the page itself, unless this page became a duplicate on purpose."),
    "CONTENT_LOST": (True, "More than four fifths of the words are gone from the delivered HTML.", "Check server rendering. The text may now appear only after scripts run."),
    "TITLE_LOST": (True, "The page has no title any more.", "Check the variable that fills the title."),
    "TITLES_COLLAPSED": (True, "Pages that had their own titles now share one.", "Check the template. It probably lost the page name."),
    "LINKS_LOST": (True, "No page links here any more.", "Restore the link, for example in the menu, the hub or the pagination."),
    "HREFLANG_LOST": (True, "Language versions are no longer named.", "Restore the missing hreflang entries on this page and on the pages they name."),
    "HREFLANG_AWAY": (True, "A language link now names a missing page or another host.", "Point the hreflang entry at the page that exists."),
    "BROKEN_TEXT": (True, "Title, heading or description shows a broken variable.", "Repair the template. The value it prints is missing."),
    "SCHEMA_LOST": (True, "Structured data for a rich result is gone.", "Restore the markup, or save a new lock if you removed it on purpose."),
    "CONTENT_SHRUNK": (False, "More than half of the words are gone.", "Confirm that the text was shortened on purpose."),
    "TEXT_BLOCK_LOST": (False, "Many pages lost a part of their text at the same time.", "Check the template or component that filled this part."),
    "TITLE_OFF_TOPIC": (False, "The title no longer shares a word with the unchanged heading.", "Read the title without the page. It should still name the topic."),
    "SCHEMA_FIELD_LOST": (False, "Fields are missing or empty in structured data.", "Compare with the fields Google requires for this type."),
    "NOINDEX_REMOVED": (False, "The page was excluded and is now open to Google.", "Confirm that the public may find it."),
    "ROBOTS_OPENED": (False, "robots.txt no longer keeps Googlebot out of this page.", "Confirm that it may be crawled."),
    "CANONICAL_LOST": (False, "The page no longer names its own canonical.", "Restore it, so that copies with parameters stay assigned to this page."),
    "DESCRIPTION_LOST": (False, "The meta description is gone.", "Restore it on pages that matter."),
    "HEADING_LOST": (False, "The main heading is gone.", "Restore one h1 that names the topic."),
    "LINKS_DROPPED": (False, "Fewer than half as many pages link here.", "Check whether a menu, a related list or a footer block disappeared."),
    "DEEPER": (False, "The page moved at least two clicks further from the home page.", "Check the hub that used to link here."),
    "SITEMAP_DROPPED": (False, "The page is still public but left the sitemap.", "Check the filter that builds the sitemap."),
    "NEW_PAGE_UNLINKED": (False, "A new public page has no link from any other page.", "Link it from a hub or a related page."),
}


def relative(url, base):
    """Address without the origin, so that a staging copy can be compared with the public site."""
    if not url:
        return None
    parts, root = urlsplit(url), urlsplit(base)
    if parts.netloc != root.netloc:
        return url
    return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


def wildcard(pattern):
    """Path pattern of _redirects, _headers and vercel.json as a regular expression."""
    source = re.escape(pattern).replace(r"\*", "(?P<splat>.*)", 1).replace(r"\*", ".*")
    source = re.sub(r"\\?:(\w+)(?:\(\?P<splat>\.\*\)|\.\*)", r"(?P<\1>.*)", source)  # :path*
    return re.compile(re.sub(r"(?<!\?P<)(?<!\()\\?:(\w+)", r"(?P<\1>[^/]+)", source) + "$")


class Redirects:
    """Rules from Netlify or Cloudflare _redirects, netlify.toml, vercel.json or a CSV with the columns from and to."""

    def __init__(self):
        self.exact, self.patterns = {}, []

    def add(self, source, target):
        source = re.sub(r"^https?://[^/]+", "", source) or "/"
        if "*" in source or re.search(r"/:\w", source):
            self.patterns.append((wildcard(source), target))
        else:
            self.exact.setdefault(source.rstrip("/") or "/", target)

    def read(self, path):
        text = path.read_text(encoding="utf-8-sig")
        if path.suffix == ".json":
            for rule in json.loads(text).get("redirects", []):
                if not rule.get("has") and not rule.get("missing"):  # Conditional rules do not hold for everyone.
                    self.add(rule["source"], rule["destination"])
        elif path.suffix == ".toml":
            for table in re.split(r"(?m)^\s*(?=\[)", text):
                if re.match(r"\[\[\s*redirects\s*\]\]", table):
                    values = {k: a or b or c for k, a, b, c in re.findall(r"""(?m)^\s*(\w+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s#]+))""", table)}
                    if values.get("status", "301").startswith("3") and "from" in values and "to" in values and not {"conditions", "query"} & set(values):
                        self.add(values["from"], values["to"])
        elif path.suffix.lower() == ".csv":
            for row in csv.reader(text.splitlines()):
                if len(row) >= 2 and (row[0].startswith("/") or "://" in row[0]):
                    self.add(row[0].strip(), row[1].strip())
        else:
            for line in text.splitlines():
                fields = line.split("#", 1)[0].split() if not line.lstrip().startswith("#") else []
                status = next((f.rstrip("!") for f in fields[2:] if re.fullmatch(r"\d{3}!?", f)), "301")
                if len(fields) >= 2 and status.startswith("3") and not any("=" in f for f in fields[2:]):
                    self.add(fields[0], fields[1])

    def target(self, path):
        clean = path.split("?")[0]
        found = self.exact.get(clean.rstrip("/") or "/")
        if found:
            return found
        for pattern, target in self.patterns:
            match = pattern.match(clean) or pattern.match(clean.rstrip("/"))
            if match:
                for name, value in match.groupdict().items():
                    target = re.sub(rf":{name}\b\*?", lambda _: value or "", target)
                return target
        return None


def header_noindex(target):
    """Paths that a _headers file excludes with X-Robots-Tag. Easy to overlook, because the HTML looks fine."""
    path, rules, current = target / "_headers", [], None
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if not line[0].isspace():
                current = wildcard(re.sub(r"^https?://[^/]+", "", line.strip()))
            elif current and re.match(r"\s*x-robots-tag\s*:.*\b(?:noindex|none)\b", line, re.I):
                rules.append(current)
    return rules


def rich_fields(blocks):
    """{type: fields with a value} for types behind rich results. With several items of a type only fields that all of them have."""
    found, pending = {}, []
    for text in blocks:
        try:
            pending.append(json.loads(text))
        except (ValueError, RecursionError):
            continue
    while pending:
        node = pending.pop()
        if isinstance(node, list):
            pending += node
        elif isinstance(node, dict):
            kinds = node.get("@type", [])
            filled = {k for k, v in node.items() if not k.startswith("@") and v not in ("", None, [], {})}
            for kind in kinds if isinstance(kinds, list) else [kinds]:
                if isinstance(kind, str) and kind in RICH:
                    found[kind] = found.get(kind, filled) & filled
            pending += [v for v in node.values() if isinstance(v, (dict, list))]
    return {kind: sorted(fields) for kind, fields in sorted(found.items())}


def listed_pages(root, base, robots_text):
    """Addresses in the sitemaps that are part of the copy."""
    names, seen, found = {"sitemap.xml", "sitemap_index.xml", "sitemap-index.xml"}, set(), set()
    home = urlsplit(base)
    names |= {urlsplit(m).path.lstrip("/") for m in re.findall(r"(?im)^\s*sitemap\s*:\s*(\S+)", robots_text)}
    pending = deque(sorted(names))
    while pending and len(seen) < 500:
        name = pending.popleft()
        path = (root / unquote(name)).resolve()
        if name in seen or not path.is_relative_to(root.resolve()) or not path.is_file():
            continue
        seen.add(name)
        pages, children = sitemap_urls(path.read_bytes())
        found |= {relative(p, base) for p in pages}
        pending.extend(urlsplit(c).path[len(home.path):] for c in children if urlsplit(c).path.startswith(home.path))
    return found, bool(seen)


def snapshot(target, base):
    """One record per address: everything whose silent change costs visibility."""
    pages, resolve, facts = load_site(target, base, MOST_PAGES)
    if not facts["complete"]:
        raise ValueError(f"{target} is a partial crawl. A missing page would prove nothing. Crawl again with a higher --max-pages.")
    base, root = facts["base"], Path(facts["audit_target"])
    robots = root / "robots.txt"
    robots_text = robots.read_text(encoding="utf-8-sig", errors="replace") if robots.is_file() and urlsplit(base).path == "/" else ""
    rules = web_rules(robots_text.splitlines())
    excluded = header_noindex(target)
    listed, has_sitemap = listed_pages(root, base, robots_text)
    # The sitemap may write /page/ or /page.html for the same file.
    listed |= {relative(resolve(base, None, urljoin(base, p))[1], base) for p in listed if p}
    links, targets = defaultdict(set), {}
    for url, page in pages.items():
        out = set()
        for link in page["parser"].links:
            if "nofollow" not in link["rel"]:
                found = resolve(url, page["parser"].base, link["href"])[1]
                if found and found != url:
                    out.add(found)
                    links[found].add(url)
        targets[url] = out
    depth, queue = ({facts["home"]: 0}, deque([facts["home"]])) if facts["home"] else ({}, deque())
    while queue:
        url = queue.popleft()
        for found in sorted(targets[url]):
            if found not in depth:
                depth[found] = depth[url] + 1
                queue.append(found)
    result = {}
    for url, page in pages.items():
        parser, path = page["parser"], relative(url, base)
        canonical = resolve(url, parser.base, parser.canonical)[0] if parser.canonical else None
        # A build may link to /page while the file is page.html. Both name the same page.
        same = canonical and (canonical == url or resolve(url, None, canonical)[1] == url)
        region = "main" if any(b["region"] == "main" for b in parser.blocks) else "content"
        refresh = re.match(r"\s*0*\s*;\s*url\s*=\s*['\"]?([^'\"]+)", parser.refresh, re.I)
        record = dict(
            index=page["public"] and not any(r.match(path) for r in excluded),
            crawl=not (rules and blocked_by(path, rules)),
            canonical="self" if same else relative(canonical, base) if parser.canonical else None,
            title=page["title"], h1=page["h1"], description=bool(parser.description),
            words=sum(len(words(b["text"])) for b in parser.blocks if b["region"] == region),
            hreflang={code: relative(resolve(url, parser.base, href)[1] or resolve(url, parser.base, href)[0], base) for code, href in sorted(parser.hreflang) if href},
            schema=rich_fields(parser.jsonld),
            linked_from=len(links[url]), clicks=depth.get(url), sitemap=path in listed)
        broken = {name: hit[0] for name, text in (("title", page["title"]), ("heading", page["h1"]), ("description", parser.description))
                  for hit in [BROKEN.search(text)] if hit}
        if broken:
            record["broken"] = broken
        if refresh:
            record["redirect"] = relative(urljoin(url, refresh[1].strip()), base)
        result[path] = record
    return dict(format=FORMAT, base_url=base, source=facts["kind"], has_sitemap=has_sitemap, pages=result), (pages, resolve, facts)


def read_lock(path):
    lock = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(lock, dict) or lock.get("format") not in {1, FORMAT} or not isinstance(lock.get("pages"), dict):
        raise ValueError(f"{path} is not a lock file of this version. Save a new one with --save.")
    return lock


def write_lock(path, lock):
    """One line per page, so that a reviewer can read the change in a pull request."""
    head = {k: v for k, v in lock.items() if k != "pages"}
    lines = [f"  {json.dumps(url, ensure_ascii=False)}: {json.dumps(page, ensure_ascii=False)}" for url, page in sorted(lock["pages"].items())]
    text = json.dumps(head, ensure_ascii=False)[:-1] + ', "pages": {\n' + ",\n".join(lines) + "\n}}\n"
    path.write_bytes(text.encode("utf-8"))


def compare(old, new, redirects, moved=lambda path: None):
    """Return (code, address, detail) for every change that matters."""
    found, before, after = [], old["pages"], dict(new["pages"])
    if "crawl" not in (old.get("source"), new.get("source")):
        # The same file, once called /page.html and once /page, because the links to it are written differently.
        for path in before:
            twin = path[:-5] if path.endswith(".html") else path + ".html"
            if path not in after and twin in after and twin not in before:
                after[path] = after.pop(twin)
    own = {urlsplit(old["base_url"]).netloc, urlsplit(new["base_url"]).netloc}

    def note(code, path, detail=""):
        found.append((code, path, detail))

    def at(address):
        """The page behind an address of the new state, whichever way it is written."""
        parts = urlsplit(address)
        if parts.netloc and parts.netloc not in own:
            return None
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        for name in (path, path.rstrip("/") + "/", path.rstrip("/"), path.rstrip("/") + ".html", re.sub(r"index(\.html?)?$", "", path)):
            if name in after:
                return name
        return None

    def follow(path):
        """(was redirected, final address, page there)."""
        seen, current, page = {path}, path, None
        for _ in range(10):
            page = at(current) if current != path or path in after else None
            step = after[page].get("redirect") if page else None
            step = step or (None if page else redirects.target(urlsplit(current).path) if not urlsplit(current).netloc or urlsplit(current).netloc in own else None) or (
                moved(current) if not page else None)
            if not step or step in seen:
                break
            seen.add(step)
            current = step
        return current != path, current, page

    def public(page):
        return page["index"] and page["crawl"] and not page.get("redirect") and page["canonical"] in (None, "self")

    def canonical(page, path):
        value = page["canonical"]
        parts = urlsplit(value or "")
        return "self" if parts.netloc in own and parts.path == path.split("?")[0] else value

    trimmed, renamed = [], set()
    for path, was in before.items():
        now, twin = after.get(path), None
        if not public(was):
            if now and not now.get("redirect"):
                if not was["index"] and now["index"]:
                    note("NOINDEX_REMOVED", path)
                if not was["crawl"] and now["crawl"]:
                    note("ROBOTS_OPENED", path)
            continue
        if now is None or now.get("redirect"):
            went, final, page = follow(path)
            outside = urlsplit(final).netloc and urlsplit(final).netloc not in own
            twin = at(path) if not went else None
            renamed.add(page)  # Links that still name the old address reach it through the redirect.
            if twin and twin != path and not after[twin].get("redirect"):
                note("ADDRESS_CHANGED", path, f"→ {twin}")
                renamed.add(twin)
                now = after[twin]
            elif not went:
                note("PAGE_LOST", path, f"was “{was['title'][:70]}”")
            elif not outside and (page is None or not after[page]["index"] or not after[page]["crawl"]):
                note("REDIRECT_DEAD", path, f"→ {final}")
            if not twin or now is None or now.get("redirect"):
                continue
        if not now["index"]:
            note("NOINDEX_ADDED", path)
        if not now["crawl"]:
            note("ROBOTS_BLOCKED", path)
        named = canonical(now, path) if not twin else "self"
        if named not in (None, "self"):
            note("CANONICAL_AWAY", path, f"→ {named}")
        elif was["canonical"] and not named:
            note("CANONICAL_LOST", path)
        if was["words"] >= 50 and now["words"] < was["words"] / 5:
            note("CONTENT_LOST", path, f"{was['words']} words before, {now['words']} now")
        elif was["words"] >= 100 and now["words"] < was["words"] / 2:
            note("CONTENT_SHRUNK", path, f"{was['words']} words before, {now['words']} now")
        if was["title"] and not now["title"]:
            note("TITLE_LOST", path, f"was “{was['title'][:70]}”")
        if was["h1"] and not now["h1"]:
            note("HEADING_LOST", path, f"was “{was['h1'][:70]}”")
        if was["description"] and not now["description"]:
            note("DESCRIPTION_LOST", path)
        for code, target in (was["hreflang"].items() if isinstance(was["hreflang"], dict) else ()):
            fresh = now["hreflang"].get(code)
            if not fresh or fresh == target:
                continue
            host, earlier = urlsplit(fresh).netloc, urlsplit(target).netloc
            if host and host not in own | {earlier} or not host and target in before and at(fresh) is None and not redirects.target(fresh):
                note("HREFLANG_AWAY", path, f"{code} → {fresh}")
                break
        for name, value in now.get("broken", {}).items():
            if was.get("broken", {}).get(name) != value:
                note("BROKEN_TEXT", path, f"{name} shows “{value}”")
                break
        gone = sorted(set(was["hreflang"]) - set(now["hreflang"]))
        if gone:
            note("HREFLANG_LOST", path, "missing: " + ", ".join(gone[:6]) + (f" and {len(gone) - 6} more" if len(gone) > 6 else ""))
        gone = sorted(set(was["schema"]) - set(now["schema"]))
        if gone:
            note("SCHEMA_LOST", path, "missing: " + ", ".join(gone))
        if isinstance(was["schema"], dict):
            gone = [f"{kind}.{field}" for kind, fields in was["schema"].items() if kind in now["schema"] for field in fields if field not in now["schema"][kind]]
            if gone:
                note("SCHEMA_FIELD_LOST", path, "missing: " + ", ".join(gone[:6]))
        if was["words"] >= 50 and was["words"] / 2 <= now["words"] <= 0.88 * was["words"]:
            trimmed.append((path, f"{was['words']} words before, {now['words']} now"))
        if was["title"] != now["title"] and was["h1"] == now["h1"]:
            heading = set(terms(now["h1"]))
            if heading & set(terms(was["title"])) and not heading & set(terms(now["title"])) and now["title"]:
                note("TITLE_OFF_TOPIC", path, f"“{now['title'][:50]}” above “{now['h1'][:50]}”")
        if was["linked_from"] and not now["linked_from"]:
            note("LINKS_LOST", path, f"{was['linked_from']} pages linked here before")
        elif was["linked_from"] >= 10 and now["linked_from"] < was["linked_from"] / 2:
            note("LINKS_DROPPED", path, f"{was['linked_from']} pages before, {now['linked_from']} now")
        if was["clicks"] is not None and now["clicks"] is not None and now["clicks"] >= max(4, was["clicks"] + 2):
            note("DEEPER", path, f"{was['clicks']} clicks before, {now['clicks']} now")
        if was["sitemap"] and not now["sitemap"] and public(now):
            note("SITEMAP_DROPPED", path)
    if len(trimmed) >= 5:  # One shorter page is an edit. Five at once are a template.
        for path, detail in trimmed:
            note("TEXT_BLOCK_LOST", path, detail)
    titles = defaultdict(list)
    for path, now in after.items():
        if path in before and public(before[path]) and now["title"]:
            titles[now["title"]].append(path)
    for title, paths in titles.items():
        earlier = Counter(before[p]["title"] for p in paths)
        if len(paths) >= 3 and len(earlier) >= max(3, 0.8 * len(paths)):
            for path in paths:
                note("TITLES_COLLAPSED", path, f"“{before[path]['title'][:50]}” became “{title[:50]}”")
    for path, now in after.items():
        unclear = {name: value for name, value in now.get("broken", {}).items() if not value.isalpha()}
        if path not in before and public(now) and unclear:
            note("BROKEN_TEXT", path, "{} shows “{}”".format(*next(iter(unclear.items()))))
        if path not in before and path not in renamed and public(now) and not now["linked_from"] and now["clicks"] != 0:
            note("NEW_PAGE_UNLINKED", path)
    explained = {path for code, path, _ in found if code in {"TITLES_COLLAPSED", "BROKEN_TEXT"}}
    return [f for f in found if f[0] != "TITLE_OFF_TOPIC" or f[1] not in explained]


def section(path):
    parts = [p for p in urlsplit(path).path.split("/") if p]
    return "/" + (parts[0] + "/" if len(parts) > 1 or path.endswith("/") and parts else "")


def allowed(rules, code, path):
    """CODE or CODE:/path/*, given for one deliberate change."""
    for rule in rules:
        name, _, pattern = rule.partition(":")
        if name == code and (not pattern or re.fullmatch(".*".join(map(re.escape, pattern.split("*"))), path)):
            return True
    return False


def report(found, old, new, rules):
    kept = [f for f in found if not allowed(rules, f[0], f[1])]
    totals = Counter(section(path) for path in old["pages"])
    groups = defaultdict(list)
    for code, path, detail in kept:
        groups[code, section(path)].append((path, detail))
    items = []
    for (code, place), pages in groups.items():
        blocking, means, action = CHECKS[code]
        pages.sort(key=lambda p: (-old["pages"].get(p[0], {}).get("linked_from", 0), p[0]))
        items.append(dict(code=code, blocking=blocking, section=place, pages=len(pages), pages_in_section=totals.get(place, len(pages)), means=means,
                          action=action, examples=[dict(page=p, detail=d) for p, d in pages[:3]], where=[p for p, _ in pages]))
    items.sort(key=lambda i: (not i["blocking"], -i["pages"], i["code"], i["section"]))
    same = set(old["pages"]) & set(new["pages"])
    return dict(base_url=new["base_url"], pages_before=len(old["pages"]), pages_now=len(new["pages"]),
                new_pages=len(set(new["pages"]) - same), titles_changed=sum(old["pages"][p]["title"] != new["pages"][p]["title"] for p in same),
                accepted=len(found) - len(kept), blocking=sum(i["pages"] for i in items if i["blocking"]), changes=items)


def headline(result):
    count = len({p for i in result["changes"] if i["blocking"] for p in i["where"]})
    state = f"BLOCKED: {count} page{'s' if count != 1 else ''} at risk" if count else "OK: no blocking change"
    extra = [f"{result['new_pages']} added", f"titles changed: {result['titles_changed']}"] + ([f"accepted: {result['accepted']}"] if result["accepted"] else [])
    return f"{state}. Pages: {result['pages_before']} before, {result['pages_now']} now, {', '.join(extra)}."


def scope_of(item):
    count, total, place = item["pages"], item["pages_in_section"], item["section"]
    if count == 1:
        return "1 page"
    inside = f" in {place}*" if place.endswith("/") and place != "/" else " outside any folder" if place == "/" else f" in {place}"
    return f"All {count} pages{inside}" if count == total else f"{count} of {total} pages{inside}" if count < total else f"{count} pages{inside}"


def show(result, lock):
    print(headline(result))
    for blocking, label in ((True, "BLOCKING"), (False, "PLEASE CHECK")):
        items = [i for i in result["changes"] if i["blocking"] is blocking]
        if items:
            print(f"\n{label}")
        for item in items:
            print(f"  [{item['code']}] {scope_of(item)}. {item['means']}\n      Fix: {item['action']}")
            for example in item["examples"]:
                print(f"      {example['page']}" + (f"  {example['detail']}" if example["detail"] else ""))
    if result["blocking"]:
        print(f"\nIntended? Save the new state with --save{f' {lock}' if lock else ''} and commit it, so the reviewer sees the change.")


def for_github(result):
    """Annotations for the checks page and a table for the job summary."""
    def clean(text, more=""):
        for char, code in (("%", "%25"), ("\r", "%0D"), ("\n", "%0A"), *((c, f"%{ord(c):02X}") for c in more)):
            text = text.replace(char, code)
        return text
    for item in result["changes"][:10]:  # GitHub shows ten of each kind per step.
        text = f"{scope_of(item)}. {item['means']} {item['action']}\n" + "\n".join(f"{e['page']} {e['detail']}" for e in item["examples"])
        print(f"::{'error' if item['blocking'] else 'warning'} title={clean('SEO guard ' + item['code'], ':,')}::{clean(text)}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        def cell(text):
            return re.sub(r"([\\`*_\[\]<>|])", r"\\\1", text).replace("\n", " ")
        lines = ["### SEO guard", "", cell(headline(result)), ""]
        if result["changes"]:
            lines += ["| | Change | Pages | Example | What to do |", "| --- | --- | --- | --- | --- |"]
            lines += [f"| {'Blocks' if i['blocking'] else 'Check'} | {cell(i['means'])} | {cell(scope_of(i))} | "
                      f"{cell(i['examples'][0]['page'] + ' ' + i['examples'][0]['detail'])} | {cell(i['action'])} |" for i in result["changes"]]
        with open(summary, "a", encoding="utf-8") as stream:
            stream.write("\n".join(lines) + "\n")


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8" if "--json" in sys.argv or os.environ.get("GITHUB_ACTIONS") else stream.encoding, errors="backslashreplace")
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("target", type=Path, help="Static build, or folder made by site_crawl.py")
    cli.add_argument("--base-url", type=deployment_url, help="Public address of the build. A crawl folder knows its own")
    cli.add_argument("--save", type=Path, help="Write the present state to this lock file")
    cli.add_argument("--against", type=Path, help="Lock file or folder with the earlier state")
    cli.add_argument("--redirects", type=Path, action="append", default=[], help="_redirects, netlify.toml, vercel.json or a CSV with from,to. A _redirects file inside the build is read by itself")
    cli.add_argument("--allow", action="append", default=[], metavar="CODE[:/path/*]", help="Accept one deliberate change")
    cli.add_argument("--json", action="store_true")
    cli.add_argument("--github", action="store_true", help="Also write annotations and a job summary for GitHub Actions")
    args = cli.parse_args()
    if not args.save and not args.against:
        cli.error("Choose --save, --against or both")
    unknown = [rule for rule in args.allow if rule.split(":")[0] not in CHECKS]
    if unknown:
        cli.error(f"Unknown code in --allow: {', '.join(unknown)}. Known: {', '.join(CHECKS)}")
    if not args.target.is_dir():
        cli.error(f"{args.target} is no folder. Build the site first")
    try:
        if args.against and not args.against.exists():
            raise ValueError(f"{args.against} does not exist yet. Create it once with --save {args.against} and commit it.")
        now, (_, resolve, facts) = snapshot(args.target, args.base_url)
        code = 0
        if args.against:
            old = snapshot(args.against, args.base_url)[0] if args.against.is_dir() else read_lock(args.against)
            redirects = Redirects()
            for path in args.redirects + [p for p in [args.target / "_redirects"] if p.is_file()]:
                redirects.read(path)

            def moved(path):
                """Redirects seen by the crawler."""
                url = urljoin(facts["base"], path)
                final = resolve(url, None, url)[0]
                return relative(final, facts["base"]) if final and final != url else None
            result = report(compare(old, now, redirects, moved), old, now, args.allow)
            if args.github:
                for_github(result)
            if args.json:
                print(json.dumps(result, indent=1, ensure_ascii=False))
            else:
                show(result, "" if args.against.is_dir() else args.against)
            code = 1 if result["blocking"] else 0
        if args.save:
            write_lock(args.save, now)
            print(f"Saved {len(now['pages'])} pages to {args.save}", file=sys.stderr)
            empty = sum(p["words"] < 10 for p in now["pages"].values())
            if empty > len(now["pages"]) / 2:
                print(f"Warning: {empty} pages deliver hardly any text without JavaScript. Lost text on them cannot be noticed.", file=sys.stderr)
        return code
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"Guard not completed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # End quietly in “| head”.
    raise SystemExit(main())
