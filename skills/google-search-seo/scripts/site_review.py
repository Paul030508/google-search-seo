#!/usr/bin/env python3
"""Turn a website copy into an ordered improvement plan: access, page topics, internal links, content, speed, trust.

Reads a folder made by site_crawl.py or a static build. Runs offline and changes nothing.

Usage:
    python3 scripts/site_review.py COPY [--json]
    python3 scripts/site_review.py BUILD --base-url https://example.com/ [--gsc pages.zip] [--save review.json]
    python3 scripts/site_review.py BUILD --base-url https://example.com/ --compare earlier-review.json
"""
import argparse
from collections import Counter, defaultdict, deque
import csv
from difflib import SequenceMatcher
from functools import lru_cache
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import unicodedata
from urllib.parse import quote, unquote, urljoin, urlsplit
import zipfile
import zlib

from gsc_compare import load_table
import site_patterns
from seo_audit import FALLBACK, SKIP_DIRS, VOID_TAGS, deployment_url

BLOCKS = set("""address article aside blockquote body caption dd details dialog div dl dt fieldset figcaption figure footer
form button h1 h2 h3 h4 h5 h6 header hr li main nav ol option p pre section summary table tbody td tfoot th thead tr ul br""".split())
TEXT_BLOCKS = {"p", "li", "dd", "td", "th", "blockquote", "figcaption", "summary", "div", "section", "article", "main", "body", "dt", "address"}
CHROME_NAMES = {"nav", "navbar", "navigation", "menu", "footer", "sidebar", "breadcrumb", "breadcrumbs", "cookie",
                "cookies", "cookiebanner", "cookie-banner", "consent", "site-header", "site-footer"}
STOP = set("""a about after all also an and any are as at be because been but by can do does for from get had has have how if in
into is it its just like may me more most my no not of off on one only or other our out over so some than that the their
them then there these they this to up us use was we were what when where which while who why will with you your
aber alle als am an auch auf aus bei bis das dass dem den der des die dies diese dieser dir durch ein eine einem einen
einer es für haben hat ich ihr ihre ihren im in ist ja kann kein keine man mit nach nicht noch nur ob oder ohne sehr sich sie
sind so über um und uns unser unsere unserem unseren unserer vom von vor war was wenn wer wie wir wird wo zu zum zur zwischen
au aux avec ce ces cette dans de des du elle en est et il ils la le les leur mais nos notre nous ou par pas pour que
qui sa se ses son sont sur un une vos votre vous
al como con del el esta este las lo los más o para pero por ser si sin su sus una uno y ya
da di della che non per una sono il gli alla nel van het een voor met niet zijn dat""".split())
GENERIC = set("""home homepage start startseite welcome willkommen herzlich index page untitled document website site web new
page1 default services service leistungen leistung products product produkte produkt overview
übersicht accueil bienvenue inicio bienvenido online official offizielle gmbh ltd inc llc ag kg""".split())
# Fine in a title, too vague to choose a link by.
FILLER = set("introduction guide guides tutorial download downloads einführung ratgeber anleitung tipps tips security sicherheit".split())
VAGUE_ANCHORS = set("""click here|here|more|read more|learn more|see more|details|link|this page|this|continue|go|find out more|
hier|hier klicken|klicken sie hier|mehr|mehr erfahren|mehr lesen|weiterlesen|weiter|mehr infos|mehr informationen|zum artikel|
en savoir plus|lire la suite|ici|cliquez ici|plus|leer más|más|aquí|ver más|más información""".replace("\n", "").split("|"))
PROMISES = re.compile(r"\b(?:" + "|".join("""your (?:(?:reliable|trusted|strong|competent) )?partner
world[- ]class|market[- ]leading|leading provider|state[- ]of[- ]the[- ]art|best[- ]in[- ]class|cutting[- ]edge
highest quality|top quality|second to none|tailor[- ]made solutions|bespoke solutions|innovative solutions|passion for
one[- ]stop[- ]shop|excellent service|unparalleled|unrivall?ed
ihr (?:(?:zuverlässiger|kompetenter|starker|verlässlicher) )?partner|höchste[r]? qualität|führender anbieter|marktführer
maßgeschneiderte lösungen|individuelle lösungen|innovative lösungen|mit leidenschaft|aus einer hand|rundum[- ]sorglos
erstklassig\\w*|einzigartig\\w*|modernste\\w*""".splitlines()) + r")\b", re.I)
WELCOME = re.compile(r"^(?:a (?:very )?warm welcome|welcome(?: to)?|(?:herzlich )?willkommen|bienvenue|bienvenidos?|we are (?:pleased|delighted|happy)|"
                     r"wir freuen uns|schön,? dass sie|in today's (?:fast|digital|modern)|in der heutigen)\b", re.I)
UTILITY = re.compile(r"\b(?:imprint|impressum|legal|privacy|datenschutz\w*|cookies?|terms|agb|nutzungsbedingungen|contact|kontakt|"
                     r"accessibility|barrierefreiheit\w*|sitemap|login|account|thanks?|danke|404|search|suche|newsletter|widerruf\w*|"
                     r"mentions|confidentialité|conditions|privacidad|aviso|sign[- ]?(?:in|up)|register|log[- ]?in)\b", re.I)
IDENTITY = re.compile(r"\b(?:about|team|company|who-we-are|über|ueber|uber|unternehmen|firma|impressum|imprint|contact|kontakt|"
                      r"propos|nosotros|contacto|chi-siamo)\b", re.I)
COINS = r"EUR|USD|GBP|CHF|AUD|CAD|NZD|SGD|HKD|IDR|INR|JPY|CNY|KRW|THB|MYR|PHP|VND|AED|SAR|ILS|ZAR|BRL|MXN|PLN|CZK|HUF|RON|SEK|NOK|DKK|TRY"
PRICE = re.compile(rf"(?:(?:[€$£¥₹₩₺₫₱฿₪]|\b(?:Rp|kr|Fr|zł|Kč|Ft|{COINS})\.?)\s?\d|\d(?:[.,]\d{{2}})?\s?(?:[€¥₹₩₺₫₱฿₪]|(?:zł|Kč|Ft|kr|{COINS})\b))")
BUY = re.compile(r"\b(?:add to (?:cart|basket|bag)|buy now|in den warenkorb|jetzt kaufen|ajouter au panier|añadir al carrito)\b", re.I)
WORD = re.compile(r"[^\W_]+(?:[-'’][^\W_]+)*")
# Lists of other pages. Their text repeats on purpose, and nobody signs them.
ARCHIVE = re.compile(r"/(?:tags?|topics?|categor(?:y|ies)|kategorien?|schlagw(?:o|ö)rt(?:er)?|authors?|autor(?:en)?|archives?|archiv)(?:/|\.html?$|$)|/page/\d+", re.I)
INVISIBLE = re.compile("[\u00ad\u200b\u2060\ufeff]")  # Soft hyphens and zero-width marks split words for a program, not for a reader.
TIME_LIMIT = 300  # Seconds for the technical audit of a large copy.

