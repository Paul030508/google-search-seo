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
import zlib

from claim_check import CLOCK, DATE, annotation, markup_claims, money, table_cell, visible_prices
from seo_audit import blocked_by, deployment_url, web_rules
from site_crawl import sitemap_urls
from site_review import load_site, terms, words

FORMAT = 3  # 1 had no addresses in hreflang and no fields in schema, 2 no prices, images and text marks. Both can still be compared.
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
    "PRICE_BROKEN": (True, "A price became zero or changed by a factor of 100 or 1000.", "Check cents and euros, thousands separators and the price field."),
    "PRICE_CONFLICT": (True, "Structured data states another price than the page shows.", "Fill both from the same field. Google only allows markup for what visitors can see."),
    "IMAGE_BROKEN": (True, "Image files this page used are no longer in the build.", "Check the asset folder and the image paths."),
    "TEMPLATE_GAP": (True, "Most pages of this section lost all prices or all images at once.", "Check the template and the data source. They may now load only after scripts run."),
    "TITLES_MIXED": (True, "Pages now carry the titles of other pages.", "Check the list or query that assigns titles to pages."),
    "CONTENT_SHRUNK": (False, "More than half of the words are gone.", "Confirm that the text was shortened on purpose."),
    "TEXT_BLOCK_LOST": (False, "Many pages lost a part of their text at the same time.", "Check the template or component that filled this part."),
    "TITLE_OFF_TOPIC": (False, "The title no longer shares a word with the unchanged heading.", "Read the title without the page. It should still name the topic."),
    "SCHEMA_FIELD_LOST": (False, "Fields are missing or empty in structured data.", "Compare with the fields Google requires for this type."),
    "NUMBERS_CHANGED": (False, "The words are the same, but numbers in the text changed.", "Compare them with the source. Nobody reads a changed number twice."),
    "PRICE_LOST": (False, "The page showed prices and shows none now.", "Confirm that this was decided."),
    "IMAGES_LOST": (False, "The page has no images in its content any more.", "Confirm that they were removed on purpose."),
    "HEADINGS_COLLAPSED": (False, "Pages that had their own main heading now share one.", "Check the template. It probably lost the page name."),
    "DESCRIPTIONS_COLLAPSED": (False, "Pages that had their own description now share one.", "Check the template, or leave the description out."),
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
    source, names = "", set()

    def group(name, inside):
        if name in names:
            return inside
        names.add(name)
        return f"(?P<{name}>{inside})"
    for part in re.split(r"(:[A-Za-z_][A-Za-z0-9_]*\*?|\*)", pattern):
        if part == "*":
            source += group("splat", ".*")
        elif re.fullmatch(r":[A-Za-z_][A-Za-z0-9_]*\*?", part):
            source += group(part.strip(":*"), ".*" if part.endswith("*") else "[^/]+")
        else:
            source += re.escape(part)
    return re.compile(source + "$")


class Redirects:
    """Rules from Netlify or Cloudflare _redirects, netlify.toml, vercel.json or a CSV with the columns from and to."""

    def __init__(self):
        self.exact, self.patterns = {}, []

    def add(self, source, target):
        source = re.sub(r"^https?://[^/]+", "", source) or "/"
        if "*" in source or re.search(r"/:[A-Za-z_]", source):
            self.patterns.append((wildcard(source), target))
        else:
            self.exact.setdefault(source.rstrip("/") or "/", target)

    def read(self, path):
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            raise ValueError(f"{path} is not a UTF-8 text file.") from None
        if path.suffix == ".json":
            try:
                rules = json.loads(text)
                rules = rules.get("redirects", []) if isinstance(rules, dict) else None
            except (ValueError, RecursionError) as error:
                raise ValueError(f"{path} is no valid JSON: {error}") from None
            if not isinstance(rules, list) or not all(isinstance(r, dict) and isinstance(r.get("source"), str) and isinstance(r.get("destination"), str) for r in rules):
                raise ValueError(f"{path}: each entry in redirects needs a source and a destination.")
            for rule in rules:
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


def markup_prices(blocks):
    found = {money(family, max(values)): True for kind, family, values, *_ in markup_claims(blocks) if kind == "PRICE"}
    return list(found)[:40]


def marks(texts):
    """(mark of the words, mark of the numbers). Dates and times are left out, because a build may print its own."""
    text = "\n".join(re.sub(r"\d\d?:\d\d(?::\d\d)?\s?Z?", "@", CLOCK.sub("@", DATE.sub("@", t))) if re.search(r"\d", t) else t for t in texts)
    # An impossible date such as 2026-77-77 is no date any more, and must still count as a changed number in the same words.
    plain = re.sub(r"\s+", " ", re.sub(r"\d+", "#", re.sub(r"\d+(?:[-./:]\d+)+Z?", "@", text)))
    return f"{zlib.crc32(plain.encode('utf-8', 'replace')):08x}", f"{zlib.crc32(' '.join(re.findall(chr(92) + 'd+', text)).encode()):08x}"


