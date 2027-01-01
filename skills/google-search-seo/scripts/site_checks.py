"""Checks that need more than one page, or more than the HTML: where a canonical really leads, which files are missing,
whether text, structured data and other pages tell the same story. Used by site_review.py, not run on its own.

Every check looks for a contradiction inside the site itself, so it needs no opinion and no outside data.
"""
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from html.parser import HTMLParser
import json
import math
import re
from statistics import median
from urllib.parse import unquote, urljoin, urlsplit
import xml.etree.ElementTree as ET

import site_patterns
from claim_check import DATE, MONTHS, PHONE, money, visible_prices
from seo_audit import VOID_TAGS, blocked_by, web_rules
from site_crawl import CLICK, sitemap_urls

NOT_FOUND = re.compile(r"^\W*(?:error\s*)?(?:404\b|(?:this |the |sorry,? (?:this |the )?)?page (?:was |is |could |can|does)?\s?(?:not|n't)\b.{0,12}(?:found|exist|available)|"
                       r"page not found|not found|(?:diese |die )?seite (?:wurde )?(?:leider )?(?:nicht gefunden|existiert nicht)|nicht gefunden|"
                       r"page (?:introuvable|non trouvée)|página no encontrada|pagina non trovata|pagina niet gevonden|halaman tidak ditemukan)", re.I)
EMPTY_LIST = re.compile(r"\b(?:no (?:products|results|items|posts|articles|entries|events|jobs|listings)(?: were| have been)? (?:found|match|available|yet|here)|"
                        r"nothing (?:found|here yet)|0 (?:results|products|items)|keine (?:produkte|artikel|ergebnisse|beiträge|einträge|termine)(?: \w+)? ?(?:gefunden|vorhanden|verfügbar)?|coming soon)\b", re.I)
PLACEHOLDER = re.compile(r"\b(?:lorem ipsum|dolor sit amet|your (?:text|title|heading|company name) (?:goes )?here|insert (?:text|title|image|name) here|"
                         r"placeholder text|sample text|text (?:goes|comes) here|hier (?:steht|folgt|kommt) (?:ihr |der |ein )?text|blindtext|mustertext|platzhaltertext)\b|"
                         r"\[(?:insert|your|todo|tbd|name|city|company)\b[^\]]{0,40}\]|\{\{\s*[\w.]+\s*\}\}", re.I)
SOLD_OUT = re.compile(r"\b(?:sold out|out of stock|currently unavailable|no longer available|discontinued|ausverkauft|nicht (?:mehr )?(?:vorrätig|verfügbar|lieferbar|auf lager)|vergriffen|en rupture de stock|agotado|esaurito|uitverkocht)\b", re.I)
IN_STOCK = re.compile(r"\b(?:in stock|available now|ready to ship|auf lager|sofort (?:lieferbar|verfügbar)|vorrätig|en stock|disponibile|op voorraad)\b", re.I)
UPCOMING = re.compile(r"\b(?:upcoming|next (?:dates?|courses?|events?|workshops?)|coming (?:dates|events)|book (?:now|your place|a place)|register now|sign up now|nächste[nr]? (?:termine?|kurse?)|kommende[nr]? (?:termine?|veranstaltungen)|jetzt (?:anmelden|buchen)|prochaines dates|próximas fechas)\b", re.I)
PAID = re.compile(r"\b(?:sponsored (?:post|article|content)|paid (?:post|article|partnership|content|for by)|(?:paid|pays|payment)\b[^.]{0,40}\b(?:this|the) (?:article|post|review|visit)|in (?:paid )?partnership with|advertisement|advertorial|bezahlter (?:beitrag|artikel)|gesponsert|werbung|anzeige)\b", re.I)
PRICE_IMAGE = re.compile(r"(?:^|[^a-z])(?:prices?|pricing|price-?list|rates|tariffs?|menu|opening-?hours|timetable|preise?|preisliste|speisekarte|öffnungszeiten|oeffnungszeiten)(?:[^a-z]|$)", re.I)
PAGING = re.compile(r"(?:/page/|/seite/|/p/|[?&](?:page|p|seite|paged)=)(\d+)", re.I)
TRACKING = re.compile(r"[?&](?:utm_\w+|gclid|fbclid|msclkid|sid|sessionid|phpsessid|jsessionid)=|;jsessionid=", re.I)
FILE_ALT = re.compile(r"\.(?:jpe?g|png|webp|gif|avif)$|^(?:img|dsc|dscn|image|photo|picture|screenshot|bild|foto|untitled|unnamed)[\s_-]*\d*$", re.I)
UPDATED = re.compile(r"\b(?:published|updated|posted|modified|reviewed|veröffentlicht|aktualisiert|geändert|stand)\b", re.I)
EVERGREEN = re.compile(r"\b(?:best|top|guide|tips?|trends?|prices?|pricing|cost|costs|checklist|comparison|review|reviews|beste[nrs]?|ratgeber|tipps|preise|kosten|vergleich|checkliste|leitfaden)\b", re.I)
# Words around a topic that do not change the question.
ORNAMENT = re.compile(r"\b(?:how to|how|what is|what are|why|when|a|an|the|your|you|our|best|top|complete|ultimate|full|simple|easy|quick|guide|guides|tips?|tricks?|for beginners|beginners?|beginner's|"
                      r"at home|step by step|explained|introduction|basics|make|need to know|everything|der|die|das|ein|eine|wie|was ist|beste[nrs]?|ratgeber|leitfaden|tipps|anleitung|für anfänger|einfach|zu hause)\b", re.I)
SOFT_TARGET = re.compile(r"/(?:login|log-in|signin|sign-in|sign_in|log_in|account|konto|cart|warenkorb|checkout|kasse|search|suche|go|out|r|ref)(?:/|$)", re.I)
WEEKDAY = r"(?:mon|tue|wed|thu|fri|sat|sun|mo|di|mi|do|fr|sa|so)[a-zäöü]*\.?"
HOURS = re.compile(rf"\b({WEEKDAY}(?:\s?(?:-|–|—|to|bis|&|and|und)\s?{WEEKDAY})?)[\s,:]*(\d{{1,2}}(?:[:.]\d\d)?\s?(?:am|pm)?\s?(?:-|–|—|to|bis)\s?\d{{1,2}}(?:[:.]\d\d)?\s?(?:am|pm)?)", re.I)
CURRENCY = {"€": "EUR", "£": "GBP", "¥": "JPY", "₹": "INR", "₩": "KRW", "₺": "TRY", "₫": "VND", "zł": "PLN", "kč": "CZK", "chf": "CHF"}
MONEY = r"(?:[€$£]\s?\d[\d.,]*|\d[\d.,]*\s?(?:€|EUR|USD|GBP|CHF|euros?|pounds?|dollars?))"
# Promises that hold for the whole business. Two values on two pages mean that one page is wrong.
PROMISES = {
    "free delivery starts at": [rf"(?:free (?:\w+ )?(?:shipping|delivery|postage)|versandkostenfrei|kostenlose[rn]? (?:versand|lieferung))\b[^.;|]{{0,45}}?(?:over|above|from|ab|über|of)\s(?:orders of\s)?({MONEY})",
                                rf"(?:orders?|bestellungen|bestellwert)\s(?:over|above|from|of|ab|über)\s({MONEY})(?: or more)?[^.;|]{{0,30}}?(?:free (?:\w+ )?(?:shipping|delivery)|(?:ship|delivered|post(?:ed)?)\s?free|versandkostenfrei|kostenlos)"],
    "time to return goods": [r"(\d{1,3})[- ]days?[- ](?:free )?(?:returns?|money[- ]back|return (?:policy|period|window))", r"\breturn(?:ed|s)?\b[^.;|]{0,50}?\bwithin (\d{1,3}) days",
                             r"(\d{1,3}) tage (?:rückgabe\w*|rückgaberecht|geld[- ]zurück)", r"\b(?:rückgabe\w*|zurückgeben|zurücksenden)\b[^.;|]{0,40}?(?:innerhalb von|binnen) (\d{1,3}) tagen"],
    "year the business was founded": [r"\b(?:founded|established|in business since|trading since|family[- ](?:run|owned)(?: business)? since|est\.)\s(?:in\s)?((?:1[789]|20)\d\d)\b", r"\b(?:gegründet|familienbetrieb seit|firmengründung)\s(?:im jahre? )?((?:1[789]|20)\d\d)\b"],
}
PROMISES = {name: [re.compile(p, re.I) for p in patterns] for name, patterns in PROMISES.items()}
# The most frequent little words tell languages apart without a library.
LANGUAGES = {code: set(text.split()) for code, text in dict(
    en="the and of to in is that for it with as on are this be by from at or an was which you your we our can will not have has",
    de="der die das und ist nicht ein eine mit für auf den von zu im dem des sich auch wird sind wir sie oder bei aus nach als werden",
    fr="le la les des et est une dans pour que qui sur avec pas nous vous votre par sont du au aux ce cette plus notre",
    es="el los las y es una para que con por del se su no más como nuestro sus al lo está son esta nuestra",
    it="il di e che la per un una con non sono del della dei nel si più come gli alla nostro anche questo",
    nl="de het een van en is dat voor met op zijn niet te aan ook wij uw bij naar wordt deze onze door",
    pt="o a os as e é uma para que com do da em não por se mais como dos nosso sua ao são",
    pl="i w na z do nie się jest to że o jak dla po od oraz przez są lub nasze",
    sv="och att det i en som är på för med av den till inte om vi ett har du kan från",
    da="og at det i en som er på for med af den til ikke om vi et har du kan fra",
    id="yang dan di untuk dengan dari ini kami anda adalah pada tidak itu ke atau dalam juga setiap akan kopi").items()}