# code: (stage, evidence line in references/evidence.md, action, retest)
RULES = {
    "HTTP_NOINDEX": (1, "Google", "Decide whether the page should be found. If so, remove noindex from the response header.", "Request the URL again and read x-robots-tag."),
    "PAGE_ERROR": (1, "Google", "Restore the page, redirect it to its real successor or remove the links to it.", "Request the URL again and expect 200, or 404 without internal links."),
    "BROKEN_LINK": (1, "Google", "Point the link at a working page or remove it.", "Crawl again and check that no internal link ends in an error."),
    "ROBOTS_IS_HTML": (1, "Google", "Serve a real robots.txt or a real 404.", "Request /robots.txt and expect plain text."),
    "GENERIC_TITLE": (2, "E1", "Write a title that names this page's topic first, then what sets it apart.", "Read the title without the page. It should be clear what the page offers."),
    "SHARED_H1": (2, "Google", "Give every page its own main heading. A site name in the header should not be the h1.", "Each page has a different h1 that names its topic."),
    "TITLE_H1_APART": (2, "E1", "Let title and main heading promise the same topic in natural words.", "Compare both lines after the change."),
    "SAME_TOPIC": (2, "Google", "Give each page its own job, or merge them and redirect the weaker address. Check traffic and links first.", "Each page answers a different question in its title and heading."),
    "NEAR_DUPLICATE": (2, "Google", "Merge the pages, or give each one content that only applies there.", "Run the review again. The pair should drop out."),
    "SWAPPED_NAMES": (2, "Google", "Pages that differ only by a name risk the doorway policy. Keep those with real local or product facts, merge the rest.", "Each remaining page holds facts that would be wrong on its sibling."),
    "DEEP_PAGE": (3, "E2", "Link the page from a hub or a strong related page.", "The page is reachable within three clicks from the home page."),
    "NO_LINK_PATH": (3, "Google", "Link the page from a related page. A sitemap entry alone gives no context.", "The page is found by following links from the home page."),
    "NO_CONTEXT_LINK": (3, "E2", "Add links from the running text of related pages. Use the suggestions below.", "At least one related page links here from its content."),
    "WEAK_ANCHOR": (3, "E3", "Replace the link text with words that describe the target.", "The link text makes sense when read on its own."),
    "LINK_TO_REDIRECT": (3, "Google", "Link straight to the final address.", "Crawl again and expect no internal redirects."),
    "NOFOLLOW_INTERNAL": (3, "Google", "Remove nofollow from links to your own public pages.", "The link has no rel=nofollow."),
    "THIN_MAIN": (4, "E4", "Answer the visitor's question on the page, or merge it into a page that does.", "A visitor can decide or act without searching again."),
    "NO_FACTS": (4, "E5", "Add facts only this business can state: figures, prices, limits, photos, examples, sources.", "The text would be wrong on a competitor's site."),
    "EMPTY_PROMISES": (4, "E5", "Replace the claim with the fact behind it, or delete it.", "Every quality claim has a number, example or source next to it."),
    "SLOW_START": (4, "E5", "Answer the main question in the first lines and drop the greeting.", "The first paragraph names the topic and the answer."),
    "NO_NEXT_STEP": (4, "Practice", "Offer the next useful step in the content, such as price, contact, booking or a related page.", "The main content has a working link or form for the next step."),
    "HERO_LAZY": (5, "E6", "If this image is in the first view, remove loading=lazy and set fetchpriority=high.", "Compare LCP field data four weeks later. A lab run shows the direction at once."),
    "HERO_NOT_IN_HTML": (5, "E6", "Put the address of the first large image into src or srcset instead of a script attribute.", "The image address is in the delivered HTML."),
    "IMAGE_NO_SIZE": (5, "Google", "Set width and height, or reserve the space with aspect-ratio.", "Nothing jumps while the page loads."),
    "BLOCKING_SCRIPTS": (5, "Google", "Add defer or async, or move scripts that are not needed for the first view.", "The first view appears without waiting for these files."),
    "HEAVY_HTML": (5, "Google", "Remove embedded data and inline images from the HTML.", "The HTML stays well below Google's 2 MB limit for one file."),
    "NOT_COMPRESSED": (5, "Practice", "Turn on gzip or Brotli for HTML, CSS and JavaScript.", "The response has a content-encoding header."),
    "NO_IDENTITY": (6, "Google", "Show who runs the site: a linked about, contact or imprint page with real details.", "Every page links to it."),
    "NO_AUTHOR": (6, "Google", "Name the author and why they know the subject, where readers would expect it.", "The article shows a byline."),
    "PRICE_NOT_VISIBLE": (6, "Google", "Show the same price in the delivered HTML and fill page and markup from one source.", "The price in the markup can be found in the page source as text."),
    "CONTACT_LINK": (6, "Practice", "Make the link use the number or address that is shown.", "A tap opens exactly what the page shows."),
    "PRICE_TEASER": (6, "Practice", "State the price of the linked page. Fill card and page from one source.", "Card and page show the same price."),
    "SOFT_404": (1, "Google", "Send status 404 or 410 for a page that does not exist, or put the promised content there and remove dead links to it.", "The address answers 404, or shows real content."),
    "MISSING_PAGE_200": (1, "Google", "Let the server answer unknown addresses with 404. Otherwise every typing error becomes a page.", "An invented address answers 404."),
    "EMPTY_LISTING": (1, "Google", "Fill the list, or set the page to noindex or 404 until it has entries.", "The page lists something, or is no longer indexable."),
    "ROBOTS_EXPIRED": (1, "Google", "Remove the expired unavailable_after rule if the page should be found.", "No robots rule names a past date."),
    "PAGE_NOFOLLOW": (1, "Google", "Remove nofollow from the robots rule, so that links from this page count.", "The robots rule has no nofollow."),
    "ROBOTS_ASSETS": (1, "Google", "Allow the files Google needs to see the page as visitors do.", "URL Inspection shows the page with its styles and images."),
    "ROBOTS_PAGE": (1, "Google", "Decide whether Google should read the page. If so, remove the rule. If not, noindex excludes it, robots.txt does not.", "The page is readable, or no longer linked."),
    "CANONICAL_TARGET": (1, "Google", "Point the canonical at the final, indexable address with the same content. Usually that is the page itself.", "The canonical address answers 200 and names itself."),
    "PAGING_CANONICAL": (1, "Google", "Let every page of a list name itself as canonical. Page 2 is no copy of page 1.", "Page 2 names its own address."),
    "HEADER_CANONICAL": (1, "Google", "Keep one canonical, either in the HTML or in the Link header.", "Both sources name the same address, or only one exists."),
    "REDIRECT_CHAIN": (1, "Google", "Redirect the first address straight to the last one and update the links.", "One redirect at most."),
    "TEMPORARY_REDIRECT": (1, "Google", "Use 301 or 308 if the move is meant to last, and link straight to the target.", "The old address answers 301 or 308."),
    "REDIRECT_TO_HOME": (1, "Google", "Redirect to the closest matching page. If none exists, answer 404. Google may treat a redirect to the home page as a soft 404.", "The old address leads to matching content or answers 404."),
    "SITEMAP_REDIRECT": (1, "Google", "List the final address.", "Every listed address answers 200 itself."),
    "SITEMAP_DATE": (1, "Google", "Write the real date of the last important change, or leave lastmod out. Google ignores dates it cannot trust.", "No date lies in the future."),
    "SITEMAP_GAP": (1, "Google", "Add the page to the sitemap, or decide that it should not be indexed.", "The sitemap lists every page that should be found."),
    "CONTENT_BY_SCRIPT": (1, "Google", "Deliver this text in the HTML. Google renders later and not always, many other readers never do.", "The text is in the page source."),
    "CONTENT_IN_FRAME": (1, "Google", "Put the content into the page itself. Google may assign the text of a frame to the framed address.", "The text is in the page source."),
    "HREFLANG_TARGET": (2, "Google", "Name the final, indexable address of the same content in the other language.", "Every named address answers 200, names itself as canonical and links back."),
    "LANGUAGE_WRONG": (2, "Google", "Correct the lang attribute or hreflang, or translate the text.", "Declared language and text agree."),
    "DESCRIPTION_OTHER_PAGE": (2, "Google", "Write a description of this page. This one was copied from another.", "The description names what the page offers."),
    "SAME_QUESTION": (2, "Google", "Read both pages. If they answer the same question, merge them and redirect the weaker address. If not, let the titles say what differs.", "Each page answers its own question."),
    "TITLE_REPEATS": (2, "Google", "Remove the repetition from the title.", "Every part of the title says something new."),
    "TITLE_CUT": (2, "Practice", "Put what matters first. Google sets no limit, but cuts long titles to fit the screen.", "The first 60 characters say what the page offers."),
    "STALE_YEAR": (2, "Google", "Bring the content up to date and then the year, or drop the year. Changing only the year is no update.", "Title, heading and content belong to the same year."),
    "CLICK_ONLY": (3, "Google", "Use <a href> for the link. Google does not press buttons.", "The page source has a link with this address."),
    "LINK_WRONG_PAGE": (3, "Practice", "Let the link lead to the page it names.", "Link text and target agree."),
    "TRACKED_LINK": (3, "Google", "Remove tracking and session parameters from internal links. They create copies of the same page.", "Internal links use the clean address."),
    "INSECURE_LINK": (3, "Google", "Link to the https address.", "No internal link starts with http:."),
    "SHORT_FOR_TYPE": (4, "Google", "Check whether the page answers its question. Add what is missing, or merge it.", "A visitor needs no second search."),
    "COPIED_TEXT": (4, "Google", "Write text that only fits this page, or let one page own it.", "The paragraph stands on one page."),
    "PLACEHOLDER_TEXT": (4, "Practice", "Replace the placeholder with real content.", "No placeholder is left."),
    "WORD_REPEATED": (4, "Google", "Write for the reader and drop the repetition. Keyword stuffing breaks Google's spam policy.", "The text reads naturally aloud."),
    "FACT_CONFLICT": (4, "Practice", "Ask the owner which value is right and correct the others.", "The same fact has one value on the whole site."),
    "IMAGE_NO_SRC": (5, "Google", "Put the address into src and use loading=lazy. Google reads src and srcset, not script attributes.", "Every image has a src in the page source."),
    "IMAGE_HEAVY": (5, "Google", "Resize the image to the size shown, save it as WebP or AVIF and offer smaller versions with srcset.", "The file is far smaller at the same visible quality."),
    "FILE_MISSING": (5, "Google", "Restore the file or remove the reference.", "The file answers 200."),
    "MIXED_CONTENT": (5, "Google", "Load the file over https. Browsers block or warn otherwise.", "The browser console shows no mixed content."),
    "ALT_FILENAME": (5, "Google", "Describe what the picture shows. A file name says nothing.", "The alt text makes sense without the picture."),
    "STAGING_ADDRESS": (6, "Practice", "Replace the address of the test system with the public one.", "No page names the test system."),
    "MARKUP_CONFLICT": (6, "Google", "Correct the wrong side and fill page and markup from one source. Google may ignore or penalise markup that contradicts the page.", "Markup and visible text say the same."),
    "MARKUP_UNSEEN": (6, "Google", "Show the content on the page or remove it from the markup.", "Every marked-up value is visible."),
    "MARKUP_LINK": (6, "Google", "Name the address of this page.", "Every address in the markup answers 200 and belongs to the page."),
    "EVENT_PAST": (6, "Google", "Remove past events from the markup, or add the next date.", "Every marked-up event lies ahead."),
    "TEMPLATE_GAP": (4, "Practice", "Open the page beside a sibling. Add what is missing, unless the page is a deliberate exception.", "The page has what its siblings have, or the exception is noted."),
    "TEMPLATE_EXTRA": (4, "Practice", "Open the page. Remove what does not belong there, unless it is a deliberate exception.", "The page has nothing that no sibling has, or the exception is noted."),
    "TEMPLATE_RULE": (4, "Practice", "Open the page. Correct the side that is wrong, unless it is a deliberate exception.", "The statement is true for this page too."),
    "TEMPLATE_VALUE": (4, "Practice", "Check the value against the source of the data.", "The value is confirmed or corrected."),
    "SITEMAP_HOST": (1, "Google", "List the addresses of the host that the pages really use.", "Each sitemap entry answers 200 without a redirect and equals the canonical."),
    "SITEMAP_UNWANTED": (1, "Google", "Decide whether the page should be found. Then correct either the sitemap or the page.", "The sitemap lists only pages that may be indexed."),
    "CONTENT_BLOCKED": (1, "Google", "Deliver the content in the HTML, or allow the file in robots.txt.", "URL Inspection shows the content in the rendered HTML."),
    "VIEWPORT_FIXED": (5, "Google", "Use width=device-width, initial-scale=1.", "The page fits a phone without zooming."),
    "COVERING_PANEL": (5, "Google", "Open the page in a browser. If the panel appears by itself, replace it with a small banner. Legal notices such as an age check may stay.", "The content is visible at once after a click in Search."),
    "HIDDEN_TEXT": (4, "Google", "Show the text or delete it. Hidden keywords break the spam policies.", "No text for search engines only."),
    "HIDDEN_LINK": (4, "Google", "Check the site for a break-in. Remove links that visitors cannot see.", "No link to another site stands in an invisible part."),
    "PAID_LINK": (4, "Google", "Mark a paid link with rel=sponsored.", "Each paid link carries rel=sponsored or nofollow."),
    "DATES_PASSED": (4, "Practice", "Add the next dates, or say that none are planned.", "At least one date lies ahead."),
    "TEXT_IN_IMAGE": (4, "Google", "Write the content as text or as a table. Keep the picture as an extra.", "The figures stand in the HTML."),
    "SENTENCE_DIFFERS": (4, "Practice", "Ask which figure is right, or whether the exception is meant.", "The figure is confirmed or corrected."),
    "CARD_DIFFERS": (4, "Practice", "Fill card and page from one source.", "Card and page name the same figures."),
    "SCHEMA_CANDIDATE": (6, "Google", "Add the markup only if every value is visible on the page. Check the required fields first.", "Validate with the Rich Results Test."),
}
STAGES = {1: "Access", 2: "Clear topic", 3: "Internal links", 4: "Useful content", 5: "Speed and files", 6: "Trust and appearance"}
# What keeps a page out of Google or misleads a buyer comes first, whatever its stage. Everything not named here is “medium”.
URGENT = {"HIDDEN_LINK", "HIDDEN_TEXT", "VIEWPORT_FIXED", "CONTENT_BLOCKED", "SITEMAP_HOST", "TEXT_IN_IMAGE", "CARD_DIFFERS", "SENTENCE_DIFFERS", "TEMPLATE_RULE", "HTTP_NOINDEX", "NOINDEX_PRESENT", "ROBOTS_ROOT_BLOCKED", "SNIPPET_BLOCKED", "CANONICAL_TARGET", "CANONICAL_OTHER_ORIGIN", "SOFT_404", "MISSING_PAGE_200", "ROBOTS_EXPIRED",
          "ROBOTS_ASSETS", "ROBOTS_PAGE", "CONTENT_BY_SCRIPT", "EMPTY_INITIAL_HTML", "BROKEN_LINK", "PAGE_ERROR", "PRICE_NOT_VISIBLE", "MARKUP_CONFLICT", "INVALID_JSONLD", "STAGING_ADDRESS",
          "PAGE_NOFOLLOW", "CANONICAL_NOINDEX", "FACT_CONFLICT", "CLICK_ONLY", "NO_LINK_PATH", "SITEMAP_NOINDEX", "SITEMAP_ROBOTS", "HREFLANG_TARGET", "PLACEHOLDER_TEXT"}
