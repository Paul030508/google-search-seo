"""Learn what the pages of one template have in common, and find the few that break it. Used by site_review.py and site_read.py.

No rule about SEO stands in this file. It counts what nearly all pages of a template share: elements, markup fields, labels,
and relations such as “the price in the markup also stands in the text”. A page that breaks what 95 of 100 siblings keep is
either a mistake or a deliberate exception. Only a person or Claude can tell, so every line is a page to open.
"""
from collections import Counter, defaultdict
import json
import re
from statistics import median
from urllib.parse import unquote, urljoin, urlsplit

PAGE_NUMBER = re.compile(r"/(?:page|seite|p)/\d+/?$|[?&](?:page|seite|p)=\d+", re.I)
HIDDEN = re.compile(r"(?:left|top|text-indent)\s*:\s*-\d{3,}|font-size\s*:\s*0|opacity\s*:\s*0(?![.\d])|display\s*:\s*none|visibility\s*:\s*hidden|clip\s*:\s*rect", re.I)
NUMBER = re.compile(r"\d+(?:[.,\u00a0]\d+)*")
MEASURE = re.compile(r"[£$€]\s?(\d+(?:[.,]\d+)*)|(?<![\d.,])(\d+(?:[.,]\d+)*)\s?(?:%|°|[€£$](?!\s?\d)|(?!(?:or|to|and|of|in|by|is|for|bis|und|oder|x)\b)[a-zµ]{1,4}\b|[A-Z]{3}\b)")
LABEL = re.compile(r"^([^:|.!?]{2,40}?)\s*(?::|\|)\s+(.{1,120})$")
MIN_PAGES = 8  # Fewer pages are no pattern.


def words_of(text):
    return re.findall(r"[^\W_]+", text.casefold())


def squash(text):
    return " ".join(words_of(text))


def mask(text):
    """The shape of a value: 1,250 g and 980 g are alike, 1.2 kg is not."""
    return re.sub(r"\s+", " ", NUMBER.sub("9", text.casefold())).strip()


def scalars(blocks):
    """(path, text) of each value in the structured data, such as Product.offers.price."""
    found, pending = [], []
    for text in blocks:
        try:
            pending.append(("", json.loads(text)))
        except (ValueError, RecursionError):
            found.append(("unreadable JSON-LD", ""))
    while pending:
        path, node = pending.pop(0)
        if isinstance(node, list):
            pending += [(path, item) for item in node]
        elif isinstance(node, dict):
            kind = node.get("@type")
            kind = "+".join(map(str, kind)) if isinstance(kind, list) else str(kind or "")
            here = kind if not path or path == "@graph" else path
            if kind and here:
                found.append((here, kind))
            for key, value in node.items():
                if key not in {"@context", "@type"}:
                    pending.append((key if key == "@graph" else f"{here}.{key}" if here else key, value))
        elif node is not None and path:
            found.append((path, str(node).strip()))
    return found


def labels(page):
    """Label and value pairs of definition lists, two-column tables and lines such as “Weight: 2 kg”."""
    result, blocks, index = {}, [b for b in page["parser"].blocks if b["region"] != "chrome"], 0
    while index < len(blocks):
        block = blocks[index]
        following = blocks[index + 1] if index + 1 < len(blocks) else None
        if following and (block["tag"], following["tag"]) in {("dt", "dd"), ("th", "td"), ("td", "td")} and len(block["text"]) <= 40 and len(following["text"]) <= 160 \
                and (block["tag"] != "td" or index == 0 or blocks[index - 1]["tag"] not in {"td", "th"}):
            result.setdefault(block["text"], following["text"])
            index += 2
            continue
        match = LABEL.match(block["text"]) if len(block["text"]) <= 160 else None
        if match:
            result.setdefault(match[1], match[2])
        index += 1
    return result


def template_of(url, base):
    """/shop/*/* for a product two folders below the shop, language folders kept."""
    path = urlsplit(url).path
    numbered = bool(PAGE_NUMBER.search(url))
    parts = [p for p in PAGE_NUMBER.sub("/", path).split("/") if p]
    keep = 2 if parts and re.fullmatch(r"[a-z]{2}(?:-[a-z]{2})?", parts[0], re.I) and len(parts) > 1 else 1
    if len(parts) <= keep and not (len(parts) == keep == 2):
        name = "/*" if parts and len(parts) == 1 and not re.fullmatch(r"[a-z]{2}(?:-[a-z]{2})?", parts[0], re.I) else "/" + "/".join(parts)
    elif len(parts) == keep:
        name = "/" + "/".join(parts[:-1]) + "/*"
    else:
        name = "/" + "/".join(parts[:keep]) + "/*" * (len(parts) - keep)
    return name + (" (further pages)" if numbered else "")