OFFSCREEN = re.compile(r"(?:left|top|text-indent|margin-left)\s*:\s*-\d{3,}|font-size\s*:\s*0(?![.\d])", re.I)
READER_ONLY = re.compile(r"sr-only|visually-?hidden|screen-?reader|skip|a11y|assistive", re.I)


def style_classes(sheets):
    """Classes that push text out of sight, and classes that cover the whole window. Only rules for one plain class."""
    buried, cover = set(), set()
    for text in sheets:
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        for names, body in re.findall(r"([^{}]{1,300})\{([^{}]{1,2000})\}", text):
            plain_names = [n.strip()[1:] for n in names.split(",") if re.fullmatch(r"\s*\.[\w-]+\s*", n)]
            if OFFSCREEN.search(body):
                buried.update(n for n in plain_names if not READER_ONLY.search(n))
            if re.search(r"position\s*:\s*fixed", body) and not re.search(r"display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?![.\d])|pointer-events\s*:\s*none|translate|z-index\s*:\s*-", body) and (
                    re.search(r"inset\s*:\s*0", body) or all(re.search(rf"(?<![\w-]){side}\s*:\s*0", body) for side in ("top", "left"))
                    and (re.search(r"(?<![\w-])(?:height\s*:\s*100(?:%|vh)|bottom\s*:\s*0)", body) and re.search(r"(?<![\w-])(?:width\s*:\s*100(?:%|vw)|right\s*:\s*0)", body))):
                cover.update(plain_names)
    return buried, cover


class Extra(HTMLParser):
    """What the text parser leaves out: files, click targets, empty containers and page metadata."""

    def __init__(self, buried=frozenset(), cover=frozenset()):
        super().__init__(convert_charrefs=True)
        self.by_style, self.viewport, self.marks, self.sunk, self.panels = (buried, cover), "", [], [], []
        self.files, self.clicks, self.scripts, self.social = [], [], [], {}
        self.waiting, self.empty, self.spare_images, self.times = [], set(), 0, []
        self.raw, self.quiet = None, 0
        self.classes, self.hidden, self.body_class, self.loads = set(), set(), "", []
        self.unseen, self.outside = [], []

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "").strip() for k, v in attrs}
        first = (a.get("class", "").split() or [""])[0]
        if tag not in {"script", "style", "a", "span", "li", "option", "br"}:
            self.classes.add(f"<{tag}{'.' + first if first and not re.search(r'[0-9]', first) else ''}>")
        if tag == "body":
            self.body_class = first
        if tag == "meta" and a.get("name", "").lower() == "viewport":
            self.viewport = a.get("content", "")
        if tag not in VOID_TAGS:
            names = set(a.get("class", "").split())
            kind = "buried" if names & self.by_style[0] or OFFSCREEN.search(a.get("style", "")) and not READER_ONLY.search(" ".join(names)) else "cover" if names & self.by_style[1] and "hidden" not in a else None
            if kind:
                self.marks.append([tag, 0, kind, 0, " ".join(sorted(names))[:60], False, a.get("aria-hidden") == "true"])
            elif self.marks and self.marks[-1][0] == tag:
                self.marks[-1][1] += 1
        if self.marks and tag in {"form", "input"}:
            self.marks[-1][5] = True
        if site_patterns.HIDDEN.search(a.get("style", "")):
            self.hidden.add(f"<{tag}> {a['style'][:60]}")
            if tag not in VOID_TAGS:
                self.unseen.append([tag, 0])
        elif self.unseen and tag == self.unseen[-1][0]:
            self.unseen[-1][1] += 1
        if tag == "a" and self.unseen and a.get("href", "").startswith(("http://", "https://")):
            self.outside.append(a["href"])
        self.loads += [v for k, v in a.items() if k.startswith("data-") and re.search(r"\.json(?:$|\?)", v)]
        if tag not in {"script", "style"}:
            for item in self.waiting:
                item[2] = False
        if tag in {"img", "script", "iframe", "source", "video", "audio", "embed", "object"}:
            for key in ("src", "data", "poster"):
                if a.get(key):
                    self.files.append((tag, a[key]))
            if tag == "img" and self.quiet:
                self.spare_images += 1
        elif tag == "link" and a.get("href") and {"stylesheet", "preload", "icon"} & set(a.get("rel", "").lower().split()):
            self.files.append(("link", a["href"]))
        elif tag == "form" and a.get("action"):
            self.files.append(("form", a["action"]))
        elif tag == "meta" and (a.get("property") or a.get("name", "")).lower().startswith("og:"):
            self.social.setdefault((a.get("property") or a["name"]).lower(), a.get("content", ""))
        elif tag == "time" and a.get("datetime"):
            self.times.append(a["datetime"])
        self.clicks += [(target, a.get("aria-label", "")) for target in CLICK.findall(a.get("onclick", ""))]
        if tag == "script":
            self.raw = [] if not a.get("src") and "json" not in a.get("type", "").lower() else None
        if tag == "noscript":
            self.quiet += 1
        if tag not in VOID_TAGS:
            self.waiting.append([tag, a.get("id", ""), True])

    def handle_endtag(self, tag):
        if tag == "script" and self.raw is not None:
            self.scripts.append("".join(self.raw))
            self.loads += re.findall(r"""(?:fetch|axios\.get|getJSON|open)\s*\((?:\s*["']GET["']\s*,)?\s*["']([^"'\s]+)["']""", self.scripts[-1])
            self.raw = None
        if tag == "noscript":
            self.quiet = max(0, self.quiet - 1)
        if self.marks and self.marks[-1][0] == tag:
            self.marks[-1][1] -= 1
            if self.marks[-1][1] < 0:
                _, _, kind, count, name, form, silent = self.marks.pop()
                if kind == "buried" and count >= 15:
                    self.sunk.append((name or "inline style", count))
                elif kind == "cover" and not silent and (form or count >= 8):
                    self.panels.append((name, count))
        if self.unseen and self.unseen[-1][0] == tag:
            self.unseen[-1][1] -= 1
            if self.unseen[-1][1] < 0:
                self.unseen.pop()
        for index in range(len(self.waiting) - 1, -1, -1):
            if self.waiting[index][0] == tag:
                name, identity, untouched = self.waiting[index]
                if untouched and identity and name in {"div", "section", "main", "article", "ul", "tbody", "p", "span"}:
                    self.empty.add(identity)
                del self.waiting[index:]
                break

    def handle_data(self, data):
        if self.raw is not None:
            self.raw.append(data)
        elif data.strip() and not (self.waiting and self.waiting[-1][0] in {"script", "style"}):
            for item in self.waiting:
                item[2] = False
            if self.marks:
                self.marks[-1][3] += len(data.split())