SMALL = {"SCHEMA_CANDIDATE", "MISSING_DESCRIPTION", "TITLE_CUT", "NO_AUTHOR", "NOT_COMPRESSED", "IMAGE_NO_SIZE", "NO_CONTEXT_LINK", "NO_NEXT_STEP", "NO_FACTS", "SLOW_START", "EMPTY_PROMISES", "WEAK_ANCHOR", "DEEP_PAGE",
         "ALT_FILENAME", "SITEMAP_GAP", "BLOCKING_SCRIPTS", "SHORT_FOR_TYPE", "MISSING_CANONICAL", "MULTIPLE_H1", "MISSING_LANG", "EMPTY_A_HREF", "EMPTY_BUTTON", "UNSUPPORTED_CRAWL_DELAY", "NO_ROBOTS_TXT", "NO_SITEMAP_DIRECTIVE"}
# Repeated in the review under a better name, or a note about the build only.
SAID_ELSEWHERE = {"NO_INCOMING_LINK", "UNCRAWLABLE_LINK", "NO_ROBOTS_TXT", "NO_SITEMAP_DIRECTIVE", "SITEMAP_INDEX", "INTENT_UNMATCHED", "SUBPATH_BUILD", "RELATIVE_CANONICAL"}
# Findings of the technical audit that keep pages out or send Google conflicting signals.
AUDIT_FIRST = {"NOINDEX_PRESENT", "SNIPPET_BLOCKED", "ROBOTS_ROOT_BLOCKED", "SITEMAP_NOINDEX", "SITEMAP_ROBOTS", "SITEMAP_CANONICAL",
               "CANONICAL_NOINDEX", "CANONICAL_SHARED", "CANONICAL_OTHER_ORIGIN", "CANONICAL_IN_BODY", "INVALID_CANONICAL",
               "MULTIPLE_CANONICALS", "EMPTY_INITIAL_HTML", "BROKEN_LOCAL_LINK", "INVALID_HEAD_ELEMENT", "META_REFRESH",
               "CONFLICTING_ROBOTS", "UNSUPPORTED_ROBOTS_NOINDEX", "SITEMAP_INVALID_XML"}
AUDIT_TOPIC = {"MISSING_TITLE", "MULTIPLE_TITLES", "MISSING_H1", "MISSING_DESCRIPTION", "DUPLICATE_TITLE", "DUPLICATE_DESCRIPTION",
               "HREFLANG_RETURN", "HREFLANG_SELF", "HREFLANG_INVALID", "HREFLANG_CONFLICT", "MISSING_IMG_ALT", "MISSING_VIEWPORT"}
AUDIT_ACTIONS = {
    "NOINDEX_PRESENT": "Ask first whether this page should be found. Remove noindex only if it should.",
    "CANONICAL_SHARED": "Point each distinct page's canonical at itself.",
    "CANONICAL_OTHER_ORIGIN": "Check whether this is a leftover staging or old address.",
    "SITEMAP_NOINDEX": "List only pages that may be indexed, or remove a mistaken noindex.",
    "SITEMAP_CANONICAL": "Let the sitemap and the canonical name the same address.",
    "BROKEN_LOCAL_LINK": "Point the link at a working page or remove it.",
    "EMPTY_INITIAL_HTML": "Deliver the main text in the HTML, or confirm that Google renders it.",
    "MISSING_TITLE": "Write a title that names the page's topic.",
    "DUPLICATE_TITLE": "Give each page its own title.",
    "DUPLICATE_DESCRIPTION": "Describe each page on its own, or leave the description out.",
    "MISSING_DESCRIPTION": "Add one or two concrete sentences to the pages that matter most.",
    "MISSING_H1": "Add one main heading that names the topic.",
    "MISSING_IMG_ALT": "Describe images that carry information. Use an empty alt for decoration.",
    "MISSING_VIEWPORT": "Add <meta name=viewport content=\"width=device-width, initial-scale=1\"> and check the page on a phone.",
    "INVALID_CANONICAL": "Write the full public address of this page into the canonical, starting with https.",
    "MULTIPLE_CANONICALS": "Keep one canonical. Several contradict each other.",
    "CANONICAL_IN_BODY": "Move the canonical into the head. Google ignores it in the body.",
    "CANONICAL_NOINDEX": "Decide for one signal: noindex for pages to exclude, a canonical for versions of a page.",
    "SNIPPET_BLOCKED": "Remove nosnippet or max-snippet:0 unless the page should appear without a text preview.",
    "ROBOTS_ROOT_BLOCKED": "Remove the rule that blocks the whole site for Googlebot if this is the public site.",
    "SITEMAP_ROBOTS": "Unblock the address in robots.txt or take it out of the sitemap.",
    "SITEMAP_INVALID_XML": "Repair the XML. Often an & in an address is not written as &amp;.",
    "INVALID_HEAD_ELEMENT": "Move the element out of the head. Browsers end the head there, and tags after it may be lost.",
    "META_REFRESH": "Replace it with a permanent redirect on the server.",
    "CONFLICTING_ROBOTS": "Keep one robots tag. Google follows the most restrictive one.",
    "UNSUPPORTED_ROBOTS_NOINDEX": "Google ignores noindex in robots.txt. Use a meta tag or the X-Robots-Tag header.",
    "MULTIPLE_TITLES": "Keep one title in the head.",
    "HREFLANG_RETURN": "Let both language versions name each other. Without the return link Google may ignore the pair.",
    "HREFLANG_SELF": "List the page itself among its language versions.",
    "HREFLANG_INVALID": "Use a language code, then a country if needed, such as en-GB. The country alone is not valid.",
    "HREFLANG_CONFLICT": "Give each language code exactly one address.",
}
# These compare against a full file list. A partial copy would raise false alarms.
NEEDS_ALL_FILES = {"BROKEN_LOCAL_LINK", "NO_INCOMING_LINK"}


def words(text):
    return [w.casefold() for w in WORD.findall(unicodedata.normalize("NFC", text))]


@lru_cache(maxsize=100_000)
def stem(word):
    """Crude, consistent ending removal so that singular and plural meet. Good enough for matching, not for display."""
    for ending in ("ungen", "en", "er", "es", "s", "e", "n"):
        if word.endswith(ending) and len(word) - len(ending) >= 4:
            return word[:-len(ending)] + ("ung" if ending == "ungen" else "")
    return word


def terms(text):
    return [stem(w) for w in words(text) if w not in STOP and (len(w) > 2 or w.isdigit())]


def tidy(text):
    return " ".join(INVISIBLE.sub("", text).split())


def title_parts(title):
    return [part.strip().casefold() for part in re.split(r"\s[|–—·:-]\s|\s?\|\s?", title) if part.strip()]