def groups(pages, base):
    """Pages by template. The address decides, and where it says little the kind of the page does."""
    first = defaultdict(list)
    for url in pages:
        first[template_of(url, base)].append(url)
    result = {}
    for name, urls in first.items():
        kinds = defaultdict(list)
        if name.count("*") <= 1 and len(urls) >= 20:
            for url in urls:
                extra = pages[url].get("extra")
                kinds[getattr(extra, "body_class", "") if extra else ""].append(url)
        if 1 < len(kinds) <= 12 and all(len(v) >= 3 for v in kinds.values()):
            result.update({f"{name} [{kind or 'other'}]": v for kind, v in kinds.items()})
        else:
            result[name] = urls
    return result


def features(site, page):
    """What the page has, as (kind, text). Only things a template decides, never running text."""
    parser, extra, url = page["parser"], page["extra"], page["url"]
    has = {("tag", c) for c in extra.classes} | {("social tag", k) for k in extra.social}
    has |= {("robots rule", t.strip()) for value in parser.robots for t in value.split(",") if t.strip()}
    header = page["entry"].get("headers", {})
    has |= {("header", f"{k}: {header[k][:60]}") for k in ("x-robots-tag", "link") if header.get(k)}
    has.add(("language", parser.lang or "none"))
    has |= {("hreflang", code) for code, _ in parser.hreflang}
    has.add(("canonical", "none" if not parser.canonical else "itself" if page["canonical"] == url else "another address"))
    if parser.refresh:
        has.add(("refresh", parser.refresh[:40]))
    has |= {("markup", path) for path, _ in page["scalars"]}
    has |= {("label", name) for name in page["labels"]}
    has |= {("heading", b["text"][:70]) for b in page["parser"].blocks if b["tag"] in {"h2", "h3", "h4"}}
    for link in parser.links:
        try:
            parts = urlsplit(urljoin(url, link["href"]))
        except ValueError:
            continue
        if parts.scheme in {"http", "https"} and parts.netloc != site.host:
            has.add(("link to", parts.netloc))
            if link["rel"]:
                has.add(("link rule", f"{parts.netloc} rel={link['rel']}"))
        elif link["region"] == "chrome" and parts.scheme in {"http", "https"}:
            site.menu[url].add(("menu link", parts.path))
    has |= {("hidden by style", s) for s in extra.hidden}
    return has


def relations(site, page):
    """Statements that are true or false for a page. Where nearly all siblings say true, false is a lead. (name, holds, detail)"""
    url, whole = page["url"], " " + page["squashed"] + " "
    name, title = squash(page["h1"]), squash(page["title"])
    slug = [w for w in words_of(unquote(urlsplit(url).path).rstrip("/").rsplit("/", 1)[-1]) if len(w) > 2 and not w.isdigit()]
    if name and title:
        shared = set(name.split()) & set(title.split())
        yield "title and heading share words", len(shared) >= 0.5 * min(len(set(name.split())), len(set(title.split()))), f"title “{page['title'][:70]}”, heading “{page['h1'][:70]}”"
    if name and slug:
        yield "the heading carries the words of the address", sum(w in name for w in slug) >= 0.5 * len(slug), f"heading “{page['h1'][:80]}”"
    if title and slug:
        yield "the title carries the words of the address", sum(w in title for w in slug) >= 0.5 * len(slug), f"title “{page['title'][:80]}”"
    about = squash(page["parser"].description)
    if about and name:
        core = [w for w in name.split() if len(w) > 3]
        if core:
            yield "the description names the topic of the heading", any(w in about for w in core), f"“{page['parser'].description[:110]}”"
    crumbs = [b["text"] for b in page["parser"].blocks if b["region"] == "chrome" and b["tag"] == "li"]
    if name and crumbs and page["parser"].breadcrumb:
        yield "the breadcrumb ends with the heading", any(squash(c) == name for c in crumbs), " / ".join(crumbs[-3:])[:120]
    pictures = [i for i in page["parser"].images if i["region"] != "chrome" and i["alt"]]
    if pictures and name:
        yield "the first picture is described with the topic", bool({w for w in name.split() if len(w) > 3} & set(words_of(pictures[0]["alt"]))), f"alt “{pictures[0]['alt'][:80]}”"
    if pictures and slug and pictures[0]["src"]:
        yield "the first picture file belongs to the address", any(w in pictures[0]["src"].casefold() for w in slug), pictures[0]["src"][-90:]
    if site.sitemap:
        yield "listed in the sitemap", url in site.sitemap, "not in the sitemap"
    parent = urljoin(url, "../" if url.endswith("/") else "./")
    if parent in site.pages and parent != url:
        yield "linked from its parent page", url in site.targets.get(parent, ()) or any(url in site.targets.get(more, ()) for more in site.more.get(parent, ())), f"{site.path(parent)} and its further pages have no link here"
        yield "links back to its parent page", parent in site.targets.get(url, ()), f"no link to {site.path(parent)}"
    seen = set()
    for path, value in page["scalars"]:
        if path in seen or not value or value.startswith(("http://", "https://")) and "schema.org" not in value or re.search(r"@id|@value|image|logo|sameAs|contentUrl|\.url$|position", path):
            continue
        seen.add(path)
        if "schema.org/" in value:
            continue
        text = squash(value)
        if text and len(text) <= 160:
            forms = {text}
            number = re.fullmatch(r"(\d+)(?:[.,](\d+))?", value)
            if number:
                forms |= {number[1]} if not (number[2] or "").strip("0") else set()
                forms |= {f"{int(number[1]):,}".replace(",", " ") + (f" {number[2]}" if (number[2] or '').strip('0') else "")} if len(number[1]) < 12 else set()
            yield f"{path} in the markup also stands in the text", any(f" {form} " in whole for form in forms), f"{path} is “{value[:60]}”, the text does not have it"


