#!/usr/bin/env python3
"""Save a small, polite copy of one website for the offline checks.

Obeys robots.txt, stays on one host, sends GET requests only and stops when the
server asks for less traffic. Writes OUT/site/ (HTML, robots.txt, sitemap.xml) and OUT/crawl.json.

Usage:
    python3 scripts/site_crawl.py https://example.com/ OUT [--max-pages 40] [--delay 1.0]
    python3 scripts/site_crawl.py http://127.0.0.1:3000/ OUT --allow-local --public-url https://example.com/
"""
import argparse
from collections import deque
import gzip
import hashlib
from html.parser import HTMLParser
import http.client
import ipaddress
import json
from pathlib import Path
import re
import socket
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import xml.etree.ElementTree as ET
import zlib

from seo_audit import blocked_by, encode_path

AGENT = "google-search-seo-review"
MAX_BYTES = 8 * 1024 * 1024
KEEP_HEADERS = ("content-type", "content-encoding", "cache-control", "x-robots-tag", "link", "last-modified")
# A GET can still change something on a badly built site. Never follow addresses that look like an action.
# Whole path segments only, so a planting basket or a guide on how to remove algae is still a page.
ACTION = re.compile(r"(?:^|/)(?:(?:my|user|account|shop|customer)[_-])?(?:log-?out|sign-?out|abmelden|delete|remove|unsubscribe|add-to-(?:cart|basket)|cart|"
                    r"basket|warenkorb|checkout|kasse|wp-admin|wp-login|login|log-in|signin|sign-in|register)"
                    r"(?:[_-](?:item|items|all|product|account|user|entry|post|from-cart|from-basket|\d+))?(?:[./]|$)", re.I)
# A bot check often answers 200. Its text must never be reviewed as if it were the page.
CHALLENGE = re.compile(r"<title>\s*(?:client challenge|just a moment|attention required|access denied|are you a robot|"
                       r"checking your browser|security check|verify(?:ing)? you are human|bot verification)", re.I)
NOT_HTML = re.compile(r"\.(?:avif|bmp|css|csv|docx?|eot|exe|gif|gz|ico|jpe?g|js|json|map|mjs|mov|mp[34]|pdf|png|pptx?|"
                      r"rss|svg|tar|tiff?|ttf|txt|wav|webm|webmanifest|webp|woff2?|xlsx?|xml|zip)$", re.I)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


# An address inside a click handler. Visitors get there, Google does not.
CLICK = re.compile(r"""(?:location(?:\.href)?\s*=|location\.(?:assign|replace)\(|window\.open\()\s*['"]([^'"\s]+)['"]""")


def markup_addresses(text):
    """Page and image addresses named in one JSON-LD block."""
    pages, files = [], []
    try:
        pending = [("", json.loads(text))]
    except (ValueError, RecursionError):
        return pages, files
    while pending:
        key, node = pending.pop()
        if isinstance(node, dict):
            pending += [(k if k != "url" or key not in {"image", "logo"} else key, v) for k, v in node.items()]
        elif isinstance(node, list):
            pending += [(key, v) for v in node]
        elif isinstance(node, str) and node.strip() and not re.search(r"\s", node.strip()):
            if key in {"image", "logo", "contentUrl", "thumbnailUrl"}:
                files.append(node.strip())
            elif key in {"url", "item", "mainEntityOfPage"}:
                pages.append(node.strip())
    return pages, files


