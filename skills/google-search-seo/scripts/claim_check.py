#!/usr/bin/env python3
"""Nothing invented. Compare every checkable claim in new pages or drafts with the sources it should come from.

A price, number, date, rating, quote, seal, promise or name that no source contains is reported, together with
the closest passage the sources do contain. Runs offline and changes nothing.

Usage:
    python3 scripts/claim_check.py NEW_PAGES --source OLD_PAGES [--facts facts.md] [--source interview.txt]
    python3 scripts/claim_check.py draft.md --source OLD_PAGES --facts facts.md --draft
    python3 scripts/claim_check.py NEW_PAGES --source OLD_PAGES --facts facts.md --proof proof.html

NEW_PAGES and sources are folders or files: HTML, Markdown, text, CSV or JSON. The facts file is a Markdown table
with the columns Fact, From and Date. A row without an origin is refused.

Exit codes: 0 every claim has a source, 1 unproven claims or open gaps, 2 not completed.
"""
import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
from functools import lru_cache
from html import escape
import json
import os
from pathlib import Path
import re
import signal
import sys
from textwrap import shorten

from seo_audit import SKIP_DIRS
from site_review import STOP, PageParser, stem, tidy, words

MOST_FILES, MOST_BYTES = 50_000, 20_000_000
TEXT_FILES, PAGE_FILES = {".md", ".txt", ".csv", ".json"}, {".html", ".htm"}

# code: (counts as unproven, what it is, what to do)
KINDS = {
    "RATING": (True, "Rating or number of reviews", "Remove it, or take it from the place where the reviews can be read. Google forbids fake reviews in markup."),
    "QUOTE": (True, "Quoted words", "Remove the quote, or add who said it and where to the facts file."),
    "SEAL": (True, "Certificate, award, licence or membership", "Remove it, or ask the owner for the document."),
    "STUDY": (True, "Appeal to a study or to experts without a link", "Link the study, or say it as your own experience."),
    "PROMISE": (True, "Promise with legal weight", "Ask the owner whether this really holds for every customer."),
    "PRICE": (True, "Price or amount of money", "Ask the owner, or leave a marked gap such as [confirm price]."),
    "NUMBER": (True, "Number", "Ask for the fact, or write the sentence without a number."),
    "DATE": (True, "Date", "Ask for the date, or leave it out."),
    "TIME": (True, "Time of day", "Compare with the real opening or service hours."),
    "CONTACT": (True, "Phone number or e-mail address", "Copy it from the present site or ask the owner."),
    "PERSON": (True, "Named author or person", "Name only people who exist and agreed."),
    "FRESHENED": (True, "Newer date on a page whose text did not change", "Set back the date, or improve the page first."),
    "GAP": (True, "Open gap or placeholder text", "Fill it with a confirmed fact, or remove the sentence."),
    "MOVED": (False, "Known value in another context", "Check that the source says it about the same thing."),
    "SUPERLATIVE": (False, "Superlative or claim to be first", "Prove it on the page, or say what is actually different."),
    "STATEMENT": (False, "New statement about the business", "Make sure the owner said so. Tone and general advice can stay."),
    "FACT_LOST": (False, "Fact of the old pages that is gone", "Confirm that visitors no longer need it."),
}

SYMBOLS = {"€": "EUR", "$": "USD", "£": "GBP", "eur": "EUR", "euro": "EUR", "euros": "EUR", "usd": "USD", "dollar": "USD", "dollars": "USD",
           "gbp": "GBP", "pound": "GBP", "pounds": "GBP", "pfund": "GBP", "chf": "CHF", "franken": "CHF", "pence": "PENCE", "cent": "CENT", "cents": "CENT"}
SCALE = {"k": 1e3, "thousand": 1e3, "tausend": 1e3, "tsd": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "millions": 1e6, "millionen": 1e6, "mio": 1e6,
         "bn": 1e9, "billion": 1e9, "billions": 1e9, "milliarde": 1e9, "milliarden": 1e9, "mrd": 1e9}
# word: (family, factor), so that 48 hours and two days are the same claim.
UNITS = {}
for family, factor, names in (
        ("time", 1 / 60, "sec secs second seconds sek sekunde sekunden"), ("time", 1, "min mins minute minutes minuten"),
        ("time", 60, "h hr hrs hour hours std stunde stunden"), ("time", 1440, "day days tag tage tagen werktag werktags werktage werktagen arbeitstag arbeitstage arbeitstagen"), ("time", 10080, "week weeks woche wochen"),
        ("months", 1, "month months monat monate monaten"), ("months", 12, "year years yr yrs jahr jahre jahren"),
        ("months", 120, "decade decades jahrzehnt jahrzehnte jahrzehnten"), ("months", 1200, "century centuries jahrhundert jahrhunderte jahrhunderten"),
        ("length", 0.001, "mm millimeter millimetre millimetres"), ("length", 0.01, "cm centimeter centimetre centimetres zentimeter"),
        ("length", 1, "metre metres meter meters"), ("length", 1000, "km kilometer kilometers kilometre kilometres"), ("miles", 1, "mile miles meile meilen"),
        ("weight", 0.001, "mg"), ("weight", 1, "g gram grams gramm"), ("weight", 1000, "kg kilo kilos kilogram kilograms kilogramm"),
        ("weight", 1e6, "tonne tonnes tonnen"), ("volume", 0.001, "ml"), ("volume", 1, "l litre litres liter liters"),
        ("area", 1, "m² qm sqm quadratmeter"), ("area", 10000, "hektar hectare hectares ha"), ("percent", 1, "% percent prozent")):
    UNITS.update(dict.fromkeys(names.split(), (family, factor)))
UNITS.update(dict.fromkeys(("square metres", "square meters", "square metre", "square meter", "sq m"), ("area", 1)))
UNITS.update(dict.fromkeys(("square feet", "square foot", "sq ft"), ("feet", 1)))
# Words between number and unit that do not change the amount: 2,000 running hours.
BETWEEN = r"(?:(?:full|whole|working|business|running|operating|service|calendar|consecutive|more|volle|ganze|gute|weitere)\s)?"
SMALL = {w: n for n, pair in enumerate("one ein|two zwei|three drei|four vier|five fünf|six sechs|seven sieben|eight acht|nine neun|ten zehn|eleven elf|twelve zwölf".split("|"), 1)
         for w in pair.split()}
SMALL.update(eine=1, einer=1, einem=1, einen=1, eines=1)
ONE = {"one", "a", "an", *(w for w in SMALL if w.startswith("ein"))}
SMALL.update({w: n for n, pair in enumerate("thirteen dreizehn|fourteen vierzehn|fifteen fünfzehn|sixteen sechzehn|seventeen siebzehn|eighteen achtzehn|nineteen neunzehn".split("|"), 13) for w in pair.split()})
TENS = {w: n * 10 for n, pair in enumerate("twenty zwanzig|thirty dreißig dreissig|forty vierzig|fifty fünfzig|sixty sechzig|seventy siebzig|eighty achtzig|ninety neunzig".split("|"), 2) for w in pair.split()}
POWERS = {"dozen": 12, "dozens": 12, "dutzend": 12, "dutzende": 12, "dutzenden": 12, "hundred": 100, "hundreds": 100, "hundert": 100, "hunderte": 100, "hunderten": 100,
          "thousand": 1000, "thousands": 1000, "tausend": 1000, "tausende": 1000, "tausenden": 1000, "million": 1e6, "millions": 1e6, "millionen": 1e6}
MONTHS = {w: n for n, group in enumerate("""january jan januar|february feb februar|march mar märz|april apr|may mai|june jun juni|july jul juli|
august aug|september sep sept|october oct oktober okt|november nov|december dec dezember dez""".replace("\n", "").split("|"), 1) for w in group.split()}

NUM = r"(?:\d{1,3}(?:[ \u00a0\u202f'’]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)*)(?!\d)"
MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
MONEY_WORD = "|".join(sorted((w for w in SYMBOLS if w.isalpha()), key=len, reverse=True))
SCALE_WORD = "|".join(sorted((w for w in SCALE if len(w) > 1), key=len, reverse=True))
SMALL_WORD = "|".join(sorted(SMALL, key=len, reverse=True))
TENS_WORD, POWER_WORD = "|".join(TENS), "|".join(sorted(POWERS, key=len, reverse=True))
# Numbers in words: twelve, thirty-five, fünfunddreißig, two hundred, thousands.
IN_WORDS = rf"(?:(?:(?:(?:{TENS_WORD})(?:[- ](?:{SMALL_WORD}))?|(?:(?:{SMALL_WORD})und)?(?:{TENS_WORD})|{SMALL_WORD}|a)[ -]?)?(?:{POWER_WORD})|(?:{TENS_WORD})[- ](?:{SMALL_WORD})|(?:(?:{SMALL_WORD})und)?(?:{TENS_WORD})|{SMALL_WORD})"
UNIT_WORD = "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True))

MAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
ADDRESS = re.compile(r"(?:https?://|www\.)\S+")
DATE = re.compile(rf"\b(?P<y1>(?:19|20)\d\d)-(?P<m1>\d\d)-(?P<d1>\d\d)\b|(?<![\d.])(?P<a>\d{{1,2}})(?P<sep>[./])(?P<b>\d{{1,2}})(?P=sep)(?P<y2>(?:19|20)\d\d)\b|"
                  rf"\b(?P<d3>\d{{1,2}})(?:\.|st|nd|rd|th)?\s+(?:of\s+)?(?P<m3>{MONTH})\b\.?(?:,?\s+(?P<y3>(?:19|20)\d\d)\b)?|"
                  rf"\b(?P<m4>{MONTH})\.?\s+(?P<d4>\d{{1,2}})(?:st|nd|rd|th)?\b(?!\s*[.,:]?\d)(?:,?\s+(?P<y4>(?:19|20)\d\d)\b)?|"
                  rf"\b(?P<m5>{MONTH})\.?\s+(?P<y5>(?:19|20)\d\d)\b", re.I)