def cards(site, url):
    """Links with numbers beside them, such as a product card, compared with the page they lead to."""
    page = site.pages[url]
    for sentence, inside, region in sentences(page):
        if len(inside) != 1 or len(sentence) > 260 or region == "chrome":
            continue
        target = site.resolve(url, page["parser"].base, inside[0]["href"])[1]
        # Figures with a unit are facts about the target. A bare number may count anything.
        figures = [a or b for a, b in MEASURE.findall(sentence)]
        if target and target != url and figures:
            there = set(NUMBER.findall(site.pages[target]["whole"] + " " + site.pages[target]["title"]))
            lost = [f for f in figures if f not in there and f.rstrip("0").rstrip(".,") not in there]
            yield target, not lost, f"“{sentence[:130]}” leads to {site.path(target)}, which has no {', '.join(lost[:3])}"


def sentences(page):
    """(sentence, its links) of the page's own text and of labels that stand in the frame, such as a delivery promise."""
    for block in page["parser"].blocks:
        if len(block["text"]) > 3000:
            continue
        for part in re.split(r"(?<=[.!?])(?<!\d\.)\s+(?=[^\W\d_a-z])", block["text"]):
            if len(part) >= 12:
                yield part, [link for link in block["links"] if link["text"] and link["text"] in part], block["region"]


def variants(site):
    """One sentence with different figures: 1,800 pages promise 30 days, one page 14."""
    shapes = defaultdict(lambda: defaultdict(list))
    for url, page in site.pages.items():
        for sentence, _, _ in sentences(page):
            if NUMBER.search(sentence) and len(words_of(sentence)) >= 4 and not re.match(r"[A-Z]?\.?\d+\.\d+", sentence) and not re.search(r"\b(?:19|20)\d\d\b", sentence):  # Dates differ by nature.
                figures = tuple(NUMBER.findall(sentence))
                if url not in shapes[mask(sentence)][figures]:
                    shapes[mask(sentence)][figures].append((url, sentence))
    for values in shapes.values():
        total = sum(map(len, values.values()))
        usual = max(values, key=lambda v: len(values[v]))
        n = len(values[usual])
        if total >= MIN_PAGES and n >= 0.9 * total and total - n <= max(3, 0.02 * total):
            for figures, places in values.items():
                if figures != usual:
                    for url, sentence in places:
                        yield "SENTENCE_DIFFERS", url, f"“{sentence[:130]}”, but {n} pages say “{values[usual][0][1][:130]}”", n / total


def prepare(site):
    site.menu = defaultdict(set)
    for url, page in site.pages.items():
        page["scalars"], page["labels"], page["squashed"] = scalars(page["parser"].jsonld), labels(page), squash(page["whole"] + " " + page["title"])
    site.targets = {u: {link["target"] for link in p["out"] if link["target"]} for u, p in site.pages.items()}
    site.more = defaultdict(list)
    for url in site.pages:
        if PAGE_NUMBER.search(url):
            site.more[PAGE_NUMBER.sub("/", url)].append(url)
    site.templates = groups(site.pages, site.base)