def image_state(parser, url, base, root):
    """{images: in the content, images_found: of these stored in the build, images_missing: named but not stored}"""
    state = Counter(images=0, images_found=0, images_missing=0)
    prefix = urlsplit(base).path
    for image in parser.images:
        if image["region"] == "chrome":
            continue
        state["images"] += 1
        source = image["data_src"].split(",")[0].split()[0] if image["data_src"].strip() else image["src"].strip()
        if not source or source.startswith("data:"):
            continue
        parts = urlsplit(urljoin(urljoin(url, parser.base or ""), source))
        if root and parts.netloc == urlsplit(base).netloc and parts.path.startswith(prefix) and not parts.query and re.search(r"\.\w{2,5}$", parts.path):
            state["images_found" if (root / unquote(parts.path[len(prefix):])).is_file() else "images_missing"] += 1
    return dict(state)


def named_in(title, text):
    """Does the title share a word with this text? Compounds count, so “Create role” fits /createrole."""
    wanted = [t for t in terms(title) if not t.isdigit()]
    squeezed, there = re.sub(r"[\W_]", "", text.casefold()), set(terms(text))
    return any(t in there or len(t) >= 4 and t in squeezed for t in wanted)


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
        pages = [address for address, _ in pages]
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
        texts = [b["text"] for b in parser.blocks if b["region"] == region]
        record["text"], record["numbers"] = marks(texts)
        if parser.description:
            record["description"] = f"{zlib.crc32(parser.description.encode('utf-8', 'replace')):08x}"
        record["title_fits"] = bool(page["title"]) and named_in(page["title"], " ".join([page["h1"], re.sub(r"[-_/.]", " ", unquote(path)), *texts]))
        record.update({k: v for k, v in image_state(parser, url, base, root if facts["kind"] == "build" else None).items() if v})
        for name, prices in (("prices", visible_prices(b["text"] for b in parser.blocks if b["region"] == region and b["tag"] != "pre")), ("markup_prices", markup_prices(parser.jsonld))):
            if prices:
                record[name] = prices
        broken = {name: hit[0] for name, text in (("title", page["title"]), ("heading", page["h1"]), ("description", parser.description))
                  for hit in [BROKEN.search(text)] if hit}
        if broken:
            record["broken"] = broken
        if refresh:
            record["redirect"] = relative(urljoin(url, refresh[1].strip()), base)
        result[path] = record
    return dict(format=FORMAT, base_url=base, source=facts["kind"], has_sitemap=has_sitemap, pages=result), (pages, resolve, facts)


PRICE = re.compile(r"[A-Z]* ?\d+(?:\.\d+)?")


def fits(value, *kinds):
    return any(value is None if kind is None else isinstance(value, kind) and not (kind is int and isinstance(value, bool)) for kind in kinds)


def sound(page):
    """Can this record have been written by snapshot()?"""
    return (isinstance(page, dict) and {"canonical", "clicks", "description"} <= set(page) and ("text" in page) == ("numbers" in page) and all(isinstance(page.get(k), bool) for k in ("index", "crawl", "sitemap")) and all(isinstance(page.get(k), str) for k in ("title", "h1"))
            and fits(page.get("canonical"), str, None) and fits(page.get("clicks"), int, None) and fits(page.get("words"), int) and fits(page.get("linked_from"), int) and fits(page.get("description"), str, bool)
            and all(isinstance(page.get(k), (dict, list)) and all(isinstance(name, str) for name in page[k]) for k in ("hreflang", "schema"))
            and (isinstance(page["hreflang"], list) or all(fits(v, str, None) for v in page["hreflang"].values()))
            and (isinstance(page["schema"], list) or all(isinstance(v, list) and all(isinstance(f, str) for f in v) for v in page["schema"].values()))
            and all(isinstance(page.get(k, ""), str) for k in ("text", "numbers", "redirect")) and all(fits(page.get(k, 0), int) for k in ("images", "images_found", "images_missing"))
            and all(isinstance(page.get(k, []), list) and all(isinstance(p, str) and PRICE.fullmatch(p) for p in page.get(k, [])) for k in ("prices", "markup_prices"))
            and isinstance(page.get("broken", {}), dict) and all(isinstance(v, str) for v in page.get("broken", {}).values()))


