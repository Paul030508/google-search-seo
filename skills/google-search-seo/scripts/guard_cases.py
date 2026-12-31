"""Offline cases for seo_guard.py and log_review.py. Run through validate_skill.py."""
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import log_review
import seo_guard

SCRIPTS = Path(__file__).resolve().parent
BASE = "https://example.com/"
AGENT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
WORDS = "The visit covers oil filters belts and the pressure vessel while our technician explains every step and leaves a written report. "


def page(name, title=None, head="", text=WORDS * 4, links=""):
    return (f'<!doctype html><html lang="en"><head><title>{name if title is None else title}</title><meta name="description" content="About {name}">'
            f'<link rel="canonical" href="{BASE}{name}/"><link rel="alternate" hreflang="en" href="{BASE}{name}/"><link rel="alternate" hreflang="de" href="{BASE}de/{name}/">'
            '<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"x"}</script>'
            f'{head}</head><body><main><h1>{name}</h1><p>{text}</p>{links}</main></body></html>')


NAMES = ("pump", "valve", "belt", "filter")
MENU = "".join(f'<a href="/{n}/">{n} details</a> ' for n in NAMES)
SITEMAP = '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(f"<url><loc>{BASE}{n}/</loc></url>" for n in NAMES) + "</urlset>"


def site(**changed):
    files = {"index.html": page("home", links=MENU).replace("/home/", "/"), "robots.txt": f"User-agent: *\nDisallow: /cart/\nSitemap: {BASE}sitemap.xml\n", "sitemap.xml": SITEMAP}
    files.update({f"{n}/index.html": page(n) for n in NAMES})
    for name, text in changed.items():
        name = name.replace("__", "/").replace("_dot_", ".")
        if text is None:
            del files[name]
        else:
            files[name] = text
    return files


def write(folder, files):
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")
    return folder