def nodes(blocks):
    """Every JSON-LD object with its types, outermost first."""
    pending = []
    for text in blocks:
        try:
            pending.append(json.loads(text))
        except (ValueError, RecursionError):
            continue
    while pending:
        node = pending.pop(0)
        if isinstance(node, list):
            pending += node
        elif isinstance(node, dict):
            kinds = node.get("@type", [])
            yield {k for k in (kinds if isinstance(kinds, list) else [kinds]) if isinstance(k, str)}, node
            pending += [v for v in node.values() if isinstance(v, (dict, list))]


def text_of(value):
    return value.strip() if isinstance(value, str) else ""


def day(text):
    """The first calendar day in a text or timestamp."""
    match = re.match(r"\s*((?:19|20)\d\d)-(\d\d)-(\d\d)", text) or None
    try:
        if match:
            return date(*map(int, match.groups()))
        for m in DATE.finditer(text):
            g = m.groupdict()
            if g["y2"]:
                a, b = int(g["a"]), int(g["b"])
                return date(int(g["y2"]), b, a) if g["sep"] == "." or a > 12 else None  # 03/04/2026 has two readings.
            if g["y3"]:
                return date(int(g["y3"]), MONTHS[g["m3"].lower()], int(g["d3"]))
            if g["y4"]:
                return date(int(g["y4"]), MONTHS[g["m4"].lower()], int(g["d4"]))
    except ValueError:
        pass
    return None