def read_lock(path):
    """The saved state. A damaged file, such as one with merge conflict marks, is refused with the place of the damage."""
    text = path.read_bytes().decode("utf-8", "replace")
    conflict = re.search(r"(?m)^(?:<{7}|={7}|>{7})", text)
    if conflict:
        raise ValueError(f"{path} holds an unsolved merge conflict in line {text.count(chr(10), 0, conflict.start()) + 1}. Build the merged site and save the lock again.")
    try:
        lock = json.loads(text)
    except (ValueError, RecursionError) as error:
        raise ValueError(f"{path} is damaged: {error}. Restore it, or save a new one with --save.") from None
    if not isinstance(lock, dict) or lock.get("format") not in (1, 2, FORMAT) or not isinstance(lock.get("pages"), dict) or not isinstance(lock.get("base_url"), str):
        raise ValueError(f"{path} is not a lock file of this version. Save a new one with --save.")
    try:
        urlsplit(lock["base_url"])
        damaged = next((name for name, page in lock["pages"].items() if not sound(page) or urlsplit(name) is None), None)
        for page in lock["pages"].values():
            for address in (page.get("canonical"), page.get("redirect"), *(page["hreflang"].values() if isinstance(page.get("hreflang"), dict) else ())) if damaged is None else ():
                urlsplit(address or "")
    except ValueError as error:
        raise ValueError(f"{path} holds an address that cannot be read: {error}") from None
    if damaged is not None:
        raise ValueError(f"{path}: the record of {damaged} is damaged. Restore the file, or save a new one with --save.")
    return lock


def write_lock(path, lock):
    """One line per page, so that a reviewer can read the change in a pull request."""
    head = {k: v for k, v in lock.items() if k != "pages"}
    lines = [f"  {json.dumps(url, ensure_ascii=False)}: {json.dumps(page, ensure_ascii=False)}" for url, page in sorted(lock["pages"].items())]
    text = json.dumps(head, ensure_ascii=False)[:-1] + ', "pages": {\n' + ",\n".join(lines) + "\n}}\n"
    path.write_bytes(text.encode("utf-8"))


def split_price(text):
    currency, _, value = text.rpartition(" ")
    return currency, float(value)


def broken_price(was, now):
    """(before, after) if a price became zero or slipped by the factor between cents and euros."""
    gone, fresh = [p for p in was if p not in now], [p for p in now if p not in was]
    for new in fresh:
        currency, value = split_price(new)
        for old in gone:
            unit, earlier = split_price(old)
            if unit == currency and earlier and (value == 0 and len(was) == len(now) or any(abs(value - earlier * f) < 0.006 for f in (100, 1000)) or any(abs(earlier - value * f) < 0.006 for f in (100, 1000) if value)):
                return old, new
    return None