CLOCK = re.compile(r"\b(?P<h>[01]?\d|2[0-4])(?:[:.](?P<m>[0-5]\d))?\s?(?P<half>am|pm|a\.m\.|p\.m\.|uhr)(?!\w)|(?<![\d:])(?P<h2>[01]?\d|2[0-4]):(?P<m2>[0-5]\d)\b(?!:)", re.I)
HOURS = re.compile(r"(?<![\d:.,€$£])\b(?P<a>\d{1,2})(?P<rest>\s?(?:-|–|—|to|bis)\s?\d{1,2}(?:[:.]\d\d)?\s?(?P<half>am|pm|uhr)\b)", re.I)
RATING = re.compile(rf"(?P<score>\b[0-5](?:[.,]\d)?)\s?(?:/|out of|von|of)\s?(?P<top>5|10)\b(?:\s(?:stars?|sternen?|punkten?))?|(?P<stars>\b[0-5](?:[.,]\d)?)[ -]?(?:stars?\b|sterne?n?\b|★)|"
                    rf"(?P<count>{NUM})\+?\s(?:[\w-]+\s){{0,2}}?(?:reviews?|ratings?|testimonials?|bewertungen|rezensionen|kundenstimmen)\b|(?P<drawn>★[★☆½]*)", re.I)
PRICE = re.compile(rf"(?P<s1>[€$£])\s?(?P<n1>{NUM})(?:\s?(?P<x1>k|m|bn|{SCALE_WORD})\b)?|\b(?P<n2>{NUM})(?:\s?(?P<x2>k|{SCALE_WORD})\.?)?\s?(?:(?P<s2>[€$£])|(?P<w2>{MONEY_WORD})\b)|"
                   rf"\b(?P<w3>eur|usd|gbp|chf)\s?(?P<n3>{NUM})", re.I)
PHONE = re.compile(r"(?<![\w.,/-])(?:\+|00|\(?0)[\d(][\d\s()/.\-\u2013]{5,}\d(?![\w])")
STANDARD = re.compile(r"\b(?:ISO|DIN|EN|IEC|SOC|PCI|ANSI|ASTM|BS)(?:[ /-](?:ISO|EN|IEC|DSS))*[ -]?\d+(?:[-:]\d+)*\b")
QUANTITY = re.compile(rf"(?<![\w.,-])(?P<n>{NUM})(?:\s?(?P<x>{SCALE_WORD})\b)?(?P<plus>\s?\+)?(?:[ \u00a0-]?{BETWEEN}(?P<u>{UNIT_WORD})(?![\w²])|\s(?P<w>[^\W\d_][\w-]*)|(?![\w]))", re.I)
RANGE = re.compile(rf"(?<![\w.,-])(?P<n>{NUM})\s?(?:-|–|—|to|bis|or|oder|(?P<pair>and|und))\s?(?P<rest>{NUM}\s?-?{BETWEEN}(?P<u>{UNIT_WORD})(?![\w²]))", re.I)
MONEY_RANGE = re.compile(rf"(?P<s>[€$£])\s?(?P<n>{NUM})\s?(?:-|–|—|to|bis)\s?(?P<rest>{NUM})(?!\s?[€$£%\w])|(?P<n2>{NUM})\s?(?:-|–|—|to|bis|(?P<pair>and|und))\s?(?P<rest2>{NUM}\s?(?P<w>[€$£]|(?:{MONEY_WORD})\b))", re.I)
YEAR = re.compile(r"\b(?:since|established|founded|est\.?|year|seit|gegründet|im jahre?)\s(?:in\s)?$", re.I)
PAIR = re.compile(r"\b(?:between|zwischen)\s$", re.I)
FREE = re.compile(r"\b(?:(?<!-)free(?! (?:from|of) (?!charge))|complimentary|no (?:extra )?charge|gratis\w*|kostenlos\w*|kostenfrei\w*)\b", re.I)
SPELLED = re.compile(rf"(?<![\w-])(?P<limit>(?:within|in under|in less than|innerhalb|binnen)\s(?:von\s)?)?(?P<n>{IN_WORDS}|an?)[ -]{BETWEEN}(?P<u>{UNIT_WORD})(?![\w²])", re.I)
MANY = re.compile(rf"(?<![\w-])(?P<about>(?:more than|nearly|almost|mehr als|fast|knapp)\s)?(?P<n>{IN_WORDS})(?P<of>\s(?:of|von))?\s(?=[^\W\d_])", re.I)
# A share is a percentage in other words, so “half” proves “50%”.
PARTS = {"half": 50, "hälfte": 50, "third": 100 / 3, "drittel": 100 / 3, "quarter": 25, "viertel": 25, "fifth": 20, "fünftel": 20, "zweite": 50, "dritte": 100 / 3, "vierte": 25, "fünfte": 20, "zehnte": 10}
SHARE = re.compile(rf"\b(?:(?P<a>{SMALL_WORD}|\d{{1,3}})\s(?:out of|von|in|of)\s(?:every\s|all\s)?(?P<b>{SMALL_WORD}|hundred|\d{{1,3}})\b(?!\s?(?:[.,]\d|{UNIT_WORD})\b)|"
                   rf"by (?:(?P<c>an?|one|two|three)[ -])?(?P<p1>half|thirds?|quarters?|fifths?)\b|(?P<d>an?|one|two|three)[ -](?P<p2>thirds?|quarters?|fifths?)(?=\s(?:of|less|more|fewer|lower|higher|cheaper|faster)\b)|(?<!first )(?<!second )(?<!last )(?<!other )(?P<p3>half)(?=\sof\s(?:all|our)\b)|(?P<g>{SMALL_WORD}|\d{{1,2}})(?=\sof\sour\b)|"
                   rf"(?P<e>ein|zwei|drei|vier)\s(?P<p4>drittel|viertel|fünftel)n?(?=\s(?:der|des|aller|ihrer|unserer|weniger|mehr|günstiger|schneller))|(?P<p5>hälfte)(?=\s(?:der|des|aller|unserer|weniger))|um die (?P<p6>hälfte)|jede[rsn]? (?P<p7>zweite|dritte|vierte|fünfte|zehnte)(?=[rsn]?\s[A-ZÄÖÜ]))", re.I)
# Few of these are a fact only if the business speaks about itself: “our two technicians”, not “ask two technicians”.
MULTIPLE = re.compile(rf"\b(?:(?P<twice>twice|doppelt|double)|(?P<n>{SMALL_WORD}|\d+)[ -]?(?:times|mal))\s(?=(?:as|so|the|die|der|das|more|faster|mehr|schneller|cheaper|longer|länger)\b)", re.I)
VAGUE = re.compile(r"\b(?:on average|a typical \w+ (?:saves?|gets?|sees?|loses?)|(?:most|almost all|nearly all) (?:of our )?(?:customers|clients|patients|guests|users|students|people)|(?:im (?:schnitt|durchschnitt)|durchschnittlich)|(?:die meisten|fast alle) (?:unserer )?(?:kunden|patienten|gäste|nutzer|schüler|teilnehmer)|in a row|in folge)\b", re.I)
RATHER = re.compile(r"\bless than an? (?:morning|afternoon|hour|day|week|month)\b|\bweniger als eine?[mnr]? (?:vormittag|stunde|tag|woche|monat)\b", re.I)
OWN = re.compile(r"\b(?:we|our|team|staff|wir|unser\w*|has|employs?|beschäftig\w+|besteht aus|consists? of)\b", re.I)
SELF = re.compile(r"\b(?:we|our|ours|(?-i:us)|wir|uns|unser\w*)\b", re.I)
POLITE = re.compile(r"\b(?:looks? forward|happy to|glad to|freu(?:t|en) (?:sich|uns)|gern(?:e)?)\b", re.I)
COUNTED = re.compile(r"""\s*(?:[\w-]+\s){0,2}?(?:employees|staff|technicians|engineers|experts|specialists|dentists|doctors|lawyers|consultants|designers|developers|trainers|teachers|drivers|colleagues|members|customers|clients|guests|patients|families|
|locations|branches|offices|shops|stores|showrooms|warehouses|clinics|restaurants|hotels|countries|cities|rooms|apartments|seats|beds|vans|vehicles|trucks|awards|prizes|patents|
|mitarbeiter\w*|techniker\w*|monteure?n?|fachkräfte\w*|experten|spezialisten|ärzte\w*|anwälte\w*|berater\w*|kolleg\w+|mitglieder\w*|kunden|kundinnen|gästen?|patienten|familien|standorten?|filialen|büros|geschäfte\w*|werkstätten|ländern?|städten?|zimmern?|wohnungen|sitzplätzen?|betten|fahrzeugen?|auszeichnungen|patenten?)\b""".replace("\n|", ""), re.I)
WORDED = re.compile(rf"\b(?:{SMALL_WORD}|{TENS_WORD}|{POWER_WORD}|an?|twice|double|doppelt|eine?[mnr]?|half|thirds?|quarters?|hälfte|jede[rsn]?)\b|(?:{TENS_WORD}|{POWER_WORD})\b|\b\d+ (?:out of|von|in|of) ", re.I)
CAPITAL = r"[A-ZÄÖÜ][\w&’'.-]*[\w&]"
NAMED = re.compile(rf"\b(?:(?:Frau|Herrn?|Mrs?\.?|Ms\.?|Professor|Prof\.?|Dr\.?)\s(?:(?:Dr|Prof|med|dent|jur|Ing|rer|nat)\.\s?)*|(?i:founded by|led by|run by|gegründet von|geleitet von|geführt von|our (?:founder|owner|CEO|head chef|chef|director|manager)|"
                   rf"unsere? (?:Inhaber(?:in)?|Geschäftsführer(?:in)?|Gründer(?:in)?|Chefköchin|Chefkoch|Trainer(?:in)?|Lehrer(?:in)?|Meister(?:in)?|Techniker(?:in)?))\s(?:(?:Dr|Prof)\.?\s)?)(?P<name>{CAPITAL}(?:\s{CAPITAL}){{0,2}})|\b(?P<name2>{CAPITAL}\s{CAPITAL})\s(?:founded|started|runs|leads|owns|gründete|leitet|führt)\b")
