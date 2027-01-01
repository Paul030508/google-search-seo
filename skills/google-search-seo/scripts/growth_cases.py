"""Offline cases for site_crawl.py, site_review.py and gsc_opportunities.py. Run through validate_skill.py."""
from concurrent.futures import ThreadPoolExecutor
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import zipfile

from site_crawl import ACTION

SCRIPTS = Path(__file__).resolve().parent
BASE = "https://example.com/"
FILL = ("The visit covers oil filters belts and the pressure vessel while our technician explains every step and leaves "
        "a written report so that you can plan the next visit without stress ")


def html(title, h1, body, head="", nav='<a href="/">Start</a> <a href="/contact/">Contact</a>'):
    return (f'<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width"><title>{title}</title>{head}</head>'
            f"<body><nav>{nav}</nav><main><h1>{h1}</h1>{body}</main></body></html>")


CONTACT = html("Contact", "Contact", '<p>Call 0113 496 0000.</p>')
HOME = html("Compressor repair in Leeds | Miller", "Compressor repair in Leeds", '<p>From £189.</p><a href="/pump/">Pump repair</a>')
PUMP = html("Pump repair from £90 | Miller", "Pump repair", '<p>A pump repair costs £90.</p>')


def healthy(**changed):
    """A small site without findings, so every case can break exactly one thing."""
    files = {"index.html": HOME, "pump/index.html": PUMP, "contact/index.html": CONTACT}
    files.update({name.replace("__", "/") + ".html": text for name, text in changed.items()})
    return files