def priced_apart(page):
    """(price in the markup, prices on the page) if none of the markup prices can be read on the page."""
    stated, shown = page.get("markup_prices"), page.get("prices")
    if not stated or not shown:
        return None
    for price in stated:
        currency, value = split_price(price)
        if any(split_price(s)[1] == value and (not currency or split_price(s)[0] == currency) for s in shown):
            return None
    return stated[0], shown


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

    trimmed, emptied, had, renamed = [], defaultdict(list), Counter(), set()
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
        slip = broken_price(was.get("prices", []), now.get("prices", []))
        if slip:
            note("PRICE_BROKEN", path, f"{slip[0]} → {slip[1]}")
        apart = priced_apart(now)
        if apart and not priced_apart(was) and was.get("markup_prices") and was.get("prices"):
            note("PRICE_CONFLICT", path, f"markup {apart[0]}, page {', '.join(apart[1][:3])}")
        if now.get("images_missing", 0) > was.get("images_missing", 0) and now.get("images_found", 0) < was.get("images_found", 0):
            note("IMAGE_BROKEN", path, f"{now['images_missing']} missing")
        for name in ("prices", "images"):
            if was.get(name) and "text" in now:
                had[name, section(path)] += 1
                if not now.get(name):
                    emptied[name, section(path)].append(path)
        if was.get("text") and was["text"] == now.get("text") and was["numbers"] != now["numbers"] and not slip:
            swapped = [p for p in was.get("prices", []) if p not in now.get("prices", [])], [p for p in now.get("prices", []) if p not in was.get("prices", [])]
            note("NUMBERS_CHANGED", path, f"{', '.join(swapped[0][:3])} → {', '.join(swapped[1][:3])}" if all(swapped) else "")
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
        if now["title"] and was["title"] != now["title"] and was["h1"] == now["h1"]:
            identity = now["h1"] + " " + re.sub(r"[-_/.]", " ", unquote(urlsplit(path).path))
            if named_in(was["title"], identity) and not named_in(now["title"], identity) or was.get("title_fits") and now.get("title_fits") is False:
                note("TITLE_OFF_TOPIC", path, f"“{now['title'][:50]}” above “{now['h1'][:50]}”" if now["h1"] else f"“{now['title'][:50]}”, was “{was['title'][:50]}”")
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
    for (name, place), paths in emptied.items():
        if len(paths) >= 5 and len(paths) >= 0.8 * had[name, place]:
            for path in paths:
                note("TEMPLATE_GAP", path, f"no {name} any more")
        else:
            for path in paths:
                note("PRICE_LOST" if name == "prices" else "IMAGES_LOST", path)
    kept = [path for path in after if path in before and public(before[path])]
    for field, code in (("title", "TITLES_COLLAPSED"), ("h1", "HEADINGS_COLLAPSED"), ("description", "DESCRIPTIONS_COLLAPSED")):
        def bare(text):
            """Entry 1 and Entry 2 are the same title. A description is stored as a mark, so its digits mean nothing."""
            return re.sub(r"\d+", "#", text) if field != "description" else text
        shared = defaultdict(list)
        for path in kept:
            was, now = before[path][field], after[path][field]
            if isinstance(was, str) and isinstance(now, str) and now and bare(was) != bare(now):
                shared[bare(now)].append(path)
        for paths in shared.values():
            earlier = {before[p][field] for p in paths}
            # A series such as “Release 14.1, Release 14.2” may get another name as a whole.
            if len(paths) >= 3 and len(earlier) >= max(3, 0.8 * len(paths)) and len({bare(e) for e in earlier}) >= 3:
                for path in paths:
                    note(code, path, "" if field == "description" else f"“{before[path][field][:50]}” became “{after[path][field][:50]}”")
    owner = defaultdict(list)
    for path in kept:
        owner[before[path]["title"]].append(path)
    mixed = [(path, owner[after[path]["title"]][0]) for path in kept if after[path]["title"] and after[path]["title"] != before[path]["title"] and after[path]["h1"] == before[path]["h1"]
             and len(owner.get(after[path]["title"], ())) == 1 and after[owner[after[path]["title"]][0]]["title"] != after[path]["title"]]
    if len(mixed) >= 3:  # Two pages may trade titles on purpose.
        settled = {path for path, _ in mixed}
        # Titles that several pages shared before prove nothing alone, but belong to the same accident.
        mixed += [(path, next(p for p in owner[after[path]["title"]] if p != path)) for path in kept if path not in settled and after[path]["title"] != before[path]["title"]
                  and after[path]["h1"] == before[path]["h1"] and set(owner.get(after[path]["title"], ())) - {path}]
        for path, other in mixed:
            note("TITLES_MIXED", path, f"“{after[path]['title'][:50]}” belonged to {other}")
    for path, now in after.items():
        unclear = {name: value for name, value in now.get("broken", {}).items() if not value.isalpha()}
        if path not in before and public(now) and unclear:
            note("BROKEN_TEXT", path, "{} shows “{}”".format(*next(iter(unclear.items()))))
        if path not in before and path not in renamed and public(now) and not now["linked_from"] and now["clicks"] != 0:
            note("NEW_PAGE_UNLINKED", path)
    explained = {path for code, path, _ in found if code in {"TITLES_COLLAPSED", "TITLES_MIXED", "BROKEN_TEXT"}}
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
                prices_changed=sum(old["pages"][p].get("prices", []) != new["pages"][p].get("prices", []) for p in same) if old["format"] == new["format"] else 0,
                accepted=len(found) - len(kept), blocking=sum(i["pages"] for i in items if i["blocking"]), changes=items)


def headline(result):
    count = len({p for i in result["changes"] if i["blocking"] for p in i["where"]})
    state = f"BLOCKED: {count} page{'s' if count != 1 else ''} at risk" if count else "OK: no blocking change"
    extra = [f"{result['new_pages']} added", f"titles changed: {result['titles_changed']}"] + ([f"prices changed: {result['prices_changed']}"] if result["prices_changed"] else []) + ([f"accepted: {result['accepted']}"] if result["accepted"] else [])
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
    for item in result["changes"][:10]:  # GitHub shows ten of each kind per step.
        text = f"{scope_of(item)}. {item['means']} {item['action']}\n" + "\n".join(f"{e['page']} {e['detail']}" for e in item["examples"])
        print(f"::{'error' if item['blocking'] else 'warning'} title={annotation('SEO guard ' + item['code'], ':,')}::{annotation(text)}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        cell = table_cell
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
    except (OSError, ValueError) as error:
        print(f"Guard not completed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # End quietly in “| head”.
    raise SystemExit(main())