def deviations(site):
    """Yield (code, page, sentence, how surprising). Prepared pages needed."""
    yield from variants(site)
    for urls in [[u for v in site.templates.values() if len(v) < MIN_PAGES for u in v]] + [v for v in site.templates.values() if len(v) >= MIN_PAGES]:
        fit = [(holds, u, detail) for u in urls for _, holds, detail in cards(site, u)]
        wrong = [(u, d) for holds, u, d in fit if not holds]
        if len(fit) >= 20 and len(wrong) <= max(2, 0.03 * len(fit)):
            for u, detail in wrong:
                yield "CARD_DIFFERS", u, detail, 1 - len(wrong) / len(fit)
    for name, urls in site.templates.items():
        total = len(urls)
        if total < MIN_PAGES:
            continue
        few = max(1, min(4, round(0.02 * total)))  # A handful of exceptions is a mistake, fifty are a second template.
        has = {u: features(site, site.pages[u]) for u in urls}
        # A current entry of the menu is often no link to itself, so a missing menu link counts only for whole groups.
        counted = Counter(f for u in urls for f in has[u])
        for feature, n in counted.items():
            kind, text = feature
            if n >= total - few and n < total:
                for u in urls:
                    if feature not in has[u]:
                        yield "TEMPLATE_GAP", u, f"no {kind} “{text}”, {n} of {total} pages of {name} have it", n / total
        # Something rare counts only where the template is otherwise strict about this kind of thing.
        rare = defaultdict(set)
        for u in urls:
            for feature in has[u]:
                if counted[feature] <= few and total >= 12:
                    rare[feature[0]].add(u)
        for kind, places in rare.items():
            if len(places) <= few:
                for u in places:
                    for feature in sorted(f for f in has[u] if f[0] == kind and counted[f] <= few):
                        yield "TEMPLATE_EXTRA", u, f"{kind} “{feature[1][:80]}”, on {counted[feature]} of {total} pages of {name}", 1 - counted[feature] / total
        truth = defaultdict(list)
        for u in urls:
            for statement, holds, detail in relations(site, site.pages[u]):
                truth[statement].append((holds, u, detail))
        for statement, results in truth.items():
            wrong = [(u, d) for holds, u, d in results if not holds]
            if len(results) >= MIN_PAGES and 0 < len(wrong) <= max(1, min(5, round(0.03 * len(results)))):
                for u, detail in wrong:
                    yield "TEMPLATE_RULE", u, f"{detail}. On {len(results) - len(wrong)} of {len(results)} pages of {name}: {statement}", 1 - len(wrong) / len(results)
        shapes = defaultdict(list)
        for u in urls:
            for label, value in site.pages[u]["labels"].items():
                shapes[label].append((mask(value), u, value))
        for label, values in shapes.items():
            seen = Counter(shape for shape, _, _ in values)
            usual, n = seen.most_common(1)[0]
            if len(values) >= MIN_PAGES and n >= 0.9 * len(values):
                for shape, u, value in values:
                    if seen[shape] <= few and shape != usual:
                        example = next(v for s, _, v in values if s == usual)
                        yield "TEMPLATE_VALUE", u, f"{label} is “{value[:60]}”, the others read like “{example[:40]}”", 1 - seen[shape] / len(values)
        # One number far away from all others, such as 12.99 among prices around 1,299.
        for label, values in list(shapes.items()) + [(p, [(mask(v), u, v) for u in urls for q, v in site.pages[u]["scalars"] if q == p]) for p in {q for u in urls for q, _ in site.pages[u]["scalars"]} if p.endswith((".price", ".lowPrice", ".ratingValue"))]:
            figures = [(float(re.sub(r"[,\u00a0](?=\d{3}(?!\d))", "", m[0]).replace(",", ".")), u, v) for _, u, v in values for m in [re.search(r"\d+(?:[,\u00a0]\d{3})*(?:\.\d+)?", v)] if m]
            if len(figures) >= 20:
                middle = median(f for f, _, _ in figures)
                near = [f for f, _, _ in figures if middle / 20 <= f <= 20 * middle]
                # Prices spread widely. Only a value with a gap to all others stands out.
                far = [(f, u, v) for f, u, v in figures if middle > 0 and (f > 20 * middle and f > 3 * max(near) or f < middle / 20 and 3 * f < min(near))]
                if 0 < len(far) <= few:
                    for f, u, v in far:
                        yield "TEMPLATE_VALUE", u, f"{label} is “{v[:60]}”, the middle of {len(figures)} pages is {middle:g}", 1 - len(far) / len(figures)