class PageParser(HTMLParser):
    """Collect text blocks, links and media together with the region they stand in."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        # (tag, region, silent, in head, in main, in article, in noscript or template), each including the elements around it.
        self.stack = [("", None, False, False, False, False, False)]
        self.title, self.description, self.robots, self.base, self.canonical = "", "", [], None, None
        self.blocks, self.links, self.images, self.head_scripts, self.jsonld = [], [], [], [], []
        self.counts = Counter()
        self.has_main = self.breadcrumb = self.author = False
        self.lang, self.hreflang, self.refresh = "", [], ""
        self.buffer, self.block_links, self.block_region, self.block_tag = [], [], None, None
        self.anchor = None
        self.raw = None

    def region(self):
        return self.stack[-1][1] or "content"

    def flush(self):
        text = tidy("".join(self.buffer))
        if text:
            self.blocks.append(dict(tag=self.block_tag or "div", text=text, region=self.block_region or self.region(),
                                    links=self.block_links))
        self.buffer, self.block_links, self.block_region, self.block_tag = [], [], None, None

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag in BLOCKS:
            self.flush()
            if self.anchor is not None:
                self.anchor["text"].append(" ")  # A card around heading and price: “Pump repair from £90”.
            if tag == "p" or tag in {"li", "td", "th", "tr", "dd", "dt", "option"}:
                self.close_open({"p"} if tag not in {"li"} else {"p", "li"}, until={"ul", "ol", "table", "div", "section"})
        if tag == "body":
            del self.stack[1:]  # A body ends an unclosed head.
        names = set((a.get("class", "") + " " + a.get("id", "")).lower().split())
        role, label = a.get("role", "").lower(), a.get("aria-label", "").lower()
        _, around, quiet, in_head, inside_main, in_article, unseen = self.stack[-1]
        change = None
        if tag == "main" or role == "main":
            change, self.has_main = "main", True
        elif tag in {"nav", "aside"} or role in {"navigation", "contentinfo", "banner", "dialog"} or names & CHROME_NAMES:
            change = "chrome"
        elif tag in {"header", "footer"} and not inside_main and not in_article:
            change = "chrome"
        if names & {"breadcrumb", "breadcrumbs"} or "breadcrumb" in label or "brotkrumen" in label:
            self.breadcrumb = True
        if names & {"author", "byline", "post-author", "entry-author", "autor"} or a.get("rel", "").lower() == "author" or a.get("itemprop") == "author":
            self.author = True
        if tag == "html" and not self.lang:
            self.lang = a.get("lang", "").strip().lower()
        silent = tag in {"script", "style", "noscript", "template", "title", "textarea", "svg", "select"} or "hidden" in a
        if tag not in VOID_TAGS:
            self.stack.append((tag, change or around, quiet or silent, in_head or tag == "head", inside_main or change == "main",
                               in_article or tag == "article", unseen or tag in {"noscript", "template"}))
        if tag == "link" and "canonical" in a.get("rel", "").lower().split() and self.canonical is None:
            self.canonical = a.get("href", "").strip()
        elif tag == "link" and a.get("hreflang") and "alternate" in a.get("rel", "").lower().split():
            self.hreflang.append((a["hreflang"].strip().lower(), a.get("href", "").strip()))
        elif tag == "base" and self.base is None:
            self.base = a.get("href")
        elif tag == "title" and not self.title:
            self.raw = []
        elif tag == "meta":
            name = a.get("name", "").lower()
            if name == "description" and not self.description:
                self.description = a.get("content", "").strip()
            elif name in {"robots", "googlebot"}:
                self.robots.append(a.get("content", "").lower())
            elif name == "author" and a.get("content"):
                self.author = True
            elif a.get("http-equiv", "").lower() == "refresh" and not self.refresh:
                self.refresh = a.get("content", "")
        elif tag == "script":
            kind = a.get("type", "").split(";")[0].strip().lower()
            self.raw = []
            if kind == "application/ld+json":
                self.counts["jsonld"] += 1
            elif a.get("src") and in_head and kind in {"", "text/javascript", "application/javascript"} \
                    and "async" not in a and "defer" not in a and "nomodule" not in a:
                self.head_scripts.append(a["src"])
        elif tag == "img" and not unseen:
            self.images.append(dict(src=a.get("src", ""), srcset=a.get("srcset", ""), lazy=a.get("loading", "").lower() == "lazy",
                                    data_src=a.get("data-src") or a.get("data-lazy-src") or a.get("data-srcset") or "",
                                    priority=a.get("fetchpriority", "").lower(), width=a.get("width", ""), height=a.get("height", ""),
                                    style=a.get("style", ""), alt=a.get("alt"), region=self.region()))
        elif tag == "a" and "href" in a:
            self.anchor = dict(href=a["href"].strip(), text=[], region=self.region(), rel=a.get("rel", "").lower(),
                               label=a.get("aria-label", "") or a.get("title", ""), block=len(self.blocks))
        if tag in {"table", "video", "iframe", "form", "article", "time", "address", "button", "input", "canvas", "audio", "figure"}:
            self.counts[tag] += 1
            if self.region() != "chrome":
                self.counts["main_" + tag] += 1

    handle_startendtag = handle_starttag

    def close_open(self, tags, until):
        for index in range(len(self.stack) - 1, -1, -1):
            name = self.stack[index][0]
            if name in tags:
                del self.stack[index:]
                return
            if name in until:
                return

    def handle_endtag(self, tag):
        if tag in BLOCKS:
            self.flush()
        if tag in {"title", "script"} and self.raw is not None:
            text = "".join(self.raw)
            if tag == "title":
                self.title = self.title or tidy(text)
            elif "@type" in text or "@graph" in text:
                self.jsonld.append(text)
            self.raw = None
        if tag == "a" and self.anchor:
            link = dict(self.anchor, text=tidy("".join(self.anchor["text"])))
            self.links.append(link)
            self.block_links.append(link)
            self.anchor = None
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        if self.raw is not None:
            self.raw.append(data)
            return
        if self.stack[-1][2] or self.stack[-1][3]:
            return
        if data.strip() and self.block_tag is None:
            self.block_region = self.region()
            self.block_tag = next((item[0] for item in reversed(self.stack) if item[0] in BLOCKS), "div")
        if self.anchor is not None:
            self.anchor["text"].append(data)
        self.buffer.append(data)


def schema_types(blocks):
    found, pending = set(), []
    for text in blocks:
        try:
            pending.append(json.loads(text))
        except (ValueError, RecursionError):
            continue
    while pending:
        node = pending.pop()
        if isinstance(node, list):
            pending.extend(node)
        elif isinstance(node, dict):
            kinds = node.get("@type", [])
            found.update(k for k in (kinds if isinstance(kinds, list) else [kinds]) if isinstance(k, str))
            pending.extend(v for v in node.values() if isinstance(v, (dict, list)))
    return found


def build_url(base, rel):
    if rel.lower().endswith(("index.html", "index.htm")) and (("/" + rel).rsplit("/", 1)[1].lower() in {"index.html", "index.htm"}):
        rel = rel[:rel.rfind("/") + 1]
    return urljoin(base, quote(rel))


def clean_urls(pages):
    """Builds with page.html that are served as /page, as Next.js and VitePress do. Return {address by file: public address}."""
    flat = {u: re.sub(r"\.html?$", "", u) for u in pages if re.search(r"\.html?$", u)}
    short, votes, own = {v: u for u, v in flat.items()}, Counter(), {}
    for url, page in pages.items() if flat else ():
        for link in page["parser"].links:
            href = re.split(r"[?#]", link["href"], maxsplit=1)[0]
            if re.search(r"\.html?$", href):
                votes["file"] += 1
            elif href:
                try:
                    votes["clean"] += urljoin(url, href) in short
                except ValueError:
                    continue
        if url in flat and page["parser"].canonical:
            path = urlsplit(page["parser"].canonical).path
            own[url] = True if path == urlsplit(flat[url]).path else False if path == urlsplit(url).path else None
    usual = votes["clean"] > votes["file"]
    return {u: v for u, v in flat.items() if (usual if own.get(u) is None else own[u])}


def load_site(target, base, most=5000):
    """Return pages keyed by address, a resolver for links and facts about the copy."""
    log = target / "crawl.json"
    sources, facts, redirects, errors, permanent, answers = [], dict(kind="build", complete=True), {}, {}, set(), {}
    if log.is_file():
        crawl = json.loads(log.read_text(encoding="utf-8"))
        base = crawl["base_url"]
        facts = dict(kind="crawl", complete=crawl["complete"], checked=crawl["checked"], robots=crawl["robots"],
                     known_but_not_fetched=crawl["known_but_not_fetched"], stopped=crawl["stopped"],
                     sitemap=set(crawl["sitemap_urls"]), problems=crawl["problems"], skipped=crawl["skipped"],
                     **{key: crawl[key] for key in ("sitemap_dates", "blocked", "missing_page_status", "files") if key in crawl})
        for entry in crawl["pages"] if crawl.get("server") else ():
            entry.get("headers", {}).setdefault("content-encoding", "not known, copied from a test server")
        for hop in crawl["start_redirects"]:
            redirects[hop["url"]] = hop["to"]
            answers[hop["url"]] = hop["status"]
            permanent |= {hop["url"]} if hop["status"] in {301, 308} else set()
        for entry in crawl["pages"]:
            if entry.get("to"):
                redirects[entry["url"]] = entry["to"]
                answers[entry["url"]] = entry["status"]
                permanent |= {entry["url"]} if entry["status"] in {301, 308} else set()
            elif entry["status"] >= 400:
                errors[entry["url"]] = entry["status"]
            elif entry.get("file"):
                path = (target / entry["file"]).resolve()
                if not path.is_relative_to(target.resolve()):
                    raise ValueError("crawl.json points outside its own folder.")
                sources.append((entry["url"], path, entry))
        home = crawl["home"]
        audit_target = target / "site"
    else:
        if not base:
            raise ValueError("Add --base-url with the address where this build is published.")
        for parent, dirs, names in os.walk(target):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (Path(parent) / d).is_symlink())
            for name in sorted(names):
                path = Path(parent) / name
                if path.suffix.lower() in {".html", ".htm"} and path.is_file() and not path.is_symlink():
                    sources.append((build_url(base, path.relative_to(target).as_posix()), path, {}))
        home = base
        audit_target = target
    if not sources:
        raise ValueError("No HTML pages found. Choose the folder made by site_crawl.py or the deployed build.")
    if len(sources) > most:
        raise ValueError(f"More than {most:,} pages. Choose one section at a time.")
    pages, aliases = {}, {}
    for url, path, entry in sources:
        parser = PageParser()
        parser.feed(path.read_text(encoding="utf-8-sig", errors="replace"))
        parser.flush()
        header = entry.get("headers", {}).get("x-robots-tag", "").lower()
        header_noindex = bool(re.search(r"(?:^|,)\s*(?:googlebot\s*:\s*)?(?:noindex|none)\b", header))
        tokens = {t.strip() for value in parser.robots for t in value.split(",")}
        meta_noindex = bool(tokens & {"noindex", "none"})
        page = dict(url=url, file=path.name, path=path, parser=parser, title=parser.title, entry=entry,
                    h1=next((b["text"] for b in parser.blocks if b["tag"] == "h1"), ""),
                    bytes=entry.get("bytes") or path.stat().st_size, header_noindex=header_noindex,
                    public=not (meta_noindex or header_noindex))
        root = audit_target if facts["kind"] == "crawl" else target
        try:
            page["local"] = path.relative_to(root.resolve() if facts["kind"] == "crawl" else root).as_posix()
        except ValueError:
            page["local"] = None  # Kept beside the tree because two addresses share one file name.
        pages[url] = page
        aliases[url] = url
    facts["fallback"] = []
    if facts["kind"] == "build":
        # Error pages and app shells are files, but no pages that anyone should find.
        for url in [u for u, p in pages.items() if FALLBACK.search(p["local"])]:
            facts["fallback"].append(pages.pop(url)["local"])
            del aliases[url]
        if not pages:
            raise ValueError("Only error pages found. Choose the deployed build.")
        for old, new in clean_urls(pages).items():
            pages[new] = dict(pages.pop(old), url=new)
            aliases[old] = aliases[new] = new
        for url in list(pages):
            path = urlsplit(url).path
            for variant in ((url.rstrip("/"), url + "index.html", url + "index") if path.endswith("/") else (re.sub(r"\.html?$", "", url),)):
                aliases.setdefault(variant, url)

    def resolve(page_url, page_base, href):
        """Return (address, page or None, went through a permanent redirect)."""
        if not href or href.startswith("#"):
            return None, None, False
        try:
            full = urljoin(urljoin(page_url, page_base or ""), href)
            parts = urlsplit(full)
            if parts.scheme not in {"http", "https"}:
                return None, None, False
            port = parts.port
        except ValueError:
            return None, None, False
        host = parts.hostname or ""
        if port and port != {"http": 80, "https": 443}[parts.scheme]:
            host += f":{port}"
        path = parts.path or "/"
        path = path if "%" in path else quote(path, safe="/:@!$&'()*+,;=-._~")
        address = f"{parts.scheme}://{host}{path}" + (f"?{parts.query}" if parts.query else "")
        hops, moved = 0, False
        while address in redirects and hops < 6:
            address, moved, hops = redirects[address], moved or address in permanent, hops + 1
        return address, aliases.get(address), moved

    home = resolve(home, None, home)[1] or home
    for page in pages.values():
        page["canonical"] = resolve(page["url"], page["parser"].base, page["parser"].canonical)[0]
        versions = {code: resolve(page["url"], page["parser"].base, href)[1] for code, href in page["parser"].hreflang}
        page["versions"] = set(versions.values()) - {None, page["url"]}
        page["language"] = next((code for code, found in versions.items() if found == page["url"] and code != "x-default"), None)
    facts.update(base=base, home=home if home in pages else None, errors=errors, audit_target=audit_target,
                 redirects=redirects, redirect_status=answers)
    return pages, resolve, facts


def prepare(pages, resolve, facts):
    """Derive content, topic and links per page."""
    repeated = Counter()
    for page in pages.values():
        repeated.update({b["text"] for b in page["parser"].blocks})
    title_terms, titles = Counter(), Counter(page["title"] for page in pages.values())
    headings = Counter(page["h1"] for page in pages.values() if page["h1"])
    for page in pages.values():
        title_terms.update(set(terms(page["title"])))
    total = len(pages)
    brand = {t for t, n in title_terms.items() if total >= 4 and n > total * 0.6}
    host = re.sub(r"^www\.", "", urlsplit(facts["base"]).hostname or "").replace("-", " ").replace(".", " ")
    host_words = set(terms(host.rsplit(" ", 1)[0]))
    parts = Counter(part for page in pages.values() for part in set(title_parts(page["title"])))
    brand |= host_words
    site_name = {w for part, n in parts.items() if total >= 4 and n > total * 0.5 for w in words(part)}
    for page in pages.values():
        p = page["parser"]
        # Text that appears on most pages is template, wherever it stands.
        shared = {text for text, n in repeated.items() if total >= 5 and n > total * 0.6}
        wanted = "main" if any(b["region"] == "main" for b in p.blocks) else "content"
        page["region"] = wanted
        page["main"] = [b for b in p.blocks if b["region"] == wanted and b["text"] not in shared]
        page["body"] = " ".join(b["text"] for b in page["main"])
        page["tokens"] = words(page["body"])
        page["terms"] = Counter(t for t in terms(page["body"]))
        page["shared_h1"] = total >= 4 and headings[page["h1"]] > total * 0.5
        title, heading = [t for t in terms(page["title"]) if t not in brand], [t for t in terms(page["h1"]) if t not in brand]
        generic = {stem(w) for w in GENERIC | FILLER}
        if page["shared_h1"]:
            heading = []
        # Judge the part of the title that is not the repeated site name. Short names such as “jj” count too.
        own = [part for part in title_parts(page["title"]) if total < 4 or parts[part] <= total * 0.5
               or page["url"] == facts["home"]]
        ignore = GENERIC | STOP | set(words(host)) | (set() if page["url"] == facts["home"] else site_name)
        page["names_topic"] = any(w not in ignore for part in own for w in words(part))
        if not page["names_topic"] and page["url"] != facts["home"] and any(w not in GENERIC | STOP for w in words(page["title"])):
            # The site or project name can be the subject. It is a gap only if the heading says more or other pages use the same title.
            page["names_topic"] = titles[page["title"]] == 1 and (page["shared_h1"] or not any(w not in ignore for w in words(page["h1"])))
        page["title_terms"] = [t for t in dict.fromkeys(title) if t not in generic]
        page["h1_terms"] = [t for t in dict.fromkeys(heading) if t not in generic]
        both = [t for t in page["h1_terms"] if t in page["title_terms"]]
        page["topic"] = both or page["h1_terms"] or page["title_terms"]
        slug = unquote(urlsplit(page["url"]).path).replace("-", " ").replace("_", " ").replace("/", " ")
        page["utility"] = bool(UTILITY.search(slug) or UTILITY.search(page["title"]) or UTILITY.search(page["h1"]))
        page["types"] = schema_types(p.jsonld)
        page["out"] = []
        for link in p.links:
            address, target, moved = resolve(page["url"], p.base, link["href"])
            if address and urlsplit(address).netloc == urlsplit(facts["base"]).netloc:
                page["out"].append(dict(link, address=address, target=target, moved=moved,
                                        content=link["region"] == wanted))
            link["external"] = bool(address and urlsplit(address).netloc != urlsplit(facts["base"]).netloc)
    return brand


def graph(pages, home):
    incoming, context = defaultdict(set), defaultdict(set)
    for url, page in pages.items():
        for link in page["out"]:
            if link["target"] and link["target"] != url and "nofollow" not in link["rel"]:
                incoming[link["target"]].add(url)
                if link["content"]:
                    context[link["target"]].add(url)
    depth = {}
    if home:
        depth, queue = {home: 0}, deque([home])
        while queue:
            url = queue.popleft()
            for link in pages[url]["out"]:
                if link["target"] and link["target"] not in depth:
                    depth[link["target"]] = depth[url] + 1
                    queue.append(link["target"])
    targets = {url: {link["target"] for link in page["out"] if link["target"] and link["target"] != url
                     and "nofollow" not in link["rel"]} for url, page in pages.items()}
    rank = dict.fromkeys(pages, 1 / len(pages))
    for _ in range(40):
        loose = sum(rank[u] for u in pages if not targets[u])
        fresh = dict.fromkeys(pages, 0.15 / len(pages) + 0.85 * loose / len(pages))
        for url, outs in targets.items():
            for target in outs:
                fresh[target] += 0.85 * rank[url] / len(outs)
        rank = fresh
    return incoming, context, depth, rank


def translated(a, b):
    """Whether two pages are language or country versions that hreflang keeps apart."""
    return b["url"] in a["versions"] or a["url"] in b["versions"] or bool(a["language"] and b["language"] and a["language"] != b["language"])


def similar_pages(pages):
    """Find groups whose main text is nearly the same, and the words that differ."""
    urls = [u for u, p in pages.items() if p["public"] and len(p["tokens"]) >= 40]
    bags = {u: Counter(pages[u]["tokens"]) for u in urls}
    pairs, compared = [], 0
    for i, a in enumerate(urls):
        for b in urls[i + 1:]:
            longest = max(len(pages[a]["tokens"]), len(pages[b]["tokens"]))
            if min(len(pages[a]["tokens"]), len(pages[b]["tokens"])) < 0.8 * longest:
                continue
            if pages[a]["canonical"] and pages[a]["canonical"] == pages[b]["canonical"]:
                continue  # Already declared as versions of one page.
            if translated(pages[a], pages[b]):
                continue
            if sum((bags[a] & bags[b]).values()) < 0.8 * longest or compared >= 3000:
                continue
            compared += 1
            left, right = pages[a]["tokens"][:3000], pages[b]["tokens"][:3000]
            match = SequenceMatcher(None, left, right, autojunk=False)
            if match.ratio() >= 0.85:
                changed = set()
                for kind, i1, i2, j1, j2 in match.get_opcodes():
                    if kind != "equal":
                        changed |= set(left[i1:i2]) | set(right[j1:j2])
                pairs.append((a, b, match.ratio(), {w for w in changed if w not in STOP}))
    parent = {u: u for u in urls}

    def root(u):
        while parent[u] != u:
            u = parent[u]
        return u
    for a, b, _, _ in pairs:
        parent[root(a)] = root(b)
    groups = defaultdict(lambda: dict(urls=[], differing=set(), size=1.0))
    for a, b, ratio, changed in pairs:
        group = groups[root(a)]
        group["differing"] |= changed
        group["size"] = min(group["size"], ratio)
    for u in urls:
        if root(u) in groups:
            groups[root(u)]["urls"].append(u)
    return list(groups.values())


def suggest_links(pages, home, context, rank, limit):
    """Find sentences that already mention another page's topic but do not link to it."""
    public = [u for u, p in pages.items() if p["public"] and not p["utility"]]

    def weights(url):
        vector = {t: (1 + math.log(n)) * math.log(1 + len(public) / seen_in[t]) for t, n in pages[url]["terms"].items()}
        length = math.sqrt(sum(v * v for v in vector.values())) or 1
        return {t: v / length for t, v in vector.items()}
    seen_in = Counter(t for u in public for t in set(pages[u]["terms"]))
    owners = Counter(frozenset(pages[u]["topic"]) for u in public)
    vectors = {u: weights(u) for u in public}
    # Which text blocks hold a word. Without this index a site with 1,000 pages would take many minutes.
    holds = defaultdict(set)
    # A blog index repeats the first lines of each post. The link belongs into the post.
    origin = {}
    for u in public:
        path = urlsplit(u).path
        key = (bool(ARCHIVE.search(path)), -path.strip("/").count("/") if path.strip("/") else 1, u)
        for block in pages[u]["main"]:
            origin[block["text"]] = min(origin.get(block["text"], key), key)
    for place, u in enumerate(public):
        for number, block in enumerate(pages[u]["main"]):
            if not block["tag"].startswith("h") and block["tag"] not in {"pre", "code"} and origin[block["text"]][2] == u:
                for t in set(terms(block["text"])):
                    holds[t].add((place, number))
    result = []
    for target in public:
        topic = pages[target]["topic"]
        if not topic or target == home or owners[frozenset(topic)] > 1:
            continue  # Two pages claim this topic. Settle that before adding links.
        # A number is no link text, and one common word such as “contents” says too little.
        rare = sorted((t for t in topic if not t.isdigit()), key=lambda t: (seen_in[t], topic.index(t)))[:3]
        if not rare or len(rare) == 1 and (seen_in[rare[0]] > max(3, min(20, 0.4 * len(public))) or len(rare[0]) < 5):
            continue
        need, options = set(rare), []
        by_source = defaultdict(list)
        for place, number in sorted(set.intersection(*(holds[t] for t in need))):
            by_source[public[place]].append(pages[public[place]]["main"][number])
        for source, blocks in by_source.items():
            if source == target or source in context[target]:
                continue
            near = sum(v * vectors[target].get(t, 0) for t, v in vectors[source].items())
            if near < (0.15 if len(rare) == 1 else 0.05):
                continue  # The words match but the pages are about different things.
            for block in blocks:
                # Parts of an address, email or identifier such as modules@example.org are no link text.
                spans = [("" if re.search(r"[@/_.:\\]$", block["text"][:m.start()][-1:]) or re.match(r"[@/_\\(]|[.:]\w", block["text"][m.end():])
                          else stem(m[0].casefold()), m.start(), m.end()) for m in WORD.finditer(block["text"])]
                best = None
                for i, (first, start, _) in enumerate(spans):
                    if first not in need:
                        continue
                    missing = set(need)
                    for j in range(i, min(len(spans), i + len(need) + 1)):
                        missing.discard(spans[j][0])
                        if not missing:
                            if best is None or spans[j][2] - start < best[1] - best[0]:
                                best = (start, spans[j][2])
                            break
                if not best:
                    continue
                phrase = block["text"][best[0]:best[1]]
                if len(words(block["text"])) < len(words(phrase)) + 4:
                    continue  # A label or a repeated chapter name, not a sentence that can carry a link.
                if any(phrase.casefold() in link["text"].casefold() for link in block["links"]):
                    continue
                left, right = max(0, best[0] - 70), min(len(block["text"]), best[1] + 70)
                options.append(dict(source=source, target=target, words=phrase,
                                    sentence=("…" if left else "") + block["text"][left:right] + ("…" if right < len(block["text"]) else ""),
                                    target_content_links=len(context[target])))
                break
        options.sort(key=lambda o: (-rank[o["source"]], o["source"]))
        result += options[:3]
    result.sort(key=lambda o: (o["target_content_links"], -rank[o["source"]], o["target"]))
    return result[:limit]


