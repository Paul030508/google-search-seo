#!/usr/bin/env python3
"""Zero-dependency technical SEO & JSON-LD auditor for local HTML files, build directories and website ZIPs.

Usage:
    python3 scripts/seo_audit.py TARGET [--zip-root FOLDER] [--base-url URL] [--json | --summary] [--no-fail]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import stat
import signal
import sys
import zipfile
import zlib
import xml.etree.ElementTree as ET
from collections import defaultdict
from contextlib import ExitStack
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urljoin, quote, unquote

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".next", ".astro"}
VOID_TAGS = set("area base br col embed hr img input link meta param source track wbr".split())
VALID_HEAD_TAGS = {"title", "meta", "link", "script", "style", "base", "noscript", "template"}
UNUSED_ROBOTS_TOKENS = {"noarchive", "nocache", "nositelinkssearchbox"}
RAW_HTML_TAG_RE = re.compile(r"</?(?:i|b|em|strong|span|div|br|p|a)\b[^>]*>", re.IGNORECASE)
# G157 restricts Google Search locale labels more narrowly than generic BCP 47.
# Offline alpha-2 snapshots from ICU 78 (languages) and IANA tzdb iso3166.tab
# (countries). Recheck new or deprecated codes against the registries before edits.
LANGUAGES = frozenset("""
aa ab ae af ak am an ar as av ay az ba be bg bi bm bn bo br bs ca ce ch co cr cs cu cv cy
da de dv dz ee el en eo es et eu fa ff fi fj fo fr fy ga gd gl gn gu gv ha he hi ho hr ht
hu hy hz ia id ie ig ii ik io is it iu ja jv ka kg ki kj kk kl km kn ko kr ks ku kv kw ky
la lb lg li ln lo lt lu lv mg mh mi mk ml mn mr ms mt my na nb nd ne ng nl nn no nr nv ny
oc oj om or os pa pi pl ps pt qu rm rn ro ru rw sa sc sd se sg si sk sl sm sn so sq sr ss
st su sv sw ta te tg th ti tk tn to tr ts tt tw ty ug uk ur uz ve vi vo wa wo xh yi yo za
zh zu
""".split())
REGIONS = frozenset("""
ad ae af ag ai al am ao aq ar as at au aw ax az ba bb bd be bf bg bh bi bj bl bm bn bo bq
br bs bt bv bw by bz ca cc cd cf cg ch ci ck cl cm cn co cr cu cv cw cx cy cz de dj dk dm
do dz ec ee eg eh er es et fi fj fk fm fo fr ga gb gd ge gf gg gh gi gl gm gn gp gq gr gs
gt gu gw gy hk hm hn hr ht hu id ie il im in io iq ir is it je jm jo jp ke kg kh ki km kn
kp kr kw ky kz la lb lc li lk lr ls lt lu lv ly ma mc md me mf mg mh mk ml mm mn mo mp mq
mr ms mt mu mv mw mx my mz na nc ne nf ng ni nl no np nr nu nz om pa pe pf pg ph pk pl pm
pn pr ps pt pw py qa re ro rs ru rw sa sb sc sd se sg sh si sj sk sl sm sn so sr ss st sv
sx sy sz tc td tf tg th tj tk tl tm tn to tr tt tv tw tz ua ug um us uy uz va vc ve vg vi
vn vu wf ws ye yt za zm zw
""".split())
# Common schema.org subtypes. The list is not exhaustive, so an unlisted subtype
# goes unchecked instead of being reported.
LOCAL_BUSINESS = frozenset("""
LocalBusiness AnimalShelter AutoDealer AutoRepair AutomotiveBusiness Bakery BarOrPub BeautySalon
BicycleStore BookStore CafeOrCoffeeShop ChildCare ClothingStore DaySpa Dentist DryCleaningOrLaundry
Electrician ElectronicsStore EmergencyService EntertainmentBusiness ExerciseGym FastFoodRestaurant
FinancialService Florist FoodEstablishment FurnitureStore GardenStore GasStation GeneralContractor
GroceryStore HVACBusiness HairSalon HardwareStore HealthAndBeautyBusiness HealthClub
HomeAndConstructionBusiness HomeGoodsStore Hotel IceCreamShop InsuranceAgency JewelryStore LegalService
Locksmith LodgingBusiness MedicalBusiness MedicalClinic MovingCompany NailSalon Notary Optician
PetStore Pharmacy Physician Plumber ProfessionalService RealEstateAgent Restaurant RoofingContractor
ShoeStore ShoppingCenter SportingGoodsStore SportsActivityLocation Store TattooParlor TouristInformationCenter
TravelAgency VeterinaryCare Winery
""".split())
ORGANIZATION = LOCAL_BUSINESS | {"Organization", "Corporation", "OnlineBusiness", "OnlineStore", "NGO",
                                 "EducationalOrganization", "MedicalOrganization", "SportsOrganization"}
SOFTWARE = {"SoftwareApplication", "WebApplication", "MobileApplication"}
EVENTS = set("""Event BusinessEvent ChildrensEvent ComedyEvent DanceEvent EducationEvent ExhibitionEvent Festival
FoodEvent LiteraryEvent MusicEvent SaleEvent ScreeningEvent SocialEvent SportsEvent TheaterEvent VisualArtsEvent""".split())
# Required top-level fields per references/features.md. Conditional fields are handled in code.
REQUIRED = {"VideoObject": ("name", "thumbnailUrl", "uploadDate"), "Recipe": ("name", "image"),
            "JobPosting": ("title", "description", "datePosted", "hiringOrganization"),
            "ProductGroup": ("name",), "ProfilePage": ("mainEntity",), "QAPage": ("mainEntity",),
            **{name: ("name", "startDate", "location") for name in EVENTS}}
SHELL_TEXT_LIMIT = 50  # Characters of body text below which a scripted page looks like an empty app shell.
LOCALE = re.compile(r"([a-z]{2})(?:-[a-z]{4})?(?:-([a-z]{2}))?")


# Files a host shows for errors or as an app shell. They are not pages of the site.
FALLBACK = re.compile(r"(?:^|/)(?:(?:404|500|_not-found|_error)(?:/index)?|200)\.html?$", re.I)


def supported_locale(value):
    if value == "x-default":
        return True
    match = LOCALE.fullmatch(value)
    return bool(match and match[1] in LANGUAGES and (not match[2] or match[2] in REGIONS))


@dataclass
class Finding:
    severity: str  # ERROR, WARN, INFO, SKIP
    file: str
    code: str
    message: str
    rule: str = ""


class SEOHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.base = None
        self.template_depth = 0
        self.code_depth = 0
        self.in_textarea = False
        self.hidden_tags = []
        self.alternates = []
        self.body_canonicals = 0
        self.annotated_canonicals = 0
        self.in_head = False
        self.in_body = False
        self.in_title = False
        self.in_h1 = False
        self.in_script = False
        self.in_style = False
        self.in_jsonld = False
        self.in_button = False
        self.in_a = False

        self.html_lang: str | None = None
        self.has_viewport = False
        self.invalid_head_tags: list[str] = []
        self.titles: list[str] = []
        self._cur_title: list[str] = []
        self.descriptions: list[str] = []
        self.canonicals: list[str] = []
        self.robots_meta: list[tuple[str, str, bool]] = []  # (name, content, in_body)
        self.h1s: list[str] = []
        self._cur_h1: list[str] = []
        self.images: list[dict[str, str | None]] = []
        self.links: list[dict[str, Any]] = []
        self._cur_a: dict[str, Any] | None = None
        self.buttons: list[dict[str, Any]] = []
        self._cur_button: dict[str, Any] | None = None
        self.jsonld_blocks: list[str] = []
        self._cur_jsonld: list[str] = []
        self.raw_html_text_snippets: list[str] = []
        self.body_seen = False
        self.text_length = 0
        self.scripts = 0
        self.noscript_depth = 0
        self.refresh: str | None = None
        self.uncrawlable: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): v for k, v in attrs}

        # Markup in an editor's initial value is literal text, even when unescaped.
        if self.in_textarea:
            return
        if t == "template":
            self.template_depth += 1
        if self.template_depth:
            return
        if t == "textarea":
            self.in_textarea = True
        if t not in VOID_TAGS and ("hidden" in attr_map or t in self.hidden_tags):
            self.hidden_tags.append(t)
        if t in {"code", "pre", "textarea", "samp"}:
            self.code_depth += 1
        if t == "base" and self.base is None and "href" in attr_map:
            self.base = attr_map["href"] or ""
        if t == "html":
            self.html_lang = attr_map.get("lang")
        elif t == "head":
            self.in_head = True
        elif t == "body":
            self.in_head = False
            self.in_body = self.body_seen = True
        elif self.in_head and t not in VALID_HEAD_TAGS:
            self.invalid_head_tags.append(t)

        if t == "noscript":
            self.noscript_depth += 1
        href = (attr_map.get("href") or "").strip()
        if t == "a" and (href.lower().startswith("javascript:") or ("href" not in attr_map
                and {"onclick", "routerlink", "data-href"}.intersection(attr_map))):
            self.uncrawlable.append(href[:60] or "a without href")
        elif t in {"span", "div", "button"} and href:
            self.uncrawlable.append(f"{t} href={href[:60]}")

        if t == "title" and not self.in_body:
            self.in_title = True
            self._cur_title = []
        elif t == "meta":
            name = (attr_map.get("name") or "").strip().lower()
            content = (attr_map.get("content") or "").strip()
            if ((attr_map.get("http-equiv") or "").strip().lower() == "refresh" and self.refresh is None
                    and not self.noscript_depth and "url" in content.lower()):
                self.refresh = content
            if name == "viewport":
                self.has_viewport = True
            elif name == "description":
                self.descriptions.append(content)
            elif name in {"robots", "googlebot", "googlebot-news"}:
                self.robots_meta.append((name, content, self.in_body))
        elif t == "link":
            rels = {(r.strip().lower()) for r in (attr_map.get("rel") or "").split()}
            if "alternate" in rels and "hreflang" in attr_map and "canonical" not in rels:
                self.alternates.append(((attr_map["hreflang"] or "").strip().lower(),
                                        (attr_map.get("href") or "").strip(), self.in_body))
            if "canonical" in rels:
                if self.in_body:
                    self.body_canonicals += 1
                    return
                if {"type", "media", "lang", "hreflang"}.intersection(attr_map):
                    self.annotated_canonicals += 1
                    return
                self.canonicals.append((attr_map.get("href") or "").strip())
        elif t == "h1" and not self.noscript_depth:
            self.in_h1 = True
            self._cur_h1 = []
        elif t == "img":
            self.images.append({"src": attr_map.get("src"), "alt": attr_map.get("alt")})
        elif t == "a":
            self.in_a = True
            self._cur_a = {
                "href": attr_map.get("href"),
                "aria_label": attr_map.get("aria-label"),
                "title": attr_map.get("title"),
                "text": [],
                "has_child_media": False,
            }
        elif t == "button":
            self.in_button = True
            self._cur_button = {
                "aria_label": attr_map.get("aria-label"),
                "title": attr_map.get("title"),
                "text": [],
                "has_child_media": False,
            }
        elif t == "script":
            self.in_script = True
            kind = (attr_map.get("type") or "").partition(";")[0].strip().lower()
            if kind == "application/ld+json":
                self.in_jsonld = True
                self._cur_jsonld = []
            elif not self.noscript_depth and kind in {
                "", "module", "text/javascript", "application/javascript", "application/ecmascript",
                "text/ecmascript", "application/x-javascript", "text/x-javascript"
            }:
                # A JSON data block, import map or template cannot render an app by itself.
                self.scripts += 1
        elif t == "style":
            self.in_style = True

        if t in {"img", "svg"}:
            if self._cur_a is not None:
                self._cur_a["has_child_media"] = True
            if self._cur_button is not None:
                self._cur_button["has_child_media"] = True

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if self.in_textarea:
            if t != "textarea":
                return
            self.in_textarea = False
        if self.template_depth:
            if t == "template":
                self.template_depth -= 1
            return
        if t in self.hidden_tags:
            while self.hidden_tags:
                if self.hidden_tags.pop() == t:
                    break
        if t in {"code", "pre", "textarea", "samp"}:
            self.code_depth = max(0, self.code_depth - 1)
        if t == "noscript":
            self.noscript_depth = max(0, self.noscript_depth - 1)
        if t == "head":
            self.in_head = False
        elif t == "body":
            self.in_body = False
        elif t == "title" and self.in_title:
            self.in_title = False
            self.titles.append(" ".join("".join(self._cur_title).split()))
        elif t == "h1" and self.in_h1:
            self.in_h1 = False
            self.h1s.append(" ".join("".join(self._cur_h1).split()))
        elif t == "a" and self.in_a and self._cur_a is not None:
            self.in_a = False
            self._cur_a["text"] = " ".join("".join(self._cur_a["text"]).split())
            self.links.append(self._cur_a)
            self._cur_a = None
        elif t == "button" and self.in_button and self._cur_button is not None:
            self.in_button = False
            self._cur_button["text"] = " ".join("".join(self._cur_button["text"]).split())
            self.buttons.append(self._cur_button)
            self._cur_button = None
        elif t == "script":
            if self.in_jsonld:
                self.jsonld_blocks.append("".join(self._cur_jsonld).strip())
                self.in_jsonld = False
            self.in_script = False
        elif t == "style":
            self.in_style = False

    def handle_data(self, data: str) -> None:
        if self.template_depth or self.in_textarea:
            return
        if self.in_title:
            self._cur_title.append(data)
        if self.in_h1:
            self._cur_h1.append(data)
        if self.in_a and self._cur_a is not None:
            self._cur_a["text"].append(data)
        if self.in_button and self._cur_button is not None:
            self._cur_button["text"].append(data)
        if self.in_jsonld:
            self._cur_jsonld.append(data)
        if self.in_body and not (self.hidden_tags or self.noscript_depth or self.in_script or self.in_style):
            self.text_length += len(" ".join(data.split()))
        if self.in_body and not self.hidden_tags and not self.code_depth and not self.in_script and not self.in_style:
            if RAW_HTML_TAG_RE.search(data):
                snippet = " ".join(data.split())[:80]
                if snippet:
                    self.raw_html_text_snippets.append(snippet)


def absolute_http(value):
    try:
        parts = urlsplit(value)
        _ = parts.port
        return (parts.scheme in {"http", "https"} and bool(parts.hostname)
                and not re.search(r"\s", value) and parts.username is None)
    except ValueError:
        return False


def origin(parts):
    return parts.scheme, parts.hostname, parts.port if parts.port is not None else (443 if parts.scheme == "https" else 80)


def local_key(url, base):
    """Match URL paths against an inventory. Never use a document URL for filesystem access."""
    target, deployment = urlsplit(url), urlsplit(base)
    if origin(target) != origin(deployment):
        return None
    path = unquote(target.path or "/")
    prefix = unquote(deployment.path or "/")
    if not path.startswith(prefix) or ".." in path.split("/"):
        return None
    return path[len(prefix):]


def candidates(key):
    if key.endswith("/") or not key:
        return [key + "index.html", key + "index.htm"]
    return [key, key + ".html", key + ".htm", key + "/index.html", key + "/index.htm"]


def url_identity(url):
    """Compare HTTP URLs without equating different paths, parameters or trailing slashes."""
    parts = urlsplit(url)
    path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
    path = re.sub(r"%[a-fA-F0-9]{2}", lambda m: m[0].upper(), path)
    return origin(parts), path, parts.query


def match_page(url, base, by_file):
    """Only make deductions when the static mapping identifies one audited HTML file."""
    if not base or not absolute_http(url):
        return None
    parts = urlsplit(url)
    if parts.query or parts.fragment or re.search(r"%(?:2f|5c)", parts.path, re.I):
        return None
    key = local_key(url, base)
    if key is None:
        return None
    matches = [by_file[name] for name in candidates(key) if name in by_file]
    return matches[0] if len(matches) == 1 else None


def canonical_url(page, address):
    value = page["canonical"]
    if not value:
        return None
    if absolute_http(value):
        return value
    try:
        if not address or urlsplit(value).scheme:
            return None
        target = urljoin(urljoin(address, page["base_href"] or ""), value)
        return target if absolute_http(target) else None
    except ValueError:
        return None


def check_relationships(by_file, base, findings, coverage):
    """Evaluate HTML annotations against the current build, without making requests."""
    returns = {}
    for rel, page in by_file.items():
        address = urljoin(base, quote(rel)) if base else None
        target = canonical_url(page, address)
        if target:
            coverage["canonical_urls"] += 1
            other = match_page(target, base, by_file)
            if other:
                coverage["canonical_pages_matched"] += 1
                if other is not page and other["excluded"]:
                    findings.append(Finding("WARN", rel, "CANONICAL_NOINDEX",
                        f"Canonical target {target!r} maps to {other['file']} with noindex. Check intended destination.", "G087/G100"))
            elif base and origin(urlsplit(target)) != origin(urlsplit(base)):
                findings.append(Finding("INFO", rel, "CANONICAL_OTHER_ORIGIN",
                    f"Canonical {target!r} uses another origin. Verify this is intentional, especially after migration.", "G087"))
        local_targets = {}
        for url in page["alternates"]:
            coverage["alternate_urls"] += 1
            other = match_page(url, base, by_file)
            if other:
                coverage["alternate_pages_matched"] += 1
                local_targets[other["file"]] = url
        returns[rel] = local_targets

    for rel, targets in returns.items():
        if targets and rel not in targets:
            findings.append(Finding("WARN", rel, "HREFLANG_SELF",
                "No static self-reference matched. Verify the public URL and locale set.", "G157"))
        for destination, href in targets.items():
            if destination != rel and rel not in returns[destination]:
                findings.append(Finding("WARN", rel, "HREFLANG_RETURN",
                    f"{href!r} maps to {destination} without a matching HTML link back to {rel}. Verify both public URLs and other delivery methods.", "G157"))


def check_canonical_groups(by_file, base, findings):
    """Distinct pages that nominate one shared URL ask Google to drop the others."""
    groups = defaultdict(list)
    for rel, page in by_file.items():
        target = canonical_url(page, urljoin(base, quote(rel)) if base else None)
        if target and not page["excluded"]:
            groups[url_identity(target)].append((page, target))
    for members in groups.values():
        target = members[0][1]
        keeper = match_page(target, base, by_file)
        # Without a matched target one member may legitimately be the preferred page.
        reference = keeper or members[0][0]
        distinct = [page["file"] for page, _ in members if page is not reference
                    and page["title"] and page["title"] != reference["title"]
                    and (not page["h1"] or page["h1"] != reference["h1"])]
        if len(distinct) >= 2:
            findings.append(Finding("WARN", ", ".join(distinct[:4]), "CANONICAL_SHARED",
                f"{len(distinct)} pages with different title or heading signals declare {target!r} as canonical. "
                "Use a self-reference unless they are true duplicates or variants.", "G087"))


def check_incoming_links(by_file, findings):
    """List public pages without a static link. A script-built menu makes this unknowable."""
    public = {rel: page for rel, page in by_file.items() if not page["excluded"] and not page["refresh"]}
    if not {"index.html", "index.htm"}.intersection(public) or any(page["shell"] for page in public.values()):
        return
    linked = {name for rel, page in by_file.items() for key in page["links"]
              for name in candidates(key) if name != rel}
    missing = sorted(rel for rel in public if rel not in linked and rel not in {"index.html", "index.htm"} and not FALLBACK.search(rel))
    if missing:
        findings.append(Finding("INFO", ", ".join(missing[:4]), "NO_INCOMING_LINK",
            f"{len(missing)} of {len(public)} public pages have no static link from another page in this build. "
            "Check rendered navigation, then link important pages.", "G047"))


def past_date(value):
    """True only for a clearly expired ISO date. Unknown formats stay unreported."""
    if not isinstance(value, str):
        return False
    try:
        # Validate the entire value. Parsing only a prefix mislabels bad dates as expired.
        if len(value) == 10:
            day = dt.date.fromisoformat(value)
        elif len(value) > 10 and value[10] == "T":
            day = dt.datetime.fromisoformat(value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else "")).date()
        else:
            return False
        return day < dt.date.today() - dt.timedelta(days=1)
    except ValueError:
        return False


def is_reference(node):
    return bool(node.get("@id")) and not set(node) - {"@id", "@type", "@context"}


def as_nodes(value):
    """Return inline objects, skipping references to nodes described elsewhere."""
    items = value if isinstance(value, list) else [value]
    return [item for item in items if isinstance(item, dict) and item and not is_reference(item)]


def has_object(value):
    items = value if isinstance(value, list) else [value]
    return any(isinstance(item, dict) and (item.get("@id") or set(item) - {"@context", "@id", "@type"})
               for item in items)


def check_offers(node, report, require_price):
    for offer in as_nodes(node.get("offers")):
        kinds = offer.get("@type")
        aggregate = "AggregateOffer" in (kinds if isinstance(kinds, list) else [kinds])
        specs = as_nodes(offer.get("priceSpecification"))
        field = "lowPrice" if aggregate else "price"
        price = offer.get(field)
        if price in (None, "") and not aggregate:
            price = next((spec.get("price") for spec in specs if spec.get("price") not in (None, "")), None)
        if price in (None, ""):
            if require_price:
                report("WARN", "OFFER_PRICE", f"Check the missing {field} in offers.", "features.md")
            continue
        if isinstance(price, bool) or not re.fullmatch(r"\d+(?:\.\d+)?", str(price).strip()):
            report("WARN", "OFFER_PRICE_FORMAT",
                   f"Use a plain number with a decimal point instead of {str(price)[:30]!r}. Put the currency in priceCurrency.", "features.md")
        currency = offer.get("priceCurrency") or next(
            (spec["priceCurrency"] for spec in specs if spec.get("priceCurrency")), None)
        if require_price and not currency:
            level = "WARN" if aggregate else "INFO"
            report(level, "OFFER_CURRENCY", "Check priceCurrency. Required for merchant listings and AggregateOffer, "
                   "recommended for a single product snippet offer.", "features.md")
        elif currency and not re.fullmatch(r"[a-zA-Z]{3}", str(currency)):
            report("WARN", "OFFER_CURRENCY_FORMAT", "Use a three-letter ISO 4217 currency code such as EUR. "
                   "Check the currency against the visible price.", "features.md")
        if past_date(offer.get("priceValidUntil")):
            report("WARN", "OFFER_EXPIRED", f"priceValidUntil {offer['priceValidUntil']!r} is in the past, so the result may not display.", "features.md")


def check_features(node, types, report):
    """Check required fields of features whose guides are summarized in references/features.md."""
    kinds = set(types)
    for kind in sorted(kinds & REQUIRED.keys()):
        missing = [field for field in REQUIRED[kind] if node.get(field) in (None, "", [], {})]
        if kind == "JobPosting" and not node.get("jobLocation") and not (
                node.get("jobLocationType") == "TELECOMMUTE" and node.get("applicantLocationRequirements")):
            missing.append("jobLocation")
        if missing:
            report("WARN", "FEATURE_FIELDS", f"{kind} lacks {', '.join(missing)} for the Google feature.", "features.md")
    if "JobPosting" in kinds and past_date(node.get("validThrough")):
        report("WARN", "JOB_EXPIRED", f"validThrough {node['validThrough']!r} is in the past. Confirm the job is closed or correct the date.", "features.md")
    # Google shows variants on other pages as a bare url plus isVariantOf.
    variant_link = node.get("url") and node.get("isVariantOf") and not set(node) - {
        "@context", "@type", "@id", "url", "isVariantOf"}
    if "Product" in kinds and not variant_link:
        missing = [] if node.get("name") else ["name"]
        if not any(has_object(node.get(field)) for field in ("offers", "review", "aggregateRating")):
            missing.append("offers, review or aggregateRating")
        if missing:
            report("WARN", "PRODUCT_FIELDS", f"Product lacks {' and '.join(missing)}.", "features.md")
    if kinds & ({"Product"} | SOFTWARE | EVENTS):
        check_offers(node, report, "Product" in kinds)
    for rating in as_nodes(node.get("aggregateRating")):
        if rating.get("ratingValue") in (None, "") or not (rating.get("ratingCount") or rating.get("reviewCount")):
            report("WARN", "RATING_FIELDS", "aggregateRating needs ratingValue and a real ratingCount or reviewCount.", "features.md")
    if kinds & ORGANIZATION and (node.get("aggregateRating") or node.get("review")):
        report("INFO", "SELF_SERVING_RATING", "Stars need reviews published by another site about this business. Verify who publishes them.", "features.md")


def check_jsonld(node, report):
    if isinstance(node, list):
        for item in node:
            check_jsonld(item, report)
        return
    if not isinstance(node, dict):
        report("WARN", "JSONLD_NODE", "Expected an object or array of nodes.", "G026")
        return
    if "@graph" in node:
        check_jsonld(node["@graph"], report)
    if "@type" not in node:
        if "@graph" not in node and "@id" not in node:
            report("INFO", "JSONLD_NO_TYPE", "Check the intended feature type and context.", "G026")
        return
    types = node["@type"]
    if isinstance(types, str):
        types = [types]
    if not isinstance(types, list) or not types or not all(isinstance(t, str) and t.strip() for t in types):
        report("ERROR", "JSONLD_INVALID_TYPE", "Expected @type to contain a string or list of strings.", "G026")
        return
    if is_reference(node):
        return  # A typed reference to a node described elsewhere.
    check_features(node, types, report)
    if "BreadcrumbList" in types:
        items = node.get("itemListElement")
        if not isinstance(items, list) or len(items) < 2:
            report("WARN", "BREADCRUMB_TOO_SHORT", "Verify at least two ListItems for Google breadcrumbs.", "G001")
        elif any(not isinstance(it, dict) or not it.get("position") for it in items):
            report("WARN", "BREADCRUMB_POSITION", "Verify ListItem positions, including any referenced nodes.", "G001")
    if LOCAL_BUSINESS.intersection(types):
        if "additionalType" in node:
            report("WARN", "LOCALBUSINESS_ADDITIONAL_TYPE", "Use an array of supported types for Google.", "G010")
        if not node.get("name") or not node.get("address"):
            report("WARN", "LOCALBUSINESS_FIELDS", "Verify the business name and physical address.", "G010")
    if SOFTWARE.intersection(types):
        offers = node.get("offers")
        offers = offers if isinstance(offers, list) else [offers]
        if not node.get("name") or not any(isinstance(o, dict) and o.get("price") not in (None, "") for o in offers):
            report("WARN", "SOFTWARE_FIELDS", "Verify name and offers.price for the app feature.", "G012")
        if not (node.get("review") or node.get("aggregateRating")):
            report("WARN", "SOFTWARE_REVIEW", "Check for a genuine review or aggregate rating for Google app eligibility.", "G012")
    if "FAQPage" in types:
        report("INFO", "FAQ_RETIRED", "Google retired FAQ rich results in 2026. Check the intended consumer.", "G186")


def audit_page(path, rel, base, inventory, findings, intent=None):
    def report(severity, code, message, rule="Local"):
        findings.append(Finding(severity, rel, code, message, rule))

    parser = SEOHTMLParser()
    parser.feed(path.read_text(encoding="utf-8-sig"))
    parser.close()
    if not parser.html_lang:
        report("INFO", "MISSING_LANG", "Check the document language for accessibility.", "A11Y")
    if not parser.has_viewport:
        report("WARN", "MISSING_VIEWPORT", "Check mobile layout and viewport configuration.")
    if parser.invalid_head_tags:
        report("ERROR", "INVALID_HEAD_ELEMENT", f"Check head markup near {parser.invalid_head_tags[0]!r}. Later metadata may be ignored.", "G098")
    title = next(iter(parser.titles), "")
    desc = next(iter(parser.descriptions), "")
    if not title:
        report("WARN", "MISSING_TITLE", "Missing or empty document title in source.", "G184")
    if len(parser.titles) > 1:
        report("WARN", "MULTIPLE_TITLES", "Multiple title elements in source. Check parsed head.", "G184")
    if len(parser.descriptions) > 1:
        report("WARN", "MULTIPLE_DESCRIPTIONS", "Check for competing meta descriptions.", "G185")
    if parser.body_canonicals:
        report("ERROR", "CANONICAL_IN_BODY", "Canonical link outside the head. Check the rendered document.", "G087")
    if parser.annotated_canonicals:
        report("WARN", "ANNOTATED_CANONICAL", "Separate alternate annotations from canonical links.", "G087")
    if len(parser.canonicals) > 1:
        report("WARN", "MULTIPLE_CANONICALS", "Check for conflicting canonical targets.", "G087")
    for value in parser.canonicals:
        try:
            parts = urlsplit(value)
            if not value or (parts.scheme and not absolute_http(value)) or (not parts.scheme and parts.netloc and not absolute_http("https:" + value)):
                raise ValueError()
            if not parts.scheme:
                report("WARN", "RELATIVE_CANONICAL", f"Relative canonical {value!r} is supported. Prefer an absolute URL.", "G087")
            if parts.fragment:
                report("WARN", "CANONICAL_FRAGMENT", "Avoid a fragment in the canonical URL.", "G087")
        except ValueError:
            report("ERROR", "INVALID_CANONICAL", f"Check empty or malformed canonical {value!r}.", "G087")

    alternates = set()
    language_targets = defaultdict(set)
    for lang, href, in_body in parser.alternates:
        if in_body:
            report("WARN", "HREFLANG_IN_BODY", "Check the alternate link outside the HTML head.", "G157")
        elif not supported_locale(lang) or not absolute_http(href) or urlsplit(href).fragment:
            report("WARN", "HREFLANG_INVALID", f"Check Google language/region support and the absolute, fragment-free URL for {lang!r}.", "G157")
        else:
            alternates.add(href)
            language_targets[lang].add(url_identity(href))
    for lang, targets in language_targets.items():
        if len(targets) > 1:
            report("WARN", "HREFLANG_CONFLICT", f"Multiple URLs for {lang!r}. Verify locale and device sets.", "G157")

    excluded = False
    web_tokens = set()
    exclusions = []
    for name, content, body in parser.robots_meta:
        tokens = {tok.strip().lower() for tok in content.split(",")}
        if name in {"robots", "googlebot"}:
            web_tokens.update(tokens)
        if body:
            report("INFO", "ROBOTS_IN_BODY", f"Google can honor {name} directives in the body.", "G100")
        if tokens & {"noindex", "none"}:
            if name in {"robots", "googlebot"}:
                excluded = True
                exclusions.append(f"{name}={content!r}")
            else:
                report("INFO", "NOINDEX_PRESENT", f"{name}={content!r} applies to News. Check web directives separately.", "G100")
        if name in {"robots", "googlebot"} and {re.sub(r"\s", "", tok) for tok in tokens} & {"nosnippet", "max-snippet:0"}:
            report("WARN", "SNIPPET_BLOCKED",
                   f"{name}={content!r} removes text snippets and direct use in AI Overviews and AI Mode. Verify intent.", "G100")
        unused = tokens & UNUSED_ROBOTS_TOKENS
        if unused:
            report("INFO", "UNUSED_ROBOTS_TOKEN", f"Unused rules {sorted(unused)}.", "G100")
    # Resolve the directive against an explicit expectation only. A filename,
    # a sitemap entry and a meta tag cannot establish the intended HTTP status.
    if excluded:
        level, code, message = {
            "indexable": ("ERROR", "PUBLIC_NOINDEX", "Web noindex conflicts with the stated indexing goal."),
            "noindex": ("INFO", "EXPECTED_NOINDEX", "Expected HTML exclusion observed. Keep it as a control."),
            None: ("WARN", "NOINDEX_PRESENT", "Verify intended exclusion and actual HTTP status before suggesting edits."),
        }[intent]
        missing = [label for label, present in (("canonical", parser.canonicals), ("description", desc)) if not present]
        detail = " Also absent in HTML: " + ", ".join(missing) + "." if missing else ""
        report(level, code, message + " " + ", ".join(exclusions) + "." + detail, "G100")
    else:
        if intent == "noindex":
            report("ERROR", "EXPECTED_NOINDEX_MISSING",
                   "Expected a web noindex in the HTML. Check headers and access controls separately.", "G100")
        if not desc:
            report("INFO", "MISSING_DESCRIPTION", "Consider a page-specific meta description.", "G185")
        if not parser.canonicals:
            report("INFO", "MISSING_CANONICAL", "No usable HTML canonical found. Check intent and HTTP headers.", "G087")
    if excluded and "all" in web_tokens:
        report("WARN", "CONFLICTING_ROBOTS", "all cannot cancel noindex, including across applicable tags.", "G100")
    if parser.refresh:
        report("INFO", "META_REFRESH", f"Meta refresh {parser.refresh[:80]!r}. Prefer an HTTP redirect for a moved page.", "G107")
    shell = (parser.body_seen and parser.scripts > 0 and parser.text_length < SHELL_TEXT_LIMIT
             and not any(parser.h1s) and not parser.refresh)
    if shell and not excluded:
        report("WARN", "EMPTY_INITIAL_HTML",
               f"Only {parser.text_length} characters of body text before scripts run. Compare the rendered page before judging content or links.", "G094")
    if not any(parser.h1s):
        report("INFO", "MISSING_H1", "Check the visual main heading.")
    elif len(parser.h1s) > 1:
        report("INFO", "MULTIPLE_H1", "Check which heading is visually dominant.", "G184")
    if any(img["src"] is not None and not img["src"].strip() for img in parser.images):
        report("WARN", "EMPTY_IMG_SRC", "Check empty image sources and rendered fallbacks.", "G023")
    if any(img["alt"] is None for img in parser.images):
        report("WARN", "MISSING_IMG_ALT", "Check alternative text for images missing alt.", "G023")
    if any(not (b["text"] or b["aria_label"] or b["title"] or b["has_child_media"]) for b in parser.buttons):
        report("INFO", "EMPTY_BUTTON", "Check accessible names of empty buttons.", "A11Y")
    for snippet in parser.raw_html_text_snippets[:3]:
        report("WARN", "RAW_HTML_IN_TEXT", f"Possible escaped HTML rendered as visible text near {snippet!r}.", "UI")
    if any(link["href"] is not None and not link["href"].strip() for link in parser.links):
        report("WARN", "EMPTY_A_HREF", "Check links with empty destinations.", "G047")
    if parser.uncrawlable:
        report("INFO", "UNCRAWLABLE_LINK", f"{len(parser.uncrawlable)} link-like elements without a crawlable a href, sample "
               f"{parser.uncrawlable[0]!r}. Check whether they are the only route to a page.", "G047")
    link_keys = set()
    if inventory is not None:
        deployment = base or "https://local.invalid/"
        page = urljoin(deployment, quote(rel))
        unresolved = set()
        for link in parser.links:
            href = (link["href"] or "").strip()
            if not href or href.startswith(("#", "?")):
                continue
            try:
                url = urljoin(urljoin(page, parser.base or ""), href)
                key = local_key(url, deployment)
            except ValueError:
                report("WARN", "INVALID_LINK", f"Malformed URL or base for {href!r}.")
                continue
            if key is not None:
                link_keys.add(key)
            if key is not None and inventory.isdisjoint(candidates(key)):
                unresolved.add(href)
        if unresolved:
            report("WARN", "BROKEN_LOCAL_LINK", f"{len(unresolved)} unresolved static targets, sample {sorted(unresolved)[:5]!r}. Verify routes and rewrites.")
    if parser.in_jsonld:
        report("ERROR", "UNCLOSED_JSONLD", "Unclosed JSON-LD script.", "G026")
    for idx, block in enumerate(parser.jsonld_blocks, 1):
        try:
            data = json.loads(block, parse_constant=reject_constant)
            if "REPLACE_WITH_" in block:
                report("ERROR", "TEMPLATE_PLACEHOLDER", f"Unresolved sample fields in JSON-LD block {idx}.")
            if isinstance(data, dict) and "@context" not in data:
                report("WARN", "JSONLD_NO_CONTEXT", f"Check context for block {idx}.", "G026")
            check_jsonld(data, report)
        except (ValueError, RecursionError) as exc:
            report("ERROR", "INVALID_JSONLD", f"Cannot process JSON-LD block {idx} ({exc}).", "G026")
    canonical = parser.canonicals[0] if len(parser.canonicals) == 1 else None
    return {"file": rel, "title": title, "description": desc, "excluded": excluded,
            "canonical": canonical, "base_href": parser.base, "alternates": sorted(alternates),
            "h1": next((text for text in parser.h1s if text), ""), "links": link_keys,
            "shell": shell, "refresh": bool(parser.refresh)}


def reject_constant(token):
    raise ValueError(f"Invalid JSON constant {token}")


def encode_path(path):
    encoded = quote(path, safe="/%?=&!$'()*+,;:@-._~")
    def normalize(match):
        c = chr(int(match[0][1:], 16))
        return c if c.isascii() and (c.isalnum() or c in "-._~") else match[0].upper()
    return re.sub(r"%[0-9a-fA-F]{2}", normalize, encoded)


def web_rules(lines):
    """Approximate standard Googlebot web groups, ignoring unrelated directives."""
    groups = defaultdict(list)
    agents, in_rules = set(), False
    for line_no, text in enumerate(lines, 1):
        field, sep, value = text.partition("#")[0].partition(":")
        field, value = field.lower().strip(), value.strip()
        if not sep:
            continue
        if field == "user-agent":
            if in_rules:
                agents.clear()
                in_rules = False
            token = re.match(r"[a-z_-]+|\*", value.lower())
            if token:
                agents.add(token[0])
                groups.setdefault(token[0], [])
        elif agents and field in ("allow", "disallow"):
            in_rules = True
            if value.startswith(("/", "*")):
                pattern = encode_path(value)
                for agent in agents:
                    groups[agent].append((len(pattern), field == "allow", line_no, pattern))
    return sorted(groups.get("googlebot", groups.get("*", [])), reverse=True)


def path_matches(path, pattern):
    """Match literal segments with * and a terminal $, without regex backtracking."""
    anchored = pattern.endswith("$")
    pattern = pattern[:-1] if anchored else pattern
    if "*" not in pattern:
        return path == pattern if anchored else path.startswith(pattern)
    first, *rest = pattern.split("*")
    if not path.startswith(first):
        return False
    pos = len(first)
    if anchored:
        tail = rest.pop()
        if not path.endswith(tail):
            return False
        path = path[:len(path) - len(tail)]
    for fragment in rest:
        start = path.find(fragment, pos)
        if start < 0:
            return False
        pos = start + len(fragment)
    return pos <= len(path)


def blocked_by(path, rules):
    path = encode_path(path)
    for _, allowed, line, pattern in rules:
        if path_matches(path, pattern):
            return None if allowed else line
    return None


def audit_root(file_at, inventory, findings, base, by_file, coverage):
    def report(severity, code, message, rule="Local"):
        findings.append(Finding(severity, filename, code, message, rule))

    filename = "robots.txt"
    rules = []
    if filename not in inventory:
        report("INFO", "NO_ROBOTS_TXT", "No root robots.txt in this build. Check the deployed origin if relevant.", "G064")
    else:
        with file_at(filename).open("rb") as stream:
            raw = stream.read(500 * 1024 + 1)
        if len(raw) > 500 * 1024:
            report("ERROR", "ROBOTS_TOO_LARGE", "Only the first 500 KiB are processed.", "G065")
        has_sitemap = False
        seen_agent = False
        # A partial final line at the size limit cannot establish a full rule.
        if len(raw) > 500 * 1024:
            raw = raw[:500 * 1024]
            raw = raw[:max(raw.rfind(b"\n"), raw.rfind(b"\r")) + 1]
        lines = raw.decode("utf-8-sig").splitlines()
        rules = web_rules(lines)
        for line_num, line in enumerate(lines, 1):
            key, sep, value = line.split("#", 1)[0].partition(":")
            if not sep:
                continue
            key, value = key.strip().lower(), value.strip()
            if key == "user-agent":
                if value:
                    seen_agent = True
                else:
                    report("WARN", "ROBOTS_EMPTY_AGENT", f"Line {line_num} has an empty User-agent directive.", "G065")
            elif key in {"allow", "disallow"} and not seen_agent:
                report("WARN", "ROBOTS_ORPHAN_RULE", f"Line {line_num} places {key} before any User-agent group.", "G065")
            elif key == "sitemap":
                has_sitemap = True
                if not absolute_http(value):
                    report("ERROR", "INVALID_SITEMAP_URL", f"Use a fully qualified sitemap URL on line {line_num}.", "G065")
            elif key == "noindex":
                report("ERROR", "UNSUPPORTED_ROBOTS_NOINDEX", f"Line {line_num} uses unsupported noindex in robots.txt.", "G065")
            elif key == "crawl-delay":
                report("INFO", "UNSUPPORTED_CRAWL_DELAY", f"Google ignores crawl-delay on line {line_num}.", "G065")
        if not has_sitemap and "sitemap.xml" in inventory:
            report("INFO", "NO_SITEMAP_DIRECTIVE", "Optional sitemap reference absent.", "G049")

    root_rule = blocked_by("/", rules)
    if root_rule:
        report("WARN", "ROBOTS_ROOT_BLOCKED", f"Line {root_rule} appears to block Googlebot at /. Check deployment intent.", "G065")

    filename = "sitemap.xml"
    if filename not in inventory:
        return
    sitemap = file_at(filename)
    size = sitemap.entry.file_size if isinstance(sitemap, ArchivedFile) else sitemap.stat().st_size
    if size > 50 * 1024 * 1024:
        report("ERROR", "SITEMAP_TOO_LARGE", "Sitemap exceeds 50 MB. Skipped parsing.", "G049")
        return
    try:
        raw = sitemap.read_text(encoding="utf-8-sig")
        if "<!doctype" in raw.lower():
            report("SKIP", "SITEMAP_DTD", "Skipped XML with a document type declaration.")
            return
        tree = ET.fromstring(raw)
    except ET.ParseError as exc:
        report("ERROR", "SITEMAP_INVALID_XML", f"Invalid XML ({exc}).", "G049")
        return
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    kind = tree.tag.split("}")[-1]
    if kind not in {"urlset", "sitemapindex"}:
        report("ERROR", "SITEMAP_ROOT", "Expected urlset or sitemapindex.", "G049")
        return
    if tree.tag != ns + kind:
        report("WARN", "SITEMAP_NAMESPACE", "Verify sitemap namespace.", "G049")
        ns = tree.tag[:-len(kind)]
    is_index = kind == "sitemapindex"
    entries = tree.findall(ns + ("sitemap" if is_index else "url"))
    if not entries:
        report("WARN", "SITEMAP_EMPTY", "No matching direct entries found.", "G049")
    if len(entries) > 50000:
        report("ERROR", "SITEMAP_URL_LIMIT", "More than 50,000 entries.", "G050" if is_index else "G049")
    if is_index:
        report("INFO", "SITEMAP_INDEX", "Child sitemap contents were not scanned.", "G050")
    for i, entry in enumerate(entries, 1):
        locs = entry.findall(ns + "loc")
        if len(locs) != 1 or not (locs[0].text or "").strip():
            report("ERROR", "SITEMAP_LOC", f"Expected one nonempty loc in entry {i}.", "G049")
            continue
        url = locs[0].text.strip()
        if not absolute_http(url):
            report("ERROR", "SITEMAP_RELATIVE_LOC", f"Check absolute URL in entry {i} ({url!r}).", "G049")
        elif not is_index:
            coverage["sitemap_urls"] += 1
            parts = urlsplit(url)
            if rules and base and origin(parts) == origin(urlsplit(base)):
                path = (parts.path or "/") + ("?" + parts.query if parts.query else "")
                line = blocked_by(path, rules)
                if line:
                    report("WARN", "SITEMAP_ROBOTS", f"Entry {i} ({url}) appears blocked for Googlebot by robots.txt line {line}. Verify the live rule and intent.", "G065/G049")
            page = match_page(url, base, by_file)
            if not page:
                continue
            coverage["sitemap_pages_matched"] += 1
            if page["excluded"]:
                report("WARN", "SITEMAP_NOINDEX", f"Entry {i} ({url}) maps to excluded {page['file']}. Verify routing and intended indexability.", "G049/G100")
            target = canonical_url(page, url)
            if target and url_identity(target) != url_identity(url):
                report("WARN", "SITEMAP_CANONICAL",
                       f"Entry {i} ({url}) maps to {page['file']} which declares {target!r}. Confirm the preferred URL and align both signals.", "G087")


def deployment_url(value):
    if not absolute_http(value) or "?" in value or "#" in value:
        raise argparse.ArgumentTypeError("Use an absolute HTTP(S) deployment directory without credentials, query or fragment.")
    return value.rstrip("/") + "/"


HTML_SUFFIXES = {".html", ".htm"}
READ_ERRORS = (OSError, ValueError, RuntimeError, EOFError, zipfile.BadZipFile, zlib.error)


@dataclass
class ArchivedFile:
    """Read an already selected member. Do not extract, follow links or run the build."""
    archive: zipfile.ZipFile
    entry: zipfile.ZipInfo

    def open(self, mode):
        if mode != "rb":
            raise ValueError("ZIP members are read-only")
        if self.entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise ValueError("Use a stored or Deflate-compressed website ZIP.")
        return self.archive.open(self.entry)

    def read_text(self, encoding):
        with self.open("rb") as stream:
            return stream.read().decode(encoding)


def archive_build(archive, requested):
    if len(archive.infolist()) > 50000:
        raise ValueError("More than 50,000 ZIP entries. Supply a smaller build.")
    prefix = "" if requested in (None, ".") else requested.rstrip("/") + "/"
    entries = {}
    ignored = SKIP_DIRS | {"__MACOSX"}
    for entry in archive.infolist():
        name = entry.filename
        if entry.is_dir():
            continue
        parts = name.split("/")
        if (entry.orig_filename != name or "\\" in name or re.match(r"^[A-Za-z]:", name)
                or any(p in {"", ".", ".."} or not p.isprintable() for p in parts)):
            raise ValueError("Unsafe ZIP path. Supply a clean, relative build tree.")
        if not name.startswith(prefix):
            continue
        rel = name[len(prefix):]
        if ignored.intersection(rel.split("/")[:-1]) or parts[-1].startswith("._"):
            continue
        if rel in entries or stat.S_ISLNK(entry.external_attr >> 16) or entry.flag_bits & 1:
            raise ValueError("Duplicate, linked or encrypted ZIP member. Supply a clean build.")
        entries[rel] = entry
    html = sorted(rel for rel in entries if Path(rel).suffix.lower() in HTML_SUFFIXES)
    if not html:
        raise ValueError("No built HTML at the selected ZIP root. Check --zip-root or the export type.")
    root_signal = any("/" not in name for name in html) or "robots.txt" in entries or "sitemap.xml" in entries
    if requested is None and not root_signal:
        folders = list(dict.fromkeys(name.rsplit("/", 1)[0] for name in html))[:3]
        raise ValueError("HTML is nested. Set --zip-root to the deployed folder or . for the archive root. "
                         f"Sample folders: {', '.join(folders)[:160]}")
    sizes = [entries[name].file_size for name in html]
    if max(sizes) > 16 * 1024**2 or sum(sizes) > 128 * 1024**2:
        raise ValueError("ZIP exceeds 16 MiB per HTML file or 128 MiB of HTML. Supply a smaller build.")

    def file_at(name):
        return ArchivedFile(archive, entries[name])

    return file_at, set(entries), [(file_at(name), name) for name in html], prefix.rstrip("/") or "."


def group_findings(findings, counts):
    groups = {}
    for f in findings:
        group = groups.setdefault((f.severity, f.code), dict(severity=f.severity, code=f.code,
                                                           occurrences=0, examples=[]))
        group["occurrences"] += 1
        if len(group["examples"]) < 2:
            group["examples"].append(dict(file=f.file[:240], message=f.message[:320], rule=f.rule))
    order = {level: i for i, level in enumerate(counts)}
    return [groups[key] for key in sorted(groups, key=lambda key: (order[key[0]], key[1]))]


def main():
    ap = argparse.ArgumentParser(description="Inspect local HTML and selected static SEO signals offline.")
    ap.add_argument("target", type=Path, help="Static build directory, website ZIP or HTML file")
    ap.add_argument("--base-url", type=deployment_url, help="Deployment URL of the build root, e.g. https://example.com/")
    ap.add_argument("--zip-root", help="Deployed folder inside a website ZIP, e.g. dist or .")
    ap.add_argument("--expect-indexable", action="append", default=[], metavar="FILE",
                    help="Flag web noindex on this exact build-relative HTML file (repeatable)")
    ap.add_argument("--expect-noindex", action="append", default=[], metavar="FILE",
                    help="Require a web noindex in this exact build-relative HTML file (repeatable)")
    output = ap.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", dest="as_json")
    output.add_argument("--summary", action="store_true", help="Grouped JSON with up to two examples per code and severity")
    ap.add_argument("--no-fail", action="store_true", help="Suppress exit 1 for findings, preserving exit 2 for incomplete input")
    args = ap.parse_args()
    if args.zip_root is not None and (not args.zip_root or args.target.suffix.lower() != ".zip" or args.target.is_dir()):
        ap.error("--zip-root requires a ZIP target and a nonempty directory or .")
    if set(args.expect_indexable) & set(args.expect_noindex):
        ap.error("Conflicting HTML expectations for the same file")
    with ExitStack() as stack:
        return run(args, stack)


def run(args, stack):
    if hasattr(sys.stdout, "reconfigure"):
        # Keep JSON portable in pipes and on Windows hosts using legacy code pages.
        sys.stdout.reconfigure(encoding="utf-8" if args.as_json or args.summary else sys.stdout.encoding,
                               errors="backslashreplace")
    target = args.target.resolve()
    findings, pages = [], []
    inventory = None
    files = []
    file_at = target.joinpath
    zip_root = None
    if target.is_dir():
        inventory = set()

        def walk_error(exc):
            findings.append(Finding("SKIP", str(exc.filename), "READ_ERROR", str(exc)))
        for parent, dirs, names in os.walk(target, onerror=walk_error):
            folder = Path(parent)
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (folder / d).is_symlink())
            for name in sorted(names):
                path = folder / name
                if path.is_symlink() or not path.is_file():
                    continue
                rel = path.relative_to(target).as_posix()
                inventory.add(rel)
                if path.suffix.lower() in HTML_SUFFIXES:
                    files.append((path, rel))
    elif target.is_file() and target.suffix.lower() == ".zip":
        try:
            archive = stack.enter_context(zipfile.ZipFile(target))
            file_at, inventory, files, zip_root = archive_build(archive, args.zip_root)
        except READ_ERRORS as exc:
            findings.append(Finding("SKIP", target.name, "ZIP_INPUT", str(exc)))
    elif target.is_file() and target.suffix.lower() in HTML_SUFFIXES:
        files.append((target, target.name))
    else:
        findings.append(Finding("SKIP", str(target), "INVALID_TARGET", "Expected a build directory, website ZIP or HTML file."))

    intents = {name: "indexable" for name in args.expect_indexable}
    intents.update({name: "noindex" for name in args.expect_noindex})
    for rel in sorted(intents.keys() - {name for _, name in files}):
        findings.append(Finding("SKIP", rel, "INTENT_UNMATCHED",
                                "No exact HTML file in this build. Check the selected root and relative filename."))
    for path, rel in files:
        try:
            pages.append(audit_page(path, rel, args.base_url, inventory, findings, intents.get(rel)))
        except READ_ERRORS + (AssertionError,) as exc:
            findings.append(Finding("SKIP", rel, "READ_ERROR", f"Cannot inspect page ({exc})."))
    coverage = dict(sitemap_urls=0, sitemap_pages_matched=0, alternate_urls=0,
                    alternate_pages_matched=0, canonical_urls=0, canonical_pages_matched=0)
    if inventory is not None:
        by_file = {page["file"]: page for page in pages}
        check_relationships(by_file, args.base_url, findings, coverage)
        check_canonical_groups(by_file, args.base_url, findings)
        if args.base_url:
            # Absolute internal links cannot be recognized without the deployment URL.
            check_incoming_links(by_file, findings)
        if not files:
            findings.append(Finding("SKIP", ".", "NO_HTML", "No HTML found. Locate the built pages or inspect the source routes."))
        if args.base_url and urlsplit(args.base_url).path != "/":
            findings.append(Finding("INFO", ".", "SUBPATH_BUILD", "Origin-level robots and sitemap checks skipped for subpath deployment."))
        else:
            try:
                audit_root(file_at, inventory, findings, args.base_url, by_file, coverage)
            except READ_ERRORS + (LookupError,) as exc:
                findings.append(Finding("SKIP", ".", "ROOT_READ_ERROR", f"Check root files and UTF-8 encoding ({exc})."))
        for field, rule in [("title", "G184"), ("description", "G185")]:
            groups = defaultdict(list)
            for page in pages:
                if page[field] and not page["excluded"] and not FALLBACK.search(page["file"]):
                    groups[page[field]].append(page["file"])
            for group in groups.values():
                # Language versions of one page may share a title, for example en-GB and en-US.
                versions = {m["file"] for m in (match_page(href, args.base_url, by_file) for href in by_file[group[0]]["alternates"]) if m}
                if len(group) > 1 and not set(group[1:]) <= versions:
                    findings.append(Finding("INFO", ", ".join(group[:4]), "DUPLICATE_" + field.upper(),
                                            f"Shared {field} across {len(group)} files. Check pagination and page purpose.", rule))

    counts = {level: sum(f.severity == level for f in findings) for level in ("ERROR", "WARN", "INFO", "SKIP")}
    result = dict(target=str(target), base_url=args.base_url, pages_scanned=len(pages),
                  pages_found=len(files), coverage=coverage, counts=counts)
    if intents:
        tested = [page for page in pages if page["file"] in intents]
        result["html_expectations"] = dict(requested=len(intents), checked=len(tested),
            conflicts=sum(page["excluded"] != (intents[page["file"]] == "noindex") for page in tested))
    if zip_root is not None:
        result["zip_root"] = zip_root
    if args.summary:
        result["groups"] = group_findings(findings, counts)
        print(json.dumps(result, ensure_ascii=False))
    elif args.as_json:
        result["findings"] = [asdict(f) for f in findings]
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        scope = f"{target} (ZIP root {zip_root})" if zip_root else str(target)
        print(f"Static SEO audit of {scope}\nScanned {len(pages)}/{len(files)} pages. {counts}")
        if intents:
            print("HTML expectations:", result["html_expectations"])
        for kind in ("sitemap", "canonical", "alternate"):
            if coverage[kind + "_urls"]:
                print(f"{kind} URL matches in local HTML: {coverage[kind + '_pages_matched']}/{coverage[kind + '_urls']}")
        for f in findings:
            print(f"{f.severity} {f.file} [{f.code}] {f.message} {f.rule}")
    if counts["SKIP"]:
        return 2
    return int(bool(counts["ERROR"]) and not args.no_fail)


if __name__ == "__main__":
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # End quietly in “| head”.
    raise SystemExit(main())