def review_cases():
    long_text = f"<p>{FILL * 5}</p>"
    town = "<p>We look after compressors in {0} and around. " + FILL * 2 + "Our team in {0} knows {0} well.</p>"
    other = html("Belt change | Miller", "Belt change", '<p>A pump repair is often cheaper than a new pump, 90 pounds on average.</p><a href="/pump/">Prices</a>')
    yield "healthy site", healthy(), {}, None
    yield "error pages and app shell are no pages", healthy(**{"404": "<title>404</title><title>Not found</title>", "200": "<div id=app></div><script src=/a.js></script>", "_not-found": "<title>404</title>"}), {}, {"MISSING_TITLE", "MULTIPLE_TITLES", "MISSING_H1", "NO_LINK_PATH", "EMPTY_INITIAL_HTML"}
    yield "soft hyphens and zero-width marks", healthy(pump__index=PUMP.replace("<h1>Pump repair", "<h1>Pum\u00adp re&shy;pair\u200b").replace("A pump repair costs £90", "Open 7 days a week")), {}, {"TITLE_H1_APART", "GENERIC_TITLE"}
    versions = '<link rel="alternate" hreflang="en-GB" href="https://example.com/gb/"><link rel="alternate" hreflang="en-US" href="https://example.com/us/">'
    market = {f"{c}/index.html": html("Valve sizes | Miller", "Valve sizes", f"<p>{FILL * 3} 7 parts</p>", versions + '<meta name="description" content="Sizes">') for c in ("gb", "us")}
    yield "two countries, one language", {**healthy(), **market}, {}, {"SWAPPED_NAMES", "NEAR_DUPLICATE", "SAME_TOPIC", "DUPLICATE_TITLE", "DUPLICATE_DESCRIPTION"}
    yield "the same without hreflang", {**healthy(), **{n: t.replace(versions, "") for n, t in market.items()}}, {"NEAR_DUPLICATE": "gb/", "DUPLICATE_TITLE": "gb/"}, None
    lists = {f"blog/{n}/index.html": html(f"{t} | Miller", t, f"<p>{FILL * 3} 7 posts</p><time>2026</time>") for n, t in (("tags/oil", "Oil posts"), ("authors/kim", "Kim posts"))}
    yield "lists of posts are no articles and no doorways", {**healthy(), **lists}, {"NEAR_DUPLICATE": "blog/tags/oil/"}, {"NO_AUTHOR", "SWAPPED_NAMES"}
    yield "generic home title", healthy(index=HOME.replace("Compressor repair in Leeds | Miller", "Welcome")), {"GENERIC_TITLE": ""}, None
    chapters = {f"c{i}/index.html": html(f"Chapter{i} | Miller manual", f"Chapter{i}", f"<p>Part {i}</p>") for i in range(5)}
    yield "hub that carries the shared name", {**healthy(), **chapters, "manual/index.html": html("Miller manual", "Miller manual", "<p>7 parts</p>")}, {}, {"GENERIC_TITLE"}
    yield "company name instead of the topic", {**healthy(), **chapters, "manual/index.html": html("Miller manual", "Valve sizes", "<p>7 parts</p>")}, {"GENERIC_TITLE": "manual/"}, None
    yield "short product name is a topic", healthy(pump__index=PUMP.replace("Pump repair from £90 | Miller", "jq | Miller")), {}, {"GENERIC_TITLE"}
    offer = '<script type="application/ld+json">{"@type":"Product","name":"Pump","offers":{"@type":"Offer","price":"%s","priceCurrency":"GBP"}}</script></head>'
    for shown, price in (("£1,099.00", "1099"), ("1.099,50 €", "1099.50"), ("CHF 1’099", "1099.00"), ("1 099,00 €", "1099"), ("£90", "90.00")):
        text = PUMP.replace("£90", shown).replace("</head>", offer % price)
        yield f"markup price shown as {shown}", healthy(pump__index=text), {}, {"PRICE_NOT_VISIBLE"}
    yield "markup with another price", healthy(pump__index=PUMP.replace("</head>", offer % "79.00")), {"PRICE_NOT_VISIBLE": "pump/"}, None
    for card, page_price, codes in (("from £90", "£90", set()), ("from £80", "£90", {"PRICE_TEASER"}), ("from £90.00", "£90", set()), ("save £20 on repairs", "£90", set()), ("from €80", "£90", set()), ("from £80", "a fair price", set())):
        teaser = HOME.replace("</main>", f'<div class="card"><a href="/pump/"><h3>Pump repair</h3><p>{card}</p></a></div></main>')
        yield f"card says {card}, page says {page_price}", healthy(index=teaser, pump__index=PUMP.replace("£90", page_price)), {c: "" for c in codes}, {"PRICE_TEASER"} - codes
    for shown, href, wrong in (("0113 496 0000", "tel:+441134960000", False), ("Call +44 (0)113 496 0000 today", "tel:00441134960000", False), ("0113 496 0000", "tel:+44-113-496-0099", True), ("0711 1234-0", "tel:+497111234", False), ("+49 711 123400 or +49 711 123401", "tel:+49711123401", False),
                                ("Call us", "tel:+441134960099", False), ("info@example.com", "MAILTO:Info@example.com?subject=Pump", False), ("info@example.com", "mailto:info@example.org", True), ("Write to us", "mailto:info@example.org", False)):
        yield f"link shows {shown} and opens {href}", healthy(pump__index=PUMP.replace("</main>", f'<p>Contact: <a href="{href}">{shown}</a></p></main>')), {"CONTACT_LINK": "pump/"} if wrong else {}, None if wrong else {"CONTACT_LINK"}
    nested = PUMP.replace("<h1>Pump repair</h1>", "<h1>\n  <strong>Pump <em>repair</em></strong>\n</h1>")
    yield "heading text in nested elements", healthy(pump__index=nested), {}, {"NO_H1", "TITLE_H1_APART"}
    vague = '<p>The pump works in winter and summer, <a href="/pump/">plus</a> or <a href="/pump/#continue">continue</a> with the valve.</p></main>'
    yield "word that is no filler here", healthy(index=HOME.replace("</main>", vague)), {}, {"WEAK_ANCHOR"}
    yield "same word on a French page", healthy(index=HOME.replace("</main>", vague).replace('lang="en"', 'lang="fr"')), {"WEAK_ANCHOR": ""}, None
    commands = {f"{n.lower().replace(' ', '-')}/index.html": html(f"{n} | Miller", n, f"<p>Creates object {i}.</p>") for i, n in enumerate(("CREATE TABLE", "CREATE TABLE AS"))}
    yield "two commands", {**healthy(), **commands}, {}, {"SAME_TOPIC"}
    slogan = {f"{n}/index.html": html(f"{n} oil | Miller", "Small fast reliable machines", f"<p>{n} costs £{i}.</p>") for i, n in enumerate(("Winter", "Summer"), 5)}
    yield "slogan as heading, own titles", {**healthy(), **slogan}, {}, {"SAME_TOPIC"}
    series = {f"r{n}/index.html": html(f"Release {n} changes | Miller", f"Release {n} changes", f"<p>Valve {n} was replaced.</p>") for n in ("14-1", "14-2")}
    yield "releases of a series", {**healthy(), **series}, {}, {"SAME_TOPIC"}
    yield "title and heading disagree", healthy(pump__index=html("Pump repair | Miller", "Winter offers", "<p>Oil from £9.</p>")), {"TITLE_H1_APART": "pump/"}, None
    shared = {f"p{i}/index.html": html(f"Topic{i} | Miller", "Miller Compressors", f"<p>Fact {i}</p>") for i in range(5)}
    yield "site name as heading", {**healthy(), **shared}, {"SHARED_H1": None}, {"SAME_TOPIC", "TITLE_H1_APART"}
    twin = html("Pump repair cost | Miller", "Pump repair cost", "<p>From £80 on weekdays.</p>")
    yield "two pages for one topic", {**healthy(pump__index=PUMP.replace("Pump repair from £90", "Pump repair cost").replace("<h1>Pump repair", "<h1>Pump repair cost")),
                                       "cost/index.html": twin}, {"SAME_TOPIC": None}, None
    kits = {f"{n}/index.html": html(f"Plugin {n} | Miller", n, f"<p>Version {i}</p>") for i, n in enumerate(("org.pump.kit", "org.pump.kit.test"))}
    yield "names that contain each other", {**healthy(), **kits}, {}, {"SAME_TOPIC"}
    yield "different topics", {**healthy(), "cost/index.html": other}, {}, {"SAME_TOPIC", "NEAR_DUPLICATE"}
    towns = {f"{t.lower()}/index.html": html(f"Service {t} | Miller", f"Service in {t}", town.format(t)) for t in ("Leeds", "York")}
    yield "only the town changes", {**healthy(), **towns}, {"SWAPPED_NAMES": "york/"}, {"NEAR_DUPLICATE"}
    copy = html("Older text | Miller", "Older text", town.format("Hull") + "<p>One additional closing remark about invoices, deadlines, parking, weather, music, sport, travel and food.</p>")
    yield "same text twice", {**healthy(), "a/index.html": copy, "b/index.html": copy}, {"NEAR_DUPLICATE": "a/"}, {"SWAPPED_NAMES"}
    versions = {f"{n}/index.html": copy.replace("<head>", '<head><link rel="canonical" href="https://example.com/a/">') for n in "ab"}
    yield "declared versions", {**healthy(), **versions}, {}, {"NEAR_DUPLICATE"}
    chain = {f"c{i}/index.html": html(f"Chapter{i} | Miller", f"Chapter{i}", f'<p>Part {i}</p><a href="/c{i + 1}/">Chapter{i + 1}</a>') for i in range(5)}
    start = HOME.replace("</main>", '<a href="/c0/">Chapter0</a></main>')
    yield "deep chain", {**healthy(index=start), **chain}, {"DEEP_PAGE": "c4/"}, None
    yield "page without a path", {**healthy(), "lost/index.html": other}, {"NO_LINK_PATH": "lost/"}, None
    yield "link only in the menu", {**healthy(index=HOME.replace('<a href="/contact/">', '<a href="/belt/">Belts</a> <a href="/contact/">')),
                                     "belt/index.html": other, "valve/index.html": html("Valve sizes | Miller", "Valve sizes", "<p>Valves from 6 mm.</p>")}, {"NO_CONTEXT_LINK": "belt/"}, None
    yield "vague link text", healthy(index=HOME.replace(">Pump repair</a>", ">Read more</a>")), {"WEAK_ANCHOR": ""}, None
    yield "nofollow on own page", healthy(index=HOME.replace('<a href="/pump/">', '<a rel="nofollow" href="/pump/">')), {"NOFOLLOW_INTERNAL": ""}, None
    yield "thin page", healthy(pump__index=html("Pump repair | Miller", "Pump repair", "<p>We repair pumps.</p>")), {"THIN_MAIN": "pump/"}, None
    yield "short page with a fact", healthy(), {}, {"THIN_MAIN", "NO_FACTS"}
    yield "long page without a fact", healthy(pump__index=html("Pump repair | Miller", "Pump repair", long_text)), {"NO_FACTS": "pump/", "NO_NEXT_STEP": "pump/"}, {"THIN_MAIN"}
    yield "promises", healthy(index=HOME.replace("<p>", "<p>Your reliable partner for innovative solutions. ")), {"EMPTY_PROMISES": ""}, None
    yield "German promises", healthy(index=HOME.replace("<p>", "<p>Ihr kompetenter Partner mit höchster Qualität, alles aus einer Hand. ")), {"EMPTY_PROMISES": ""}, None
    yield "greeting", healthy(index=HOME.replace("<p>", "<p>Welcome to our website, we are glad you are here. ")), {"SLOW_START": ""}, None
    photo = '<img src="/a.jpg" alt="Shop" width="900" height="600" {}>'
    yield "late main image", healthy(index=HOME.replace("<p>", photo.format('loading="lazy"') + "<p>")), {"HERO_LAZY": ""}, None
    yield "logo may load late", healthy(index=HOME.replace("<p>", '<img src="/logo.png" alt="" width="900" height="90" loading="lazy">' + photo.format("") + "<p>")), {}, {"HERO_LAZY"}
    yield "late image below the main content", healthy(index=HOME.replace("</main>", "</main>" + photo.format('loading="lazy"'))), {}, {"HERO_LAZY"}
    yield "image address only in a script attribute", healthy(index=HOME.replace("<p>", '<img data-src="/a.jpg" alt="Shop" width="900" height="600"><p>')), {"HERO_NOT_IN_HTML": ""}, None
    yield "image without size", healthy(index=HOME.replace("<p>", '<img src="/a.jpg" alt="Shop"><p>')), {"IMAGE_NO_SIZE": ""}, None
    yield "blocking script", healthy(index=HOME.replace("</head>", '<script src="/a.js"></script></head>')), {"BLOCKING_SCRIPTS": ""}, None
    yield "deferred and module scripts", healthy(index=HOME.replace("</head>", '<script defer src="/a.js"></script><script type="module" src="/b.js"></script></head>')), {}, {"BLOCKING_SCRIPTS"}
    yield "heavy HTML", healthy(pump__index=PUMP.replace("</main>", "<!--" + "x" * 1_000_001 + "--></main>")), {"HEAVY_HTML": "pump/"}, None
    anonymous = {name: text.replace('<a href="/contact/">Contact</a>', "") for name, text in healthy().items() if "contact" not in name}
    yield "nobody responsible", {**anonymous, "belt/index.html": other.replace('<a href="/contact/">Contact</a>', "")}, {"NO_IDENTITY": ""}, None
    post = html("Belt wear | Miller", "Belt wear", '<p>A belt lasts 4,000 hours.</p><time datetime="2026-01-01">1 January</time>')
    yield "article without author", {**healthy(), "blog/belt/index.html": post}, {"NO_AUTHOR": "blog/belt/", "SCHEMA_CANDIDATE": "blog/belt/"}, None
    yield "software manual under /guide/ is no article", {**healthy(), "guide/belt/index.html": post}, {}, {"NO_AUTHOR"}
    yield "article with byline", {**healthy(), "blog/belt/index.html": post.replace("<p>", '<p class="byline">By Sam</p><p>')}, {}, {"NO_AUTHOR"}
    yield "shop page without markup", healthy(pump__index=PUMP.replace("</main>", "<button>Add to cart</button></main>")), {"SCHEMA_CANDIDATE": "pump/"}, None
    yield "audit findings are included", healthy(pump__index=PUMP.replace("</head>", '<meta name="robots" content="noindex"></head>')), {"NOINDEX_PRESENT": "pump/"}, None