def is_vague(link, lang):
    text = link["text"].casefold().strip(" .…»›→>")
    if text not in VAGUE_ANCHORS or text == "plus" and not lang.startswith("fr"):
        return False
    # In a reference manual “continue” can be the subject. Then the address names it as well.
    return text not in re.split(r"[^\w]+", unquote(link["href"]).casefold())


def first_image(page):
    """The first content image that is not obviously an icon. A guess at the largest element, not a measurement."""
    for image in page["parser"].images:
        size = [int(v) for v in (image["width"], image["height"]) if v.isdigit()]
        if image["region"] != page["region"] or (size and max(size) < 200):
            continue
        if re.search(r"\.svg(?:$|\?)|logo|icon|avatar|pixel|spacer", (image["src"] or image["data_src"]).lower()):
            continue
        return image
    return None


def check_page(page, home, note):
    p, url = page["parser"], page["url"]
    opening = next((b["text"] for b in page["main"] if b["tag"] in TEXT_BLOCKS and len(words(b["text"])) >= 5), "")
    count = len(page["tokens"])
    if page["title"] and not page["names_topic"] and not page["utility"] and (
            url == home or not IDENTITY.search(urlsplit(url).path.replace("_", "-"))):
        note("GENERIC_TITLE", url, f"“{page['title'][:90]}” names no topic")
    elif page["title_terms"] and page["h1_terms"] and url != home and not page["utility"] and not any(
            a == b or (min(len(a), len(b)) >= 5 and a[:5] == b[:5]) for a in page["title_terms"] for b in page["h1_terms"]) and not any(
            t in page["body"][:600].casefold() for t in page["title_terms"]):
        note("TITLE_H1_APART", url, f"title “{page['title'][:70]}”, heading “{page['h1'][:70]}”")
    if page["utility"] or not count and p.counts["jsonld"] == 0 and not p.blocks:
        return
    media = sum(p.counts["main_" + kind] for kind in ("table", "video", "iframe", "form", "canvas", "audio"))
    article = not ARCHIVE.search(urlsplit(url).path) and (bool(page["types"] & {"Article", "BlogPosting", "NewsArticle"}) or (
        p.counts["main_article"] == 1 and p.counts["main_time"] > 0) or bool(re.search(r"/(?:blog|news|ratgeber|magazin|guides|articles?)/[^/]+", url)))
    # Short is fine when the page states facts or leads somewhere. Google sets no word count.
    if count < 80 and not media and not re.search(r"\d", page["body"]) and sum(link["content"] for link in page["out"]) < 5:
        note("THIN_MAIN", url, f"{count} words of page-specific text and no figure, table, form or video")
    external = sum(link["external"] for link in p.links if link["region"] != "chrome")
    photos = [i for i in p.images if i["region"] == page["region"]]
    if count >= 120 and not re.search(r"\d", page["body"]) and not media and not external and len(photos) < 2:
        note("NO_FACTS", url, f"{count} words without a figure, table, source or second image")
    promises = list(dict.fromkeys(m[0].casefold() for m in PROMISES.finditer(page["body"])))
    if len(promises) >= 2:
        note("EMPTY_PROMISES", url, "“" + "”, “".join(promises[:4]) + "”")
    if WELCOME.search(opening):
        note("SLOW_START", url, f"starts with “{opening[:90]}”")
    if count >= 80 and not media and not p.counts["main_button"] and not any(
            link["region"] != "chrome" and not link["href"].startswith("#") for link in p.links):
        note("NO_NEXT_STEP", url, "no link, button or form in the content")
    weak = [link for link in page["out"] if link["content"] and link["target"] and not link["label"]
            and is_vague(link, p.lang)]
    if weak:
        note("WEAK_ANCHOR", url, f"“{weak[0]['text']}” → {weak[0]['address']}" + (f" and {len(weak) - 1} more" if len(weak) > 1 else ""))
    blocked = [link for link in page["out"] if "nofollow" in link["rel"] and link["target"]]
    if blocked:
        note("NOFOLLOW_INTERNAL", url, f"“{blocked[0]['text'][:50]}” → {blocked[0]['address']}")
    hero = first_image(page)
    if hero:
        shown = (hero["src"] or hero["data_src"])[:90]
        if hero["data_src"] and (not hero["src"] or hero["src"].startswith("data:")):
            note("HERO_NOT_IN_HTML", url, shown)
        elif hero["lazy"] and not hero["src"].startswith("data:"):
            note("HERO_LAZY", url, shown)
    unsized = [i for i in photos if i["src"] and not (i["width"] and i["height"]) and "aspect-ratio" not in i["style"]
               and not re.search(r"\.svg(?:$|\?)|avatar|icon|logo", i["src"].lower())]
    if unsized:
        note("IMAGE_NO_SIZE", url, f"{len(unsized)} images, for example {unsized[0]['src'][:80]}. CSS may reserve the space, so check")
    if p.head_scripts:
        note("BLOCKING_SCRIPTS", url, f"{len(p.head_scripts)} in the head, for example {p.head_scripts[0][:80]}")
    if page["bytes"] > 1_000_000:
        note("HEAVY_HTML", url, f"{page['bytes'] / 1_000_000:.1f} MB of HTML")
    headers = page["entry"].get("headers")
    if headers is not None and page["bytes"] > 10_000 and not headers.get("content-encoding"):
        note("NOT_COMPRESSED", url, f"{page['bytes'] // 1000} KB without content-encoding")
    if article and not p.author and not any("author" in text for text in p.jsonld):
        note("NO_AUTHOR", url, "looks like an article without a named author")
    types = page["types"]
    prices = markup_prices(p.jsonld)
    if prices:
        text = " ".join(b["text"] for b in p.blocks)
        absent = sorted(x for x in prices if not shows_price(text, x))
        if len(absent) == len(prices):
            why = "the page text shows other prices" if PRICE.search(text) else "no price in the delivered text, it may appear only after scripts run"
            note("PRICE_NOT_VISIBLE", url, f"markup says {absent[0]:.2f}, {why}")
    sells = any(BUY.search(b["text"]) for b in p.blocks if b["tag"] == "button") or any(BUY.search(link["text"]) for link in p.links)
    if PRICE.search(page["body"]) and sells and not types & {"Product", "ProductGroup"}:
        note("SCHEMA_CANDIDATE", url, "Product: price and buy button are visible")
    if article and not types & {"Article", "BlogPosting", "NewsArticle"}:
        note("SCHEMA_CANDIDATE", url, "Article: author, date and headline")
    if p.breadcrumb and "BreadcrumbList" not in types:
        note("SCHEMA_CANDIDATE", url, "BreadcrumbList: a visible breadcrumb exists")
    if url == home and not types & {"WebSite", "Organization", "LocalBusiness"} and not any(t.endswith(("Business", "Organization", "Store")) for t in types):
        note("SCHEMA_CANDIDATE", url, "Organization and WebSite on the home page")