class Links(HTMLParser):
    """Links to follow, addresses a page only mentions, and the files it needs."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.base, self.found, self.mentioned, self.files, self.block = None, [], [], [], None

    def handle_starttag(self, tag, attrs):
        values = {k: (v or "").strip() for k, v in attrs}
        kinds = values.get("rel", "").lower().split()
        if tag == "base" and self.base is None:
            self.base = values.get("href")
        if tag == "a" and values.get("href"):
            self.found.append(values["href"])
        elif tag == "link" and values.get("href"):
            if "canonical" in kinds or "alternate" in kinds and values.get("hreflang"):
                self.mentioned.append(values["href"])
            elif {"stylesheet", "icon", "preload"} & set(kinds):
                self.files.append(values["href"])
        elif tag in {"img", "script", "iframe", "source", "video", "audio"}:
            self.files += [values[key] for key in ("src", "data-src", "poster") if values.get(key)]
        elif tag == "meta" and values.get("property", "").lower() == "og:image" and values.get("content"):
            self.files.append(values["content"])
        if tag == "script" and values.get("type", "").lower().startswith("application/ld+json"):
            self.block = []
        self.mentioned += CLICK.findall(values.get("onclick", ""))

    def handle_data(self, data):
        if self.block is not None:
            self.block.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.block is not None:
            pages, files = markup_addresses("".join(self.block))
            self.mentioned += pages
            self.files += files
            self.block = None


def clean(url):
    """Drop the fragment and normalize scheme, host and escaping, but never the path or a trailing slash."""
    parts = urlsplit(url)
    port = parts.port
    host = (parts.hostname or "").encode("idna").decode("ascii") if parts.hostname else ""
    if port and port != {"http": 80, "https": 443}.get(parts.scheme):
        host += f":{port}"
    path = quote(unquote(parts.path or "/"), safe="/:@!$&'()*+,;=-._~") if "%" not in parts.path else parts.path
    return urlunsplit((parts.scheme.lower(), host, path or "/", parts.query, ""))


def public_host(host):
    """Reject private targets when the name resolves here. Behind a proxy the name may not resolve locally."""
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        pass
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return False
    try:
        return all(ipaddress.ip_address(info[4][0].split("%")[0]).is_global
                   for info in socket.getaddrinfo(host, None))
    except OSError:
        return True


def fetch(opener, url, timeout, method="GET"):
    """One request without following redirects. Returns status, headers, body and milliseconds."""
    request = Request(url, method=method, headers={"User-Agent": f"{AGENT} (site review requested by its owner)",
                                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.8,*/*;q=0.1",
                                    "Accept-Encoding": "gzip"})
    start = time.monotonic()
    try:
        response = opener.open(request, timeout=timeout)
    except HTTPError as error:
        response = error
    with response:
        first = round((time.monotonic() - start) * 1000)
        raw = response.read(MAX_BYTES + 1)
        headers = {}
        for name, value in response.headers.items():
            key = name.lower()
            headers[key] = f"{headers[key]}, {value}" if key in headers else value
        status = response.status if hasattr(response, "status") else response.code
    if len(raw) > MAX_BYTES:
        raise ValueError("response exceeds 8 MiB")
    if headers.get("content-encoding", "").strip().lower() == "gzip" and raw:
        unpacker = zlib.decompressobj(16 + zlib.MAX_WBITS)
        body = unpacker.decompress(raw, MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("unpacked response exceeds 8 MiB")
    else:
        body = raw
    return status, headers, body, first


def decode(body, content_type):
    match = re.search(r"charset=[\"']?([\w.-]+)", content_type or "", re.I) or re.search(
        r"<meta[^>]+charset=[\"']?([\w.-]+)", body[:4096].decode("ascii", "ignore"), re.I)
    try:
        return body.decode(match[1] if match else "utf-8")
    except (LookupError, UnicodeDecodeError):
        return body.decode("utf-8", "replace")


def rules_for(text):
    """Rules of our own group, otherwise of the * group, plus the longest requested delay."""
    groups, agents, open_group = {}, [], False
    delays, sitemaps = {}, []
    for number, line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        name, _, value = line.split("#", 1)[0].partition(":")
        name, value = name.strip().lower(), value.strip()
        if name == "sitemap":
            sitemaps.append(value)
        elif name == "user-agent":
            agents = agents + [value.lower()] if open_group else [value.lower()]
            open_group = True
            for agent in agents:
                groups.setdefault(agent, [])
        elif name in {"allow", "disallow"}:
            open_group = False
            if value:
                pattern = encode_path(value)
                for agent in agents:
                    groups[agent].append((len(pattern), name == "allow", number, pattern))
        elif name == "crawl-delay":
            open_group = False
            if re.fullmatch(r"\d+(?:\.\d+)?", value):
                for agent in agents:
                    delays[agent] = float(value)
    key = AGENT if AGENT in groups else "*"
    return sorted(groups.get(key, []), reverse=True), delays.get(key, 0.0), sitemaps


def sitemap_urls(body):
    """Return (address, last change) per page, and child sitemaps. Entity declarations are refused."""
    text = body.decode("utf-8", "replace")
    if "<!doctype" in text.lower() or "<!entity" in text.lower():
        return [], []
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return [], []
    kind = root.tag.rsplit("}", 1)[-1]
    found = []
    for item in root:
        told = {}
        for node in item:
            if node.text:
                told.setdefault(node.tag.rsplit("}", 1)[-1], node.text.strip())
        if told.get("loc"):
            found.append((told["loc"], told.get("lastmod", "")))
    return (found, []) if kind == "urlset" else ([], [address for address, _ in found]) if kind == "sitemapindex" else ([], [])


def local_name(url):
    """Map an address to the file name the offline tools expect for it."""
    path = unquote(urlsplit(url).path)
    parts = [p for p in path.split("/") if p]
    safe = all(p not in {".", ".."} and len(p.encode()) < 200 and not re.search(r'[<>:"\\|?*\x00-\x1f]', p)
               and not p.endswith((" ", ".")) for p in parts)
    if urlsplit(url).query or not safe:
        return None
    if parts and not path.endswith("/") and parts[-1].lower().endswith((".html", ".htm")):
        return "/".join(parts)
    return "/".join(parts + ["index.html"])


def swap_origin(url, source, target):
    """The same address on the other host. Used when a test server names its public address in links and sitemaps."""
    parts, old, new = urlsplit(url), urlsplit(source), urlsplit(target)
    return urlunsplit((new.scheme, new.netloc, *parts[2:])) if parts.netloc == old.netloc else url


def crawl(start, out, max_pages, delay, timeout, with_queries, allow_local, public_url=None, max_files=40, max_maps=20):
    opener = build_opener(NoRedirect)
    start = clean(start)
    problems, pages, redirects = [], [], {}
    host = urlsplit(start).hostname
    if not allow_local and not public_host(host):
        raise ValueError(f"{host} is not a public address. Use --allow-local for your own test server.")

    public_root = clean(urljoin(public_url, "/")) if public_url else None

    def near(url):
        """Requests go to the server that was named, even where the pages link to their public address."""
        return swap_origin(clean(url), public_root, start) if public_root else clean(url)

    def polite(url):
        time.sleep(delay)
        return fetch(opener, url, timeout)

    # Settle the preferred address first, so http or a missing www does not end the crawl after one page.
    chain, current = [], start
    for _ in range(6):
        status, headers, body, ms = polite(current) if chain else fetch(opener, current, timeout)
        if status not in {301, 302, 303, 307, 308} or not headers.get("location"):
            break
        target = near(urljoin(current, headers["location"]))
        chain.append(dict(url=current, status=status, to=target))
        redirects[current] = target
        if urlsplit(target).scheme not in {"http", "https"} or (
                not allow_local and not public_host(urlsplit(target).hostname or "")):
            raise ValueError("The start address redirects to a target that is not a public website.")
        current = target
    else:
        raise ValueError("More than five redirects at the start address.")
    if status in {401, 403, 429} or status >= 500:
        raise ValueError(f"The server answered {status} for {current}. It refuses this client. "
                         "Do not try to evade it. Ask the owner for the built files or a URL Inspection result.")
    home = urlsplit(current)
    root = f"{home.scheme}://{home.netloc}/"
    first_page = {current: (status, headers, body, ms)}

    rules, wanted_delay, listed = [], 0.0, []
    site = out / "site"
    site.mkdir(parents=True)
    status, headers, body, _ = polite(root + "robots.txt")
    robots = dict(status=status)
    if status == 200:
        text = body.decode("utf-8", "replace")
        if re.match(r"\s*<(?:!doctype|html)", text, re.I):
            robots["html_instead"] = True
        else:
            (site / "robots.txt").write_text(text, encoding="utf-8")
            rules, wanted_delay, listed = rules_for(text)
    elif status == 429 or status >= 500:
        raise ValueError(f"robots.txt answered {status}. Google can stop crawling in this state. Fix that first.")
    if wanted_delay > 30:
        raise ValueError(f"robots.txt asks for {wanted_delay:g} seconds between requests. Use the built files instead.")
    delay = max(delay, wanted_delay)

    def allowed(url):
        parts = urlsplit(url)
        path = encode_path((parts.path or "/") + ("?" + parts.query if parts.query else ""))
        return not blocked_by(path, rules)

    if not allowed(current):
        raise ValueError(f"robots.txt asks crawlers to stay away from {current}. Use the built files instead.")

    in_sitemap, changed, todo, seen_maps = [], {}, deque(listed or [root + "sitemap.xml"]), set()
    maps_read = 0
    while todo and maps_read < max_maps and len(in_sitemap) < 50_000:
        address = near(urljoin(root, todo.popleft()))
        if address in seen_maps or urlsplit(address).netloc != home.netloc:
            continue
        seen_maps.add(address)
        maps_read += 1
        try:
            status, headers, body, _ = polite(address)
            if body[:2] == b"\x1f\x8b":
                body = gzip.decompress(body) if len(body) < 1024 * 1024 else b""
        except (OSError, ValueError, zlib.error, http.client.HTTPException) as error:
            problems.append(dict(url=address, problem=str(error)[:200]))
            continue
        if status != 200:
            problems.append(dict(url=address, problem=f"sitemap status {status}"))
            continue
        found, children = sitemap_urls(body)
        if found and address == root + "sitemap.xml":
            (site / "sitemap.xml").write_bytes(body)
        for item, date in found:
            if urlsplit(item).scheme in {"http", "https"}:
                in_sitemap.append(near(urljoin(address, item)))
                if date:
                    changed[in_sitemap[-1]] = date[:40]
        todo.extend(children)

    queue, seen = deque([current]), {current}
    if current != root:
        queue.append(root)
        seen.add(root)
    waiting = deque(url for url in dict.fromkeys(in_sitemap) if urlsplit(url).netloc == home.netloc)
    used, stopped, failures, skipped = set(), None, 0, dict(robots=0, query=0, action=0)
    mentioned, needed, blocked, left_alone = deque(), {}, {}, {}

    def wanted(url):
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or parts.netloc != home.netloc or NOT_HTML.search(parts.path):
            return False
        if parts.query and not with_queries:
            skipped["query"] += 1
            return False
        if ACTION.search(parts.path):
            skipped["action"] += 1
            if len(left_alone) < 50:
                left_alone[url] = True
            return False
        if not allowed(url):
            skipped["robots"] += 1
            if len(blocked) < 500:
                blocked[url] = True
            return False
        return True

    while len(pages) < max_pages and not stopped:
        # Follow links first. Sitemap entries fill the rest, so unlinked pages stay visible as such.
        if queue:
            url, via = queue.popleft(), "link"
        else:
            while waiting and waiting[0] in seen:
                waiting.popleft()
            while mentioned and mentioned[0] in seen:
                mentioned.popleft()
            if not waiting and not mentioned:
                break
            url, via = (waiting.popleft(), "sitemap") if waiting else (mentioned.popleft(), "mention")
            seen.add(url)
            if not wanted(url):
                continue
        try:
            if url in first_page:
                status, headers, body, ms = first_page.pop(url)
            elif not allowed(url):
                skipped["robots"] += 1
                continue
            else:
                status, headers, body, ms = polite(url)
        except (OSError, URLError, ValueError, zlib.error, http.client.HTTPException) as error:
            problems.append(dict(url=url, problem=str(error)[:200]))
            failures += 1
            if failures >= 3:
                stopped = "three failed requests in a row"
            continue
        entry = dict(url=url, status=status, found_by=via, first_byte_ms=ms, bytes=len(body),
                     headers={k: headers[k][:300] for k in KEEP_HEADERS if k in headers})
        pages.append(entry)
        if status == 429 or status >= 500:
            failures += 1
            if status == 429 or failures >= 3:
                stopped = f"server answered {status}"
            continue
        failures = 0
        if status in {301, 302, 303, 307, 308} and headers.get("location"):
            target = near(urljoin(url, headers["location"]))
            entry["to"] = redirects[url] = target
            if target not in seen and wanted(target):
                seen.add(target)
                queue.appendleft(target)
            continue
        if status != 200 or "html" not in headers.get("content-type", "text/html").lower():
            continue
        text = decode(body, headers.get("content-type"))
        if CHALLENGE.search(text[:20_000]):
            entry["challenge"] = True
            stopped = f"{url} answered with a bot check instead of the page"
            continue
        name = local_name(url)
        if name is None or name in used or (site / name).is_dir() or any(
                (site / parent).is_file() for parent in Path(name).parents if str(parent) != "."):
            # Two addresses can share one file name. Keep the second outside the tree with its real address.
            name = f"../other/{hashlib.sha256(url.encode()).hexdigest()[:16]}.html"
        used.add(name)
        entry["file"] = name = name[3:] if name.startswith("../") else f"site/{name}"
        target_file = out / name
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_bytes(text.encode("utf-8", "replace"))
        parser = Links()
        try:
            parser.feed(text)
        except AssertionError as error:
            problems.append(dict(url=url, problem=f"HTML parser stopped: {error}"[:200]))
        for href in parser.found:
            try:
                target = near(urljoin(urljoin(url, parser.base or ""), href))
            except (ValueError, UnicodeError):
                continue
            if target not in seen and wanted(target):
                seen.add(target)
                queue.append(target)
        for kind, hrefs in (("page", parser.mentioned), ("file", parser.files)):
            for href in hrefs:
                try:
                    target = near(urljoin(urljoin(url, parser.base or ""), href))
                    same = urlsplit(target).scheme in {"http", "https"} and urlsplit(target).netloc == home.netloc
                except (ValueError, UnicodeError):
                    continue
                if same and kind == "page" and target not in seen:
                    mentioned.append(target)
                elif same and kind == "file":
                    needed[target] = needed.get(target, 0) + 1

    # How the server treats an address that cannot exist. Answering 200 here hides every later mistake.
    probe = root + "seo-review-no-such-page-5d1f/"
    missing = None
    if not stopped and allowed(probe):
        try:
            missing = polite(probe)[0]
        except (OSError, ValueError, zlib.error, http.client.HTTPException):
            pass

    # Images, scripts and styles, the most used first. A HEAD request costs the server almost nothing.
    files = []
    for url in sorted(needed, key=lambda u: -needed[u])[:0 if stopped else max_files]:
        if not allowed(url) or ACTION.search(urlsplit(url).path):
            continue
        try:
            whole = allow_local and not delay or re.search(r"\.css$", urlsplit(url).path, re.I)
            status, headers, body, _ = fetch(opener, url, timeout) if allow_local and not delay else (
                time.sleep(delay), fetch(opener, url, timeout, *(() if whole else ("HEAD",))))[1]
        except (OSError, URLError, ValueError, zlib.error, http.client.HTTPException) as error:
            problems.append(dict(url=url, problem=str(error)[:200]))
            continue
        if status in {403, 405, 429, 501}:
            if status == 429:
                break
            continue  # The server refuses this kind of request. That says nothing about the file.
        if status == 200 and "css" in headers.get("content-type", "") and 0 < len(body) < 1_000_000:
            (out / "css").mkdir(exist_ok=True)
            (out / "css" / f"{hashlib.sha256(url.encode()).hexdigest()[:16]}.css").write_bytes(body)
        size = headers.get("content-length", "")
        files.append(dict(url=url, status=status, bytes=len(body) or (int(size) if size.isdigit() else None),
                          type=headers.get("content-type", "")[:80]))

    unfinished = len(queue) + sum(url not in seen for url in waiting)
    result = dict(start=start, base_url=root, home=current, checked=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                  agent=AGENT, delay_seconds=delay, complete=not unfinished and not stopped,
                  known_but_not_fetched=unfinished, stopped=stopped, robots=robots, start_redirects=chain,
                  skipped=skipped, sitemap_urls=in_sitemap, sitemap_dates=changed, blocked=list(blocked), not_opened=list(left_alone), missing_page_status=missing,
                  sitemaps_not_read=len(set(todo) - seen_maps),
                  pages=pages, files=files, files_not_checked=max(0, len(needed) - len(files)), problems=problems)
    if public_root:
        def far(url):
            return swap_origin(url, root, public_root)
        result.update(server=root, base_url=public_root, home=far(current), sitemap_urls=[far(u) for u in in_sitemap],
                      sitemap_dates={far(u): d for u, d in changed.items()}, blocked=[far(u) for u in blocked], not_opened=[far(u) for u in left_alone])
        for entry in pages + chain + problems + files:
            entry.update({key: far(entry[key]) for key in ("url", "to") if key in entry})
    (out / "crawl.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    return result


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("url")
    cli.add_argument("out", type=Path, help="New folder for the copy")
    cli.add_argument("--max-pages", type=int, default=40, help="1 to 500, default 40. Up to 5000 on your own test server")
    cli.add_argument("--delay", type=float, help="Seconds between requests, default 1, at least 0.5. robots.txt can raise it. No pause on your own test server")
    cli.add_argument("--timeout", type=float, default=20)
    cli.add_argument("--max-files", type=int, help="Images, scripts and styles to check for errors and size, default 40, on your own test server 3000")
    cli.add_argument("--with-queries", action="store_true", help="Also follow addresses with a ? query")
    cli.add_argument("--allow-local", action="store_true", help="Permit your own test server on a private address")
    cli.add_argument("--public-url", help="Address where these pages are published. Results then name it instead of the test server")
    args = cli.parse_args()
    if urlsplit(args.url).scheme not in {"http", "https"} or not urlsplit(args.url).hostname:
        cli.error("Give a full address such as https://example.com/")
    if urlsplit(args.url).username is not None:
        cli.error("Remove the credentials from the address")
    own = args.allow_local and not public_host(urlsplit(args.url).hostname)
    if not 1 <= args.max_pages <= (5000 if own else 500):
        cli.error("--max-pages must be between 1 and 500, or 5000 on your own test server")
    if args.public_url and (urlsplit(args.public_url).scheme not in {"http", "https"} or not urlsplit(args.public_url).hostname):
        cli.error("--public-url needs a full address such as https://example.com/")
    args.delay = (0 if own else 1.0) if args.delay is None else args.delay
    if args.delay < 0.5 and not own:
        cli.error("--delay must be at least 0.5 seconds on a public site")
    if args.out.exists():
        cli.error(f"{args.out} already exists. Choose a new folder.")
    try:
        result = crawl(args.url, args.out, args.max_pages, max(args.delay, 0), args.timeout,
                       args.with_queries, args.allow_local, args.public_url,
                       (3000 if own else 40) if args.max_files is None else max(0, args.max_files), 200 if own else 20)
    except (OSError, ValueError, zlib.error, http.client.HTTPException) as error:
        print(f"Crawl not completed: {error}", file=sys.stderr)
        return 2
    if not any("file" in p for p in result["pages"]):
        print(f"Crawl not completed: no page was saved. {result['stopped'] or 'The start address returned no HTML.'}", file=sys.stderr)
        return 2
    statuses = {}
    for page in result["pages"]:
        statuses[page["status"]] = statuses.get(page["status"], 0) + 1
    print(f"Saved {sum('file' in p for p in result['pages'])} pages from {result.get('server', result['base_url'])} to {args.out}. "
          f"Responses by status: {statuses}")
    if not result["complete"]:
        print(f"Partial copy: {result['known_but_not_fetched']} known addresses not fetched. {result['stopped'] or ''}".strip())
    if result["not_opened"]:
        print(f"Not opened because the address looks like an action, check by hand: {', '.join(result['not_opened'][:12])}")
    home = args.out / next((p["file"] for p in result["pages"] if "file" in p), "")
    named = re.search(r"""<link\b[^>]*rel=["']?canonical["']?[^>]*href=["'](https?://[^/"']+)""", home.read_text(encoding="utf-8", errors="replace"), re.I) if home.is_file() else None
    if own and not args.public_url and named and urlsplit(named[1]).netloc != urlsplit(args.url).netloc:
        print(f"The pages name {named[1]}/ as their address. Sitemaps, canonicals and links point there, so this copy misses them. "
              f"Repeat with --public-url {named[1]}/")
    print(f"Next: python3 scripts/site_review.py {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