# “As seen in Forbes” needs a source for Forbes, not only for “as seen in”.
BACKED = re.compile(rf"\b(?i:trusted by|used by|chosen by|backed by|as seen (?:on|in)|featured (?:on|in|by)|members? of the|partners? of|bekannt aus|partner von|mitglied (?:im|in der|der|bei|von))\s(?:[a-zäöüß]+\s){{0,5}}?(?P<names>{CAPITAL}(?:(?:,\s(?:and\s|und\s)?|\s(?:and|und|&)\s(?:(?:on|in|dem|der|the)\s)?|\s(?:for\s|of\s(?:the\s)?)?){CAPITAL}|\s\d+\b)*)")
QUESTION = re.compile(r"\?\W*$|^(?:(?:\w+ )?(?:good )?(?:reasons|tips|ways|gründe|tipps|wege)|compare|check|read|ask|look|choose|prefer|avoid|how|what|which|when|why|if|so prüfen|so erkennen|wie|was|welche\w*|wann|warum|wenn|ob|achten|write|call|contact|visit|feel free|schreiben|rufen|besuchen|fragen|vergleichen|prüfen|lesen|vermeiden)\b(?!.*\b(?:we|our|wir|unser\w*)\b)", re.I)

SEAL = re.compile(r"""\b(?:(?:iso|tüv|dekra)[- ]?(?:geprüft|zertifiziert|certified|approved)|certified|certifications?|accredited|accreditation|award[- ]winning|awards?\b(?=.{0,40}\b(?:won|winner|received|for|20\d\d))|
|(?:won|winner of)\s(?:the|an?)\s[\w\s-]{0,40}awards?|gold medal|licensed and insured|fully (?:licensed|insured|qualified)|(?:licensed|insured|bonded)\b|gas safe|trust ?pilot|official (?:[\w-]+\s){0,2}?(?:partner|dealer|supplier)|voted (?:the )?(?:best|number one|no\.? ?1|\w+ of the year)|trusted by|featured (?:on|in|by)(?=\s(?:the\s)?[A-Z])|
|won (?:the |an? )?(?:gold|silver|bronze|first|second|third|prize|title)|registered with|regulated by|protected by|backed by|used by|chosen by|\w+[- ]trained(?=\W*$)|(?:five|four|three|5|4)-star \w+|authori[sz]ed (?:dealer|partner|reseller)|members? of the\s[A-Z]\w+|as seen (?:on|in)|recommended by|approved by|tested by|clinically (?:proven|tested)|
|zertifizierte?[rnms]?|zertifikate?|zertifizierung|akkreditiert\w*|preisgekrönt\w*|ausgezeichnet(?:e[rnms]?)?\s(?:mit|als|vom|von|durch)|testsieger|meisterbetrieb|innungs\w+|tüv|dekra|gütesiegel|prüfsiegel|
|offizielle[rn]? (?:[\w-]+[ -])?(?:partner|händler)|fair[- ]?trade|bio[- ]zertifiziert\w*|autorisierter (?:partner|händler)|mitglied (?:im|in der|der|bei)|bekannt aus|empfohlen von|von \w+ empfohlen|(?:deutscher?|europa|welt|vize|landes)[ -]?(?:vize)?meister(?:in)?|goldmedaille|(?:staatlich |kassen|krankenkassen )?anerkannt|registriert bei|geprüft von|genutzt von|klinisch getestet|dermatologisch getestet)\b""".replace("|\n|", "|"), re.I)
PROMISE = re.compile(r"""\b(?:guarantee[ds]?|warrant(?:y|ies)|money[- ]back|full refund|no obligation|risk[- ]free|24/7|24 hours a day|around the clock|same[- ]day|next[- ]day|
|free (?:delivery|shipping|quotes?|quotations?|consultations?|returns?|estimates?|trials?|parking|installation|support|cancellation)|free of charge|no hidden (?:costs|fees|charges)|within (?:minutes|seconds|hours)|(?:co2|carbon|climate)[- ]neutral|zero[- ]emission|made in (?!china\b)(?=[A-Z])\w+|hand[- ]?made|wheelchair[- ]accessible|step[- ]free|bpa[- ]free|cruelty[- ]free|non[- ]toxic|hypoallergenic|fixed price|cancel any ?time|(?:renewable|green) (?:energy|electricity)|forged by hand|made by hand|by hand in|never (?:missed|failed|lost|had)|(?:german|european|uk) servers|
|garantie[nr]?t?|gewährleistung|geld[- ]zurück\w*|kostenlos\w*|kostenfrei\w*|gratis\w*|unverbindlich\w*|risikofrei|rund um die uhr|noch am (?:selben|gleichen) tag|festpreis\w*|ohne (?:tierversuche|nachzahlung|versteckte kosten)|innerhalb eines tages|(?:deutschen|europäischen) servern|\w+ gehminuten|innerhalb (?:von |weniger )?(?:minuten|sekunden|stunden)|(?:co2|klima)-?neutral\w*|co2-?frei\w*|noch nie|ökostrom|emissionsfrei\w*|hergestellt in|handgefertigt\w*|barrierefrei\w*|allergikergeeignet\w*|versandkostenfrei|keine versteckten kosten)\b""".replace("|\n|", "|"), re.I)
STUDY = re.compile(r"""\b(?:(?:recent |new |many |several )?(?:studies|research|surveys?|experts?|scientists?|doctors?|data)\s(?:has |have |clearly |also )?(?:shows?|shown|prove[sn]?|suggests?|found|finds?|confirms?|agree|say|recommend)|
|scientifically (?:proven|backed)|proven by (?:science|studies)|wissenschaftlich (?:belegt|bewiesen|erwiesen|bestätigt|geprüft)\w*|erwiesenermaßen|nachweislich\w*|
|according to (?:an? |the |recent |new )*(?:study|studies|survey|research|experts?|report)|(?:studien|untersuchungen|umfragen|experten|forscher|ärzte|wissenschaftler)\s(?:zeigen|belegen|beweisen|bestätigen|empfehlen|sagen|sind sich einig)|
|(?:laut|nach) (?:einer |aktuellen |neuen |neuesten |der )*(?:studien?|umfragen?|untersuchung|experten))\b""".replace("|\n|", "|"), re.I)
SUPERLATIVE = re.compile(r"""\b(?:(?:the|our|your|uk's|world's|city's)\s(?:best(?!\s(?:time|way|moment|place|season|method|approach|practices?|results?)\b)|cheapest|fastest|largest|biggest|leading|most\s(?:trusted|popular|reliable|experienced|advanced))|no\.?\s?1|number one|#1|market leader|unbeatable|unmatched|(?:nobody|no one|no other)\b(?=.*\b(?:\w+er|as)\b)|
|best (?:prices?|quality|service)|lowest prices?|(?:der|die|das|den|dem|unsere?|ihre?)\s(?:beste[rnms]?(?!\s(?:zeit|zeitpunkt|weg|moment|fall|methode|jahreszeit|ergebnisse?)\b)|günstigste[rnms]?|schnellste[rnms]?|größte[rnms]?|führende[rnms]?|modernste[rnms]?)|nr\.?\s?1|nummer (?:1|eins)|marktführer|unschlagbar\w*|(?:niemand|kein\w* (?:betrieb|anbieter|unternehmen|andere\w*|firma))\b(?=.*\b\w+er\b)|beste (?:preise|qualität|leistung)|
|bestpreis\w*|einzige[rnms]?\sanbieter)(?!\w)""".replace("|\n|", "|"), re.I)
GAP = re.compile(r"""\[(?:(?:confirm|insert|add|your|ask|check|bitte|noch|hier|enter)\s[^\]]{1,80}|(?:tbd|todo|price|preis|datum|zahl|angabe|ergänzen|fehlt|confirm|company name|city)\b[^\]]{0,80})\](?!\()|lorem ipsum|(?-i:\b(?:TODO|FIXME)\b(?!\s(?:list|items?|comments?)\b)|\bTB[DC]\b|(?<![\\\w])XX+(?!\w))|
|\b(?:max|erika) mustermann\b|\bmusterfirma\b|\bmusterstra(?:ß|ss)e\b|\byour (?:company|business|city) name\b|\bjohn doe\b|\bjane doe\b""".replace("|\n|", "|"), re.I)
QUOTED = re.compile(r"“([^“”]{20,600})”|„([^„“”]{20,600})[“”]|«([^«»]{20,600})»")
SPOKEN = re.compile(r"\b(?:i|we|my|our|us|me|ich|wir|mich|uns|mein\w*|unser\w*|recommend\w*|empfehl\w*|thanks?|danke\w*)\b", re.I)
OUTLINE = re.compile(r"^(?:\d+(?:\.\d+)*\.|\d+(?:\.\d+)+)\s+(?=\S)")  # “6.17. Options” numbers a heading.
REVIEW_NAMES = re.compile(r"testimonial|review|bewertung|kundenstimme|rezension|quote", re.I)
SENTENCE = re.compile(r"(?<=[.!?])(?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bSt\.)(?<!\bMrs\.)(?<!\bProf\.)(?<!\bca\.)(?<!\bNo\.)(?<!\bNr\.)(?<!\bmed\.)(?<!\bdent\.)[\"”“»]?\s+(?=[\"“„«]?[A-ZÄÖÜ0-9€$£])")