def guard_cases():
    """(name, changed files, expected findings, more files such as redirects)."""
    pump = "pump__index_dot_html"
    yield "nothing changed", {}, set()
    yield "words and title changed", {pump: page("pump", "Pump repair from £90", text=WORDS * 3 + "Now with a price.")}, set()
    yield "noindex tag", {pump: page("pump", head='<meta name="robots" content="noindex">')}, {("NOINDEX_ADDED", "/pump/")}
    yield "noindex for Googlebot only", {pump: page("pump", head='<meta name="googlebot" content="none">')}, {("NOINDEX_ADDED", "/pump/")}
    yield "noindex in _headers", {"_headers": "/pump/*\n  X-Robots-Tag: noindex\n/cart/*\n  X-Robots-Tag: noindex\n"}, {("NOINDEX_ADDED", "/pump/")}
    yield "whole site blocked", {"robots_dot_txt": f"User-agent: *\nDisallow: /\nSitemap: {BASE}sitemap.xml\n"}, {("ROBOTS_BLOCKED", p) for p in ("/", "/pump/", "/valve/", "/belt/", "/filter/")}
    yield "rule for another crawler", {"robots_dot_txt": f"User-agent: OtherBot\nDisallow: /\n\nUser-agent: *\nDisallow: /cart/\nSitemap: {BASE}sitemap.xml\n"}, set()
    yield "canonical to staging", {pump: page("pump").replace(f'canonical" href="{BASE}', 'canonical" href="https://staging.example.net/')}, {("CANONICAL_AWAY", "/pump/")}
    yield "canonical to the home page", {pump: page("pump").replace(f'canonical" href="{BASE}pump/', f'canonical" href="{BASE}')}, {("CANONICAL_AWAY", "/pump/")}
    yield "canonical removed", {pump: page("pump").replace('rel="canonical"', 'rel="x"')}, {("CANONICAL_LOST", "/pump/")}
    yield "text only after scripts", {pump: page("pump", text="Loading")}, {("CONTENT_LOST", "/pump/")}
    yield "text shortened a little", {pump: page("pump", text=WORDS * 3), "valve__index_dot_html": page("valve", text=WORDS * 3)}, set()
    yield "empty title", {pump: page("pump", "")}, {("TITLE_LOST", "/pump/")}
    yield "one title for all", {f"{n}__index_dot_html": page(n, "Shop") for n in NAMES}, {("TITLES_COLLAPSED", f"/{n}/") for n in NAMES}
    yield "language version dropped", {pump: page("pump").replace('hreflang="de"', 'data-x="de"')}, {("HREFLANG_LOST", "/pump/")}
    yield "product markup dropped", {pump: page("pump").replace('"Product"', '"Thing"')}, {("SCHEMA_LOST", "/pump/")}
    yield "helper type dropped", {pump: page("pump").replace('"name":"x"', '"name":"x","brand":{"@type":"Brand","name":"y"}')}, set()
    yield "heading and description dropped", {pump: page("pump").replace("<h1>pump</h1>", "").replace('name="description"', 'name="x"')}, {("HEADING_LOST", "/pump/"), ("DESCRIPTION_LOST", "/pump/")}
    yield "language link to another host", {pump: page("pump").replace(f'"de" href="{BASE}', '"de" href="https://staging.example.net/')}, {("HREFLANG_AWAY", "/pump/")}
    yield "language link to a page that was never here", {pump: page("pump").replace("/de/pump/", "/de/pumpe/")}, set()
    yield "language link to a missing page", {pump: page("pump").replace(f'"en" href="{BASE}pump/', f'"en" href="{BASE}en/pump/')}, {("HREFLANG_AWAY", "/pump/")}
    yield "broken variable in the title", {pump: page("pump", "undefined | Miller")}, {("BROKEN_TEXT", "/pump/")}
    yield "broken variable in the description", {pump: page("pump").replace("About pump", "Buy {{ product.name }} now")}, {("BROKEN_TEXT", "/pump/")}
    yield "word that only contains a broken value", {pump: page("pump", "pump nullification and undefinedness")}, set()
    yield "new page with a raw object", {"extra__index_dot_html": page("extra", "[object Object]"), pump: page("pump", links='<a href="/extra/">extra</a>')}, {("BROKEN_TEXT", "/extra/")}
    yield "new page about null", {"extra__index_dot_html": page("extra", "What null means"), pump: page("pump", links='<a href="/extra/">extra</a>')}, set()
    yield "field emptied in the markup", {pump: page("pump").replace('"name":"x"', '"name":""')}, {("SCHEMA_FIELD_LOST", "/pump/")}
    yield "title about something else", {pump: page("pump", "Entry 7")}, {("TITLE_OFF_TOPIC", "/pump/")}
    yield "page under an address without the slash", {pump: None, "pump_dot_html": page("pump", "").replace(f'canonical" href="{BASE}pump/', f'canonical" href="{BASE}pump'),
                                                            "index_dot_html": page("home", links=MENU.replace("/pump/", "/pump")).replace("/home/", "/"), "sitemap_dot_xml": SITEMAP.replace("/pump/", "/pump")}, {("ADDRESS_CHANGED", "/pump/"), ("TITLE_LOST", "/pump/")}
    yield "menu entry removed", {"index_dot_html": page("home", links=MENU.replace("/pump/", "#")).replace("/home/", "/")}, {("LINKS_LOST", "/pump/")}
    yield "links to /pump/index", {"index_dot_html": page("home", links=MENU.replace("/pump/", "/pump/index")).replace("/home/", "/")}, set()
    yield "page moved, links left to the redirect", {pump: None, "pumps__index_dot_html": page("pumps"), "sitemap_dot_xml": SITEMAP.replace("/pump/", "/pumps/"), "_redirects": "/pump/ /pumps/ 301\n"}, set()
    yield "links set to nofollow", {"index_dot_html": page("home", links=MENU.replace('href="/pump/"', 'rel="nofollow" href="/pump/"')).replace("/home/", "/")}, {("LINKS_LOST", "/pump/")}
    yield "sitemap entry removed", {"sitemap_dot_xml": SITEMAP.replace(f"<url><loc>{BASE}pump/</loc></url>", "")}, {("SITEMAP_DROPPED", "/pump/")}
    yield "new page without a link", {"extra__index_dot_html": page("extra")}, {("NEW_PAGE_UNLINKED", "/extra/")}
    yield "page deleted", {pump: None}, {("PAGE_LOST", "/pump/")}
    yield "page moved with _redirects", {pump: None, "pumps__index_dot_html": page("pumps"), "index_dot_html": page("home", links=MENU.replace("/pump/", "/pumps/")).replace("/home/", "/"),
                                         "_redirects": "# moved\n/pump/ /pumps/ 301\n"}, set()
    yield "wildcard redirect", {pump: None, "new__pump__index_dot_html": page("new/pump"), "index_dot_html": page("home", links=MENU.replace("/pump/", "/new/pump/")).replace("/home/", "/"),
                                "_redirects": "/pu* /new/pu:splat 301\n"}, set()
    yield "redirect to nothing", {pump: None, "_redirects": "/pump/ /gone/ 301\n"}, {("REDIRECT_DEAD", "/pump/")}
    yield "redirect loop", {pump: None, "_redirects": "/pump/ /pumps/ 301\n/pumps/ /pump/ 301\n"}, {("REDIRECT_DEAD", "/pump/")}
    yield "rewrite is no redirect", {pump: None, "_redirects": "/pump/ /valve/ 404\n"}, {("PAGE_LOST", "/pump/")}
    yield "meta refresh as redirect", {pump: f'<!doctype html><title>Moved</title><meta http-equiv="refresh" content="0; url={BASE}valve/">'}, set()
    yield "meta refresh to nothing", {pump: f'<!doctype html><title>Moved</title><meta http-equiv="refresh" content="0; url={BASE}gone/">'}, {("REDIRECT_DEAD", "/pump/")}


