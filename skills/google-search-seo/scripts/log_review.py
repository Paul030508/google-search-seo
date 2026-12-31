#!/usr/bin/env python3
"""What Googlebot really requested. Reads server logs, separates real from fake Googlebot and shows wasted crawling.

Reads Apache and Nginx logs in the common or combined format, with or without the host in front, W3C logs with a
#Fields line (IIS, CloudFront), and logs with one JSON object per line (Caddy, Cloudflare Logpush, Nginx). Files may be gzipped. No visitor address is printed or stored.

Usage:
    python3 scripts/log_review.py access.log access.log.1.gz --ranges live
    python3 scripts/log_review.py logs/ --ranges common-crawlers.json --site BUILD --base-url https://example.com/

Exit codes: 0 completed, 2 not completed.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import gzip
import ipaddress
import json
from pathlib import Path
import re
import signal
import sys
from urllib.parse import parse_qsl, unquote_plus, urlsplit
import urllib.request

from seo_audit import deployment_url

RANGES = "https://developers.google.com/static/crawling/ipranges/common-crawlers.json"
LINE = re.compile(r'^(?:(?P<host>[^\s\[]+)\s+)??(?P<ip>[0-9a-fA-F.:]+),?\s.*?\[(?P<day>\d{2}/\w{3}/\d{4}):[^\]]*\]\s+"(?P<request>(?:[^"\\]|\\.)*)"\s+(?P<status>\d{3})\s+\S+(?P<rest>.*)$')
ASSET = re.compile(r"\.(?:css|js|mjs|map|png|jpe?g|gif|webp|avif|svg|ico|woff2?|ttf|mp4|webm|pdf|zip|json|xml|txt)$", re.I)
# What the servers call the same thing in JSON logs. The first name that is present counts.
JSON_NAMES = dict(ip=("client_ip", "clientip", "remote_ip", "remote_addr", "ip"), host=("clientrequesthost", "http_host", "host"), address=("clientrequesturi", "request_uri", "uri", "request"),
                  status=("edgeresponsestatus", "status", "status_code"), agent=("clientrequestuseragent", "user-agent", "http_user_agent", "user_agent"),
                  time=("edgestarttimestamp", "ts", "time_iso8601", "time_local", "timestamp", "time"))
MOST_ADDRESSES = 2_000_000


def lines_of(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as stream:
        yield from stream


def json_request(line):
    """The same tuple as in requests_in from one line of JSON, or None."""
    try:
        data, flat = json.loads(line), {}
    except (ValueError, RecursionError):
        return None
    stack = [data]
    while stack:
        item = stack.pop()
        for key, value in item.items() if isinstance(item, dict) else ():
            if isinstance(value, dict):
                stack.append(value)
            elif value not in (None, "", []):
                flat.setdefault(key.lower(), value[0] if isinstance(value, list) else value)
    found = {name: next((flat[k] for k in keys if k in flat), None) for name, keys in JSON_NAMES.items()}
    try:
        time = found["time"]
        if isinstance(time, (int, float)):
            while time > 1e11:  # Milliseconds, microseconds or nanoseconds.
                time /= 1000
            day = datetime.fromtimestamp(time, timezone.utc).date().isoformat()
        elif re.match(r"\d{4}-\d\d-\d\d", time):
            day = time[:10]
        else:
            day = datetime.strptime(time[:11], "%d/%b/%Y").date().isoformat()
        parts = str(found["address"]).split()  # Either the address alone or “GET /page HTTP/1.1”.
        address = parts[1] if len(parts) > 1 else parts[0]
        return str(ipaddress.ip_address(found["ip"])), day, str(found["host"] or "").split(":")[0], address, int(found["status"]), found["agent"] and str(found["agent"])
    except (TypeError, ValueError, IndexError, OverflowError, OSError):
        return None


def requests_in(path):
    """Yield (ip, day, host, address, status, user agent). A line that cannot be read yields None."""
    fields = None
    for line in lines_of(path):
        if line.startswith("#"):
            if line.lower().startswith("#fields:"):
                fields = [f.lower() for f in line.split()[1:]]
            continue
        if not line.strip():
            continue
        if line.startswith("{"):
            yield json_request(line)
            continue
        if fields:
            values = line.rstrip("\n").split("\t") if "\t" in line else line.split()
            row = dict(zip(fields, values))
            try:
                query = row.get("cs-uri-query", "-")
                agent = row.get("cs(user-agent)", "-")
                yield (row["c-ip"], row["date"], row.get("x-host-header") or row.get("cs-host") or row.get("cs(host)") or "",
                       row["cs-uri-stem"] + (f"?{query}" if query not in {"-", ""} else ""), int(row["sc-status"]), unquote_plus(unquote_plus(agent)))
            except (KeyError, ValueError):
                yield None
            continue
        match = LINE.match(line)
        if not match:
            yield None
            continue
        parts = match["request"].split()
        quoted = re.findall(r'"((?:[^"\\]|\\.)*)"', match["rest"])
        try:
            day = datetime.strptime(match["day"], "%d/%b/%Y").date().isoformat()
        except ValueError:
            yield None
            continue
        yield match["ip"], day, (match["host"] or "").split(":")[0], parts[1] if len(parts) > 1 else "", int(match["status"]), quoted[1] if len(quoted) > 1 else None


def networks(source):
    """Google's published addresses, from its website or from a saved copy of the same file."""
    if source == "live":
        request = urllib.request.Request(RANGES, headers={"User-Agent": "log-review"})
        with urllib.request.urlopen(request, timeout=30) as answer:
            data = json.load(answer)
    else:
        data = json.loads(Path(source).read_text(encoding="utf-8"))
    found = [ipaddress.ip_network(p.get("ipv4Prefix") or p.get("ipv6Prefix")) for p in data["prefixes"]]
    if not found:
        raise ValueError("The address list is empty")
    return found, str(data.get("creationTime", ""))[:10]