class Site(BaseHTTPRequestHandler):
    """A deliberately awkward server. It records every request."""
    pages, seen, agents = {}, [], []

    def do_GET(self):
        self.seen.append(self.path)
        self.agents.append(self.headers["User-Agent"])
        status, headers, body = self.pages.get(self.path, (404, {}, "<h1>Gone</h1>"))
        data = body.encode() if isinstance(body, str) else body
        self.send_response(status)
        for name, value in {"Content-Type": "text/html; charset=utf-8", "Content-Length": str(len(data)), **headers}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


def run(name, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / name), *map(str, args)], capture_output=True, encoding="utf-8",
                          errors="replace", timeout=60)


def crawl_cases(tmp, check):
    """One server and several crawls. check(tool, name, passed, detail) records each case."""
    def serve(pages):
        handler = type("Handler", (Site,), dict(pages=pages, seen=[], agents=[]))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server, handler, f"http://127.0.0.1:{server.server_port}/"

    def crawl(url, out, *more):
        return run("site_crawl.py", url, tmp / out, "--allow-local", "--delay", "0", *more)

    links = "".join(f'<a href="{h}">{t}</a> ' for h, t in (
        ("/old", "Old address"), ("/broken", "Broken"), ("/hidden/", "Hidden"), ("/private/x", "Private"), ("/logout", "Log out"),
        ("/list?sort=1", "Sorted"), ("/a.pdf", "PDF"), ("https://example.org/", "Elsewhere"), ("/new/", "New address"), ("//[", "Malformed")))
    big = html("Large page | Miller", "Large page", "<p>5 facts</p>" + "<!-- padding -->" * 900)
    server, handler, url = serve({
        "/": (200, {}, HOME.replace("</main>", links + "</main>")), "/pump/": (200, {}, PUMP), "/contact/": (200, {}, CONTACT),
        "/old": (301, {"Location": "/new/"}, ""), "/new/": (200, {}, big),
        "/hidden/": (200, {"X-Robots-Tag": "noindex"}, PUMP.replace("Pump repair", "Valve repair")),
        "/robots.txt": (200, {"Content-Type": "text/plain"}, "User-agent: *\nDisallow: /private/\n"),
        "/sitemap.xml": (200, {"Content-Type": "application/xml"}, ""),
    })
    # A sitemap needs absolute addresses, and the port is known only now.
    handler.pages["/sitemap.xml"] = (200, {"Content-Type": "application/xml"},
                                     f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>{url}only-listed/</loc></url></urlset>')
    handler.pages["/only-listed/"] = (200, {}, html("Listed page | Miller", "Listed page", "<p>7 facts</p>"))
    done = crawl(url, "copy")
    log = json.loads((tmp / "copy/crawl.json").read_text(encoding="utf-8")) if done.returncode == 0 else {}
    if not log:
        server.shutdown()
        return check("site_crawl.py", "copies a site", False, done.stderr)
    by_url = {p["url"].replace(url, "/"): p for p in log.get("pages", [])}
    check("site_crawl.py", "complete copy", done.returncode == 0 and log["complete"], done.stderr)
    check("site_crawl.py", "obeys robots.txt", "/private/x" not in handler.seen and log["skipped"]["robots"] > 0, handler.seen)
    check("site_crawl.py", "leaves actions, queries and files alone",
          ACTION.search("/remove-item/5") and ACTION.search("/my-account/login.php") and not ACTION.search("/mesh-planting-basket/") and not ACTION.search("/guides/remove-algae/") and not {"/logout", "/list?sort=1", "/a.pdf"} & set(handler.seen), handler.seen)
    check("site_crawl.py", "asks for each address once", len(handler.seen) == len(set(handler.seen)), handler.seen)
    check("site_crawl.py", "names itself without claiming to be Googlebot", all("google-search-seo-review" in a and "Googlebot" not in a for a in handler.agents), handler.agents[:1])
    check("site_crawl.py", "records redirects and errors", by_url["/old"].get("to") == url + "new/" and by_url["/broken"]["status"] == 404, by_url)
    check("site_crawl.py", "marks pages found only in the sitemap", by_url["/only-listed/"]["found_by"] == "sitemap", by_url)
    done = run("site_review.py", tmp / "copy", "--json")
    report = json.loads(done.stdout) if done.returncode == 0 else dict(plan=[])
    found = {item["code"]: [w.replace(url, "/") for w in item["where"]] for item in report["plan"]}
    for code, place in (("BROKEN_LINK", "/"), ("LINK_TO_REDIRECT", "/"), ("HTTP_NOINDEX", "/hidden/"), ("NOT_COMPRESSED", "/new/"), ("NO_LINK_PATH", "/only-listed/")):
        check("site_review.py", f"crawl shows {code}", place in found.get(code, []), done.stderr or found)
    server.shutdown()

    server, handler, url = serve({"/": (200, {}, HOME), "/robots.txt": (200, {}, "<!doctype html><title>App</title>"),
                                  "/pump/": (200, {"Content-Encoding": "gzip"}, gzip.compress(PUMP.encode())),
                                  "/sitemap.xml": (200, {}, "SITEMAP"), "/dead/": (410, {}, "gone")})
    handler.pages["/sitemap.xml"] = (200, {}, f"<urlset><url><loc>{url}dead/</loc></url></urlset>")
    done = crawl(url, "app")
    report = json.loads(run("site_review.py", tmp / "app", "--json").stdout)
    codes = {item["code"] for item in report["plan"]}
    check("site_review.py", "HTML instead of robots.txt", "ROBOTS_IS_HTML" in codes, codes)
    check("site_review.py", "listed page that answers with an error", "PAGE_ERROR" in codes, codes)
    check("site_crawl.py", "reads compressed pages", "Pump repair" in (tmp / "app/site/pump/index.html").read_text(encoding="utf-8"), done.stderr)
    done = crawl(url, "few", "--max-pages", "1")
    log = json.loads((tmp / "few/crawl.json").read_text(encoding="utf-8"))
    check("site_crawl.py", "says when the copy is partial", not log["complete"] and log["known_but_not_fetched"] > 0 and "Partial" in done.stdout, done.stdout)
    report = json.loads(run("site_review.py", tmp / "few", "--json").stdout)
    check("site_review.py", "partial copy raises no missing-page alarm",
          not {"NO_LINK_PATH", "BROKEN_LOCAL_LINK", "NO_CONTEXT_LINK"} & {i["code"] for i in report["plan"]}, report["plan"])
    check("site_crawl.py", "keeps an existing folder", crawl(url, "few").returncode == 2)
    log["pages"][0]["file"] = "../../outside.html"
    (tmp / "few/crawl.json").write_text(json.dumps(log), encoding="utf-8")
    check("site_review.py", "refuses a log that points outside", run("site_review.py", tmp / "few").returncode == 2)
    server.shutdown()

    # A test server whose pages name the public site, as a production build does.
    public = "https://shop.example/"
    server, handler, url = serve({
        "/": (200, {}, HOME.replace('href="/pump/"', f'href="{public}pump/"').replace("</head>", f'<link rel="canonical" href="{public}"></head>')), "/pump/": (200, {}, PUMP), "/contact/": (200, {}, CONTACT),
        "/robots.txt": (200, {"Content-Type": "text/plain"}, f"Sitemap: {public}map.xml\n"), "/moved/": (301, {"Location": public + "pump/"}, ""),
        "/map.xml": (200, {}, f"<urlset><url><loc>{public}listed/</loc></url><url><loc>{public}moved/</loc></url><url><loc>https://other.example/</loc></url></urlset>"),
        "/listed/": (200, {}, html("Listed page | Miller", "Listed page", "<p>7 facts</p>"))})
    done = crawl(url, "own", "--public-url", public)
    log = json.loads((tmp / "own/crawl.json").read_text(encoding="utf-8")) if done.returncode == 0 else dict(pages=[])
    got = {p["url"]: p.get("to") for p in log["pages"]}
    check("site_crawl.py", "own server under its public address", got == {public: None, public + "pump/": None, public + "contact/": None, public + "listed/": None, public + "moved/": public + "pump/"}
          and log["base_url"] == log["home"] == public, done.stderr or got)
    done = run("site_review.py", tmp / "own", "--json")
    codes = {item["code"] for item in json.loads(done.stdout)["plan"]} if done.returncode == 0 else {"-"}
    check("site_review.py", "own server raises no alarm about the host", not codes & {"-", "CANONICAL_OTHER_ORIGIN", "BROKEN_LINK"}, done.stderr or codes)
    server.shutdown()

    for name, pages, words in (
            ("stops on refusal", {"/": (403, {}, "no")}, "403"),
            ("stops when robots.txt fails", {"/": (200, {}, HOME), "/robots.txt": (503, {}, "")}, "503"),
            ("recognises a bot check", {"/": (200, {}, "<title>Just a moment...</title><p>Checking your browser</p>")}, "bot check"),
            ("respects a full block", {"/": (200, {}, HOME), "/robots.txt": (200, {}, "User-agent: *\nDisallow: /\n")}, "robots.txt")):
        server, handler, url = serve(pages)
        done = crawl(url, name.replace(" ", "-"))
        check("site_crawl.py", name, done.returncode == 2 and words in done.stderr and len(handler.seen) <= 3, done.stderr)
        server.shutdown()
    server, handler, url = serve({"/": (200, {}, HOME), "/pump/": (429, {}, ""), "/contact/": (200, {}, CONTACT)})
    handler.pages["/"] = (200, {}, HOME.replace("<nav>", '<nav><a href="/pump/">Pump</a>'))
    done = crawl(url, "busy")
    check("site_crawl.py", "stops at 429", handler.seen[-1] == "/pump/" and "429" in done.stdout, handler.seen)
    server.shutdown()
    check("site_crawl.py", "private address needs permission", "not a public address" in run("site_crawl.py", "http://127.0.0.1:9/", tmp / "no").stderr)
    check("site_crawl.py", "minimum delay on public sites", run("site_crawl.py", BASE, tmp / "no", "--delay", "0").returncode == 2)


def table(rows, header="Top queries,Clicks,Impressions,CTR,Position"):
    return header + "\n" + "\n".join(",".join(str(c) for c in row) for row in rows) + "\n"


def opportunity_cases(tmp, check):
    tool = "gsc_opportunities.py"

    def ask(name, text, *more):
        path = tmp / name
        path.write_bytes(text if isinstance(text, bytes) else text.encode())
        done = run(tool, path, *more)
        return done, json.loads(done.stdout) if done.returncode == 0 else {}

    top = [(f"belt kind{i}", 100, 1000, "10%", "3.0") for i in range(8)]
    weak = ("belt price", 20, 1000, "2%", "3.1")
    done, data = ask("own.csv", table(top + [weak]))
    check(tool, "finds a weak click rate by the site's own average", [r["query"] for r in data["low_click_rate"]] == ["belt price"]
          and data["low_click_rate"][0]["clicks_at_own_average"] == 100, done.stderr or data)
    done, data = ask("small.csv", table(top[:3] + [weak]))
    check(tool, "too few rows give no verdict", data["low_click_rate"] == []
          and data["own_click_rate_by_position"]["3"]["ctr_percent"] is None, data)
    done, data = ask("noise.csv", table(top + [("belt colour", 2, 40, "5%", "3.0")]))
    check(tool, "chance is not a finding", data["low_click_rate"] == [], data)
    near = [("pump repair cost", 4, 3000, "0.1%", "8,4"), ("pump repair price list", 1, 900, "0.1%", "12.0"), ("rare", 0, 10, "0%", "5")]
    done, data = ask("near.csv", '"' + table(top + near).replace(",", '","').replace("\n", '"\n"').rstrip('"').replace('8","4', "8,4"))
    check(tool, "reads decimal commas and orders by demand", [r["query"] for r in data.get("close_to_top", [])] == ["pump repair cost", "pump repair price list"]
          and data["close_to_top"][0]["position"] == 8.4 and data["close_to_top"][0]["clicks_at_own_position_3_rate"] == 300, done.stderr or data)
    done, data = ask("brand.csv", table(top + [("Miller belts", 900, 1000, "90%", "1.0")]), "--brand", "miller")
    check(tool, "brand queries stay apart", data["brand"]["rows"] == 1 and data["protect"][0]["query"] != "Miller belts", data)
    asked = [("how long does a belt last", 3, 700, "0%", "9"), ("wie lange hält ein riemen", 1, 300, "0%", "9")]
    done, data = ask("ask.csv", table(top + asked))
    check(tool, "lists questions", len(data["questions"]) == 2, data)
    done, data = ask("topic.csv", table(top + [("pump repair", 1, 500, "0%", "9"), ("repair pump cost", 1, 400, "0%", "9"), ("valve", 1, 300, "0%", "9")]))
    check(tool, "groups variations of one topic", any(t["queries"] == 2 and t["impressions"] == 900 for t in data["topics"]), data["topics"])
    pair = [("pump repair", "https://example.com/pump/", 9, 600, "8.0"), ("pump repair", "https://example.com/cost/", 3, 400, "11.0"), ("belt", "https://example.com/", 5, 500, "2.0")]
    done, data = ask("pair.csv", table(pair, "query,page,clicks,impressions,position"))
    check(tool, "shows competing pages", len(data["several_pages"]) == 1 and len(data["several_pages"][0]["pages"]) == 2, data)
    site = tmp / "site"
    for name, text in healthy().items():
        (site / name).parent.mkdir(parents=True, exist_ok=True)
        (site / name).write_text(text, encoding="utf-8")
    done, data = ask("fit.csv", table([("pump repair emergency", 2, 800, "0%", "9.0")]), "--site", site, "--base-url", BASE)
    row = data["close_to_top"][0]
    check(tool, "names the page and the missing word", row["best_page"] == BASE + "pump/" and row["words_missing"]["title"] == ["emergency"]
          and row["match"].startswith("guessed"), data)
    with zipfile.ZipFile(tmp / "export.zip", "w") as z:
        z.writestr("Queries.csv", table(top))
        z.writestr("Pages.csv", table([("https://example.com/", 5, 50, "10%", "2")], "Top pages,Clicks,Impressions,CTR,Position"))
        z.writestr("Filters.csv", "Filter,Value\nSearch type,Web\n")
    done = run(tool, tmp / "export.zip")
    check(tool, "reads the ZIP download", done.returncode == 0 and "web" in json.dumps(json.loads(done.stdout)["filters"]).lower(), done.stderr)
    for name, text in (("unclear number", table([("a", 1, 10, "1%", "1.234,5")])), ("more clicks than impressions", table([("a", 11, 10, "1%", "1")])),
                       ("position missing", table([("a", 1, 10)], "Query,Clicks,Impressions")), ("repeated query", table([("a", 1, 10, "1%", "1")] * 2)),
                       ("two periods", table([("a", 1, 10, 2, 20, "1")], "Query,Clicks,Impressions,Clicks,Impressions,Position"))):
        done, _ = ask("bad.csv", text)
        check(tool, "refuses " + name, done.returncode == 2 and "Traceback" not in done.stderr, done.stderr)


def run_cases(errors, tally):
    """Return the review codes that were triggered. Failures are added to errors."""
    triggered, lock = set(), threading.Lock()

    def check(tool, name, passed, detail=""):
        with lock:
            tally[tool] += 1
            if not passed:
                errors.append(f"{tool}: {name}: {str(detail)[:400]}")

    def one(folder, name, files, required, absent):
        for path, text in files.items():
            target = folder / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        done = run("site_review.py", folder, "--base-url", BASE, "--json")
        if done.returncode:
            return check("site_review.py", name, False, done.stderr)
        found = {item["code"]: item["where"] for item in json.loads(done.stdout)["plan"]}
        with lock:
            triggered.update(found)
        wrong = [c for c, place in required.items() if c not in found or place is not None and BASE + place not in found[c]]
        noise = set(found) & (absent or set())
        if name == "healthy site":
            noise = set(found) - {"MISSING_DESCRIPTION", "MISSING_CANONICAL", "SCHEMA_CANDIDATE"}
        check("site_review.py", name, not wrong and not noise, dict(missing=wrong, unexpected=noise, found=found))

    with tempfile.TemporaryDirectory() as td, ThreadPoolExecutor(max_workers=6) as pool:
        tmp = Path(td)
        jobs = [pool.submit(one, tmp / f"case{i}", *case) for i, case in enumerate(review_cases())]
        for part in ("crawl", "gsc"):
            (tmp / part).mkdir()
        jobs += [pool.submit(crawl_cases, tmp / "crawl", check), pool.submit(opportunity_cases, tmp / "gsc", check)]
        for job in jobs:
            job.result()
        # The before and after comparison keeps removed pages apart from repaired ones.
        old, new = tmp / "old", tmp / "new"
        for folder, files in ((old, healthy(index=HOME.replace("Compressor repair in Leeds | Miller", "Home"), lost__index=PUMP.replace("Pump", "Valve"))), (new, healthy())):
            for path, text in files.items():
                (folder / path).parent.mkdir(parents=True, exist_ok=True)
                (folder / path).write_text(text, encoding="utf-8")
        run("site_review.py", old, "--base-url", BASE, "--save", tmp / "old.json")
        done = run("site_review.py", new, "--base-url", BASE, "--compare", tmp / "old.json", "--json")
        result = json.loads(done.stdout)["comparison"] if done.returncode == 0 else {}
        check("site_review.py", "comparison", result.get("resolved", {}).get("GENERIC_TITLE") == 1 and result["page_removed"].get("NO_LINK_PATH") == 1
              and not result["new"], done.stderr or result)
        (tmp / "other.json").write_text('{"plan": 3}')
        done = run("site_review.py", new, "--base-url", BASE, "--compare", tmp / "other.json")
        check("site_review.py", "comparison with a file that is no review", done.returncode == 2 and "no review saved with --save" in done.stderr, done.stderr)
        done = run("site_review.py", new, "--base-url", "https://example.org/", "--compare", tmp / "old.json")
        check("site_review.py", "comparison with another site is refused", done.returncode == 2, done.stdout)
        (tmp / "pages.csv").write_text(table([(BASE + "pump/", 5, 900, "1%", "9"), (BASE, 1, 10, "1%", "9")], "Top pages,Clicks,Impressions,CTR,Position"), encoding="utf-8")
        done = run("site_review.py", new, "--base-url", BASE, "--gsc", tmp / "pages.csv", "--json")
        pages = json.loads(done.stdout)["pages"] if done.returncode == 0 else [{}]
        check("site_review.py", "Search Console data sets the order", pages[0].get("page") == BASE + "pump/" and pages[0]["impressions"] == 900, done.stderr)
        done = run("site_review.py", new)
        check("site_review.py", "asks for the address of a build", done.returncode == 2 and "--base-url" in done.stderr, done.stderr)
        text = PUMP.replace("</main>", "<p>Before a repair we check whether a belt change is enough. A belt change costs 40 pounds.</p></main>")
        link = html("Belt change | Miller", "Belt change", "<p>A belt change takes 30 minutes. We check the pump, the repair history and the belt.</p>")
        for path, body in {"pump/index.html": text, "belt/index.html": link}.items():
            (new / path).parent.mkdir(parents=True, exist_ok=True)
            (new / path).write_text(body, encoding="utf-8")
        done = run("site_review.py", new, "--base-url", BASE, "--json")
        hints = json.loads(done.stdout)["link_suggestions"] if done.returncode == 0 else []
        check("site_review.py", "suggests a link where the words already stand",
              any(h["source"] == BASE + "pump/" and h["target"] == BASE + "belt/" and h["words"] == "belt change" for h in hints), done.stderr or hints)
    # Codes that only a server can produce are checked by name in crawl_cases.
    return triggered | {"BROKEN_LINK", "LINK_TO_REDIRECT", "HTTP_NOINDEX", "NOT_COMPRESSED", "ROBOTS_IS_HTML", "PAGE_ERROR"}