def plain(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def written(text):
    """The words with their signs, because pg_config and pg-config can be two things."""
    return " ".join(text.casefold().split())


def digits(text):
    return re.sub(r"\D", "", text.replace("(0)", "")).lstrip("0")


def overlap(a, b):
    """Share of the shorter text that also stands in the other one."""
    left, right = Counter(a["tokens"]), Counter(b["tokens"])
    return sum((left & right).values()) / max(1, min(sum(left.values()), sum(right.values())))


def spoken(tokens):
    """The language of a text, or None when it is short or mixed."""
    if len(tokens) < 50:
        return None
    shares = sorted(((sum(t in little for t in tokens) / len(tokens), code) for code, little in LANGUAGES.items()), reverse=True)
    return shares[0][1] if shares[0][0] >= 0.12 and shares[0][0] >= 1.7 * shares[1][0] else None


class Site:
    """The review's own data plus the few lookups all checks share."""

    def __init__(self, pages, resolve, facts, target, tools):
        self.pages, self.resolve, self.facts, self.tools = pages, resolve, facts, tools
        self.redirects, self.errors = facts["redirects"], facts["errors"]
        self.base, self.home, self.host = facts["base"], facts["home"], urlsplit(facts["base"]).netloc
        self.secure = facts["base"].startswith("https:")
        self.public = [u for u, p in pages.items() if p["public"]]
        self.today = day(facts.get("checked") or "") or datetime.now(timezone.utc).date()
        self.files = {f["url"]: f for f in facts.get("files", ())}
        root = facts["audit_target"]
        robots = root / "robots.txt"
        lines = robots.read_text(encoding="utf-8", errors="replace").splitlines() if robots.is_file() else []
        self.rules = web_rules(lines)
        # The image crawler obeys its own group. Without one it follows the rules for Googlebot.
        named = [re.sub(r"(?i)^(\s*user-agent\s*:\s*)googlebot\s*(#.*)?$", r"\1other", line) for line in lines]
        named = [re.sub(r"(?i)^(\s*user-agent\s*:\s*)googlebot-image\b", r"\1googlebot", line) for line in named]
        self.image_rules = web_rules(named) if named != lines and any(re.match(r"(?i)\s*user-agent\s*:\s*googlebot-image\b", line) for line in lines) else None
        self.sitemap, self.dates = set(facts.get("sitemap", ())), dict(facts.get("sitemap_dates", {}))
        if facts["kind"] == "build":
            for path in sorted(root.glob("sitemap*.xml"))[:20]:
                if path.is_file() and not path.is_symlink() and path.stat().st_size < 20_000_000:
                    for address, changed in sitemap_urls(path.read_bytes())[0]:
                        self.sitemap.add(address)
                        if changed:
                            self.dates[address] = changed
        folder = root.parent / "css" if facts["kind"] == "crawl" else root
        sheets = [p for p in sorted(folder.rglob("*.css"))[:60] if p.is_file() and not p.is_symlink() and p.stat().st_size < 1_000_000] if folder.is_dir() else []
        looks = style_classes(p.read_text(encoding="utf-8", errors="replace") for p in sheets)
        inline = {}
        for url, page in pages.items():
            text = page["path"].read_text(encoding="utf-8-sig", errors="replace")
            own = "".join(re.findall(r"<style\b[^>]*>(.*?)</style", text, re.S | re.I))
            if own not in inline:
                inline[own] = tuple(a | b for a, b in zip(looks, style_classes([own])))
            page["extra"] = extra = Extra(*inline[own])
            extra.feed(text)
            page["whole"] = " ".join(b["text"] for b in page["parser"].blocks)
            page["markup"] = list(nodes(page["parser"].jsonld))

    def address(self, page, href):
        """The address as written, before any redirect. None for another site."""
        try:
            full = urljoin(urljoin(page["url"], page["parser"].base or ""), href.strip())
            parts = urlsplit(full)
        except ValueError:
            return None
        if parts.scheme not in {"http", "https"} or parts.netloc != self.host:
            return None
        return full.split("#")[0]

    def hops(self, address):
        """[(address, status)] for each redirect on the way, and where it ends."""
        way = []
        while self.redirects.get(address, address) != address and len(way) < 10:
            way.append((address, self.facts["redirect_status"].get(address, 301)))
            address = self.redirects[address]
            if any(address == seen for seen, _ in way):
                return way, None
        return way, address

    def path(self, address):
        parts = urlsplit(address)
        return (parts.path or "/") + (f"?{parts.query}" if parts.query else "") if parts.netloc == self.host else address

    def linking(self, address):
        """Pages that link to this address as written."""
        return self.written.get(address, [])


def check_canonicals(site, note):
    for url, page in site.pages.items():
        href = page["parser"].canonical
        header = re.search(r'<([^>]+)>\s*;[^,]*rel="?canonical', page["entry"].get("headers", {}).get("link", ""), re.I)
        if header and href and site.address(page, header[1]) != site.address(page, href):
            note("HEADER_CANONICAL", url, f"the HTML names {href[:90]}, the Link header {header[1][:90]}")
        target = site.address(page, href) if href else None
        if not target or not page["public"]:
            continue
        if site.secure and target.startswith("http:"):
            note("CANONICAL_TARGET", url, f"names the unencrypted address {target}")
            continue
        way, end = site.hops(target)
        if way:
            back = " back to this page" if site.resolve(url, None, end or "")[1] == url else f" to {site.path(end)}" if end else " in a circle"
            note("CANONICAL_TARGET", url, f"names {site.path(target)}, which redirects ({way[0][1]}){back}")
            continue
        if target in site.errors:
            note("CANONICAL_TARGET", url, f"names {site.path(target)}, which answers {site.errors[target]}")
            continue
        other = site.resolve(url, page["parser"].base, href)[1]
        if not other or other.rstrip("/") == url.rstrip("/"):
            continue
        chosen = site.pages[other]
        mine, theirs = PAGING.search(url), PAGING.search(other)
        if not chosen["public"]:
            note("CANONICAL_TARGET", url, f"names {site.path(other)}, which is set to noindex")
        elif mine and int(mine[1]) > 1 and not theirs:
            note("PAGING_CANONICAL", url, f"names {site.path(other)}, although it lists other entries")
        elif chosen["canonical"] and site.resolve(other, None, chosen["canonical"])[1] not in {None, other}:
            note("CANONICAL_TARGET", url, f"names {site.path(other)}, which itself names {site.path(chosen['canonical'])}")
        elif site.tools["translated"](page, chosen) or page["speaks"] and chosen["speaks"] and page["speaks"] != chosen["speaks"]:
            note("CANONICAL_TARGET", url, f"names the version in another language, {site.path(other)}")
        elif page["title"] != chosen["title"] and overlap(page, chosen) < 0.7:
            note("CANONICAL_TARGET", url, f"names {site.path(other)}, a page with other content (“{chosen['title'][:60]}”)")


def check_redirects(site, note):
    asked = Counter(address for address in site.written) | Counter(site.sitemap)
    for address in sorted(asked):
        if site.redirects.get(address, address) == address:
            continue
        sources = site.linking(address)
        way, end = site.hops(address)
        where = f"linked from {len(sources)} page{'s' if len(sources) != 1 else ''}" if sources else "listed in the sitemap"
        place = sources[0] if sources else address
        if end is None:
            note("REDIRECT_CHAIN", place, f"{site.path(address)} redirects in a circle, {where}")
            continue
        if len(way) > 1:
            note("REDIRECT_CHAIN", place, " → ".join(site.path(a) for a, _ in way) + f" → {site.path(end)}, {where}")
        temporary = [a for a, status in way if status in {302, 307}]
        if temporary and not any(SOFT_TARGET.search(urlsplit(a).path) for a in (address, end)) and address != site.base and urlsplit(address).path not in {"", "/"}:
            note("TEMPORARY_REDIRECT", place, f"{site.path(temporary[0])} answers {site.facts['redirect_status'][temporary[0]]} and leads to {site.path(end)}, {where}")
        if site.home and site.resolve(end, None, end)[1] == site.home and len([x for x in urlsplit(address).path.split("/") if x]) >= 1 \
                and not re.search(r"/(?:index|home|start(?:seite)?)(?:\.\w+)?/?$|^/[a-z]{2}(?:-[a-z]{2})?/?$", urlsplit(address).path, re.I):
            note("REDIRECT_TO_HOME", place, f"{site.path(address)} leads to the home page, {where}")
        if address in site.sitemap:
            note("SITEMAP_REDIRECT", address, f"listed, but redirects to {site.path(end)}")


def check_sitemap(site, note):
    # Entries for another site of the same owner are allowed. The same pages under a second host are not.
    foreign = sorted(u for u in site.sitemap if urlsplit(u).netloc != site.host)
    if foreign and sum(site.base.rstrip("/") + urlsplit(u).path in site.pages for u in foreign) >= 0.5 * len(foreign):
        note("SITEMAP_HOST", foreign[0], f"{len(foreign)} of {len(site.sitemap)} entries name {urlsplit(foreign[0]).netloc}, the pages live on {site.host}")
    first = site.facts["audit_target"] / "sitemap.xml"  # The page audit reports on this file already.
    done = {u for u, _ in sitemap_urls(first.read_bytes())[0]} if first.is_file() and not first.is_symlink() else set()
    for address in sorted(site.sitemap - done):
        page = site.pages.get(site.resolve(address, None, address)[1])
        line = blocked_by(site.path(address), site.rules) if site.rules and urlsplit(address).netloc == site.host else None
        if line:
            note("SITEMAP_UNWANTED", address, f"robots.txt line {line} blocks it")
        elif page and not page["public"] and not page["header_noindex"]:
            note("SITEMAP_UNWANTED", address, "carries noindex")
        elif page and page["canonical"] not in {None, page["url"]}:
            note("SITEMAP_UNWANTED", address, f"names {site.path(page['canonical'])} as canonical")
    late, broken = [], []
    for address, text in site.dates.items():
        stamp = day(text)
        if not re.match(r"\d{4}(?:-\d\d(?:-\d\d(?:T[\d:.]+(?:Z|[+-]\d\d:?\d\d)?)?)?)?$", text):
            broken.append((address, text))
        elif stamp and (stamp - site.today).days > 1:
            late.append((address, text))
    if late:
        note("SITEMAP_DATE", late[0][0], f"{len(late)} of {len(site.dates)} entries carry a lastmod in the future, for example {late[0][1]}")
    if broken:
        note("SITEMAP_DATE", broken[0][0], f"{len(broken)} entries carry a lastmod Google cannot read, for example “{broken[0][1]}”")
    if len(site.sitemap) >= 5 and site.facts["complete"]:
        listed = {site.resolve(u, None, u)[1] for u in site.sitemap} - {None}
        known = [u for u in site.public if site.pages[u]["canonical"] in {None, u} and not site.pages[u]["utility"] and not PAGING.search(u)]
        gone = [u for u in known if u not in listed]
        if len(gone) <= 0.5 * len(known):
            for u in gone:
                note("SITEMAP_GAP", u, "indexable, but not in the sitemap")


def check_access(site, note):
    status = site.facts.get("missing_page_status")
    if status == 200:
        note("MISSING_PAGE_200", site.base, "an invented address answered 200 instead of 404")
    for url, page in site.pages.items():
        names = [page["title"], page["h1"]]
        if any(NOT_FOUND.search(n) for n in names if n) and not re.search(r"/(?:404|not-found|error)", urlsplit(url).path):
            links = len(site.incoming.get(url, ()))
            note("SOFT_404", url, f"answers 200 with “{next(n for n in names if NOT_FOUND.search(n))[:60]}”" + (f", linked from {links} pages" if links else ""))
        elif page["public"] and len(page["tokens"]) < 70 and (empty := EMPTY_LIST.search(page["body"])):
            note("EMPTY_LISTING", url, f"“{empty[0]}” and nothing else to read")
        told = page["parser"].robots + [page["entry"].get("headers", {}).get("x-robots-tag", "").lower()]
        for value in told:
            end = re.search(r"unavailable_after\s*:\s*([^,]+(?:,\s*\d[^,]*)?)", value)
            stamp = day(end[1]) if end else None
            if stamp and stamp <= site.today:
                note("ROBOTS_EXPIRED", url, f"unavailable_after {end[1].strip()[:40]} has passed, so Google drops the page")
        tokens = {t.strip() for value in told for t in value.split(",")}
        if page["public"] and "nofollow" in tokens:
            note("PAGE_NOFOLLOW", url, "nofollow applies to every link on the page")
    if site.rules:
        counted = defaultdict(list)
        for url in site.public:
            for kind, src in site.pages[url]["extra"].files:
                address = site.address(site.pages[url], src) if kind in {"link", "script", "img"} else None
                line = blocked_by(site.path(address), site.rules) if address else None
                if line and (kind != "script" or not re.search(r"analytics|tracking|gtm|pixel", address)):
                    counted[line, "images" if kind == "img" else "styles or scripts"].append((url, address))
        for url in site.public:
            for load in site.pages[url]["extra"].loads:
                address = site.address(site.pages[url], load)
                line = blocked_by(site.path(address), site.rules) if address else None
                if line:
                    note("CONTENT_BLOCKED", url, f"a script fetches {site.path(address)}, which robots.txt line {line} blocks")
        for (line, kind), hits in counted.items():
            note("ROBOTS_ASSETS", hits[0][0], f"robots.txt line {line} blocks {kind} that {len({u for u, _ in hits})} pages need, for example {site.path(hits[0][1])}")
        for address in site.facts.get("blocked", ()):
            sources, line = site.linking(address), blocked_by(site.path(address), site.rules)
            if line and sources and "?" not in address and not SOFT_TARGET.search(urlsplit(address).path) and not site.tools["utility"].search(address):
                note("ROBOTS_PAGE", sources[0], f"links to {site.path(address)}, which robots.txt line {line} keeps Google from reading")


def check_images_open(site, note):
    counted = defaultdict(list)
    for url in site.public if site.image_rules else ():
        for kind, src in site.pages[url]["extra"].files:
            address = site.address(site.pages[url], src) if kind == "img" else None
            line = blocked_by(site.path(address), site.image_rules) if address else None
            if line and not blocked_by(site.path(address), site.rules):
                counted[line].append((url, address))
    for line, hits in counted.items():
        note("ROBOTS_ASSETS", hits[0][0], f"robots.txt line {line} keeps Googlebot-Image from pictures on {len({u for u, _ in hits})} pages, for example {site.path(hits[0][1])}")


def check_honesty(site, note):
    """Links nobody sees, paid links without a mark, dates that have passed, prices only a picture shows."""
    for url in site.public:
        page = site.pages[url]
        width = re.search(r"width\s*=\s*(\d+)", page["extra"].viewport)
        if width and int(width[1]) > 480:
            note("VIEWPORT_FIXED", url, f"viewport “{page['extra'].viewport[:60]}” shrinks the page on a phone")
        if page["extra"].sunk:
            note("HIDDEN_TEXT", url, f"{page['extra'].sunk[0][1]} words in “{page['extra'].sunk[0][0]}” stand outside the visible page")
        if page["extra"].panels:
            note("COVERING_PANEL", url, f"“{page['extra'].panels[0][0]}” covers the whole window in the delivered page")
        hidden = [h for h in page["extra"].outside if urlsplit(h).netloc and urlsplit(h).netloc != site.host]
        if hidden:
            note("HIDDEN_LINK", url, f"{len(hidden)} link{'s' if len(hidden) != 1 else ''} to {urlsplit(hidden[0]).netloc} in a part that visitors cannot see")
        text = " ".join(b["text"] for b in page["main"])
        paid = PAID.search(text)
        if paid:
            open_links = [link["href"] for link in page["parser"].links if link["region"] != "chrome" and link["href"].startswith("http") and urlsplit(link["href"]).netloc != site.host
                          and not {"sponsored", "nofollow", "ugc"} & set(link["rel"].split())]
            if open_links:
                note("PAID_LINK", url, f"“{paid[0][:60]}”, but the link to {urlsplit(open_links[0]).netloc} has no rel=sponsored")
        soon = UPCOMING.search(text)
        if soon:
            dates = [d for d in (day(m[0]) for m in DATE.finditer(text)) if d]
            if len(dates) >= 2 and max(dates) < site.today:
                note("DATES_PASSED", url, f"“{soon[0]}”, but the latest date in the text is {max(dates)}")
        for image in page["parser"].images:
            told = (image["alt"] or "") + " " + unquote(urlsplit(image["src"]).path).rsplit("/", 1)[-1].rsplit(".", 1)[0]
            if image["region"] != "chrome" and PRICE_IMAGE.search(told) and len((image["alt"] or "").split()) <= 6 and not re.search(MONEY, text):
                note("TEXT_IN_IMAGE", url, f"{image['src'][-70:]}, alternative text “{(image['alt'] or '')[:50]}”, and no price in the text")
                break


def check_files(site, note):
    users = defaultdict(list)
    for url in site.public:
        page = site.pages[url]
        plain_http = [(kind, src) for kind, src in page["extra"].files if site.secure and src.lower().startswith("http://")]
        if plain_http:
            note("MIXED_CONTENT", url, f"{len(plain_http)} over http, for example <{plain_http[0][0]}> {plain_http[0][1][:90]}")
        for _, src in page["extra"].files:
            address = site.address(page, src)
            if address:
                users[address].append(url)
        for kinds, node in page["markup"]:
            for value in (node.get("image"), node.get("logo")):
                for item in value if isinstance(value, list) else [value]:
                    address = site.address(page, text_of(item.get("url") if isinstance(item, dict) else item) or "#") if item else None
                    if address and address != url:
                        users[address].append(url)
        image = page["extra"].social.get("og:image")
        if image and site.address(page, image):
            users[site.address(page, image)].append(url)
        lost = [i for i in page["parser"].images if i["data_src"] and not i["src"] and not i["srcset"] and i["region"] != "chrome"]
        if lost and len(lost) > page["extra"].spare_images:
            note("IMAGE_NO_SRC", url, f"{len(lost)} images have an address only in a script attribute, for example {lost[0]['data_src'][:80]}")
        named = [i["alt"] for i in page["parser"].images if i["alt"] and FILE_ALT.search(i["alt"].strip()) and i["region"] != "chrome"]
        if named:
            note("ALT_FILENAME", url, f"alt=“{named[0][:60]}”" + (f" and {len(named) - 1} more" if len(named) > 1 else ""))
    if site.facts["kind"] == "build":
        root = site.facts["audit_target"].resolve()
        for address in users:
            path = (root / unquote(urlsplit(address).path[len(urlsplit(site.base).path):])).resolve()
            if path.is_relative_to(root) and path.is_file():
                site.files[address] = dict(status=200, bytes=path.stat().st_size, type="image" if re.search(r"\.(?:jpe?g|png|webp|gif|avif)$", path.name, re.I) else "")
    for address, file in site.files.items():
        used = list(dict.fromkeys(users.get(address, ())))
        if not used:
            continue
        where = f", used on {len(used)} pages" if len(used) > 1 else ""
        if file["status"] >= 400:
            note("FILE_MISSING", used[0], f"{site.path(address)} answers {file['status']}{where}")
        elif (file["bytes"] or 0) > 400_000 and (file["type"].startswith("image") or re.search(r"\.(?:jpe?g|png|webp|gif|avif)$", address, re.I)):
            note("IMAGE_HEAVY", used[0], f"{site.path(address)} weighs {file['bytes'] / 1000:,.0f} KB{where}")


def check_rendering(site, note):
    for url in site.public:
        page, extra = site.pages[url], site.pages[url]["extra"]
        filled = []
        for script in extra.scripts:
            if re.search(r"innerHTML|insertAdjacentHTML|textContent|innerText|appendChild|append\(|\.html\(", script):
                filled += [name for name in extra.empty if re.search(rf"['\"#]{re.escape(name)}['\"]", script)]
        if filled:
            note("CONTENT_BY_SCRIPT", url, f"the element “{filled[0]}” is empty in the delivered HTML and filled by a script" + (f", the rest has {len(page['tokens'])} words" if len(page["tokens"]) < 80 else ""))
        elif len(page["tokens"]) < 40 and page["parser"].counts["main_iframe"]:
            inner = [src for kind, src in extra.files if kind == "iframe" and site.address(page, src)]
            if inner:
                note("CONTENT_IN_FRAME", url, f"{len(page['tokens'])} words of its own, the rest comes from the frame {inner[0][:80]}")


def check_links(site, note):
    linked = {link["target"] for page in site.pages.values() for link in page["out"]}
    owners = defaultdict(set)
    for url in site.public:
        page = site.pages[url]
        for name in {written(page["h1"]), written(re.split(r"\s[|–—·]\s", page["title"])[0])}:
            if len(name) >= 8 and " " in name:
                owners[name].add(url)
    for url, page in site.pages.items():
        for href, label in page["extra"].clicks:
            address, target, _ = site.resolve(url, page["parser"].base, href)
            if address and urlsplit(address).netloc == site.host and (target or address) not in linked and address not in site.errors:
                note("CLICK_ONLY", url, f"{site.path(address)} is reached only through a click handler, no link on the site names it")
        wrong = None
        for link in page["out"]:
            named = owners.get(written(link["text"]), ())
            target = link["target"]
            if len(named) == 1 and link["content"] and target and target not in named and not wrong and url not in named:
                meant = next(iter(named))
                if meant != site.home and not target.startswith(meant) and site.pages[target]["canonical"] != meant and site.pages[meant]["canonical"] != target and not site.tools["translated"](site.pages[meant], site.pages[target]):
                    wrong = f"“{link['text'][:60]}” leads to {site.path(target)}, but {site.path(meant)} carries that name"
        if wrong:
            note("LINK_WRONG_PAGE", url, wrong)
        marked = [link["address"] for link in page["out"] if TRACKING.search(link["address"])]
        if marked:
            note("TRACKED_LINK", url, f"{len(marked)} internal links carry tracking or session parameters, for example {site.path(marked[0])[:90]}")
        if site.secure:
            old = [link["href"] for link in page["parser"].links if link["href"].lower().startswith("http://" + site.host)]
            if old:
                note("INSECURE_LINK", url, f"{len(old)} internal links use http, for example {old[0][:90]}")
        own = ".".join(site.host.split(":")[0].split(".")[-2:])
        said = [link["href"] for link in page["parser"].links] + [src for _, src in page["extra"].files] + [page["parser"].canonical or ""] \
            + [href for _, href in page["parser"].hreflang] + [page["extra"].social.get("og:url", "")] + re.findall(r"https?://[^\s\"'<>\\]+", " ".join(page["parser"].jsonld))
        for address in said:
            host = re.match(r"(?:https?:)?//([^/:?#]+)", address)
            host = host[1].lower() if host else ""
            if host != site.host.split(":")[0] and (host in {"localhost", "127.0.0.1", "0.0.0.0"} or host.endswith(own)
                                                    and re.match(r"(?:[\w-]+[.-])?(?:staging|stage|dev|test|local|uat|qa)[\w-]*\.", host)):
                note("STAGING_ADDRESS", url, f"names {address[:110]}")
                break


def check_markup(site, note):
    for url in site.public:
        page = site.pages[url]
        whole, squashed = page["whole"], plain(page["whole"])
        products = [n for k, n in page["markup"] if k & {"Product", "ProductGroup"} and text_of(n.get("name"))]
        terms = site.tools["terms"]
        if len(products) == 1:
            node = products[0]
            named = set(terms(node["name"]))
            shown = set(terms(page["h1"] + " " + page["title"]))
            if named and shown and not named & shown:
                note("MARKUP_CONFLICT", url, f"the markup describes “{node['name'][:60]}”, the page is about “{page['h1'][:60]}”")
            offers = node.get("offers")
            offers = [o for o in (offers if isinstance(offers, list) else [offers]) if isinstance(o, dict)]
            stock = {text_of(o.get("availability")).rsplit("/", 1)[-1] for o in offers} - {""}
            # Short lines state the stock. A sentence such as “never out of stock” does not.
            lines = [b["text"] for b in page["main"] if len(b["text"].split()) <= 9]
            gone, there = next((t for t in lines if SOLD_OUT.search(t)), None), next((t for t in lines if IN_STOCK.search(t) and not SOLD_OUT.search(t)), None)
            if stock == {"InStock"} and gone and not there:
                note("MARKUP_CONFLICT", url, f"the markup says InStock, the page “{gone[:60]}”")
            elif stock and stock <= {"OutOfStock", "SoldOut", "Discontinued"} and there and not gone:
                note("MARKUP_CONFLICT", url, f"the markup says {min(stock)}, the page “{there[:60]}”")
            coins = {text_of(o.get("priceCurrency")).upper() for o in offers} - {""}
            seen = {p.split()[0] for p in visible_prices(b["text"] for b in page["main"])}
            if len(coins) == 1 and seen and coins <= {"EUR", "USD", "GBP", "CHF"} and not coins & seen:
                note("MARKUP_CONFLICT", url, f"the markup prices are in {min(coins)}, the page shows {', '.join(sorted(seen))}")
        unseen = []
        for kinds, node in page["markup"]:
            if "AggregateRating" in kinds or isinstance(node.get("aggregateRating"), dict):
                rating = node if "AggregateRating" in kinds else node["aggregateRating"]
                numbers = [str(rating.get(key, "")).strip() for key in ("ratingValue", "reviewCount", "ratingCount")]
                numbers = [n for n in numbers if re.fullmatch(r"[\d.,]+", n)]
                if numbers and not any(re.search(rf"(?<![\d.,]){re.escape(form)}(?![\d]|[.,]\d)", whole) for n in numbers for form in {n, n.replace(".", ","), n.replace(",", "."), re.sub(r"\.0$", "", n)}):
                    unseen.append(f"a rating of {numbers[0]}" + (f" from {numbers[1]} reviews" if len(numbers) > 1 else ""))
            if "Question" in kinds and "FAQPage" in page["types"] and text_of(node.get("name")) and plain(node["name"]) not in squashed:
                unseen.append(f"the question “{node['name'][:60]}”")
            if kinds & {"Article", "BlogPosting", "NewsArticle"}:
                writer = node.get("author")
                writer = writer[0] if isinstance(writer, list) and writer else writer
                name = text_of(writer.get("name") if isinstance(writer, dict) else writer)
                if name and plain(name) not in squashed and plain(name) not in page["credits"]:
                    unseen.append(f"the author {name[:40]}")
                first, last = day(text_of(node.get("datePublished"))), day(text_of(node.get("dateModified")))
                if first and last and last < first:
                    note("MARKUP_CONFLICT", url, f"dateModified {last} lies before datePublished {first}")
                if first and (first - site.today).days > 1:
                    note("MARKUP_CONFLICT", url, f"datePublished {first} lies in the future")
                shown = {d for b in page["parser"].blocks if len(b["text"].split()) <= 16 and UPDATED.search(b["text"]) for d in [day(UPDATED.split(b["text"], maxsplit=1)[1])] if d}
                stamps = {day(t) for t in page["extra"].times}
                shown |= stamps - {None} if len(stamps) == 1 else set()  # Several dates belong to teasers of other articles.
                if shown and first and not shown & {first, last}:
                    note("MARKUP_CONFLICT", url, f"the markup dates are {first}" + (f" and {last}" if last and last != first else "") + f", the page shows {min(shown)}")
            if kinds & {"Event"} or any(k.endswith("Event") for k in kinds):
                end = day(text_of(node.get("endDate")) or text_of(node.get("startDate")))
                if end and end < site.today:
                    note("EVENT_PAST", url, f"“{text_of(node.get('name'))[:50]}” ended on {end}")
            number = digits(text_of(node.get("telephone")))
            if len(number) >= 6:
                visible = {digits(m[0]) for b in page["parser"].blocks for m in PHONE.finditer(b["text"])}
                visible |= {digits(unquote(link["href"][4:])) for link in page["parser"].links if link["href"].lower().startswith("tel:")}
                visible = {v for v in visible if len(v) >= 6}
                if visible and not any(v.endswith(number[-8:]) or number.endswith(v[-8:]) for v in visible):
                    note("MARKUP_CONFLICT", url, f"the markup names the phone number {node['telephone'][:30]}, the page shows others")
            place = node.get("address") if isinstance(node.get("address"), dict) else None
            if place and text_of(place.get("streetAddress")) and text_of(str(place.get("postalCode", ""))):
                street, code = plain(place["streetAddress"]), plain(str(place["postalCode"]))
                at = squashed.find(street) if len(street) >= 6 else -1
                near = squashed[at + len(street):at + len(street) + 70] if at >= 0 else ""
                if near and code not in near and code.replace(" ", "") not in near.replace(" ", "") and re.search(r"\b\d{4,5}\b|\b[a-z]{1,2}\d[\da-z]? \d[a-z]{2}\b", near):
                    note("MARKUP_CONFLICT", url, f"the markup says postcode {place['postalCode']}, the page shows another one next to {place['streetAddress'][:40]}")
            hours = node.get("openingHoursSpecification")
            stated = {text_of(h.get(key))[:5] for h in (hours if isinstance(hours, list) else [hours]) if isinstance(h, dict) for key in ("opens", "closes")} - {""}
            if stated:
                shown = {f"{h:02d}:{m:02d}" for match in HOURS.finditer(whole) for h, m in clock_pair(match[2])}
                if shown and not stated <= shown and (missing := sorted(stated - shown)):
                    note("MARKUP_CONFLICT", url, f"the markup opening hours contain {missing[0]}, the page shows {', '.join(sorted(shown)[:4])}")
            for key in ("url", "mainEntityOfPage", "item"):
                value = node.get(key)
                value = value.get("@id") if isinstance(value, dict) else value
                address = site.address(page, text_of(value) or "#") if value else None
                if not address:
                    continue
                way, end = site.hops(address)
                if (end or address) in site.errors:
                    note("MARKUP_LINK", url, f"{key} names {site.path(address)}, which answers {site.errors[end or address]}")
                elif way:
                    note("MARKUP_LINK", url, f"{key} names {site.path(address)}, which redirects")
                elif key != "item" and kinds & {"Product", "Article", "BlogPosting", "NewsArticle"} and len(products) <= 1:
                    other = site.resolve(url, None, address)[1]
                    if other and other != url and page["canonical"] in {None, url}:
                        note("MARKUP_LINK", url, f"{key} names another page, {site.path(other)}")
        if unseen:
            note("MARKUP_UNSEEN", url, f"the markup contains {unseen[0]}, the page does not show it" + (f". {len(unseen) - 1} more" if len(unseen) > 1 else ""))
        social = page["extra"].social.get("og:url")
        if social and site.address(page, social):
            other = site.resolve(url, None, site.address(page, social))[1]
            if other and other != url and page["canonical"] in {None, url}:
                note("MARKUP_LINK", url, f"og:url names another page, {site.path(other)}")


def clock_pair(text):
    """Both ends of “9am–5.30pm” as (hour, minute)."""
    found = re.findall(r"(\d{1,2})(?:[:.](\d\d))?\s?(am|pm)?", text, re.I)[:2]
    if len(found) == 2 and found[1][2] and not found[0][2] and int(found[0][0]) >= int(found[1][0]) % 12:
        found[0] = (found[0][0], found[0][1], "am")
    for hour, minute, half in found:
        value = int(hour) % 12 + (12 if half.lower() == "pm" else 0) if half else int(hour)
        if value < 25:
            yield value, int(minute or 0)


def check_words(site, note):
    pages, public = site.pages, [u for u in site.public if site.pages[u]["canonical"] in {None, u}]
    terms, seen_in = site.tools["terms"], Counter(t for u in site.public for t in set(site.pages[u]["terms"]))
    rare = max(2, 0.25 * len(site.public))
    holders = defaultdict(set)
    for u in public:
        for t in pages[u]["terms"]:
            if seen_in[t] <= rare:
                holders[t].add(u)
    shared = Counter(pages[u]["parser"].description for u in public)
    for url in public:
        page = pages[url]
        title, year = page["title"], site.today.year
        told = {t for t in terms(page["parser"].description) if seen_in[t] <= rare}
        if len(told) >= 5 and shared[page["parser"].description] < 3:
            own = sum(t in page["terms"] for t in told) / len(told)
            if own < 0.35:
                shares = Counter(u for t in told for u in holders[t] if u != url)
                best, count = shares.most_common(1)[0] if shares else (None, 0)
                # An overview repeats the descriptions of its pages. A copied one names the other page's topic and not its own.
                named = [set(terms(pages[u]["h1"] or pages[u]["title"])) for u in (url, best)] if best else [set(), set()]
                about, family = set(terms(page["parser"].description)), best and (urlsplit(best).path.startswith(urlsplit(url).path) or urlsplit(url).path.startswith(urlsplit(best).path))
                if best and best != site.home and not family and count / len(told) >= max(0.6, own + 0.3) \
                        and (named[1] - named[0]) & about and not (named[0] - named[1]) & about and not site.tools["translated"](page, pages[best]):
                    note("DESCRIPTION_OTHER_PAGE", url, f"“{page['parser'].description[:90]}” describes {site.path(best)}")
        parts = [plain(p) for p in re.split(r"\s[|–—·-]\s|\s?\|\s?", title) if plain(p)]
        if len(parts) != len(set(parts)):
            note("TITLE_REPEATS", url, f"“{title[:100]}” says the same twice")
        elif len(title) > 70:
            note("TITLE_CUT", url, f"{len(title)} characters: “{title[:110]}”")
        old = [int(y) for y in re.findall(r"(?<![\d/-])(20[0-3]\d)(?![\d/-])", title + " " + page["h1"])]
        if old and max(old) < year and EVERGREEN.search(title + " " + page["h1"]):
            note("STALE_YEAR", url, f"“{title[:90]}” still names {max(old)}")
        gap = PLACEHOLDER.search(" ".join((title, page["parser"].description, page["whole"])))
        if gap and not page["parser"].counts["pre"] + page["parser"].counts["code"]:
            note("PLACEHOLDER_TEXT", url, f"“{gap[0][:70]}”")
        # Running text only. A list of files or tags repeats words by nature.
        prose = [w for b in page["main"] if b["tag"] == "p" and len(b["text"].split()) >= 10 for w in plain(b["text"]).split()]
        count = Counter(w for w in prose if len(w) > 3 and not any(w in little for little in LANGUAGES.values()))
        if len(prose) >= 90 and count:
            word, often = count.most_common(1)[0]
            pair, twice = Counter(zip(prose, prose[1:])).most_common(1)[0]
            if often >= 14 and often / len(prose) > 0.13 or twice >= 8 and 2 * twice / len(prose) > 0.09 and all(len(w) > 3 for w in pair):
                shown, often = (" ".join(pair), twice) if twice > 0.6 * often else (word, often)
                note("WORD_REPEATED", url, f"“{shown}” stands {often} times in {len(prose)} words of running text")
        declared, spoken_here = (page["parser"].lang or "").split("-")[0], page["speaks"]
        if spoken_here and declared and declared != spoken_here and declared in LANGUAGES and {declared, spoken_here} != {"sv", "da"}:
            note("LANGUAGE_WRONG", url, f"lang=“{page['parser'].lang}”, but the text reads as {spoken_here}")
        elif spoken_here and page["language"] and page["language"].split("-")[0] in LANGUAGES and page["language"].split("-")[0] != spoken_here:
            note("LANGUAGE_WRONG", url, f"hreflang says {page['language']}, but the text reads as {spoken_here}")


def check_rivals(site, note):
    """Two guides in one folder that answer the same question in other words. Site_review.py finds those with equal words."""
    stem, folders = site.tools["stem"], defaultdict(list)

    def key(url, text):
        """Only the little words of the page's own language go. “Pour” is one in French, but not in “pour over coffee”."""
        little = LANGUAGES.get(site.pages[url]["speaks"] or (site.pages[url]["parser"].lang or "en")[:2], LANGUAGES["en"])
        return [stem(w) for w in plain(text).split() if len(w) > 2 and w not in little]
    for url in site.public:
        page = site.pages[url]
        parts = [x for x in urlsplit(url).path.split("/") if x]
        if len(parts) > 1 and not page["utility"] and page["canonical"] in {None, url} and not PAGING.search(url) and len(page["tokens"]) >= 60 \
                and " " in page["h1"].strip() and not page["shared_h1"]:
            folders[tuple(parts[:-1])].append(url)
    for urls in folders.values():
        if not 2 <= len(urls) <= 400:
            continue
        core = {u: set(key(u, ORNAMENT.sub(" ", site.pages[u]["h1"]))) for u in urls}
        body = {u: Counter(key(u, site.pages[u]["body"])) for u in urls}
        held = Counter(t for topic in core.values() for t in topic)
        weight = {t: math.log(1 + len(urls) / n) for t, n in held.items()}
        for i, a in enumerate(urls):
            for b in urls[i + 1:]:
                both, every = core[a] & core[b], core[a] | core[b]
                if len(both) < 2 or min(held[t] for t in both) > 3 or re.findall(r"\d+", site.pages[a]["h1"]) != re.findall(r"\d+", site.pages[b]["h1"]):
                    continue
                if not (core[a] <= core[b] or core[b] <= core[a]) or sum(weight[t] for t in both) < 0.5 * sum(weight[t] for t in every):
                    continue
                one, two = body[a], body[b]
                near = sum(one[t] * two[t] for t in one) / math.sqrt(sum(v * v for v in one.values()) * sum(v * v for v in two.values()) or 1)
                if near >= 0.55 and not site.tools["translated"](site.pages[a], site.pages[b]) and site.alike.get(a, -1) != site.alike.get(b, -2):
                    note("SAME_QUESTION", a, f"“{site.pages[a]['h1'][:60]}” and “{site.pages[b]['h1'][:60]}” ({site.path(b)}) read like one question")


def check_languages(site, note):
    claimed = defaultdict(list)
    for url in site.public:
        page = site.pages[url]
        for code, href in page["parser"].hreflang:
            address = site.address(page, href)
            if not address:
                continue
            way, end = site.hops(address)
            other = site.resolve(url, page["parser"].base, href)[1]
            if (end or address) in site.errors:
                note("HREFLANG_TARGET", url, f"{code} names {site.path(address)}, which answers {site.errors[end or address]}")
            elif way:
                note("HREFLANG_TARGET", url, f"{code} names {site.path(address)}, which redirects to {site.path(end) if end else 'itself'}")
            elif other and not site.pages[other]["public"]:
                note("HREFLANG_TARGET", url, f"{code} names {site.path(other)}, which is set to noindex")
            elif other and site.pages[other]["canonical"] not in {None, other}:
                note("HREFLANG_TARGET", url, f"{code} names {site.path(other)}, whose canonical points elsewhere")
            if other and other != url and code != "x-default":
                claimed[code, other].append(url)
    for (code, other), sources in claimed.items():
        kin = [s for s in sources if not any(site.tools["translated"](site.pages[s], site.pages[t]) for t in sources if t != s)]
        if len(kin) > 1:
            answer = site.pages[other]["versions"]
            wrong = [s for s in kin if s not in answer] or kin[1:]
            note("HREFLANG_TARGET", wrong[0], f"{code} names {site.path(other)}, which {site.path(next(s for s in kin if s != wrong[0]))} also claims as its translation")


def check_content(site, note):
    pages = site.pages
    blocks = defaultdict(list)
    for url in site.public:
        if site.tools["archive"].search(urlsplit(url).path) or pages[url]["canonical"] not in {None, url}:
            continue
        for block in pages[url]["main"]:
            if len(block["text"].split()) >= 35 and block["tag"] not in {"pre", "code"}:
                blocks[plain(block["text"])].append(url)
    pairs = defaultdict(int)
    for text, urls in blocks.items():
        urls = list(dict.fromkeys(urls))
        for first in urls[:1] if 2 <= len(urls) <= 12 else ():
            for other in urls[1:]:
                linked = {link["target"] for link in pages[first]["out"] if link["content"]} | {link["target"] for link in pages[other]["out"] if link["content"]}
                if not {first, other} <= linked and not (other in linked and overlap(pages[first], pages[other]) < 0.2) and site.alike.get(first, -1) != site.alike.get(other, -2):
                    pairs[first, other] += len(text.split())
    for (first, other), count in pairs.items():
        if count < 45:
            continue
        note("COPIED_TEXT", other, f"{count} words stand word for word on {site.path(first)} too")
    folders = defaultdict(list)
    for url in site.public:
        parts = [x for x in urlsplit(url).path.split("/") if x]
        if len(parts) >= 2 and not pages[url]["utility"] and not PAGING.search(url) and pages[url]["tokens"]:
            folders[tuple(parts[:-1])].append(url)
    for urls in folders.values():
        usual = median(len(pages[u]["tokens"]) for u in urls)
        for u in urls if len(urls) >= 4 else ():
            if len(pages[u]["tokens"]) < min(130, 0.45 * usual):
                note("SHORT_FOR_TYPE", u, f"{len(pages[u]['tokens'])} words, its neighbours usually have {usual:.0f}")


def check_facts(site, note):
    """The same promise with two values, a phone number with a slip, two sets of opening hours."""
    said = {name: defaultdict(list) for name in PROMISES}
    numbers, hours = defaultdict(set), defaultdict(lambda: defaultdict(set))
    for url in site.pages:
        page = site.pages[url]
        for block in page["parser"].blocks:
            if len(block["text"]) < 1500:
                for name, patterns in PROMISES.items():
                    for pattern in patterns:
                        for match in pattern.finditer(block["text"]):
                            value = next(iter(visible_prices([match[1]])), None) if "delivery" in name else match[1]
                            if value:
                                said[name][value].append((url, match[0]))
            for match in HOURS.finditer(block["text"]):
                span = tuple(clock_pair(match[2]))
                if len(span) == 2:
                    hours[plain(re.sub(WEEKDAY, lambda m: m[0][:2], match[1], flags=re.I))][span].add(url)
            for match in PHONE.finditer(block["text"]):
                if 8 <= len(digits(match[0])) <= 14 and not DATE.search(match[0]):
                    numbers[digits(match[0])[-10:]].add(url)
        for kinds, node in page["markup"]:
            if text_of(str(node.get("foundingDate", "")))[:4].isdigit():
                said["year the business was founded"][str(node["foundingDate"])[:4]].append((url, "foundingDate in the markup"))
    for name, values in said.items():
        if len(values) > 1:
            ranked = sorted(values.items(), key=lambda item: -len({u for u, _ in item[1]}))
            usual = ranked[0]
            for value, places in ranked[1:]:
                note("FACT_CONFLICT", places[0][0], f"{name}: {value} here (“{places[0][1][:70]}”), {usual[0]} on {site.path(usual[1][0][0])}"
                     + (f" and {len({u for u, _ in usual[1]}) - 1} more pages" if len({u for u, _ in usual[1]}) > 1 else ""))
    if numbers:
        main, places = max(numbers.items(), key=lambda item: len(item[1]))
        for number, where in numbers.items():
            if len(places) >= 5 and len(where) <= 2 and len(number) == len(main) and number != main:
                wrong = [i for i, (a, b) in enumerate(zip(number, main)) if a != b]
                swapped = len(wrong) == 2 and wrong[1] == wrong[0] + 1 and number[wrong[0]] == main[wrong[1]] and number[wrong[1]] == main[wrong[0]]
                if swapped or len(wrong) == 1 and wrong[0] < len(main) - 2:
                    note("FACT_CONFLICT", min(where), f"phone number ending {number[-6:]}, on {len(places)} pages it ends {main[-6:]}")
    for days, spans in hours.items():
        usual, places = max(spans.items(), key=lambda item: len(item[1]))
        if site.one_place and len(site.pages) >= 4 and len(places) > 0.5 * len(site.pages):
            for span, where in spans.items():
                if span != usual:
                    here, there = ("–".join(f"{h}:{m:02d}" for h, m in s) for s in (span, usual))
                    note("FACT_CONFLICT", min(where), f"opening hours {days}: {here} here, {there} on {len(places)} pages")


def check_templates(site, note):
    """Pages that break what their siblings share. At most eight lines per page and one line per cause."""
    site_patterns.prepare(site)
    causes, rows = Counter(), defaultdict(list)
    for code, url, sentence, surprise in site_patterns.deviations(site):
        rows[url, code].append((surprise, sentence))
    for (url, code), found in rows.items():
        found.sort(key=lambda f: (-f[0], f[1]))
        shown = "; ".join(sentence for _, sentence in found[:4])
        note(code, url, shown + (f"; and {len(found) - 4} more differences" if len(found) > 4 else ""))


def run(pages, resolve, facts, incoming, alike, tools, note):
    """All checks. tools holds the helpers of site_review.py, which imports this module."""
    for page in pages.values():
        page["speaks"] = spoken(page["tokens"])
        page["credits"] = plain(" ".join(b["text"] for b in page["parser"].blocks if b["region"] == "chrome"))
    site = Site(pages, resolve, facts, None, tools)
    site.incoming, site.alike = incoming, alike
    site.written = defaultdict(list)
    for url, page in pages.items():
        for link in page["parser"].links:
            address = site.address(page, link["href"])
            if address and url not in site.written[address]:
                site.written[address].append(url)
    postcodes = {plain(str(node["address"]["postalCode"])) for page in pages.values() for _, node in page["markup"]
                 if isinstance(node.get("address"), dict) and node["address"].get("postalCode")}
    site.one_place = len(postcodes) <= 1
    for check in (check_access, check_canonicals, check_redirects, check_sitemap, check_files, check_rendering,
                  check_links, check_markup, check_words, check_rivals, check_languages, check_content, check_facts, check_images_open, check_honesty, check_templates):
        check(site, note)