def review(paths, ranges, host, site, base):
    real, cache = Counter(), {}
    status, days, parameters, folders = Counter(), defaultdict(Counter), Counter(), Counter()
    addresses, missing, moved, failing, robots, other_hosts = Counter(), Counter(), Counter(), Counter(), Counter(), Counter()
    named, unread, total, no_agent = defaultdict(set), 0, 0, 0
    for path in paths:
        for item in requests_in(path):
            if item is None:
                unread += 1
                continue
            total += 1
            ip, day, at, address, code, agent = item
            if agent is None:
                no_agent += 1
                continue
            if "googlebot" not in agent.lower():
                continue
            if ranges:
                if ip not in cache:
                    try:
                        number = ipaddress.ip_address(ip)
                        cache[ip] = any(number.version == n.version and number in n for n in ranges)
                    except ValueError:
                        cache[ip] = False
                if not cache[ip]:
                    real["fake"] += 1
                    continue
            real["googlebot"] += 1
            if host and at and at.lower() != host:
                other_hosts[at.lower()] += 1
                continue
            if "://" in address:
                parts = urlsplit(address)
                address = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
            days[day][code // 100] += 1
            status[code] += 1
            address = re.sub(r"%[0-9a-f]{2}", lambda m: m[0].upper(), address, flags=re.I)  # %c3 and %C3 are the same letter.
            plain, _, query = address.partition("?")
            if plain == "/robots.txt":
                robots[code] += 1
                continue
            if code >= 500 or code == 429:
                days[day]["trouble"] += 1
                failing[address] += 1
            if ASSET.search(plain):
                real["assets"] += 1
                continue
            real["pages"] += 1
            if len(addresses) < MOST_ADDRESSES or address in addresses:
                addresses[address] += 1
            if code in (404, 410):
                missing[address] += 1
            elif code in (301, 302, 307, 308):
                moved[address] += 1
            if query:
                real["with parameters"] += 1
                for name in {n for n, _ in parse_qsl(query, keep_blank_values=True)}:
                    parameters[name] += 1
                    if len(named[name]) < 100_000:
                        named[name].add(address)
            first = [p for p in plain.split("/") if p]
            folders["/" + (first[0] + "/" if len(first) > 1 or plain.endswith("/") and first else "")] += 1
    if not total:
        raise ValueError(f"No readable log line. {unread} lines were in an unknown format. Expected: common, combined, W3C with #Fields or JSON lines.")
    if no_agent == total:
        raise ValueError("The log has no user agent. Switch the server to a format with it, such as combined, then Googlebot can be told apart.")
    pages, findings = real["pages"], []

    def note(code, text, action, examples=()):
        findings.append(dict(code=code, text=text, action=action, examples=list(examples)))

    def top(counter, count=5):
        return [f"{url}  {n}×" for url, n in counter.most_common(count)]

    bad = sum(n for c, n in robots.items() if c >= 500 or c == 429)
    if bad:
        note("ROBOTS_UNAVAILABLE", f"robots.txt failed {bad} of {sum(robots.values())} times.",
             "Fix this first. Google stops crawling a site for the first 12 hours in which robots.txt answers with 5xx or 429.")
    trouble = sum(failing.values())
    if trouble and trouble >= max(5, 0.01 * sum(status.values())):
        worst = max(days, key=lambda d: days[d]["trouble"])
        note("SERVER_ERRORS", f"{trouble} requests ended in a server error or 429, most on {worst} ({days[worst]['trouble']}).",
             "Find the cause in the application log of that day. Google crawls less while a host fails.", top(failing))
    if pages:
        if real["with parameters"] >= max(20, 0.2 * pages):
            note("PARAMETER_CRAWL", f"{real['with parameters']} of {pages} page requests ({real['with parameters'] / pages:.0%}) went to addresses with parameters.",
                 "Decide per parameter. Keep page numbers open, they lead to your products and articles. Block sorting and filters nobody searches for in robots.txt.",
                 [f"{n}=  {c} requests, {len(named[n])}{'+' if len(named[n]) >= 100_000 else ''} addresses" for n, c in parameters.most_common(6)])
        if sum(moved.values()) >= max(10, 0.1 * pages):
            note("REDIRECT_CRAWL", f"{sum(moved.values())} page requests ({sum(moved.values()) / pages:.0%}) were redirected.",
                 "Change internal links and the sitemap to the final address. Keep the redirects.", top(moved))
        if sum(missing.values()) >= max(10, 0.05 * pages):
            note("NOT_FOUND_CRAWL", f"{sum(missing.values())} page requests ({sum(missing.values()) / pages:.0%}) found nothing.",
                 "Redirect addresses that have a real successor. The others may stay 404, that is the right answer.", top(missing))
    known = None
    if site:
        from seo_guard import snapshot  # Only needed here.
        lock = snapshot(site, base)[0]
        known = lock["pages"]
        asked = {re.sub(r"index\.html?$", "", a.partition("?")[0]).rstrip("/") for a in addresses}
        asked |= {re.sub(r"\.html?$", "", a) for a in asked}
        public = [p for p, r in known.items() if r["index"] and r["crawl"] and r["canonical"] in (None, "self") and not r.get("redirect")]
        never = [p for p in public if re.sub(r"index\.html?$", "", p).rstrip("/") not in asked and re.sub(r"\.html?$", "", p) not in asked]
        if pages and never:
            never.sort(key=lambda p: (-known[p]["linked_from"], p))
            note("NEVER_CRAWLED", f"{len(never)} of {len(public)} public pages were not requested in this period.",
                 "A few days prove little. Over several weeks, check the internal links and the sitemap for these pages.",
                 [f"{p}  linked from {known[p]['linked_from']} pages" for p in never[:5]])
    if ranges and real["fake"] and not real["googlebot"]:
        note("NO_REAL_GOOGLEBOT", f"All {real['fake']} requests that call themselves Googlebot come from other addresses.",
             "Either these are fakes, or the log shows the address of a CDN or load balancer. Then log the client address instead, or use the CDN's own log.")
    return dict(lines=total, unread=unread, first_day=min(days, default=None), last_day=max(days, default=None), days=len(days), verified=bool(ranges),
                googlebot=real["googlebot"], fake=real["fake"], pages=pages, distinct_pages=len(addresses), assets=real["assets"],
                other_hosts=dict(other_hosts.most_common(5)), status={str(k): v for k, v in sorted(status.items())}, folders=dict(folders.most_common(8)),
                known_pages=len(known) if known else None, findings=findings)


def show(r):
    print(f"{r['lines']:,} requests read" + (f", {r['unread']:,} lines not understood" if r["unread"] else ""))
    if not r["googlebot"]:
        print("No request from Googlebot in these logs." if not r["fake"] else "")
    else:
        proof = "confirmed by Google's address list" if r["verified"] else "NOT confirmed, any program can use this name. Add --ranges live"
        print(f"Googlebot: {r['googlebot']:,} requests, {proof}. {r['first_day']} to {r['last_day']}")
        print(f"  {r['pages']:,} for {r['distinct_pages']:,} different pages, {r['assets']:,} for files such as images and scripts")
        print("  Answers: " + ", ".join(f"{code} {n:,}×" for code, n in r["status"].items()))
        print("  Folders: " + ", ".join(f"{place} {n:,}" for place, n in r["folders"].items()))
    if r["fake"]:
        print(f"Fakes: {r['fake']:,} requests only pretend to be Googlebot. They are left out below.")
    if r["other_hosts"]:
        print("Left out, other hosts: " + ", ".join(f"{h} {n:,}" for h, n in r["other_hosts"].items()))
    for item in r["findings"]:
        print(f"\n[{item['code']}] {item['text']}\n    {item['action']}")
        for example in item["examples"]:
            print(f"    {example}")
    if r["googlebot"] and not r["findings"]:
        print("\nNothing to repair in what Googlebot requested.")
    size = r["known_pages"] or r["distinct_pages"]
    if r["googlebot"] and size < 10_000:
        print(f"\nCrawl budget: {size:,} pages seen. Google's guide on this topic starts at about 10,000 pages that change daily.\n"
              "For this site the errors above matter, the share of crawling hardly does.")


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8" if "--json" in sys.argv else stream.encoding, errors="backslashreplace")
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("logs", type=Path, nargs="+", help="Log files or folders with log files")
    cli.add_argument("--ranges", help="'live' to load Google's address list, or a saved copy of it")
    cli.add_argument("--host", help="Only this host, for logs that hold several")
    cli.add_argument("--site", type=Path, help="Build or crawl folder, to find pages Googlebot never requested")
    cli.add_argument("--base-url", type=deployment_url, help="Public address of the build")
    cli.add_argument("--json", action="store_true")
    args = cli.parse_args()
    paths = [f for p in args.logs for f in (sorted(x for x in p.rglob("*") if x.is_file()) if p.is_dir() else [p])]
    try:
        ranges, _ = networks(args.ranges) if args.ranges else (None, None)
        result = review(paths, ranges, args.host and args.host.lower(), args.site, args.base_url)
    except (OSError, ValueError, EOFError) as error:
        print(f"Log review not completed: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=1, ensure_ascii=False))
    else:
        show(result)
    return 0


if __name__ == "__main__":
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # End quietly in “| head”.
    raise SystemExit(main())