def log_line(ip, address, status, day=1, agent=AGENT, start=""):
    return f'{start}{ip} - - [{day:02d}/Dec/2026:10:00:00 +0000] "GET {address} HTTP/1.1" {status} 512 "-" "{agent}"\n'


def run_guard_cases(errors, tally):
    """Return the guard codes that were triggered. Failures are added to errors."""
    triggered = set()

    def check(tool, name, passed, detail=""):
        tally[tool] += 1
        if not passed:
            errors.append(f"{tool}: {name}: {str(detail)[:400]}")

    def run(tool, *args, env=None):
        return subprocess.run([sys.executable, str(SCRIPTS / tool), *map(str, args)], capture_output=True, text=True, encoding="utf-8", env=env)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        before = seo_guard.snapshot(write(tmp / "before", site()), BASE)[0]
        clean = before["pages"]["/pump/"]
        check("seo_guard.py", "record of a page", clean["index"] and clean["crawl"] and clean["canonical"] == "self" and clean["hreflang"] == {"de": "/de/pump/", "en": "/pump/"}
              and clean["schema"] == {"Product": ["name"]} and clean["linked_from"] == 1 and clean["clicks"] == 1 and clean["sitemap"], clean)

        def compare(folder, old=before):
            now, (_, resolve, facts) = seo_guard.snapshot(folder, BASE)
            rules = seo_guard.Redirects()
            if (folder / "_redirects").is_file():
                rules.read(folder / "_redirects")
            return {(code, path) for code, path, _ in seo_guard.compare(old, now, rules)}, now
        for number, (name, changed, expected) in enumerate(guard_cases()):
            found, _ = compare(write(tmp / f"g{number}", site(**changed)))
            triggered |= {code for code, _ in found}
            check("seo_guard.py", name, found == expected, sorted(found ^ expected))
        # The other direction, and link depth.
        closed = seo_guard.snapshot(write(tmp / "closed", site(pump__index_dot_html=page("pump", head='<meta name="robots" content="noindex">'),
                                                               robots_dot_txt=f"User-agent: *\nDisallow: /belt/\nSitemap: {BASE}sitemap.xml\n")), BASE)[0]
        found, _ = compare(tmp / "before", closed)
        triggered |= {code for code, _ in found}
        check("seo_guard.py", "private pages opened", found == {("NOINDEX_REMOVED", "/pump/"), ("ROBOTS_OPENED", "/belt/")}, found)
        chain = {"index_dot_html": page("home", links='<a href="/valve/">valve details</a>').replace("/home/", "/")}
        chain.update({f"{a}__index_dot_html": page(a, links=f'<a href="/{b}/">{b} details</a>') for a, b in zip(("valve", "belt", "filter"), ("belt", "filter", "pump"))})
        found, _ = compare(write(tmp / "deep", site(**chain)))
        triggered |= {code for code, _ in found}
        check("seo_guard.py", "page moved away from the home page", found == {("DEEPER", "/pump/")}, found)
        many = {f"p{i}__index_dot_html": page(f"p{i}", links='<a href="/pump/">pump details</a>') for i in range(12)}
        wide = seo_guard.snapshot(write(tmp / "wide", site(**many)), BASE)[0]
        few = {name: text.replace("/pump/", "#") if name[1:2].isdigit() and int(name.split("__")[0][1:]) > 3 else text for name, text in many.items()}
        found, _ = compare(write(tmp / "few", site(**few)), wide)
        triggered |= {code for code, _ in found}
        check("seo_guard.py", "most links to a page dropped", ("LINKS_DROPPED", "/pump/") in found, found)
        long = seo_guard.snapshot(write(tmp / "long", site(pump__index_dot_html=page("pump", text=WORDS * 12))), BASE)[0]
        found, _ = compare(tmp / "before", long)
        triggered |= {code for code, _ in found}
        check("seo_guard.py", "text cut to a third", found == {("CONTENT_SHRUNK", "/pump/")}, found)
        full = {f"p{i}__index_dot_html": page(f"p{i}", links='<a href="/pump/">pump</a>') for i in range(6)}
        long = seo_guard.snapshot(write(tmp / "full", site(**full)), BASE)[0]
        less = {n: t.replace(WORDS * 4, WORDS * 3) for n, t in full.items()}
        found, _ = compare(write(tmp / "less", site(**less)), long)
        triggered |= {code for code, _ in found}
        check("seo_guard.py", "six pages lose the same part", found == {("TEXT_BLOCK_LOST", f"/p{i}/") for i in range(6)}, found)
        # Builds of Next.js and VitePress: the file is pump.html, the address /pump.
        def flat(ending, sitemap=True):
            files = {"index.html": page("home", links=f'<a href="/pump{ending}">pump</a> <a href="/valve{ending}">valve</a>').replace("/home/", "/"), "404.html": "<title>Not found</title><p>Nothing here",
                     **{f"{n}.html": page(n).replace(f'canonical" href="{BASE}{n}/', f'canonical" href="{BASE}{n}{ending}') for n in ("pump", "valve")}}
            return {**files, "sitemap.xml": SITEMAP.replace("/</loc>", "</loc>")} if sitemap else files
        short = seo_guard.snapshot(write(tmp / "short", flat("")), BASE)[0]
        check("seo_guard.py", "address without .html, error page left out", set(short["pages"]) == {"/", "/pump", "/valve"} and short["pages"]["/pump"]["sitemap"] and short["pages"]["/pump"]["canonical"] == "self", short)
        named = seo_guard.snapshot(write(tmp / "named", flat(".html")), BASE)[0]
        found, _ = compare(tmp / "named", short)
        check("seo_guard.py", "same files, links with .html", set(named["pages"]) == {"/", "/pump.html", "/valve.html"} and not found, found)
        found, _ = compare(write(tmp / "unlisted", flat("", sitemap=False)), short)
        check("seo_guard.py", "sitemap lost on a site without .html", found == {("SITEMAP_DROPPED", "/pump"), ("SITEMAP_DROPPED", "/valve")}, found)
        first = json.loads(json.dumps(before))
        first["format"] = 1
        first.pop("source", None)
        for record in first["pages"].values():
            record["hreflang"], record["schema"] = sorted(record["hreflang"]), sorted(record["schema"])
        (tmp / "format1.json").write_text(json.dumps(first))
        found, _ = compare(tmp / "before", seo_guard.read_lock(tmp / "format1.json"))
        check("seo_guard.py", "lock file of version 9.2", not found, found)
        # Staging copies, other spellings of an address, redirect files.
        staging = seo_guard.snapshot(write(tmp / "staging", {n: t.replace(BASE, "https://preview.example.net/") for n, t in site().items()}), "https://preview.example.net/")[0]
        check("seo_guard.py", "staging copy equals the public site", not seo_guard.compare(before, staging, seo_guard.Redirects()))
        mixed = seo_guard.snapshot(tmp / "before", "https://preview.example.net/")[0]
        check("seo_guard.py", "staging copy that names the public site", not seo_guard.compare(before, mixed, seo_guard.Redirects()), seo_guard.compare(before, mixed, seo_guard.Redirects()))
        rules = seo_guard.Redirects()
        (tmp / "vercel.json").write_text('{"redirects":[{"source":"/blog/:slug","destination":"/articles/:slug","permanent":true},{"source":"/docs/:path*","destination":"/manual/:path*"},'
                                         '{"source":"/beta/","destination":"/x/","has":[{"type":"cookie","key":"b"}]}]}')
        (tmp / "map.csv").write_text("from,to\nhttps://example.com/a.b/x,/y/\n")
        rules.read(tmp / "vercel.json")
        rules.read(tmp / "map.csv")
        got = [rules.target(p) for p in ("/blog/hi", "/blog/hi/", "/docs/a/b", "/a.b/x", "/axb/x", "/beta/", "/blogs/hi")]
        (tmp / "netlify.toml").write_text('[build]\n  publish = "dist"\n\n[[redirects]]\n  from = "/old/*"\n  to = "/new/:splat"\n\n[[redirects]]\n  from = \'/app/*\'\n  to = "/index.html"\n  status = 200\n\n'
                                          '[[redirects]]\n  from = "/fr"\n  to = "/fr/"\n  status = 302\n  conditions = {Country = ["FR"]}\n')
        toml = seo_guard.Redirects()
        toml.read(tmp / "netlify.toml")
        check("seo_guard.py", "netlify.toml", [toml.target(p) for p in ("/old/a", "/app/x", "/fr")] == ["/new/a", None, None], (toml.exact, toml.patterns))
        check("seo_guard.py", "vercel.json and CSV", got == ["/articles/hi", "/articles/hi", "/manual/a/b", "/y/", None, None, None], got)
        flat_build = [d for c, p, d in seo_guard.compare(before, seo_guard.snapshot(write(tmp / "flat", {**site(pump__index_dot_html=None), "pump.html": page("pump")}), BASE)[0], seo_guard.Redirects()) if c == "ADDRESS_CHANGED"]
        check("seo_guard.py", "same page under another spelling", flat_build == ["→ /pump.html"], flat_build)
        # Command line.
        lock = tmp / "seo.lock.json"
        done = run("seo_guard.py", tmp / "before", "--base-url", BASE, "--save", lock)
        text = lock.read_text(encoding="utf-8")
        check("seo_guard.py", "lock file has one line per page", done.returncode == 0 and len(text.splitlines()) == 5 + 2 and json.loads(text) == before, done.stderr)
        shell = {n: page(n.split("/")[0], text="").replace("<h1>", "<!--").replace("</h1>", "-->") for n in ("a/index.html", "b/index.html", "index.html")}
        done = run("seo_guard.py", write(tmp / "shell", shell), "--base-url", BASE, "--save", tmp / "shell.json")
        check("seo_guard.py", "empty pages are named when saving", done.returncode == 0 and "without JavaScript" in done.stderr, done.stderr)
        check("seo_guard.py", "unchanged build passes", run("seo_guard.py", tmp / "before", "--base-url", BASE, "--against", lock).returncode == 0)
        bad = write(tmp / "bad", site(pump__index_dot_html=page("pump", head='<meta name="robots" content="noindex">')))
        summary = tmp / "summary.md"
        done = run("seo_guard.py", bad, "--base-url", BASE, "--against", lock, "--github", env=dict(os.environ, GITHUB_STEP_SUMMARY=str(summary)))
        check("seo_guard.py", "annotation and summary", done.returncode == 1 and "::error title=SEO guard NOINDEX_ADDED::1 page. " in done.stdout and "/pump/" in summary.read_text(encoding="utf-8"), done.stdout)
        done = run("seo_guard.py", bad, "--base-url", BASE, "--against", tmp / "before", "--allow", "NOINDEX_ADDED:/pump/*", "--json")
        check("seo_guard.py", "accepted change, folder instead of lock file", done.returncode == 0 and json.loads(done.stdout)["accepted"] == 1, done.stderr or done.stdout)
        check("seo_guard.py", "accepting elsewhere changes nothing", run("seo_guard.py", bad, "--base-url", BASE, "--against", lock, "--allow", "NOINDEX_ADDED:/belt/*").returncode == 1)
        check("seo_guard.py", "unknown code is refused", run("seo_guard.py", bad, "--base-url", BASE, "--against", lock, "--allow", "NOINDEX").returncode == 2)
        done = run("seo_guard.py", bad, "--base-url", BASE, "--against", tmp / "missing.json")
        check("seo_guard.py", "missing lock file", done.returncode == 2 and "--save" in done.stderr, done.stderr)
        (tmp / "broken.json").write_text("[]")
        check("seo_guard.py", "foreign file as lock", run("seo_guard.py", bad, "--base-url", BASE, "--against", tmp / "broken.json").returncode == 2)

        # Logs. 192.0.2.0/24 stands for Google here, 203.0.113.0/24 for everyone else.
        ranges = tmp / "ranges.json"
        ranges.write_text('{"creationTime":"2026-12-30T00:00:00","prefixes":[{"ipv4Prefix":"192.0.2.0/24"},{"ipv6Prefix":"2001:db8::/32"}]}')
        nets = log_review.networks(ranges)[0]

        def logs(name, text, site_folder=None, host=None, known=nets):
            path = tmp / name
            path.write_bytes(gzip.compress(text.encode()) if name.endswith(".gz") else text.encode())
            return log_review.review([path], known, host, site_folder, BASE)

        def codes(result):
            return {f["code"] for f in result["findings"]}
        calm = "".join(log_line("192.0.2.7", f"/p/{i}/", 200, 1 + i % 9) for i in range(40))
        result = logs("calm.log", calm + log_line("203.0.113.5", "/x", 404) * 30 + log_line("203.0.113.6", "/", 200, agent="Firefox") + "no log line\n")
        check("log_review.py", "real, fake and other visitors", (result["googlebot"], result["fake"], result["lines"], result["unread"], codes(result)) == (40, 30, 71, 1, set()), result)
        check("log_review.py", "no address of a visitor in the result", "203.0.113" not in json.dumps(result) and "192.0.2" not in json.dumps(result))
        check("log_review.py", "gzip and IPv6", logs("a.gz", log_line("2001:db8::1", "/", 200))["googlebot"] == 1)
        result = logs("host.log", log_line("192.0.2.7", "/", 200, start="shop.example.com:443 ") + log_line("192.0.2.7", "/", 200, start="blog.example.com:443 "), host="shop.example.com")
        check("log_review.py", "one host out of two", result["pages"] == 1 and result["other_hosts"] == {"blog.example.com": 1}, result)
        result = logs("error.log", calm + "".join(log_line("192.0.2.7", f"/p/{i}/", 503, 5) for i in range(9)) + log_line("192.0.2.7", "/robots.txt", 500))
        check("log_review.py", "server errors with their day", codes(result) == {"SERVER_ERRORS", "ROBOTS_UNAVAILABLE"} and "2026-12-05 (9)" in result["findings"][1]["text"], result["findings"])
        result = logs("waste.log", calm + "".join(log_line("192.0.2.7", f"/shoes/?color={i % 3}&sort=a&page={i}", 200) for i in range(30)) + "".join(log_line("192.0.2.7", f"/old/{i}", 301) for i in range(12))
                      + "".join(log_line("192.0.2.7", f"/none/{i}", 404) for i in range(12)))
        check("log_review.py", "parameters, redirects and missing pages", codes(result) == {"PARAMETER_CRAWL", "REDIRECT_CRAWL", "NOT_FOUND_CRAWL"} and any(e.startswith("sort=  30 requests, 30") for e in result["findings"][0]["examples"]), result["findings"])
        check("log_review.py", "only fakes or a proxy", codes(logs("cdn.log", log_line("203.0.113.5", "/", 200) * 5)) == {"NO_REAL_GOOGLEBOT"})
        result = logs("site.log", "".join(log_line("192.0.2.7", u, 200) for u in ("/", "/pump/", "/valve", "/belt/index.html")), tmp / "before")
        check("log_review.py", "pages never requested", codes(result) == {"NEVER_CRAWLED"} and result["findings"][0]["examples"] == ["/filter/  linked from 1 pages"], result["findings"])
        iis = ("#Software: IIS\n#Fields: date time cs-method cs-uri-stem cs-uri-query c-ip cs(User-Agent) sc-status\n2026-12-01 10:00:00 GET /x a=1 192.0.2.9 "
               "Mozilla/5.0+(compatible;+Googlebot/2.1) 200\n")
        front = ("#Version: 1.0\n#Fields: date time c-ip cs-method cs(Host) cs-uri-stem sc-status cs(User-Agent) cs-uri-query x-host-header\n2026-12-01\t10:00:00\t192.0.2.9\tGET\td1.cloudfront.net\t/x\t200\t"
                 "Mozilla/5.0%20(compatible;%20Googlebot/2.1)\t-\texample.com\n")
        first, second = logs("iis.log", iis), logs("front.log", front, host="example.com")
        check("log_review.py", "IIS and CloudFront", first["pages"] == second["pages"] == 1 and first["first_day"] == "2026-12-01", (first, second))
        plain = tmp / "common.log"
        plain.write_text('192.0.2.7 - - [01/Dec/2026:10:00:00 +0000] "GET / HTTP/1.1" 200 512\n')
        done = run("log_review.py", plain)
        check("log_review.py", "log without user agent", done.returncode == 2 and "combined" in done.stderr, done.stderr)
        done = run("log_review.py", tmp / "calm.log")
        check("log_review.py", "unconfirmed requests are labelled", done.returncode == 0 and "NOT confirmed" in done.stdout and "Crawl budget" in done.stdout, done.stdout + done.stderr)
        done = run("log_review.py", tmp / "broken.json")
        check("log_review.py", "file that is no log", done.returncode == 2, done.stdout)
    return triggered
