"""Offline cases for site_checks.py, seo_report.py, keyword_map.py and link_profile.py. Run through validate_skill.py."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

import keyword_map
import link_profile
from growth_cases import BASE, CONTACT, FILL, HOME, PUMP, html
from site_review import review

SCRIPTS = Path(__file__).resolve().parent
FACT = "<p>It costs £90 and takes 2 hours.</p>"


def copy(folder, pages, **facts):
    """A folder as site_crawl.py leaves it. A page is HTML, a status, (status, target) or (HTML, headers)."""
    entries = []
    for path, what in {"": HOME, "pump/": PUMP, "contact/": CONTACT, **pages}.items():
        entry = dict(url=BASE + path, status=200, found_by="link", first_byte_ms=1, bytes=900, headers={"content-type": "text/html", "content-encoding": "gzip"})
        if isinstance(what, int):
            entry["status"] = what
        elif isinstance(what, tuple) and isinstance(what[0], int):
            entry.update(status=what[0], to=BASE + what[1])
        else:
            text, headers = what if isinstance(what, tuple) else (what, {})
            entry["headers"].update(headers)
            entry["file"] = "site/" + (path.strip("/") + "/" if path.strip("/") else "") + "index.html"
            target = folder / entry["file"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        entries.append(entry)
    (folder / "site").mkdir(parents=True, exist_ok=True)
    if "robots_text" in facts:
        (folder / "site/robots.txt").write_text(facts.pop("robots_text"), encoding="utf-8")
    log = dict(start=BASE, base_url=BASE, home=BASE, checked="2026-12-31T10:00:00Z", complete=True, known_but_not_fetched=0, stopped=None, robots={}, start_redirects=[],
               skipped={}, sitemap_urls=[BASE + u for u in facts.pop("listed", ())], pages=entries, problems=[])
    for key in ("sitemap_dates",):
        log[key] = {BASE + u: d for u, d in facts.pop(key, {}).items()}
    log["files"] = [dict(url=BASE + u, status=s, bytes=b, type="image/jpeg") for u, s, b in facts.pop("files", ())]
    log["blocked"] = [BASE + u for u in facts.pop("blocked", ())]
    (folder / "crawl.json").write_text(json.dumps({**log, **facts}), encoding="utf-8")
    return folder


def page(name, body=FACT, head=""):
    return html(f"{name} | Miller", name, body, head)


def home(*links):
    return HOME.replace("</main>", "".join(f'<a href="{h}">{t}</a> ' for h, t in links) + "</main>")


def markup(**node):
    return f'<script type="application/ld+json">{json.dumps(node)}</script>'


def canonical(path):
    return f'<link rel="canonical" href="{BASE}{path}">'


def many(sentence, names=("oil", "belt", "valve", "tank", "hose", "gauge")):
    return {f"{n}/": page(f"{n.title()} service", f"<p>{sentence.format(n)}</p>" + FACT) for n in names}


GERMAN = ("Wir warten die Anlage und prüfen dabei auch das Ventil, damit sie nicht ausfällt. Der Techniker ist mit dem Wagen bei Ihnen und nimmt sich die Zeit für eine Erklärung. "
          "Nach der Wartung wird ein Bericht für Sie erstellt, den wir mit Ihnen besprechen. Die Kosten werden vor dem Termin genannt und sind auch bei mehr Aufwand nicht höher als vereinbart. ")
CURED = ("Compressed air dryers remove moisture before it reaches the painting line, because water ruins every coat of paint and rusts the tools. "
         "Our workshop keeps three sizes ready for a loan during any repair, delivers them in the morning, connects the hoses and collects them again after the final test run. ")


def shelf(change=None, count=30):
    """A category and its products from one template. change edits single pages: {number: function on the HTML}."""
    result, cards = {}, []
    for n in range(count):
        name = f"{('Red', 'Blue', 'Green')[n % 3]} hose {('short', 'long')[n % 2]} no {n + 11}"
        path, price = f"hoses/{name.lower().replace(' ', '-')}/", 20 + n
        node = {"@type": "Product", "name": name, "offers": {"@type": "Offer", "price": f"{price}.00", "priceCurrency": "GBP"}}
        body = (f"<p>£{price}</p><h2>Details</h2><table><tr><th>Weight</th><td>{300 + 7 * n} g</td></tr></table><p>Delivery to the door takes 3 working days.</p>"
                f"<p>Fits pump series {n} and {n + 40}.</p><a href=\"/hoses/\">All hoses</a>")
        text = page(name, body, markup(**node) + canonical(path))
        result[path] = (change or {}).get(n, lambda t: t)(text)
        cards.append(f'<li><a href="/{path}">{name}</a> £{price}</li>')
    listing = page("Hoses", "<ul>" + "".join(cards) + "</ul>")
    return {**result, "": home(("/hoses/", "Hoses")), "hoses/": (change or {}).get("list", lambda t: t)(listing)}


def cases():
    """name, pages, facts, codes with their page, codes that must stay away."""
    yield "404 page sent as 200", {"gifts/": page("Page not found", "<p>Sorry, nothing here.</p>")}, {}, {"SOFT_404": "gifts/"}, None
    yield "article about 404 errors", {"blog/404-errors/": page("How to fix a 404 page", f"<p>{FILL}</p>" + FACT)}, {}, {}, {"SOFT_404"}
    yield "server never answers 404", {}, dict(missing_page_status=200), {"MISSING_PAGE_200": ""}, None
    yield "server answers 404", {}, dict(missing_page_status=404), {}, {"MISSING_PAGE_200"}
    yield "empty category", {"shop/filters/": page("Filters", "<p>No products found.</p>")}, {}, {"EMPTY_LISTING": "shop/filters/"}, None
    for end, codes in (("2026-10-01", {"ROBOTS_EXPIRED": "sale/"}), ("2027-10-01", {})):
        yield f"available until {end}", {"sale/": page("Summer sale", head=f'<meta name="robots" content="unavailable_after: {end}">')}, {}, codes, None if codes else {"ROBOTS_EXPIRED"}
    yield "nofollow for a whole page", {"oil/": page("Oil", head='<meta name="robots" content="index, nofollow">')}, {}, {"PAGE_NOFOLLOW": "oil/"}, None
    styled = page("Oil", head='<link rel="stylesheet" href="/assets/a.css">')
    yield "blocked styles", {"oil/": styled}, dict(robots_text="User-agent: *\nDisallow: /assets/\n"), {"ROBOTS_ASSETS": "oil/"}, None
    yield "styles allowed again", {"oil/": styled}, dict(robots_text="User-agent: *\nDisallow: /assets/\nAllow: /assets/*.css\n"), {}, {"ROBOTS_ASSETS"}
    yield "links to a blocked page", {"": home(("/prices/", "Prices"))}, dict(robots_text="User-agent: *\nDisallow: /prices\n", blocked=("prices/",)), {"ROBOTS_PAGE": ""}, None
    yield "blocked cart is normal", {"": home(("/cart/", "Cart"))}, dict(robots_text="User-agent: *\nDisallow: /cart\n", blocked=("cart/",)), {}, {"ROBOTS_PAGE"}
    for name, target, extra in (("redirects back", "old/", {"old/": (301, "oil/")}), ("is missing", "gone/", {"gone/": 404}), ("shows other content", "pump/", {}),
                                ("is closed", "shut/", {"shut/": page("Oil", head='<meta name="robots" content="noindex">')})):
        yield f"canonical {name}", {"oil/": page("Oil", f"<p>{FILL}</p>", canonical(target)), **extra}, {}, {"CANONICAL_TARGET": "oil/"}, None
    yield "canonical of itself", {"oil/": page("Oil", head=canonical("oil/"))}, {}, {}, {"CANONICAL_TARGET", "HEADER_CANONICAL"}
    yield "copy with a canonical", {"oil/": page("Oil", f"<p>{CURED}</p>"), "print/": page("Oil", f"<p>{CURED}</p>", canonical("oil/"))}, {}, {}, {"CANONICAL_TARGET"}
    yield "canonical of page 2", {"blog/": page("Blog"), "blog/page/2/": page("Blog", head=canonical("blog/"))}, {}, {"PAGING_CANONICAL": "blog/page/2/"}, None
    yield "two canonicals", {"oil/": (page("Oil", head=canonical("oil/")), {"link": f'<{BASE}pump/>; rel="canonical"'})}, {}, {"HEADER_CANONICAL": "oil/"}, None
    chain = {"": home(("/a/", "Prices")), "a/": (301, "b/"), "b/": (301, "pump/")}
    yield "two redirects in a row", chain, {}, {"REDIRECT_CHAIN": ""}, {"TEMPORARY_REDIRECT"}
    yield "redirect in a circle", {"": home(("/a/", "Prices")), "a/": (301, "b/"), "b/": (301, "a/")}, {}, {"REDIRECT_CHAIN": ""}, None
    yield "temporary redirect", {"": home(("/a/", "Prices")), "a/": (302, "pump/")}, {}, {"TEMPORARY_REDIRECT": ""}, {"REDIRECT_CHAIN"}
    yield "redirect to the sign-in page", {"": home(("/orders/", "Orders")), "orders/": (302, "login/"), "login/": page("Sign in")}, {}, {}, {"TEMPORARY_REDIRECT"}
    yield "old product leads home", {"": HOME, "pump/": PUMP.replace("</main>", '<a href="/shop/old-pump/">Old pump</a></main>'), "shop/old-pump/": (301, "")}, {}, {"REDIRECT_TO_HOME": "pump/"}, None
    yield "sitemap lists a redirect", {"a/": (301, "pump/")}, dict(listed=("", "pump/", "a/")), {"SITEMAP_REDIRECT": "a/"}, None
    for stamp, wrong in (("2027-03-01", True), ("yesterday", True), ("2026-12-30T08:00:00+01:00", False), ("2026-12", False)):
        yield f"sitemap date {stamp}", {}, dict(listed=("",), sitemap_dates={"": stamp}), {"SITEMAP_DATE": ""} if wrong else {}, None if wrong else {"SITEMAP_DATE"}
    parts = many("We service the {0} of your compressor.")
    yield "page missing from the sitemap", parts, dict(listed=("", "pump/", "contact/", *list(parts)[1:])), {"SITEMAP_GAP": "oil/"}, None
    filled = page("Gift box", '<div id="text"></div><script>document.getElementById("text").innerHTML = "<p>A box with two filters</p>"</script>')
    yield "text written by a script", {"gift/": filled}, {}, {"CONTENT_BY_SCRIPT": "gift/"}, None
    yield "script fills a box that has text", {"gift/": filled.replace('id="text">', 'id="text"><p>A box with two filters</p>')}, {}, {}, {"CONTENT_BY_SCRIPT"}
    yield "text from a frame", {"terms/": page("Terms", '<iframe src="/terms-inner.html"></iframe>')}, {}, {"CONTENT_IN_FRAME": "terms/"}, None
    pair = f'<link rel="alternate" hreflang="en" href="{BASE}oil/"><link rel="alternate" hreflang="de" href="{BASE}de/oel/">'
    german = page("Ölwechsel", f"<p>{GERMAN}</p>", pair).replace('lang="en"', 'lang="de"')
    yield "language pair", {"oil/": page("Oil", head=pair), "de/oel/": german}, {}, {}, {"HREFLANG_TARGET", "LANGUAGE_WRONG", "SAME_TOPIC"}
    yield "language pair with a dead end", {"oil/": page("Oil", head=pair), "de/oel/": 404}, {}, {"HREFLANG_TARGET": "oil/"}, None
    yield "language pair with a redirect", {"oil/": page("Oil", head=pair), "de/oel/": (301, "de/neu/"), "de/neu/": german.replace("de/oel/", "de/neu/")}, {}, {"HREFLANG_TARGET": "oil/"}, None
    yield "wrong lang attribute", {"de/oel/": german.replace('lang="de"', 'lang="en"').replace(pair, "")}, {}, {"LANGUAGE_WRONG": "de/oel/"}, None
    about = '<meta name="description" content="Air dryers keep moisture away from the painting line. Loan units in three sizes during any repair.">'
    swapped = {"dryer/": page("Air dryers", f"<p>{CURED}</p>" + FACT), "oil/": page("Oil change", f"<p>{FILL}</p>" + FACT, about)}
    yield "description of another page", swapped, {}, {"DESCRIPTION_OTHER_PAGE": "oil/"}, None
    yield "description of this page", {"dryer/": swapped["dryer/"].replace("</head>", about + "</head>"), "oil/": swapped["oil/"].replace(about, "")}, {}, {}, {"DESCRIPTION_OTHER_PAGE"}
    yield "title says it twice", {"oil/": page("Oil").replace("Oil | Miller</title>", "Oil change | Oil change | Miller</title>")}, {}, {"TITLE_REPEATS": "oil/"}, None
    yield "very long title", {"oil/": page("Oil").replace("Oil | Miller</title>", "Oil change for screw compressors of every size, brand and age in the whole of Yorkshire</title>")}, {}, {"TITLE_CUT": "oil/"}, None
    for name, wrong in (("Best air dryers 2024", True), ("Best air dryers 2026", False), ("Our history since 2004", False)):
        yield name, {"dryer/": page(name)}, {}, {"STALE_YEAR": "dryer/"} if wrong else {}, None if wrong else {"STALE_YEAR"}
    click = """<button onclick="location.href='/special/'">Offer</button>"""
    yield "page behind a button", {"pump/": PUMP.replace("</main>", click + "</main>"), "special/": page("Offer")}, {}, {"CLICK_ONLY": "pump/"}, None
    yield "button beside a link", {"": home(("/special/", "Offer")), "pump/": PUMP.replace("</main>", click + "</main>"), "special/": page("Offer")}, {}, {}, {"CLICK_ONLY"}
    yield "link text names another page", {"": home(("/contact/", "Air dryers")), "dryer/": page("Air dryers")}, {}, {"LINK_WRONG_PAGE": ""}, None
    yield "tracking in an internal link", {"": home(("/pump/?utm_source=home", "Repair"))}, {}, {"TRACKED_LINK": ""}, None
    yield "internal link without https", {"": home(("http://example.com/pump/", "Repair"))}, {}, {"INSECURE_LINK": ""}, None
    yield "test system in the page", {"": home(("https://staging.example.com/pump/", "Repair"))}, {}, {"STAGING_ADDRESS": ""}, None
    yield "own subdomain", {"": home(("https://blog.example.com/", "Blog"))}, {}, {}, {"STAGING_ADDRESS"}
    guides = {f"guides/{n}/": page(f"{n.title()} guide", f"<p>{(CURED + FILL).replace('air', n)}</p>" + FACT) for n in ("oil", "belt", "valve")}
    yield "one page far shorter than its neighbours", {**guides, "guides/hose/": page("Hose guide", "<p>Hoses last 5 years.</p>")}, {}, {"SHORT_FOR_TYPE": "guides/hose/"}, None
    yield "paragraph copied", {"dryer/": page("Air dryers", f"<p>{CURED}</p>" + FACT), "loan/": page("Loan units", f"<p>{CURED}</p><p>{FILL * 2}</p>")}, {}, {"COPIED_TEXT": "loan/"}, None
    for text, wrong in (("Lorem ipsum dolor sit amet", True), ("[Insert city name here]", True), ("Hello {{ customer }}", True), ("A sample of oil", False)):
        yield f"text “{text}”", {"oil/": page("Oil", f"<p>{text}</p>" + FACT)}, {}, {"PLACEHOLDER_TEXT": "oil/"} if wrong else {}, None if wrong else {"PLACEHOLDER_TEXT"}
    stuffed = "<p>" + "Our compressor repair Leeds team offers compressor repair Leeds for every compressor repair Leeds job you have today. " * 6 + "</p>"
    yield "keyword stuffing", {"leeds/": page("Repair in Leeds", stuffed)}, {}, {"WORD_REPEATED": "leeds/"}, None
    yield "ordinary text", {"dryer/": page("Air dryers", f"<p>{CURED}</p><p>{FILL}</p>")}, {}, {}, {"WORD_REPEATED"}
    shipping = many("Free shipping on orders over £50 for every {0}.")
    yield "two limits for free delivery", {**shipping, "faq/": page("Questions", "<p>Free delivery on orders over £75.</p>")}, {}, {"FACT_CONFLICT": "faq/"}, None
    yield "one limit for free delivery", {**shipping, "faq/": page("Questions", "<p>Orders over £50.00 ship free. A pump costs £75.</p>")}, {}, {}, {"FACT_CONFLICT"}
    phones = many("Questions about the {0}? Call 0113 496 0000.")
    yield "slip in a phone number", {**phones, "faq/": page("Questions", "<p>Call 0113 469 0000.</p>")}, {}, {"FACT_CONFLICT": "faq/"}, None
    yield "a second phone number", {**phones, "faq/": page("Questions", "<p>Workshop: 0113 496 0172.</p>")}, {}, {}, {"FACT_CONFLICT"}
    open_hours = many("Service for your {0}. Mon-Fri 8:00-17:00.")
    yield "other opening hours", {**open_hours, "visit/": page("Visit us", "<p>Mon-Fri 9:00-17:00</p>")}, {}, {"FACT_CONFLICT": "visit/"}, None
    lazy = '<img data-src="/a.jpg" alt="Shop"><p>Oil</p>'
    yield "image without src", {"oil/": page("Oil", lazy)}, {}, {"IMAGE_NO_SRC": "oil/"}, None
    yield "image with a noscript twin", {"oil/": page("Oil", lazy + '<noscript><img src="/a.jpg" alt="Shop"></noscript>')}, {}, {}, {"IMAGE_NO_SRC"}
    photo = {"oil/": page("Oil", '<img src="/a.jpg" alt="Shop" width="9" height="9">' + FACT)}
    yield "huge image", photo, dict(files=[("a.jpg", 200, 1_800_000)]), {"IMAGE_HEAVY": "oil/"}, {"FILE_MISSING"}
    yield "missing image", photo, dict(files=[("a.jpg", 404, 0)]), {"FILE_MISSING": "oil/"}, {"IMAGE_HEAVY"}
    yield "image over http", {"oil/": page("Oil", '<img src="http://example.com/a.jpg" alt="Shop" width="9" height="9">')}, {}, {"MIXED_CONTENT": "oil/"}, None
    yield "file name as alt text", {"oil/": page("Oil", '<img src="/a.jpg" alt="IMG_2041.jpg" width="9" height="9">')}, {}, {"ALT_FILENAME": "oil/"}, None
    offer = {"@type": "Offer", "price": "90", "priceCurrency": "GBP", "availability": "https://schema.org/InStock"}
    product = {"@type": "Product", "name": "Oil filter", "offers": offer}
    shop = "<p>£90.00</p><p>{}</p>"
    for line, node, wrong in (("Sold out", product, "InStock"), ("In stock", product, ""), ("€90", {**product, "offers": {**offer, "priceCurrency": "USD"}}, "priced in USD"),
                              ("In stock", {**product, "name": "Leather gloves"}, "other product")):
        yield f"product page “{line}” {wrong}", {"filter/": page("Oil filter", shop.format(line), markup(**node))}, {}, {"MARKUP_CONFLICT": "filter/"} if wrong else {}, None if wrong else {"MARKUP_CONFLICT", "MARKUP_UNSEEN"}
    rated = {**product, "aggregateRating": {"@type": "AggregateRating", "ratingValue": "4.8", "reviewCount": "212"}}
    yield "invisible rating", {"filter/": page("Oil filter", shop.format("In stock"), markup(**rated))}, {}, {"MARKUP_UNSEEN": "filter/"}, None
    yield "visible rating", {"filter/": page("Oil filter", shop.format("4.8 out of 5, 212 reviews"), markup(**rated))}, {}, {}, {"MARKUP_UNSEEN"}
    post = {"@type": "Article", "headline": "Belt wear", "author": {"@type": "Person", "name": "Sam Reed"}, "datePublished": "2026-03-01", "dateModified": "2026-03-09"}
    for text, wrong in (("By Sam Reed. Published 1 March 2026", False), ("By Sam Reed. Published 1 May 2026", True)):
        yield text, {"blog/belt/": page("Belt wear", f"<p>{text}</p>" + FACT, markup(**post))}, {}, {"MARKUP_CONFLICT": "blog/belt/"} if wrong else {}, None if wrong else {"MARKUP_CONFLICT", "MARKUP_UNSEEN"}
    shop_node = {"@type": "LocalBusiness", "name": "Miller", "telephone": "+44 113 496 0000",
                 "openingHoursSpecification": {"@type": "OpeningHoursSpecification", "opens": "08:00", "closes": "17:00"}}
    yield "business data as shown", {"visit/": page("Visit us", "<p>Mon-Fri 8am-5pm. Call 0113 496 0000.</p>", markup(**shop_node))}, {}, {}, {"MARKUP_CONFLICT"}
    yield "other hours in the markup", {"visit/": page("Visit us", "<p>Mon-Fri 9am-5pm. Call 0113 496 0000.</p>", markup(**shop_node))}, {}, {"MARKUP_CONFLICT": "visit/"}, None
    yield "other phone in the markup", {"visit/": page("Visit us", "<p>Mon-Fri 8am-5pm. Call 0113 496 0999.</p>", markup(**shop_node))}, {}, {"MARKUP_CONFLICT": "visit/"}, None
    yield "markup names a dead address", {"filter/": page("Oil filter", shop.format("In stock"), markup(**product, url=BASE + "old-filter/")), "old-filter/": 404}, {}, {"MARKUP_LINK": "filter/"}, None
    for stamp, wrong in (("2026-05-01", True), ("2027-05-01", False)):
        yield f"event on {stamp}", {"day/": page("Open day", head=markup(**{"@type": "Event", "name": "Open day", "startDate": stamp}))}, {}, {"EVENT_PAST": "day/"} if wrong else {}, None if wrong else {"EVENT_PAST"}
    rivals = {"blog/compressor-noise-guide/": page("How to reduce compressor noise at home", "<p>To reduce compressor noise put rubber feet under the frame. Compressor noise rises with wear, so change worn bearings and belts early. "
                                                   "Measure the noise 1 metre from the compressor before and after each step. Many neighbours complain at 65 decibels. A compressor in a shed needs fresh air, or it overheats and gets louder.</p>"),
              "blog/reduce-noise/": page("Compressor noise: a guide for beginners", "<p>Compressor noise comes from the motor, the intake and the frame. A hood can reduce the noise by half. Keep the compressor away from walls, because walls reflect noise. "
                                         "A second intake filter costs 30 pounds and makes the compressor quieter at once. Noise also falls with lower speed, so choose a larger compressor that runs slowly.</p>"),
              "blog/winter/": page("Preparing hoses for frost", f"<p>{FILL}</p>" + FACT)}
    # “Pour” is a little word in French only.
    pour = {u: t.replace("compressor", "pour").replace("Compressor", "Pour").replace("noise", "coffee").replace("Noise", "Coffee") for u, t in rivals.items()}
    yield "topic word that is a stop word elsewhere", pour, {}, {"SAME_QUESTION": "blog/compressor-noise-guide/"}, None
    learned = {"TEMPLATE_GAP", "TEMPLATE_EXTRA", "TEMPLATE_RULE", "TEMPLATE_VALUE", "SENTENCE_DIFFERS", "CARD_DIFFERS"}
    yield "thirty products from one template", shelf(), {}, {}, learned
    fifth = next(u for u in shelf() if u.endswith("no-15/"))
    for name, code, old, new in (("lacks a heading", "TEMPLATE_GAP", "<h2>Details</h2>", ""), ("alone has a refresh", "TEMPLATE_EXTRA", "</head>", '<meta http-equiv="refresh" content="90"></head>'),
                                 ("names another price in the text", "TEMPLATE_RULE", "<p>£24</p>", "<p>£29</p>"), ("has a weight in another unit", "TEMPLATE_VALUE", "328 g", "0.33 stone"),
                                 ("promises another time", "SENTENCE_DIFFERS", "3 working days", "9 working days")):
        yield f"one product of thirty {name}", shelf({4: lambda t, old=old, new=new: t.replace(old, new)}), {}, {code: fifth}, None
    yield "price on the card differs from the product", shelf({"list": lambda t: t.replace("£24<", "£19<")}), {}, {"CARD_DIFFERS": "hoses/"}, None
    yield "sitemap of the wrong host", many("We service the {0}."), dict(sitemap_urls=[f"https://www.example.com/{n}/" for n in ("oil", "belt", "valve")]), {"SITEMAP_HOST": None}, None
    yield "sitemap also lists another site", many("We service the {0}."), dict(sitemap_urls=[BASE + "oil/", "https://jobs.example.com/driver/"]), {}, {"SITEMAP_HOST"}
    for name, target in (("closed", {"oil/": page("Oil", head='<meta name="robots" content="noindex">')}), ("copy", {"oil/": page("Oil", f"<p>{FILL}</p>", canonical("pump/"))})):
        yield f"sitemap lists a {name} page", target, dict(listed=("oil/",)), {"SITEMAP_UNWANTED": "oil/"}, None
    rates = page("Rates", '<div id="r">Loading</div><script>fetch("/data/rates.json").then(show)</script>')
    yield "script loads a blocked file", {"rates/": rates}, dict(robots_text="User-agent: *\nDisallow: /data/\n"), {"CONTENT_BLOCKED": "rates/"}, None
    yield "script loads an open file", {"rates/": rates}, dict(robots_text="User-agent: *\nDisallow: /cart/\n"), {}, {"CONTENT_BLOCKED"}
    picture = {"oil/": page("Oil", '<img src="/img/a.jpg" alt="Oil can" width="9" height="9">' + FACT)}
    yield "pictures closed to the image crawler", picture, dict(robots_text="User-agent: *\nDisallow:\n\nUser-agent: Googlebot-Image\nDisallow: /img/\n"), {"ROBOTS_ASSETS": "oil/"}, None
    yield "pictures closed to another crawler", picture, dict(robots_text="User-agent: *\nDisallow:\n\nUser-agent: OtherBot\nDisallow: /img/\n"), {}, {"ROBOTS_ASSETS"}
    casino = '<div style="position:absolute;left:-9999px"><div>x</div><a href="https://casino.example/">Slots</a></div>'
    yield "hidden link to a casino", {"oil/": page("Oil", casino + FACT)}, {}, {"HIDDEN_LINK": "oil/"}, None
    yield "visible link after a hidden box", {"oil/": page("Oil", '<div style="display:none"><div>x</div></div><a href="https://maker.example/">Maker</a>' + FACT)}, {}, {}, {"HIDDEN_LINK"}
    for width, wrong in (("1100", True), ("device-width", False)):
        yield f"viewport {width}", {"fish/": page("Koi").replace("width=device-width", f"width={width}")}, {}, {"VIEWPORT_FIXED": "fish/"} if wrong else {}, None if wrong else {"VIEWPORT_FIXED"}
    buried, panel = "<p>" + "pond net cheap pond net buy " * 4 + "</p>", '<form action="/news/"><p>Ten per cent off your first order with our letter</p><input name="mail"></form>'
    for name, style, block, code in (("keywords off the screen", ".more{position:absolute;left:-9999px}", f'<div class="more">{buried}</div>', "HIDDEN_TEXT"),
                                     ("newsletter over the whole window", ".win{position:fixed;inset:0;z-index:9}", f'<div class="win">{panel}</div>', "COVERING_PANEL")):
        yield name, {"oil/": page("Oil", block + FACT, f"<style>{style}</style>")}, {}, {code: "oil/"}, None
    yield "help for screen readers and a closed window", {"oil/": page("Oil", f'<div class="sr-only">{buried}</div><div class="win">{panel}</div>' + FACT,
                                                                       "<style>.sr-only{position:absolute;left:-9999px}.win{position:fixed;inset:0;display:none}</style>")}, {}, {}, {"HIDDEN_TEXT", "COVERING_PANEL"}
    for rel, wrong in (("", True), (' rel="sponsored"', False)):
        yield f"paid article, link{rel}", {"visit/": page("A visit", f'<p>This is a paid partnership with Acme. In paid partnership with <a href="https://acme.example/"{rel}>Acme</a>.</p>')}, {}, {"PAID_LINK": "visit/"} if wrong else {}, None if wrong else {"PAID_LINK"}
    for years, wrong in (("2024", True), ("2027", False)):
        yield f"courses in {years}", {"courses/": page("Courses", f"<p>Upcoming dates: 4 March {years} and 9 May {years}. Book now.</p>")}, {}, {"DATES_PASSED": "courses/"} if wrong else {}, None if wrong else {"DATES_PASSED"}
    shown = '<img src="/img/prices.png" alt="prices" width="9" height="9">'
    yield "price list as a picture", {"rates/": page("Rates", shown + "<p>All rates include travel.</p>")}, {}, {"TEXT_IN_IMAGE": "rates/"}, None
    yield "price list as text and picture", {"rates/": page("Rates", shown + "<p>One hour costs £60.</p>")}, {}, {}, {"TEXT_IN_IMAGE"}
    yield "two guides for one question", rivals, {}, {"SAME_QUESTION": "blog/compressor-noise-guide/"}, None


def toolbox(tmp, check):
    """The tools that hand over results or read exports."""
    def run(name, *args):
        return subprocess.run([sys.executable, str(SCRIPTS / name), *map(str, args)], capture_output=True, encoding="utf-8", errors="replace", timeout=60)

    site = copy(tmp / "tools", {"": home(("/gone/", "<b>Old</b>")), "gone/": 404, "old/": (301, "pump/"), "shut/": page("Internal", head='<meta name="robots" content="noindex">'),
                                "dryer/": page("Air dryers", f"<p>{CURED}</p><p>We also sell filter mats.</p>")})
    (tmp / "review.json").write_text(json.dumps(review(site, None)), encoding="utf-8")
    (tmp / "notes.json").write_text(json.dumps({"summary": "One <dead> link.", "BROKEN_LINK": {"why": "Buyers end here.", "fix": "<a href=\"/pump/\">Pump</a>"}, "skip": ["MISSING_DESCRIPTION"]}), encoding="utf-8")
    done = run("seo_report.py", tmp / "review.json", tmp / "r.html", "--notes", tmp / "notes.json")
    text = (tmp / "r.html").read_text(encoding="utf-8") if done.returncode == 0 else ""
    check("seo_report.py", "page with notes, everything escaped", "Buyers end here." in text and "&lt;dead&gt;" in text and '<a href="/pump/">Pump' not in text and "Broken link" in text
          and "Left out on purpose: MISSING_DESCRIPTION" in text and "<script" not in text and "http-equiv" not in text, done.stderr)
    check("seo_report.py", "keeps an existing file", run("seo_report.py", tmp / "review.json", tmp / "r.html").returncode == 2)
    done = run("seo_report.py", tmp / "review.json", tmp / "r.md")
    check("seo_report.py", "Markdown checklist", done.returncode == 0 and "- [ ] `/`" in (tmp / "r.md").read_text(encoding="utf-8"), done.stderr)
    (tmp / "wrong.json").write_text('{"TYPO": {"why": "x"}}', encoding="utf-8")
    done = run("seo_report.py", tmp / "review.json", tmp / "r2.html", "--notes", tmp / "wrong.json")
    check("seo_report.py", "note for a finding that does not exist", done.returncode == 2 and "TYPO" in done.stderr and not (tmp / "r2.html").exists(), done.stderr)
    check("seo_report.py", "file that is no review", run("seo_report.py", tmp / "wrong.json", tmp / "r3.html").returncode == 2)

    for text, value in (("1,300", 1300), ("1.300", 1300), ("1K – 10K", 10000), ("10 - 100", 100), ("2.4", 2.4), ("90", 90), ("1 Tsd. – 10 Tsd.", 10000), ("", None), ("n/a", None)):
        check("keyword_map.py", f"reads {text!r}", keyword_map.amount(text) == value, keyword_map.amount(text))
    big = copy(tmp / "big", {**shelf(), "guides/care/": page("Hose care", "<p>Rinse the hose after 40 hours of use. Store it dry.</p>")})
    for args, inside, outside in (([], ["/hoses/*: 30 pages", "Weight"], []), (["--table", "/hoses/*"], ["Red hose short no 11 | 20.00 | 300 g"], ["Hose care"]),
                                  (["--text", "/guides/*"], ["Rinse the hose"], ["Red hose"]), (["--facts"], ["30 pages, e.g. /hoses/", "3 working days", "40 hours"], ["£24"]),
                                  (["--find", "working DAYS"], ["30 pages"], ["Rinse"]), (["--text", "/hoses/*", "--words", "20"], ["Continue with --skip"], ["no 40"])):
        done = run("site_read.py", big, *args)
        check("site_read.py", " ".join(args) or "templates", done.returncode == 0 and all(t in done.stdout for t in inside) and not any(t in done.stdout for t in outside), done.stdout[:600] + done.stderr)
    check("site_read.py", "no page fits", run("site_read.py", big, "--text", "/none/*").returncode == 2)
    check("site_read.py", "broken pattern", run("site_read.py", big, "--find", "(").returncode == 2)
    planner = "Keyword Stats 2026-12-31\nKeyword\tAvg. monthly searches\nair dryers\t1,300\ndryers air\t1,300\nbuy pump repair\t1K – 10K\ncompressor rental\t500\nfilter mats price\t\n"
    (tmp / "planner.csv").write_bytes(planner.encode("utf-16"))
    (tmp / "plain.txt").write_text("air dryers\ncompressor jobs\n", encoding="utf-8")
    result = keyword_map.run([tmp / "planner.csv", tmp / "plain.txt"], site, None, ["jobs"])
    states = {t["topic"]: (t["state"], urlsplit(t["page"] or "").path, t["largest_volume"]) for t in result["topics"]}
    check("keyword_map.py", "topics, volumes and pages", states == {"air dryers": ("covered", "/dryer/", 1300), "buy pump repair": ("covered", "/pump/", 10000),
          "compressor rental": ("missing", "", 500), "filter mats price": ("mentioned only", "/dryer/", None)}, states)
    (tmp / "formula.txt").write_text("=1+1 pump\n", encoding="utf-8")
    done = run("keyword_map.py", tmp / "formula.txt", "--csv", tmp / "out.csv")
    with open(tmp / "out.csv", encoding="utf-8-sig", newline="") as sheet:
        check("keyword_map.py", "no formula in the spreadsheet", done.returncode == 0 and list(csv.reader(sheet))[1][0].startswith("'="), done.stderr)
    (tmp / "odd.csv").write_text("a;b;c\n1;2;3\n", encoding="utf-8")
    check("keyword_map.py", "file without search terms", run("keyword_map.py", tmp / "odd.csv").returncode == 2)

    head = "Referring page URL,Target URL,Anchor\n"
    rows = [("https://a.example/1", "gone/"), ("https://b.example/1", "gone/"), ("https://a.example/2", "old/"), ("https://c.example/", ""), ("https://c.example/2", "shut/")]
    (tmp / "links.csv").write_text(head + "".join(f"{s},{BASE}{t},Miller\n" for s, t in rows) + "https://c.example/,https://other.example/,x\n", encoding="utf-8")
    result = link_profile.run([tmp / "links.csv"], site)
    got = {state: [(urlsplit(i["page"]).path, i["linking_sites"]) for i in items] for state, items in result["states"].items()}
    check("link_profile.py", "sorts links by what they reach", got == {"dead": [("/gone/", 2)], "redirect": [("/old/", 1)], "works": [("/", 1)], "noindex": [("/shut/", 1)]} and result["other_hosts"] == 1, got)
    (tmp / "gsc.csv").write_text(f"Target page,Incoming links,Linking sites\n{BASE}pump/,40,7\n", encoding="utf-8")
    check("link_profile.py", "Search Console export", link_profile.run([tmp / "gsc.csv"], site)["states"]["works"][0]["linking_sites"] == 7)
    check("link_profile.py", "file without addresses", run("link_profile.py", tmp / "odd.csv", "--site", site).returncode == 2)


def run_check_cases(errors, tally):
    """Return the review codes these cases triggered."""
    triggered = set()

    def check(tool, name, passed, detail=""):
        tally[tool] += 1
        if not passed:
            errors.append(f"{tool}: {name}: {str(detail)[:400]}")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for number, (name, pages, facts, required, absent) in enumerate(cases()):
            found = {item["code"]: item["where"] for item in review(copy(tmp / str(number), pages, **facts), None)["plan"]}
            triggered |= set(found)
            wrong = {c: found.get(c) for c, place in required.items() if c not in found or place is not None and BASE + place not in found[c]}
            noise = {c: found[c] for c in set(found) & (absent or set())}
            check("site_checks.py", name, not wrong and not noise, dict(missing=wrong, unexpected=noise, found=sorted(found)))
        toolbox(tmp, check)
    return triggered