PRICE_ASIDE = re.compile(r"\b(?:over|under|above|below|save|off|up to|saving|budget|discount|fine|über|unter|spar\w*|rabatt|bis zu|mindestbestellwert)\b", re.I)


def contact_links(pages, note):
    """The page shows one phone number or address, and a tap uses another."""
    for url, page in pages.items():
        for link in page["parser"].links:
            scheme, _, where = link["href"].strip().partition(":")
            if scheme.lower() == "mailto":
                shown, goes = {m.lower() for m in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", link["text"])}, unquote(where.split("?")[0]).strip().lower()
                wrong = len(shown) == 1 and "@" in goes and "," not in goes and goes not in shown
            elif scheme.lower() == "tel":
                numbers = [re.sub(r"\D", "", m).lstrip("0") for m in re.findall(r"[+(]?\d[\d\s()./\-\u2010-\u2013]{5,}\d", link["text"].replace("(0)", ""))]
                goes = re.sub(r"\D", "", re.split("[;,]", unquote(where).replace("(0)", ""))[0]).lstrip("0")
                # A national number is the end of the international one. The link may leave out an extension such as “-0”.
                extension = re.search(r"[\-\u2010-\u2013](\d{1,3})\D*$", link["text"])
                numbers += [numbers[0][:-len(extension[1])]] if len(numbers) == 1 and extension else []
                wrong = len(set(numbers)) in {1, 1 + bool(extension)} and min(len(numbers[-1]), len(goes)) >= 6 and not any(n in goes or goes in n for n in numbers)
            else:
                continue
            if wrong:
                note("CONTACT_LINK", url, f"“{link['text'][:70]}” opens {link['href'][:70]}")
                break


def teaser_prices(pages, note):
    """A card says “from £189”, and the page behind it knows no such price."""
    from claim_check import visible_prices  # Imported here, because claim_check itself uses this module.
    shown = {}
    for url, page in pages.items():
        lone = {id(b["links"][0]): b["text"] for b in page["parser"].blocks if len(b["links"]) == 1}
        said = {(link["href"], link["text"]): text for link in page["parser"].links for text in [lone.get(id(link), "")] if text}
        for link in page["out"]:
            target = link["target"]
            text = next((t for t in (link["text"], said.get((link["href"], link["text"]), "")) if re.search(r"\d", t) and len(words(t)) <= 14), "")
            if not text or not target or target == url or target not in pages or PRICE_ASIDE.search(text):
                continue
            offered = visible_prices([text])
            if not offered:
                continue
            if target not in shown:
                shown[target] = visible_prices(b["text"] for b in pages[target]["parser"].blocks if b["region"] != "chrome")
            if shown[target] and not set(offered) & set(shown[target]) and offered[0].split()[0] in {p.split()[0] for p in shown[target]}:
                note("PRICE_TEASER", url, f"“{text[:70]}” leads to {urlsplit(target).path}, which shows {', '.join(shown[target][:3])}")
                break


def markup_prices(blocks):
    """Prices a page states for its products in JSON-LD."""
    found, pending = set(), []
    for text in blocks:
        try:
            pending.append((json.loads(text), False))
        except (ValueError, RecursionError):
            continue
    while pending:
        node, product = pending.pop()
        if isinstance(node, list):
            pending += [(n, product) for n in node]
        elif isinstance(node, dict):
            kinds = node.get("@type", [])
            kinds = set(kinds if isinstance(kinds, list) else [kinds])
            if product and kinds & {"Offer", "AggregateOffer"}:
                for key in ("price", "lowPrice"):
                    try:
                        found.add(round(float(node[key]), 2))
                    except (KeyError, TypeError, ValueError):
                        pass
                continue  # Shipping costs and instalments below are other prices.
            # Similar products on the page are not its own offer.
            pending += [(v, product or bool(kinds & {"Product", "ProductGroup"})) for k, v in node.items()
                        if isinstance(v, (dict, list)) and k not in {"isRelatedTo", "isSimilarTo", "isAccessoryOrSparePartFor"}]
    return {price for price in found if price > 0}


def shows_price(text, price):
    """Whether the number stands in the text, in any common notation: 1,099.00, 1.099,00, 1 099 or 1099."""
    cents = round(price * 100)
    digits = {re.sub(r"\D", "", n) for n in re.findall(r"\d(?:[\d.,'’\u00a0\u202f]|\s(?=\d{3}\b))*", text)}
    return str(cents) in digits or cents % 100 == 0 and str(cents // 100) in digits


def folder_of(url):
    parts = [x for x in urlsplit(url).path.split("/") if x]
    return "/" + (parts[0] + "/" if len(parts) > 1 or parts and url.endswith("/") else "")


def run_audit(facts):
    """Reuse the technical checker. Its findings keep their own codes."""
    script = Path(__file__).with_name("seo_audit.py")
    result = subprocess.run([sys.executable, str(script), str(facts["audit_target"]), "--base-url", facts["base"], "--json", "--no-fail"],
                            capture_output=True, encoding="utf-8", errors="replace", timeout=TIME_LIMIT)
    try:
        report = json.loads(result.stdout)
    except ValueError:
        raise ValueError(f"The technical audit did not finish: {result.stderr[-200:]}") from None
    findings = report["findings"]
    return [f for f in findings if facts["kind"] == "build" or f["code"] not in NEEDS_ALL_FILES]


def review(target, base, gsc=None, limit=12):
    pages, resolve, facts = load_site(target, base)
    prepare(pages, resolve, facts)
    home = facts["home"]
    incoming, context, depth, rank = graph(pages, home)
    impressions = {}
    if gsc:
        dimension, table, _, _ = load_table(gsc, "page")
        for address, row in table.items():
            match = resolve(address, None, address)[1]
            if match:
                impressions[match] = impressions.get(match, 0) + row["impressions"]
    found = defaultdict(list)

    def note(code, url, detail):
        found[code].append((url, detail))

    audit = run_audit(facts)
    public = {u for u, p in pages.items() if p["public"]}
    for url, page in pages.items():
        if page["header_noindex"]:
            note("HTTP_NOINDEX", url, f"x-robots-tag: {page['entry']['headers']['x-robots-tag'][:80]}" + (", although the sitemap lists it" if url in facts.get("sitemap", ()) else ""))
    for address, status in facts["errors"].items():
        sources = [u for u, p in pages.items() for link in p["out"] if link["address"] == address]
        if sources:
            note("BROKEN_LINK", sources[0], f"→ {address} answers {status}" + (f", linked from {len(set(sources))} pages" if len(set(sources)) > 1 else "")
                 + (", listed in the sitemap" if address in facts.get("sitemap", ()) else ""))
        else:
            note("PAGE_ERROR", address, f"answers {status}" + (", listed in the sitemap" if address in facts.get("sitemap", ()) else ""))
    if facts.get("robots", {}).get("html_instead"):
        note("ROBOTS_IS_HTML", facts["base"] + "robots.txt", "returns an HTML page")
    shared = [u for u, p in pages.items() if p["shared_h1"]]
    if shared:
        note("SHARED_H1", shared[0], f"{len(shared)} pages share the heading “{pages[shared[0]]['h1'][:70]}”")
    groups = similar_pages(pages)
    alike = {u: i for i, group in enumerate(groups) for u in group["urls"]}
    for group in groups:
        differing = sorted(group["differing"])
        swapped = len(group["urls"]) >= 2 and 0 < len(differing) <= 6 * len(group["urls"])
        named = any(set(terms(pages[u]["h1"] + " " + pages[u]["title"])) & {stem(w) for w in differing} for u in group["urls"])
        code = "SWAPPED_NAMES" if swapped and named and not any(ARCHIVE.search(urlsplit(u).path) for u in group["urls"]) else "NEAR_DUPLICATE"
        for other in group["urls"][1:]:
            note(code, other, "same group as " + urlsplit(group["urls"][0]).path)
        note(code, group["urls"][0], f"{len(group['urls'])} pages share at least {group['size'] * 100:.0f}% of their text: "
             + ", ".join(urlsplit(u).path for u in group["urls"][:5]) + (f". Only these words differ: {', '.join(differing[:10])}" if swapped else ""))
    main_pages = [u for u in pages if u in public and not pages[u]["utility"]]
    owners, place = defaultdict(list), {u: i for i, u in enumerate(main_pages)}
    for u in main_pages:
        for t in set(pages[u]["topic"]):
            owners[t].append(u)
    for a in main_pages:
        shares = Counter(u for t in set(pages[a]["topic"]) for u in owners[t] if place[u] > place[a])
        for b in sorted((u for u, n in shares.items() if n >= 2), key=place.get):
            left, right = set(pages[a]["topic"]), set(pages[b]["topic"])
            if site_patterns.PAGE_NUMBER.search(a) or site_patterns.PAGE_NUMBER.search(b):
                continue  # Page 2 of a list has the topic of page 1 by design.
            if re.findall(r"\d+", pages[a]["h1"] or pages[a]["title"]) != re.findall(r"\d+", pages[b]["h1"] or pages[b]["title"]):
                continue  # Release 14.1 and 14.2, or part 1 and part 2, are a series.
            names = {pages[u]["h1"] or pages[u]["title"] for u in (a, b)}
            if len({name.casefold() for name in names}) == 2 and all(not re.search(r"\s", name) or name.isupper() for name in names):
                continue  # Two different products, packages or commands, even if one name contains the other.
            titles = [set(pages[u]["title_terms"]) for u in (a, b)]
            if all(titles) and len(titles[0] & titles[1]) < 0.5 * len(titles[0] | titles[1]):
                continue  # The heading repeats a slogan or a section name. The titles tell the pages apart.
            if translated(pages[a], pages[b]) or a in alike and alike[a] == alike.get(b) or len(left & right) < 2 or home in (a, b) or (
                    pages[a]["canonical"] and pages[a]["canonical"] == pages[b]["canonical"]):
                continue
            if len(left & right) / len(left | right) >= 0.75:
                note("SAME_TOPIC", a, f"“{pages[a]['title'][:60]}” and “{pages[b]['title'][:60]}” ({urlsplit(b).path})")
    for url in main_pages:
        page = pages[url]
        if url != home and home:
            if url not in depth and facts["complete"]:
                note("NO_LINK_PATH", url, "not reachable by links from the home page")
            elif depth.get(url, 0) > 3:
                note("DEEP_PAGE", url, f"{depth[url]} clicks from the home page")
            hub = len({link["target"] for link in page["out"] if link["content"] and link["target"]}) >= 3
            if url in depth and not hub and not context[url] and len(main_pages) >= 4 and facts["complete"]:
                note("NO_CONTEXT_LINK", url, f"{len(incoming[url])} page{'s link' if len(incoming[url]) != 1 else ' links'} here, none from {'their' if len(incoming[url]) != 1 else 'its'} content")
    for url in pages:
        page = pages[url]
        moved = [link for link in page["out"] if link["moved"] and not UTILITY.search(urlsplit(link["address"]).path.replace("_", "-"))]
        if moved:
            note("LINK_TO_REDIRECT", url, f"“{moved[0]['text'][:50] or moved[0]['href'][:50]}” ends at {moved[0]['address']}")
        if page["public"] and page["parser"].blocks:
            check_page(page, home, note)
    teaser_prices({u: pages[u] for u in public if u in pages}, note)
    contact_links(pages, note)
    import site_checks  # It uses claim_check.py, which itself reads pages with this module.
    site_checks.run(pages, resolve, facts, incoming, alike, dict(terms=terms, stem=stem, translated=translated, utility=UTILITY, archive=ARCHIVE), note)

    def works(page, link):
        address, target, _ = resolve(page["url"], page["parser"].base, link["href"])
        return address and (target or link["external"] or (facts["kind"] == "crawl" and address not in facts["errors"]))
    if len(pages) >= 3 and not any(works(p, link) and IDENTITY.search(unquote(link["href"]).replace("_", "-") + " " + link["text"])
                                   for p in pages.values() for link in p["parser"].links):
        note("NO_IDENTITY", home or facts["base"], "no working link to an about, contact or imprint page")

    strength = {u: i for i, u in enumerate(sorted(pages, key=lambda u: (-impressions.get(u, 0), -rank[u], u)))}
    plan = []
    grouped, sizes, by_file = defaultdict(list), Counter(), {p["local"]: u for u, p in pages.items() if p["local"]}
    for f in audit:
        if f["code"] not in SAID_ELSEWHERE and f["severity"] != "SKIP":
            names = f["file"].split(", ") if f["code"].startswith(("DUPLICATE_", "CANONICAL_SHARED")) else [f["file"]]
            names = [name for name in names if name not in facts["fallback"]]
            grouped[f["code"]] += [(by_file.get(name, name), f["message"][:200]) for name in names]
            total = re.search(r"across (\d+) files|^(\d+) pages", f["message"]) if len(names) > 1 else None
            sizes[f["code"]] += int(total[1] or total[2]) if total else 0
    for code, items in grouped.items():
        # A deliberate noindex is normal, so ask before calling it a defect.
        if not items:
            continue
        plan.append(dict(stage=1 if code in AUDIT_FIRST else 2 if code in AUDIT_TOPIC else 6, code=code, pages=sizes[code] or len({u for u, _ in items}), evidence="Google",
                         action=AUDIT_ACTIONS.get(code, "Read the note and correct the element it names."), retest="Repeat the audit.",
                         examples=[dict(page=u, detail=d) for u, d in items[:8]], where=[u for u, _ in items]))
    for code, items in found.items():
        stage, evidence, action, retest = RULES[code]
        items.sort(key=lambda item: strength.get(item[0], len(strength)))
        plan.append(dict(stage=stage, code=code, pages=len({u for u, _ in items}), evidence=evidence, action=action, retest=retest,
                         examples=[dict(page=u, detail=d) for u, d in items[:30 if code.startswith("TEMPLATE_") or code.endswith("_DIFFERS") else 8]], where=[u for u, _ in items]))
        if impressions:
            plan[-1]["impressions"] = sum(impressions.get(u, 0) for u in {u for u, _ in items})
    for item in plan:
        item["priority"] = "high" if item["code"] in URGENT else "low" if item["code"] in SMALL else "medium"
    order = {"high": 0, "medium": 1, "low": 2}
    plan.sort(key=lambda p: (p["stage"], order[p["priority"]], -p.get("impressions", 0), -p["pages"], p["code"]))
    ordered = sorted(pages, key=lambda u: strength[u])
    links = suggest_links(pages, home, context, rank, limit)
    overview = [dict(page=u, title=pages[u]["title"], topic=" ".join(pages[u]["topic"]), words=len(pages[u]["tokens"]),
                     clicks_from_home=depth.get(u), linked_from=len(incoming[u]), linked_from_content=len(context[u]),
                     internal_rank=round(rank[u] * len(pages), 2), indexable=pages[u]["public"],
                     **({"impressions": impressions[u]} if u in impressions else {})) for u in ordered]
    scope = dict(base_url=facts["base"], source=facts["kind"], pages=len(pages), indexable=len(public), complete=facts["complete"],
                 folders=dict(Counter(map(folder_of, pages)).most_common()) if len({folder_of(u) for u in pages}) > 1 else {})
    for key in ("known_but_not_fetched", "stopped"):
        if facts.get(key):
            scope[key] = facts[key]
    if facts["fallback"]:
        scope["error_pages_left_out"] = facts["fallback"]
    if not home:
        scope["note"] = "No home page in this copy, so click depth is unknown."
    if gsc:
        scope["pages_with_impressions"] = len(impressions)
    return dict(scope=scope, plan=plan, link_suggestions=links, pages=overview)


def compare(old, new):
    """Which findings went away, stayed or appeared, counted by page and code."""
    def keys(report):
        return {(str(item["code"]), place) for item in report["plan"] for place in map(str, item["where"])}, {str(p["page"]) for p in report["pages"]}
    try:
        (before, pages_before), address = keys(old), old["scope"]["base_url"]
    except (TypeError, KeyError, AttributeError):
        raise ValueError("The file for --compare is no review saved with --save.") from None
    if address != new["scope"]["base_url"]:
        raise ValueError("The earlier review belongs to another site.")
    after, pages_after = keys(new)
    gone_pages = pages_before - pages_after

    def tally(items):
        return dict(sorted(Counter(code for code, _ in items).items()))
    dropped = {item for item in before - after if item[1] in gone_pages}
    return dict(before=len(before), after=len(after), resolved=tally(before - after - dropped), page_removed=tally(dropped),
                remaining=tally(before & after), new=tally(after - before), pages_no_longer_in_copy=sorted(gone_pages))


def show(result):
    scope = result["scope"]
    print(f"Site review of {scope['base_url']}: {scope['pages']} pages, {scope['indexable']} without noindex, "
          f"{'complete copy' if scope['complete'] else 'PARTIAL copy, so missing pages prove nothing'}")
    if "comparison" in result:
        c = result["comparison"]
        print(f"\nCompared with the earlier review: {c['before']} findings before, {c['after']} now")
        for key in ("resolved", "page_removed", "remaining", "new"):
            print(f"  {key.replace('_', ' ')}: " + (", ".join(f"{k} {v}" for k, v in c[key].items()) or "none"))
    first = [item for item in result["plan"] if item["priority"] == "high"]
    if first:
        print("\nLOOK HERE FIRST")
        for item in first[:12]:
            print(f"  {item['code']}: {item['examples'][0]['page']}: {item['examples'][0]['detail'][:150]}" + (f" (and {item['pages'] - 1} more)" if item["pages"] > 1 else ""))
    stage = None
    for item in result["plan"]:
        if item["stage"] != stage:
            stage = item["stage"]
            print(f"\n{stage}. {STAGES[stage].upper()}")
        seen = f", {item['impressions']} impressions" if "impressions" in item else ""
        print(f"  [{item['code']}] {item['priority']}, {item['pages']} page{'s' if item['pages'] != 1 else ''}{seen}. {item['action']} ({item['evidence']})")
        if item["pages"] >= 5 and scope["folders"]:
            counted = Counter(folder_of(u) for u in set(item["where"]))
            print("      Where: " + ", ".join(f"{place} {n} of {scope['folders'].get(place, n)}" for place, n in counted.most_common(3)))
        same = len({example["detail"] for example in item["examples"]}) == 1  # One mistake in a template needs one example.
        shown = item["examples"][:1 if same else 30 if item["code"].startswith("TEMPLATE_") or item["code"].endswith("_DIFFERS") else 8 if item["priority"] == "high" else 5]
        for example in shown:
            print(f"      {example['page']}: {example['detail']}")
        rest = [u for u in dict.fromkeys(item["where"]) if u not in {e["page"] for e in shown}]
        if rest:
            print("      Also: " + ", ".join(urlsplit(u).path or u for u in rest[:12]) + (f" and {len(rest) - 12} more, see --json" if len(rest) > 12 else ""))
    if result["link_suggestions"]:
        print("\nLINKS TO ADD, the words are already in the text")
        for s in result["link_suggestions"]:
            print(f"  {s['source']}\n      “{s['words']}” → {s['target']}\n      in: {s['sentence']}")
    print("\nE1 to E6 are explained in references/evidence.md. Every line is a lead to verify on the page, not a verdict.")


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8" if "--json" in sys.argv else stream.encoding, errors="backslashreplace")
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("target", type=Path, help="Folder made by site_crawl.py, or a static build with --base-url")
    cli.add_argument("--base-url", type=deployment_url)
    cli.add_argument("--gsc", type=Path, help="Search Console pages export. Orders the plan by impressions")
    cli.add_argument("--links", type=int, default=12, help="Most link suggestions to print, default 12")
    cli.add_argument("--save", type=Path, help="Write the full JSON here for a later --compare")
    cli.add_argument("--compare", type=Path, help="Earlier review JSON of the same site")
    cli.add_argument("--json", action="store_true")
    args = cli.parse_args()
    if not args.target.is_dir():
        cli.error("Choose a folder: a site_crawl.py copy or a static build")
    try:
        result = review(args.target, args.base_url, args.gsc, max(0, args.links))
        if args.compare:
            result["comparison"] = compare(json.loads(args.compare.read_text(encoding="utf-8")), result)
        if args.save:
            args.save.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    except (OSError, ValueError, csv.Error, RuntimeError, zipfile.BadZipFile, EOFError, zlib.error,
            subprocess.TimeoutExpired) as error:
        print(f"Review not completed: {error}", file=sys.stderr)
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