def pieces(text, most=1200):
    """Cut endless text, such as a table of numbers without a full stop. The patterns would take minutes on it."""
    while len(text) > most:
        at = text.rfind(" ", most // 2, most) + 1 or most
        yield text[:at].rstrip()
        text = text[at:]
    yield text


def sentences(text):
    return [piece for sentence in SENTENCE.split(text) for piece in pieces(sentence)]


def quotes_in(text):
    """Quoted passages of five words or more. Straight marks open and close alternately."""
    found = [next(g for g in m.groups() if g) for m in QUOTED.finditer(text)]
    parts = text.split('"')
    if len(parts) % 2:
        found += [q for q in parts[1::2] if q and not q[0].isspace() and not q[-1].isspace()]
    return [q for q in found if len(words(q)) >= 5]


def value_of(text):
    """All readings of a written number. 1.234 is a thousand in German and a fraction in English."""
    text = re.sub(r"(?<=\d)[ \u00a0\u202f'’](?=\d{3})", "", text)
    seps = re.findall(r"[.,]", text)
    if not seps:
        return {float(text)}
    if len(set(seps)) == 2 and seps.count(seps[-1]) == 1:
        return {float(text.replace("," if seps[-1] == "." else ".", "").replace(",", "."))}
    if len(seps) == 1:
        plain = {float(text.replace(",", "."))}
        return plain | {float(re.sub("[.,]", "", text))} if re.fullmatch(r"[1-9]\d{0,2}[.,]\d{3}", text) else plain
    if len(set(seps)) == 1 and re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", text):
        return {float(re.sub("[.,]", "", text))}
    return {text}  # A version such as 3.12.4.


def scaled(values, factor):
    return {round(v * factor, 4) if isinstance(v, float) else v for v in values}


def in_words(text):
    """thirty-five, fünfunddreißig and two hundred as a number."""
    text = text.lower()
    if text in SMALL or text in {"a", "an"}:
        return SMALL.get(text, 1)
    for power, value in POWERS.items():
        if text.endswith(power):
            front = text[:-len(power)].strip(" -")
            return value * (in_words(front) if front else 1)
    for ten, value in TENS.items():
        if text.startswith(ten):
            return value + SMALL.get(text[len(ten):].strip(" -"), 0)
        if text.endswith(ten):
            return value + SMALL.get(re.sub("und$", "", text[:-len(ten)]), 0)
    return 1


@lru_cache(maxsize=200_000)
def claims_in(text):
    """Checkable claims in one sentence as (kind, family, set of readings, words as written, position)."""
    found, rest = [], text

    def take(pattern, make):
        nonlocal rest
        for match in list(pattern.finditer(rest)):
            made = make(match)
            if made:
                kind, family, values = made
                found.append((kind, family, frozenset(values), match[0].strip(" .,;"), match.start()))
                if kind == "NUMBER" and match.re is QUANTITY and match["w"]:
                    found[-1] = (*found[-1][:3], match[0][:match.start("w") - match.start()].strip(), match.start())
                rest = rest[:match.start()] + "\x00" * len(match[0]) + rest[match.end():]

    def price(m):
        number, unit, scale = m["n1"] or m["n2"] or m["n3"], m["s1"] or m["s2"] or m["w2"] or m["w3"], m["x1"] or m["x2"]
        currency = SYMBOLS[unit.lower()]
        factor = SCALE[scale.lower()] if scale else 1
        return "PRICE", {"PENCE": "GBP", "CENT": "EUR"}.get(currency, currency), scaled(value_of(number), factor * (0.01 if currency in {"PENCE", "CENT"} else 1))

    def date(m):
        if m["y1"]:
            return "DATE", "date", {(int(m["y1"]), int(m["m1"]), int(m["d1"]))}
        if m["y2"]:
            a, b, year = int(m["a"]), int(m["b"]), int(m["y2"])
            return "DATE", "date", {(year, month, day) for day, month in ((a, b), (b, a)) if month <= 12 and (m["sep"] == "/" or (day, month) == (a, b))} or {(year, b, a)}
        month = MONTHS[(m["m3"] or m["m4"] or m["m5"]).lower()]
        day, year = m["d3"] or m["d4"], m["y3"] or m["y4"] or m["y5"]
        if (m["m3"] or m["m4"] or m["m5"]).lower() in {"may", "mar", "march"} and not year and not (m["m3"] or m["m4"] or m["m5"])[0].isupper():
            return None
        return "DATE", "date", {(int(year) if year else None, month, int(day) if day else None)}

    def clock(m):
        hour, minute, half = int(m["h"] or m["h2"]), int(m["m"] or m["m2"] or 0), (m["half"] or "").lower()
        if half.startswith("p") and hour < 12:
            hour += 12
        elif half.startswith("a") and hour == 12:
            hour = 0
        return "TIME", "clock", {float(hour * 60 + minute)}

    def rating(m):
        if m["drawn"]:
            return ("RATING", "score", {float(m["drawn"].count("★"))}) if len(m["drawn"]) >= 3 else None
        return ("RATING", "reviews", value_of(m["count"])) if m["count"] else ("RATING", "score", value_of(m["score"] or m["stars"]))

    def quantity(m):
        unit = (m["u"] or "").lower()
        values = scaled(value_of(m["n"]), SCALE[m["x"].lower()] if m["x"] else 1)
        if unit in UNITS:
            family, factor = UNITS[unit]
            return "NUMBER", family, scaled(values, factor)
        if not m["x"] and not m["plus"] and all(isinstance(v, float) and v <= 12 and v == int(v) for v in values) and not (m["w"] and OWN.search(text) and COUNTED.match(text, m.start("w"))):
            return None  # Steps, list items, “3 reasons”.
        noun = (m["w"] or "").lower()
        if re.fullmatch(r"(?:19|20)\d\d", m["n"]) and not m["x"] and not m["plus"] and YEAR.search(text[:m.start()]):
            return "NUMBER", "year", values
        return "NUMBER", stem(noun) if noun and noun not in STOP else "", values

    def share(m):
        if m["g"]:
            return "NUMBER", "", {float(m["g"]) if m["g"].isdigit() else float(in_words(m["g"]))}
        part = m["p1"] or m["p2"] or m["p3"] or m["p4"] or m["p5"] or m["p6"] or m["p7"]
        if part:
            count = m["c"] or m["d"] or m["e"]
            return "NUMBER", "percent", {round(PARTS[re.sub("s$", "", part.lower())] * (in_words(count) if count else 1), 4)}
        few, all_of = (float(x) if x.isdigit() else in_words(x) for x in (m["a"], m["b"]))
        return ("NUMBER", "percent", {round(100 * few / all_of, 4)}) if 0 < few < all_of and all_of >= 3 else None

    def many(m):
        value, after = in_words(m["n"]), re.match(r"[^\W\d_][\w-]*", text[m.end():])
        if m["n"].lower() in POWERS and not m["n"].lower().endswith(("s", "e", "en")) and not m["about"] and not SELF.search(text):
            return None  # “A hundred little things”.
        if value < 13 and not (m["about"] and value >= 5) and not (value > 1 and OWN.search(text) and COUNTED.match(text, m.end())):
            return None
        noun = after[0].lower() if after else ""
        return "NUMBER", stem(noun) if noun and noun not in STOP else "", {float(value)}

    text = rest = text.translate({0x2082: "2"})
    if re.search(r"[\d@★]", text):
        take(ADDRESS, lambda m: ("", "", ())), found.clear()
        take(MAIL, lambda m: ("CONTACT", "mail", {m[0].lower()}))
        take(STANDARD, lambda m: ("SEAL", "standard", {re.sub(r"[\s:-]+", "", m[0]).upper()}))
        take(DATE, date)
        for match in list(HOURS.finditer(rest)):
            half = match["half"].lower()
            later = re.search(r"\d{1,2}", match["rest"])
            # In “9 to 5 pm” the first number is a morning hour, in “2 to 5 pm” it is not.
            hour = int(match["a"]) + (12 if half == "pm" and int(match["a"]) < int(later[0]) < 12 else 0)
            found.append(("TIME", "clock", frozenset({float(hour * 60)}), match[0], match.start()))
            rest = rest[:match.start("a")] + "\x00" * len(match["a"]) + rest[match.end("a"):]
        take(re.compile(r"24\s?/\s?7"), lambda m: ("PROMISE", "promise", {"24/7"}))
        take(PHONE, lambda m: ("CONTACT", "phone", {re.sub(r"\D", "", m[0].replace("(0)", "")).lstrip("0")}) if 7 <= len(re.sub(r"\D", "", m[0])) <= 15 else None)
        take(RATING, rating)
        for match in list(MONEY_RANGE.finditer(rest)):
            if match["pair"] and not PAIR.search(rest[:match.start()]):
                continue
            unit, number, name = (match["s"], match["rest"], "rest") if match["s"] else (match["w"], match["n2"], "n2")
            found.append(("PRICE", SYMBOLS[unit.lower()], frozenset(value_of(number)), match[0], match.start(name)))
            end = match.end(name) if match["s"] else match.start("rest2")  # The dash goes too, or “-9 €” would not count as a price.
            rest = rest[:match.start(name)] + "\x00" * (end - match.start(name)) + rest[end:]
        take(PRICE, price)
        take(CLOCK, clock)
        for match in list(RANGE.finditer(rest)):
            if match["pair"] and not PAIR.search(rest[:match.start()]):
                continue
            family, factor = UNITS[match["u"].lower()]
            found.append(("NUMBER", family, frozenset(scaled(value_of(match["n"]), factor)), match[0], match.start()))
            rest = rest[:match.start()] + "\x00" * (match.start("rest") - match.start()) + rest[match.start("rest"):]
        take(QUANTITY, quantity)
    if WORDED.search(rest):
        take(SHARE, share)
        # “One day” is a figure of speech, “within one day” is a promise.
        take(SPELLED, lambda m: ("NUMBER", UNITS[m["u"].lower()][0], {round(in_words(m["n"]) * UNITS[m["u"].lower()][1], 4)}) if m["limit"] or m["n"].lower() not in ONE else None)
        take(MULTIPLE, lambda m: ("NUMBER", "times", {2.0 if m["twice"] else float(m["n"]) if m["n"].isdigit() else float(in_words(m["n"]))}) if m["twice"] or m["n"].lower() not in ONE else None)
        take(MANY, many)
        take(RATHER, lambda m: ("NUMBER", "limit", {" ".join(words(m[0]))}))
    for match in NAMED.finditer(rest):
        name = (match["name"] or match["name2"]).rstrip(".")
        found.append(("PERSON", "name", frozenset({name}), name, match.start()))
    if QUESTION.search(text):
        take(GAP, lambda m: ("GAP", "gap", {m[0].lower()}))
        return found  # “Which certificates exist?” promises nothing.
    for match in BACKED.finditer(rest):
        for name in re.split(r",\s(?:and\s|und\s)?|\s(?:and|und|&)\s(?:(?:on|in|dem|der|the)\s)?", match["names"]):
            found.append(("SEAL", "name", frozenset({name}), name, match.start("names")))
    take(VAGUE, lambda m: ("NUMBER", "vague", {" ".join(words(m[0]))}))
    take(PROMISE, lambda m: ("PROMISE", "promise", {" ".join(w[:6] for w in words(m[0]))}))  # guarantee, guaranteed
    take(SEAL, lambda m: ("SEAL", "seal", {" ".join(w[:6] for w in words(m[0]))}))
    take(SUPERLATIVE, lambda m: ("SUPERLATIVE", "superlative", {" ".join(stem(w) for w in words(m[0]) if w not in STOP) or m[0].lower()}))
    take(GAP, lambda m: ("GAP", "gap", {m[0].lower()}))
    return found


def money(currency, value):
    return f"{currency} {value:.2f}".replace(".00", "").strip()


def visible_prices(texts):
    """Prices a visitor reads, without repetition and in the order of the page."""
    found = {}
    for text in texts:
        if re.search(r"[€$£]|\b(?:eur|usd|gbp|chf|euros?|pounds?|dollars?|franken)\b", text, re.I) and re.search(r"\d", text):
            for kind, currency, values, *_ in (claim for piece in pieces(text) for claim in claims_in(piece)):
                if kind == "PRICE":
                    found[money(currency, max(values))] = True  # 1.234 € is a thousand, never three decimals.
    return list(found)[:40]


@lru_cache(maxsize=100_000)
def topic(text):
    """Words a claim is about, without the numbers themselves."""
    return frozenset(stem(w) for w in words(text) if w not in STOP and len(w) > 2 and not w[0].isdigit() and w not in UNITS and w not in SYMBOLS)


def wording_without_numbers(sentence):
    """The same sentence with another number has the same wording."""
    return tuple(w for w in words(DATE.sub(" ", sentence)) if not w[0].isdigit() and w not in SMALL)


class Reader(PageParser):
    """The page parser, plus testimonials, names and the date a page claims for itself."""

    def __init__(self):
        super().__init__()
        self.said, self.people, self.alts, self.row, self.term = None, [], [], 0, ""

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        super().handle_starttag(tag, attrs)
        if tag == "img" and a.get("alt"):
            self.alts.append(a["alt"])
        elif tag == "tr":
            self.row += 1
        elif tag == "meta" and a.get("name", "").lower() == "author" and a.get("content"):
            self.people.append(tidy(a["content"]))
        review = REVIEW_NAMES.search(a.get("class", "") + " " + a.get("itemprop", ""))
        if self.said is None and tag not in {"img", "br", "input", "meta", "link", "hr"} and (tag == "blockquote" or review):
            self.said, self.said_by = len(self.stack), "review" if review else "blockquote"

    handle_startendtag = handle_starttag

    def flush(self):
        count = len(self.blocks)
        super().flush()
        if len(self.blocks) > count:
            block = self.blocks[-1]
            block["said"] = self.said is not None and self.said_by
            block["row"] = self.row if any(item[0] == "tr" for item in self.stack) else 0
            if block["tag"] == "dt":
                self.term = block["text"]
            block["term"] = self.term if block["tag"] == "dd" else ""

    def handle_endtag(self, tag):
        super().handle_endtag(tag)
        if self.said is not None and len(self.stack) < self.said:
            self.flush()
            self.said = None


def markup_claims(blocks):
    """Claims in JSON-LD that a reader of the page may never see. Yields (kind, family, values, as written, words around)."""
    pending, found = [], []
    for text in blocks:
        try:
            pending.append((json.loads(text), "", ""))
        except (ValueError, RecursionError):
            continue
    while pending:
        node, key, name = pending.pop()
        if isinstance(node, list):
            pending += [(n, key, name) for n in node]
        elif isinstance(node, dict):
            name = node.get("name") if isinstance(node.get("name"), str) else name
            currency = node.get("priceCurrency") if isinstance(node.get("priceCurrency"), str) else ""
            for field, value in node.items():
                items = value if isinstance(value, list) else [value]
                for item in items:
                    if isinstance(item, (dict, list)):
                        pending.append((item, field, name))
                        if field == "author" and isinstance(item, dict) and isinstance(item.get("name"), str) and item.get("@type") == "Person":
                            found.append(("PERSON", "name", {item["name"]}, item["name"], name))
                        continue
                    text = str(item).strip()
                    if item is None or not text:
                        continue
                    shown = f"{field}: {text[:80]}"
                    try:
                        number = {float(text.replace(",", "."))}
                    except ValueError:
                        number = None
                    if field in {"price", "lowPrice", "highPrice"} and number:
                        found.append(("PRICE", currency.upper(), number, shown, name))
                    elif field == "ratingValue" and number:
                        found.append(("RATING", "score", number, shown, name))
                    elif field in {"reviewCount", "ratingCount"} and number:
                        found.append(("RATING", "reviews", number, shown, name))
                    elif field == "telephone":
                        found.append(("CONTACT", "phone", {re.sub(r"\D", "", text).lstrip("0")}, shown, name))
                    elif field == "email":
                        found.append(("CONTACT", "mail", {text.lower().removeprefix("mailto:") if hasattr(str, "removeprefix") else text.lower().replace("mailto:", "")}, shown, name))
                    elif field == "foundingDate" and re.match(r"\d{4}", text):
                        found.append(("NUMBER", "", {float(text[:4])}, shown, name))
                    elif field in {"opens", "closes"} and re.match(r"\d\d:\d\d", text):
                        found.append(("TIME", "clock", {float(int(text[:2]) * 60 + int(text[3:5]))}, shown, name))
                    elif field in {"award", "hasCredential"}:
                        found.append(("QUOTE", "said", {text}, shown, name))
                    elif field == "reviewBody":
                        found.append(("QUOTE", "said", {text}, shown, name))
                    elif field == "author" and key != "review":
                        found.append(("PERSON", "name", {text}, shown, name))
    return found


def changed_date(blocks):
    """The latest dateModified a page states."""
    return max((m for text in blocks for m in re.findall(r'"dateModified"\s*:\s*"(\d{4}-\d\d-\d\d)', text)), default="")


def files_of(path):
    if path.is_file():
        yield path, path.name
    elif path.is_dir():
        count = 0
        for folder, folders, names in os.walk(path):
            folders[:] = sorted(f for f in folders if f not in SKIP_DIRS and not f.startswith("."))
            for name in sorted(names):
                file = Path(folder) / name
                if file.suffix.lower() in PAGE_FILES and not file.is_symlink():
                    count += 1
                    if count > MOST_FILES:
                        raise ValueError(f"{path} holds more than {MOST_FILES} pages")
                    yield file, file.relative_to(path).as_posix()
    else:
        raise ValueError(f"{path} does not exist")


def read(path):
    """Yield {name, passages, markup, people, day, text} for each page or text file."""
    for file, name in files_of(path):
        kind = file.suffix.lower()
        if kind not in PAGE_FILES | TEXT_FILES:
            raise ValueError(f"{file} cannot be read. Save it as text, Markdown, CSV or HTML first.")
        if file.stat().st_size > MOST_BYTES:
            raise ValueError(f"{file} is larger than {MOST_BYTES // 1_000_000} MB")
        text = file.read_text(encoding="utf-8-sig", errors="replace")
        if kind in PAGE_FILES or re.match(r"\s*<(?:!doctype|html)\b", text, re.I):
            parser = Reader()
            parser.feed(text)
            parser.close()
            parser.flush()
            heading, passages, rows = "", [], defaultdict(list)
            for block in parser.blocks:
                rows[block["row"]].append(block["text"])
            for block in [dict(text=t, said=False, tag="", links=[]) for t in (parser.title, parser.description) if t] + parser.blocks + [
                    dict(text=t, said=False, tag="", links=[]) for t in dict.fromkeys(parser.alts)]:
                if re.fullmatch(r"h[1-4]", block["tag"] or ""):
                    heading = block["text"]
                near = " ".join([block.get("term", ""), *(rows[block["row"]][:12] if block.get("row") else [])])
                about = near if len(topic(near)) >= 2 else f"{heading} {near}"  # A table row says more about its cells than the heading does.
                passages.append((block["text"], about, block["said"], bool(block["links"])))
            yield dict(name=name, passages=passages, markup=markup_claims(parser.jsonld), people=parser.people, day=changed_date(parser.jsonld), lang=parser.lang[:2],
                       tokens=[w for b in parser.blocks if b["region"] != "chrome" for w in words(DATE.sub(" ", b["text"]))])
        else:
            heading, passages = "", []
            for line in re.split(r"\n", text):
                said, linked = line.lstrip().startswith(">"), bool(re.search(r"\]\(|https?://", line))
                plain = tidy(re.sub(r"\]\([^)]*\)", "]", re.sub(r"^\s*(?:#+|>|[-*+]|\d+\.)\s+|[*_`]{1,3}(?=\S)|(?<=\S)[*_`]{1,3}", "", line)))
                plain = re.sub(r"\[([^\]]*)\](?=$|[\s.,;:!?)])", lambda m: m[0] if GAP.search(m[0]) else m[1], plain)
                if line.lstrip().startswith("#"):
                    heading = plain
                if plain and not re.fullmatch(r"[|:\s-]+", plain):
                    passages.append((plain, heading, said, linked))
            yield dict(name=name, passages=passages, markup=[], people=[], day="", lang="", tokens=words(text))


def read_facts(path):
    """Rows of the facts table. Every fact needs an origin and a date, and a guess is no origin."""
    rows, bad = [], []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.lstrip().startswith("|"):
            continue
        cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if all(re.fullmatch(r":?-+:?", c) for c in cells if c) or cells[0].casefold() in {"fact", "fakt", "tatsache"}:
            continue
        if len(cells) < 3 or not all(cells[:3]):
            bad.append(f"line {number} needs three filled columns: Fact, From, Date")
        elif re.search(r"\b(?:claude|assum\w+|estimat\w+|guess\w*|typical|probabl\w+|annahme|angenommen|geschätzt\w*|schätzung|vermut\w+|unknown|unbekannt|todo|tbd)\b", cells[1], re.I):
            bad.append(f"line {number}: “{cells[1]}” is no origin. Name the person or document that confirmed the fact")
        elif not re.search(r"\d{4}", cells[2]):
            bad.append(f"line {number}: the date needs a year")
        else:
            rows.append(dict(fact=cells[0], origin=f"{cells[1]}, {cells[2]}"))
    if bad:
        raise ValueError(f"{path}: " + "; ".join(bad[:5]))
    if not rows:
        raise ValueError(f"{path} holds no facts. Write a Markdown table with the columns Fact, From and Date.")
    return rows


class Evidence:
    """Everything the sources say, searchable by value and by wording."""

    def __init__(self):
        self.values, self.families, self.terms, self.sequences, self.starts = defaultdict(list), defaultdict(list), defaultdict(list), [], []
        self.same_words, self.passages, self.known = defaultdict(list), None, {}
        self.loose = dict(DATE=defaultdict(list), CONTACT=defaultdict(list))  # Compared by likeness, not only by equality.

    def add(self, text, about, where, lang="", confirmed=False):
        self.sequences.append((" " + " ".join(words(text)) + " ", where, text))
        for sentence in sentences(OUTLINE.sub("", text)):
            subject = topic(sentence)
            shown = sentence
            if about.strip() and len(words(sentence)) < 3:  # “1 kg” alone explains nothing, its table row does.
                shown = shorten(about if sentence in about else f"{about}: {sentence}", 200, placeholder=" …")
            entry = (subject if len(subject) >= 3 else subject | topic(about), shown, where, lang, confirmed)
            made = claims_in(sentence)
            for kind, family, values, _, _ in made:
                self.record(kind, family, values, entry)
            if made:
                self.same_words[wording_without_numbers(sentence)].append((made, entry))

    def record(self, kind, family, values, entry):
        group = "NUMBER" if kind == "RATING" and family == "reviews" else kind
        for value in values:
            self.values[group, value].append((family, entry))
            if kind in self.loose:
                self.loose[kind][value].append((family, entry))
        entries = self.families[group, family]
        for term in entry[0]:
            self.terms[group, family, term].append(len(entries))
        entries.append((values, entry))

    def finish(self):
        self.joined, position = [], 0
        for text, _, _ in self.sequences:
            self.starts.append(position)
            self.joined.append(text)
            position += len(text) + 1
        self.joined = "\n".join(self.joined)

    def wording(self, text):
        """Where the sources use these words in this order."""
        wanted = " ".join(words(text))
        at = self.joined.find(f" {wanted} ") if wanted else -1
        if at < 0:
            return None
        index = bisect_left(self.starts, at + 1) - 1
        return self.sequences[index][2], self.sequences[index][1]

    def supports(self, sentence):
        """False for a statement about the business itself of which no source passage holds half the words."""
        subject = topic(sentence) if SELF.search(ADDRESS.sub(" ", sentence)) and not QUESTION.search(sentence) and not POLITE.search(sentence) else ()
        if len(subject) < 2 or self.wording(sentence):
            return True
        if self.passages is None:  # Built only when a text really is new.
            self.passages = defaultdict(list)
            for number, (_, _, text) in enumerate(self.sequences):
                for term in topic(text):
                    self.passages[term].append(number)
        shared = Counter()
        for term in subject:
            shared.update(self.passages.get(term, ()))
        return bool(shared) and max(shared.values()) * 2 >= len(subject)

    def free(self, subject):
        """A source passage in which something about the same subject is free of charge."""
        subject = {term for term in subject if not FREE.fullmatch(term)}
        fitting = [(len(topic(part) & subject), part, where) for _, where, text in self.sequences if FREE.search(text) for part in sentences(text) if FREE.search(part)]
        count, text, where = max(fitting, key=lambda f: f[0], default=(0, "", ""))
        return (None, text, where) if count else None

    def altered(self, kind, family, values, sentence):
        """The source sentence with the same words, if all such sentences state another value."""
        key = wording_without_numbers(sentence)
        others = self.same_words.get(key, []) if len(key) >= 4 else []
        mine = sum(k == kind and f == family for k, f, *_ in claims_in(sentence))
        others = [(made, entry) for made, entry in others if sum(k == kind and f == family for k, f, *_ in made) == mine]
        if others and not any(k == kind and f == family and v & values for made, _ in others for k, f, v, *_ in made):
            return others[0][1]
        return None

    def closest(self, kind, family, subject):
        """(entry about the same thing with a value of the same kind, words in common)"""
        group, shared = "NUMBER" if kind == "RATING" and family == "reviews" else kind, Counter()
        for term in subject:
            places = self.terms.get((group, family, term), ())
            if len(places) <= 3000:  # A word on every page says nothing.
                shared.update(places)
        if not shared:
            return None, None, 0
        place, count = max(shared.items(), key=lambda i: (i[1], -i[0]))
        return (*self.families[group, family][place], count)

    def number(self, kind, family, values, subject, lang=""):
        """(entry that proves it, same subject, closest other entry)"""
        if (kind, family, values) not in self.known:  # The same number often stands on hundreds of pages.
            self.known[kind, family, values] = self.matching(kind, family, values)
        exact = self.known[kind, family, values]
        if exact:
            best = max(exact, key=lambda e: (len(e[0] & subject), e[4]))
            return best, bool(best[0] & subject) or len(best[0]) < 2 or len(subject) < 2 or bool(lang and best[3] and lang != best[3]), None
        _, near, count = self.closest(kind, family, subject)
        return None, False, near if count >= 2 else None

    def matching(self, kind, family, values):
        """Entries that state this value."""
        group = "NUMBER" if kind == "RATING" and family == "reviews" else kind
        hits = [(f, e) for v in values for f, e in self.values.get((group, v), [])]
        if kind == "CONTACT" and family == "phone":
            hits += [(f, e) for v, found in self.loose["CONTACT"].items() for f, e in found if f == "phone" and any(min(len(v), len(w)) >= 7 and (v.endswith(w[-9:]) or w.endswith(v[-9:])) for w in values)]
        if kind == "DATE":  # “May 2026” is covered by “3 May 2026”.
            hits += [(f, e) for v, found in self.loose["DATE"].items() for f, e in found if any(all(a is None or b is None or a == b for a, b in zip(v, w)) and sum(a == b is not None for a, b in zip(v, w)) >= 1 and v[1] == w[1] for w in values)]
        exact = [e for f, e in hits if f == family or (kind == "PRICE" and not (f and family))]
        if not exact and family not in {u[0] for u in UNITS.values()}:
            # A bare number, or one before another noun: “412 customers” and “412 clients”.
            exact = [e for f, e in hits if f not in {u[0] for u in UNITS.values()}] if kind in {"NUMBER", "RATING"} else exact
        return exact


def check(pages, evidence, sites):
    """Return a list of findings and a list of proofs."""
    findings, proofs = [], []

    def judge(kind, family, values, shown, sentence, about, page):
        values = frozenset(values)
        page, whole = page["name"], page
        subject = topic(sentence)
        subject = subject if len(subject) >= 3 else subject | topic(about)
        if kind == "GAP":
            if re.fullmatch(r"[A-Z]+", shown) and evidence.wording(sentence):
                return None  # “XXL” or a page about TODO comments, already public.
            return findings.append(dict(code="GAP", page=page, claim=shown, sentence=sentence, near=None))
        if kind in {"QUOTE", "PERSON"} or family == "name":
            source = evidence.wording(next(iter(values)))
            proof, same, near = ((None, source[0], source[1]), True, None) if source else (None, False, None)
        else:
            proof, same, near = evidence.number(kind, family, values, subject, whole["lang"])
            other = evidence.altered(kind, family, values, sentence) if proof and kind in {"PRICE", "NUMBER", "RATING", "DATE", "TIME", "CONTACT"} else None
            if other and not (proof[4] and proof[0] & subject):
                proof, near = None, other  # The number exists somewhere, but this very sentence had another one.
            if not proof and (kind in {"SEAL", "PROMISE", "SUPERLATIVE"} and family != "standard" or family in {"vague", "limit"}):
                source = evidence.wording(shown)
                proof, same = ((None, source[0], source[1]), True) if source else (None, False)
                if not proof and kind == "PROMISE" and FREE.search(shown):  # “A free trial” and “free of charge”: the same promise only if a person says so.
                    proof = evidence.free(subject)
        if not proof:
            findings.append(dict(code=kind, page=page, claim=shown, sentence=sentence, fact=(family, values), near=near and dict(text=near[1], source=near[2])))
        else:
            proofs.append(dict(fact=(kind, family, values), page=page, claim=shown, sentence=sentence, evidence=proof[1], source=proof[2]))
            if kind == "PROMISE" and not same:
                findings.append(dict(code="MOVED", page=page, claim=shown, sentence=sentence, near=dict(text=proof[1], source=proof[2])))
            if kind in {"PRICE", "NUMBER", "RATING"} and proof[0] is not None and not (proof[4:] and proof[4] and proof[0] & subject):
                others, better, count = evidence.closest(kind, family, subject)
                fits = len(proof[0] & subject)
                rival = better and count >= max(3, fits + 2) and not others & values
                if rival:
                    proof = better
                if rival or not same and (family not in {"", "year"} or kind != "NUMBER") and not proof[0] & topic(about):
                    findings.append(dict(code="MOVED", page=page, claim=shown, sentence=sentence, near=dict(text=proof[1], source=proof[2])))

    for page in pages:
        done = set()
        for text, heading, said, linked in page["passages"]:
            if text.lstrip().startswith(("©", "Copyright", "(c)")):
                continue
            if (text, said) in done:
                continue
            done.add((text, said))
            said = said and bool(said == "review" or SPOKEN.search(text))  # A blockquote often only indents.
            quoted = [text.strip("\"“”„«» ")] if said and len(words(text)) >= 5 and not re.match(r"[-–—]", text) else quotes_in(text)
            for quote in quoted:
                judge("QUOTE", "said", {quote}, quote[:160], text, heading, page)
            if said and len(words(text)) >= 5:
                continue  # The quote stands or falls as a whole.
            for sentence in sentences(OUTLINE.sub("", text)):
                made = claims_in(sentence)
                for kind, family, values, shown, _ in made:
                    judge(kind, family, values, shown, sentence, heading, page)
                study = STUDY.search(sentence)
                if not made and not study and sentence != heading and not evidence.supports(sentence):
                    findings.append(dict(code="STATEMENT", page=page["name"], claim=sentence, sentence=sentence, near=None))
                if study and not linked and not evidence.wording(sentence):
                    findings.append(dict(code="STUDY", page=page["name"], claim=study[0], sentence=sentence, near=None))
        for kind, family, values, shown, about in page["markup"]:
            judge(kind, family, frozenset(values), shown, f"markup of {about}" if about else "structured data", about or "", page)
        for person in page["people"]:
            judge("PERSON", "name", {person}, person, "author of the page", "", page)
        for site in sites:
            was = site.get(page["name"])
            if was and page["day"] > was["day"] and was["day"] and page["tokens"] == was["tokens"]:
                findings.append(dict(code="FRESHENED", page=page["name"], claim=f"dateModified {was['day']} became {page['day']}", sentence="The text is the same as before.", near=None))
    return findings, proofs


def lost(pages, sites):
    """Prices, contacts and seals the old pages stated and no new page states."""
    now = Evidence()
    for page in pages:
        for text, heading, *_ in page["passages"]:
            now.add(text, heading, page["name"])
        for kind, family, values, shown, about in page["markup"]:
            now.record(kind, family, frozenset(values), (topic(about or ""), shown, page["name"], "", False))
    now.finish()
    gone, seen = [], set()
    for site in sites:
        for page in site.values():
            for text, heading, *_ in page["passages"]:
                for sentence in sentences(text):
                    for kind, family, values, shown, _ in claims_in(sentence):
                        if kind in {"PRICE", "CONTACT", "SEAL"} and (kind, values) not in seen and not now.number(kind, family, values, set())[0] and not now.wording(shown):
                            seen.add((kind, values))
                            gone.append(dict(code="FACT_LOST", page=page["name"], claim=shown, sentence=sentence, near=None))
    return gone


def group(findings):
    """£189 in ten sentences is one fact to confirm, and so is the same sentence on 200 pages."""
    merged = {}
    for item in findings:
        entry = merged.setdefault((item["code"], item.pop("fact", None) or (item["claim"], item["sentence"])), dict(item, pages=[], sentences=[]))
        entry["near"] = entry["near"] or item["near"]
        for key, value in (("pages", item["page"]), ("sentences", item["sentence"])):
            if value not in entry[key]:
                entry[key].append(value)
    order = list(KINDS)
    return sorted(merged.values(), key=lambda i: (order.index(i["code"]), -len(i["pages"]), i["pages"][0]))


def show(result, most):
    unproven, total = result["unproven"], result["facts"]
    state = f"UNPROVEN: {unproven} fact{'s' if unproven != 1 else ''} without a source" if unproven else "OK: every fact has a source"
    gaps = f", {result['gaps']} open gap{'s' if result['gaps'] != 1 else ''}" if result["gaps"] else ""
    print(f"{state}{gaps}. {total} facts checked on {result['pages']} page{'s' if result['pages'] != 1 else ''}, {result['proven']} found in the sources.")
    for blocking, label in ((True, "WITHOUT A SOURCE"), (False, "PLEASE CHECK")):
        items = [i for i in result["findings"] if KINDS[i["code"]][0] is blocking]
        if items:
            print(f"\n{label}")
        for code in dict.fromkeys(i["code"] for i in items):
            chosen = [i for i in items if i["code"] == code]
            print(f"  [{code}] {KINDS[code][1]}, {len(chosen)}. {KINDS[code][2]}")
            for item in chosen[:most]:
                where = item["pages"][0] + (f" and {len(item['pages']) - 1} more" if len(item["pages"]) > 1 else "")
                around = item["sentence"] if item["sentence"] != item["claim"] else ""
                print(f"      {where}: “{item['claim'][:120]}”" + (f" in “{around[:150]}{'…' if len(around) > 150 else ''}”" if around and code not in {"QUOTE"} else ""))
                if len(item["sentences"]) > 1:
                    print(f"          stated in {len(item['sentences'])} different sentences")
                if item["near"]:
                    print(f"          the source says: “{item['near']['text'][:150]}” ({item['near']['source']})")
            if len(chosen) > most:
                print(f"      and {len(chosen) - most} more, see --json")
    print("\nA claim with a source can still be outdated or false. A reader with knowledge of the business has the last word.")


def annotation(text, more=""):
    """Text for a workflow command. It comes from files that a pull request may control."""
    for char, code in (("%", "%25"), ("\r", "%0D"), ("\n", "%0A"), *((c, f"%{ord(c):02X}") for c in more)):
        text = text.replace(char, code)
    return text


def table_cell(text):
    return re.sub(r"([\\`*_\[\]<>|])", r"\\\1", text).replace("\n", " ")


def for_github(result, most=20):
    """Annotations for the checks page and a table for the job summary."""
    rows = []
    for item in result["findings"][:most]:
        blocking, means, action = KINDS[item["code"]]
        print(f"::{'error' if blocking else 'warning'} title={annotation(f'Claim check {means}', ':,')}::" + annotation(f"{item['pages'][0]}: “{item['claim'][:120]}”. {action}"))
        rows.append(f"| {'No source' if blocking else 'Check'} | {table_cell(item['claim'][:200])} | {table_cell(item['sentence'][:200])} | {table_cell(', '.join(item['pages'][:3]))} |")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(f"### Claim check\n\n{result['facts']} facts checked, {result['unproven']} without a source, {result['gaps']} open gaps.\n\n")
            if rows:
                more = len(result["findings"]) - len(rows)
                summary.write("| | Words | Sentence | Pages |\n| --- | --- | --- | --- |\n" + "\n".join(rows) + (f"\n\nand {more} more" if more > 0 else "") + "\n\n")


def write_proof(path, result, proofs):
    """One row per claim with the passage that proves it, for the person who signs off."""
    def cell(text):
        return re.sub(r"\s+", " ", str(text)).replace("|", "\\|")[:220]
    lines = ["# Where every fact comes from", "", f"{result['facts']} facts on {result['pages']} pages, {result['unproven']} without a source.", ""]
    if result["unproven"]:
        lines += ["## Without a source", "", "| Page | Claim | Sentence |", "| --- | --- | --- |"]
        lines += [f"| {cell(', '.join(i['pages'][:3]))} | {cell(i['claim'])} | {cell(i['sentence'])} |" for i in result["findings"] if KINDS[i["code"]][0]] + [""]
    lines += ["## With a source", "", "| Page | Claim | Sentence | Source | It says |", "| --- | --- | --- | --- | --- |"]
    seen = set()
    for item in proofs:
        if item["fact"] not in seen:
            seen.add(item["fact"])
            lines.append(f"| {cell(item['page'])} | {cell(item['claim'])} | {cell(item['sentence'])} | {cell(item['source'])} | {cell(item['evidence'])} |")
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


STYLE = """:root{--paper:#fbfaf6;--ink:#1d2b27;--soft:#5d6d67;--line:#dcdfd6;--ok:#d5ecd9;--okline:#2f7d4f;--bad:#fbd9d2;--badline:#b3341d;--ask:#fbebc3;--askline:#8a6100}
@media (prefers-color-scheme:dark){:root{--paper:#14201c;--ink:#e6ede9;--soft:#9fb0a9;--line:#2c3d37;--ok:#1f4a31;--okline:#8fd6a8;--bad:#5c2419;--badline:#ffb3a3;--ask:#4d3d10;--askline:#f3d07a}}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:17px/1.65 Georgia,"Times New Roman",serif}main{max-width:72rem;margin:auto;padding:2.5rem 1.25rem 5rem}
h1{font-size:2rem;line-height:1.2;margin:0 0 .5rem}h2{font-size:1.25rem;margin:3rem 0 1rem;padding-top:1rem;border-top:2px solid var(--ink);overflow-wrap:anywhere}p{margin:0 0 .9rem}.lead{color:var(--soft);max-width:44rem}
.row{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:0 2.5rem;border-bottom:1px solid var(--line);padding:.7rem 0;break-inside:avoid}.row p{margin:0;overflow-wrap:anywhere}.row.head p{font-weight:700}
.note{font:14px/1.5 system-ui,sans-serif;color:var(--soft);margin:0 0 .35rem;overflow-wrap:anywhere}.note b{color:var(--ink)}mark{color:inherit;padding:.05em .15em;border-bottom:2px solid}
mark.ok{background:var(--ok);border-color:var(--okline)}mark.bad{background:var(--bad);border-color:var(--badline)}mark.ask{background:var(--ask);border-color:var(--askline)}sup{font:700 11px/1 system-ui,sans-serif}
ol.ask li{margin:0 0 .6rem;max-width:52rem}@media(max-width:46rem){.row{grid-template-columns:1fr;gap:.4rem}}@media print{body{font-size:12pt}main{padding:0}}"""


def marked(text, marks):
    """The passage with every fact marked. marks: [(words as written, class, note number)]"""
    spots, taken, reached = [], bytearray(len(text)), {}
    for claim, kind, number in marks:
        at = text.find(claim, reached.get(claim, 0))
        while at >= 0 and any(taken[at:at + len(claim)]):
            at = text.find(claim, at + 1)
        reached[claim] = at + len(claim) if at >= 0 else len(text)  # The next mark for the same words starts behind this one.
        if at >= 0:
            taken[at:at + len(claim)] = b"\1" * len(claim)
            spots.append((at, at + len(claim), kind, number))
    out, done = "", 0
    for start, end, kind, number in sorted(spots):
        out += escape(text[done:start]) + f'<mark class="{kind}">{escape(text[start:end])}</mark>' + (f"<sup>{number}</sup>" if number else "")
        done = end
    return out + escape(text[done:])


# The person who signs off reads the page in the language of the text. German is the only second one so far.
GERMAN = {
    "RATING": "Bewertung oder Zahl der Bewertungen", "QUOTE": "Wörtliches Zitat", "SEAL": "Zertifikat, Auszeichnung, Zulassung oder Partner", "STUDY": "Berufung auf Studien oder Fachleute ohne Link",
    "PROMISE": "Rechtlich bindendes Versprechen", "PRICE": "Preis oder Betrag", "NUMBER": "Zahl", "DATE": "Datum", "TIME": "Uhrzeit", "CONTACT": "Telefonnummer oder E-Mail-Adresse",
    "PERSON": "Genannte Person", "FRESHENED": "Neueres Datum bei unverändertem Text", "GAP": "Offene Lücke oder Platzhalter", "MOVED": "Bekannter Wert in anderem Zusammenhang",
    "SUPERLATIVE": "Superlativ oder Alleinstellung", "STATEMENT": "Neue Aussage über das Unternehmen", "FACT_LOST": "Angabe der alten Seiten, die jetzt fehlt",
}
LABELS = {
    "en": dict(title="Where every fact comes from", ask="Please confirm, correct or strike out", none="No source", check="Please check", says="The source says",
               count="{facts} facts checked, {proven} with a source, {unproven} without.", lead="{0}Green</mark> stands in a source, {1}red</mark> in none, {2}yellow</mark> needs a look. A source can still be outdated, so the last word is yours."),
    "de": dict(title="Woher jede Angabe stammt", ask="Bitte bestätigen, berichtigen oder streichen", none="Keine Quelle", check="Bitte prüfen", says="In der Quelle steht",
               count="{facts} Angaben geprüft, {proven} mit Quelle, {unproven} ohne.", lead="{0}Grün</mark> steht in einer Quelle, {1}Rot</mark> in keiner, {2}Gelb</mark> braucht einen Blick. Auch eine Quelle kann veraltet sein, das letzte Wort haben Sie."),
}


def language(pages):
    """de or en. The text counts, because a Markdown draft states no language."""
    counts = Counter(word for page in pages for word in page["tokens"])
    return "de" if sum(counts[w] for w in ("der", "die", "und", "das", "mit", "für", "wir", "ist")) > sum(counts[w] for w in ("the", "and", "of", "with", "for", "we", "is", "to")) else "en"


def write_review(path, result, detail):
    """The pages with every fact marked and its source beside it, for the person who signs off."""
    lang = language(detail["pages"])
    label = LABELS[lang]
    notes, asked = defaultdict(lambda: defaultdict(list)), {}  # page -> sentence -> [(words, class, note)]
    for item in detail["proofs"]:
        notes[item["page"]][item["sentence"]].append((item["claim"], "ok", f"“{item['evidence'][:220]}” · {item['source']}"))
    for item in detail["findings"]:
        blocking, means, _ = KINDS[item["code"]]
        means = GERMAN[item["code"]] if lang == "de" else means
        near = f" {label['says']}: “{item['near']['text'][:220]}” · {item['near']['source']}" if item["near"] else ""
        if item["code"] == "MOVED":
            notes[item["page"]][item["sentence"]] = [n for n in notes[item["page"]][item["sentence"]] if n[0] != item["claim"]]
        notes[item["page"]][item["sentence"]].append((item["claim"], "bad" if blocking else "ask", (f"{label['none']}." if blocking and item["code"] == "NUMBER" else f"{label['none' if blocking else 'check']}. {means}.") + near))
    for item in result["findings"]:
        if KINDS[item["code"]][0]:
            asked.setdefault(item["sentence"], []).append(item["claim"])
    body, everything = [], len(detail["pages"]) <= 10
    for page in detail["pages"]:
        rows, seen, own = [], set(), notes[page["name"]]
        for text, heading, *_ in page["passages"]:
            if text in seen:
                continue
            seen.add(text)
            found = [n for sentence in dict.fromkeys([text, *sentences(OUTLINE.sub("", text))]) for n in own.pop(sentence, [])]
            found.sort(key=lambda n: text.find(n[0]))
            marks = [(claim, kind, number) for number, (claim, kind, _) in enumerate(found, 1)]
            lines = [f'<p class="note"><b>{number}&ensp;{escape(shorten(claim, 60, placeholder=" …"))}</b> {escape(note)}</p>' for number, (claim, _, note) in enumerate(found, 1)]
            if marks or everything:
                rows.append(f'<div class="row{" head" if text == heading else ""}"><p>{marked(text, marks)}</p><div>{"".join(lines)}</div></div>')
        for sentence, more in own.items():  # Facts from the head and from structured data stand in no passage.
            rows.append(f'<div class="row"><p class="note">{escape(sentence)}</p><div>' + "".join(f'<p class="note"><mark class="{kind}">{escape(claim)}</mark> {escape(note)}</p>' for claim, kind, note in more) + "</div></div>")
        if rows:
            body.append(f"<h2>{escape(page['name'])}</h2>" + "".join(rows))
    questions = "".join(f"<li>{marked(shorten(sentence, 400, placeholder=' …'), [(claim, 'bad', '') for claim in claims])}</li>" for sentence, claims in asked.items())
    path.write_bytes((f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>{label['title']}</title><style>{STYLE}</style></head>
<body><main><h1>{label['title']}</h1>
<p class="lead">{label['count'].format(**result)} {label['lead'].format(*(f'<mark class="{kind}">' for kind in ('ok', 'bad', 'ask')))}</p>
""" + (f'<h2>{label["ask"]}</h2><ol class="ask">{questions}</ol>' if questions else "") + "\n".join(body) + "\n</main></body></html>\n").encode("utf-8"))


def examine(target, sources, facts=(), draft=False, detail=None):
    """(result, proofs). A dict given as detail receives everything the review page needs."""
    pages = list(read(target))
    if not pages:
        raise ValueError(f"{target} holds no page to check")
    evidence, sites = Evidence(), []
    for source in sources:
        site = {page["name"]: page for page in read(source)}
        if not site:
            raise ValueError(f"{source} holds no text")
        sites.append(site)
        label = source.name or str(source)
        for page in site.values():
            where = f"{label}/{page['name']}" if source.is_dir() else label
            for text, heading, *_ in page["passages"]:
                evidence.add(text, heading, where, page["lang"])
            for kind, family, values, shown, about in page["markup"]:
                if kind in {"QUOTE", "PERSON"}:
                    evidence.add(next(iter(values)), about or "", where)
                else:
                    evidence.record(kind, family, frozenset(values), (topic(about or ""), shown, where, page["lang"], False))
            for person in page["people"]:
                evidence.add(person, "author", where)
    for path in facts:
        for row in read_facts(path):
            evidence.add(row["fact"], "", row["origin"], confirmed=True)
    evidence.finish()
    findings, proofs = check(pages, evidence, sites)
    sites = [site for site, source in zip(sites, sources) if source.is_dir()] if target.is_dir() else []
    if detail is not None:
        detail.update(pages=pages, proofs=proofs, findings=[dict(f) for f in findings if not (draft and f["code"] == "GAP")])
    findings = group(findings + lost(pages, sites))
    if draft:
        findings = [f for f in findings if f["code"] != "GAP"]
    unproven = [f for f in findings if KINDS[f["code"]][0] and f["code"] != "GAP"]
    proven = len({p["fact"] for p in proofs})
    result = dict(pages=len(pages), facts=proven + len([f for f in findings if f["code"] not in {"GAP", "MOVED", "FACT_LOST", "FRESHENED", "STUDY", "STATEMENT"}]), proven=proven, unproven=len(unproven),
                  gaps=sum(f["code"] == "GAP" for f in findings), findings=[{k: v for k, v in f.items() if k != "page"} for f in findings])
    return result, proofs


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8" if "--json" in sys.argv or os.environ.get("GITHUB_ACTIONS") else stream.encoding, errors="backslashreplace")
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("target", type=Path, help="New pages or a draft: folder or file")
    cli.add_argument("--source", type=Path, action="append", default=[], help="Where facts may come from, such as the old site. Can be repeated")
    cli.add_argument("--facts", type=Path, action="append", default=[], help="Markdown table with the columns Fact, From and Date")
    cli.add_argument("--draft", action="store_true", help="Accept marked gaps such as [confirm price]")
    cli.add_argument("--proof", type=Path, help="Write down the source of every fact: .html shows the pages with marked facts, .md a table")
    cli.add_argument("--most", type=int, default=5, help="Examples per kind, default 5")
    cli.add_argument("--github", action="store_true", help="Also write annotations and a job summary for GitHub Actions")
    cli.add_argument("--json", action="store_true")
    args = cli.parse_args()
    if not args.source and not args.facts:
        cli.error("Name at least one --source or --facts. Without sources nothing can be proven")
    try:
        detail = {}
        result, proofs = examine(args.target, args.source, args.facts, args.draft, detail)
        if args.proof:
            if args.proof.suffix.lower() in PAGE_FILES:
                write_review(args.proof, result, detail)
            else:
                write_proof(args.proof, result, proofs)
            print(f"Wrote {args.proof}", file=sys.stderr)
        if args.json:
            print(json.dumps(result, indent=1, ensure_ascii=False))
        else:
            show(result, args.most)
            if args.github:
                for_github(result)
        return 1 if result["unproven"] or result["gaps"] else 0
    except (OSError, ValueError) as error:
        print(f"Claim check not completed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # End quietly in “| head”.
    raise SystemExit(main())
