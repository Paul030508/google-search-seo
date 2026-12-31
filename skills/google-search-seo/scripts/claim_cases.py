"""Offline cases for claim_check.py. Run through validate_skill.py."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import claim_check

SCRIPTS = Path(__file__).resolve().parent

# What the owner is known to have said. The new sentences below are checked against it.
KNOWN = """
Pump repair costs £189 including the first hour. We are on site within 48 hours of your call.
Maintenance costs £240 a year. Call 0113 496 0000 on weekdays from 7 am to 5 pm or write to service@example.com.
Sam Miller founded the workshop on 3 May 1998 and has repaired 1,250 pumps since.
The workshop is ISO 9001 certified. Every repair has a guarantee of 12 months. Quotes are free of charge.
Our pumps are rated 4.6 out of 5 in 87 reviews on the trade portal.
Anna Berg wrote: “The pump was running again before lunch and the price was exactly as agreed.”
Die Wartung kostet 1.450,50 € im Jahr. Der Techniker kommt innerhalb von zwei Tagen.
Wir sind seit 1998 Meisterbetrieb. Die Prüfung dauert 90 Minuten und senkt den Verbrauch um 12,5 %.
Delivery takes 3 to 5 working days. The hall has 1,200 square metres.
"""

# (new sentence, codes that must be reported). An empty set means: this follows from the sources.
SENTENCES = [
    ("The first visit is £189.", set()),
    ("A pump repair for 189 pounds, first hour included.", set()),
    ("A pump repair for GBP 189.00.", set()),
    ("Pump repair from £198.", {"PRICE"}),
    ("Pump repair from €189.", {"PRICE"}),
    ("Pump repairs cost between £150-£189.", {"PRICE"}),
    ("We are on site within two days.", set()),
    ("We are on site within 48-hour windows.", set()),
    ("We are on site within 24 hours of your call.", {"NUMBER"}),
    ("On site in 24 to 48 hours.", {"NUMBER"}),
    ("We have repaired 1250 pumps.", set()),
    ("We have repaired more than 1,300 pumps.", {"NUMBER"}),
    ("We have repaired 12,500 pumps.", {"NUMBER"}),
    ("Founded in 1998 by Sam Miller.", set()),
    ("Founded in 1989 by Sam Miller.", {"NUMBER"}),
    ("Since May 1998.", set()),
    ("Opened on 03.05.1998.", set()),
    ("Opened on 1998-05-03.", set()),
    ("Opened on 4 May 1998.", {"DATE"}),
    ("Call +44 113 496 0000.", set()),
    ("Call +44 (0)113 496 0000.", set()),
    ("Call 0113 496 0001.", {"CONTACT"}),
    ("Write to sales@example.com.", {"CONTACT"}),
    ("Weekdays 7:00–17:00.", set()),
    ("Weekdays from 7am to 5pm.", set()),
    ("Weekdays 7 to 5 pm.", set()),
    ("Weekdays from 8 am to 5 pm.", {"TIME"}),
    ("Open 24/7.", {"PROMISE"}),
    ("ISO 9001 certified workshop.", set()),
    ("ISO 14001 certified workshop.", {"SEAL"}),
    ("Our award-winning team.", {"SEAL"}),
    ("The team is accredited by the trade body.", {"SEAL"}),
    ("Every repair is guaranteed for one year and costs £189.", set()),
    ("Every repair has a guarantee of 24 months.", {"NUMBER"}),
    ("Money-back promise on every repair.", {"PROMISE"}),
    ("Free delivery on all parts.", {"PROMISE"}),
    ("Rated 4.6/5 in 87 reviews.", set()),
    ("Rated 4.9/5 in 87 reviews.", {"RATING"}),
    ("Rated 4.6/5 in 870 reviews.", {"RATING"}),
    ("★★★★★ from our customers.", {"RATING"}),
    ("“The pump was running again before lunch and the price was exactly as agreed.”", set()),
    ("“The best workshop in the whole county, we recommend it to everybody.”", {"QUOTE", "SUPERLATIVE"}),
    ("Studies show that a serviced pump lasts longer.", {"STUDY"}),
    ("According to a recent survey most pumps fail in winter.", {"STUDY"}),
    ("Laut einer Studie halten gewartete Pumpen länger.", {"STUDY"}),
    ("The best workshop for pumps.", {"SUPERLATIVE"}),
    ("Der führende Anbieter für Pumpen.", {"SUPERLATIVE"}),
    ("Die Wartung kostet 1450,50 Euro im Jahr.", set()),
    ("Die Wartung kostet 1.540,50 € im Jahr.", {"PRICE"}),
    ("Der Techniker kommt innerhalb von 48 Stunden.", set()),
    ("Der Techniker kommt innerhalb von drei Tagen.", {"NUMBER"}),
    ("Meisterbetrieb seit 1998.", set()),
    ("TÜV-geprüft und Testsieger.", {"SEAL"}),
    ("Kostenlose Beratung vor Ort.", {"PROMISE"}),
    ("Die Prüfung dauert 1,5 Stunden.", set()),
    ("Der Verbrauch sinkt um 12,5 Prozent.", set()),
    ("Der Verbrauch sinkt um 25 %.", {"NUMBER"}),
    ("Delivery takes 5 days.", set()),
    ("Delivery takes 3-5 business days.", set()),
    ("Delivery takes 2-5 business days.", {"MOVED"}),  # Two days is known, but from the visit.
    ("The hall has 1200 m².", set()),
    ("Three reasons to call us, and 5 steps to a dry cellar.", set()),
    ("Repair costs [confirm price].", {"GAP"}),
    ("Lorem ipsum dolor sit amet.", {"GAP"}),
    ("Ask Max Mustermann for the TODO.", {"GAP"}),
    ("Put it on your TODO list and buy an XXL shirt.", set()),
    ("You may call us, and we march on.", set()),
    ("See https://example.com/2031/99-tips for more.", set()),
]


def page(body, head="", lang="en"):
    return f'<!doctype html><html lang="{lang}"><head><title>Pumps</title>{head}</head><body><main><h1>Pump repair</h1>{body}</main></body></html>'


def ld(**data):
    return f'<script type="application/ld+json">{json.dumps({"@context": "https://schema.org", **data})}</script>'


PRODUCT = dict(name="Pump", offers={"@type": "Offer", "price": "189", "priceCurrency": "GBP"})
# (name, new page, codes)
# Written after two rounds with sentences the rules had never met. They missed 22 of 60 and 28 of 50.
SENTENCES += [
    ("Our mechanics have thirty-five years of practice.", {"NUMBER"}), ("Seit über drei Jahrzehnten Ihr Partner.", {"NUMBER"}), ("Wir haben über zweihundert Pumpen gebaut.", {"NUMBER"}),
    ("Three out of four customers return.", {"NUMBER"}), ("Our pumps cut power use by half.", {"NUMBER"}), ("Jeder zweite Keller ist feucht.", {"NUMBER"}), ("Unsere Kunden sparen ein Drittel ihrer Kosten.", {"NUMBER"}),
    ("Our team has nine technicians.", {"NUMBER"}), ("We have 3 branches.", {"NUMBER"}), ("Join thousands of happy gardeners.", {"NUMBER"}), ("Most customers call again.", {"NUMBER"}), ("Twice as fast as other pumps.", {"NUMBER"}),
    ("Dr. Anna Berger checks every pump.", {"PERSON"}), ("Emma Clarke founded the workshop.", {"PERSON"}), ("Trusted by Siemens.", {"SEAL"}), ("As seen in Forbes and Wired.", {"SEAL"}), ("We are an official Bosch partner.", {"SEAL"}),
    ("Wissenschaftlich belegt: Pumpen sparen Strom.", {"STUDY"}), ("Climate-neutral delivery.", {"PROMISE"}), ("Klimaneutral produziert.", {"PROMISE"}), ("CO₂-neutral geliefert.", {"PROMISE"}), ("Made in Germany.", {"PROMISE"}),
    ("We answer within one working day.", {"NUMBER"}), ("Nobody in Leeds repairs pumps faster.", {"SUPERLATIVE"}),
    ("We plant a tree for every booking.", {"STATEMENT"}), ("Unsere Dichtungen sind vegan.", {"STATEMENT"}),
    # Ranges: both ends count, and the first one takes the unit of the second.
    ("Delivery takes three working days at most, usually within 3 working days.", set()), ("Delivery takes 3-8 working days.", {"NUMBER"}), ("Delivery takes between 3 and 5 working days.", set()), ("Delivery takes between 4 and 5 working days.", {"NUMBER"}),
    ("Pump repair costs 189-250 €.", {"PRICE"}), ("Pump repair costs between 150 and 189 €.", {"PRICE"}), ("Wartung zwischen 1.200 und 1.450,50 €.", {"PRICE"}),
    ("You do not pay for a quote, it is gratis.", {"MOVED"}), ("Free delivery of every pump.", {"PROMISE"}),
    # The same words without a fact.
    ("The first half of the course is theory.", set()), ("A quarter turn closes the valve.", set()), ("Third parties never see your address.", set()), ("Hundert Kleinigkeiten machen den Unterschied.", set()),
    ("The best time to drain a pump is autumn.", set()), ("Which certificates does a plumber need?", set()), ("Compare guarantees before you sign.", set()), ("One day the seal will wear out.", set()), ("Ask two technicians for a price.", set()),
    ("Feel free to call us.", set()), ("Our team looks forward to your visit.", set()), ("Wir freuen uns auf Ihren Besuch.", set()),
]
PAGES = [
    ("price only in the markup", page("<p>Pump</p>", ld(**{"@type": "Product"}, **dict(PRODUCT, offers={"@type": "Offer", "price": "199", "priceCurrency": "GBP"}))), {"PRICE"}),
    ("known price in the markup", page("<p>Pump</p>", ld(**{"@type": "Product"}, **PRODUCT)), set()),
    ("invented rating in the markup", page("<p>Pump</p>", ld(**{"@type": "Product"}, name="Pump", aggregateRating={"@type": "AggregateRating", "ratingValue": 4.9, "reviewCount": 312})), {"RATING"}),
    ("invented review in the markup", page("<p>Pump</p>", ld(**{"@type": "Product"}, name="Pump", review={"@type": "Review", "reviewBody": "Five stars from the whole team here"})), {"QUOTE"}),
    ("unknown author", page("<p>Pump</p>", ld(**{"@type": "Article"}, headline="Pumps", author={"@type": "Person", "name": "Dr. Jane Smith"})), {"PERSON"}),
    ("known author", page("<p>Pump</p>", ld(**{"@type": "Article"}, headline="Pumps", author={"@type": "Person", "name": "Sam Miller"})), set()),
    ("unknown author in a meta tag", page("<p>Pump</p>", '<meta name="author" content="Eve Stone">'), {"PERSON"}),
    ("invented description", page("<p>Pump</p>", '<meta name="description" content="Repairs from £99.">'), {"PRICE"}),
    ("invented alt text", page('<img src="a.jpg" alt="Our 45 technicians">'), {"NUMBER"}),
    ("testimonial by its class", page('<div class="testimonial"><p>They saved our production twice this winter.</p></div>'), {"QUOTE"}),
    ("indented text is no testimonial", page("<blockquote><p>Close the valve before the pump is opened.</p></blockquote>"), set()),
    ("block quote that speaks", page("<blockquote><p>They came at once and we would call them again.</p></blockquote>"), {"QUOTE"}),
    ("study with a link", page('<p>Studies show that <a href="https://example.org/study">serviced pumps last longer</a>.</p>'), set()),
    ("cells take their meaning from the row", page("<table><tr><td>Pump repair</td><td>£189</td></tr><tr><td>Maintenance a year</td><td>£240</td></tr></table>"), set()),
    ("cells in the wrong row", page("<table><tr><td>Yearly maintenance contract</td><td>£189</td></tr></table>"), {"MOVED"}),
    ("same words, other number", page("<p>Maintenance costs £189 a year.</p>"), {"PRICE"}),
    ("copyright line is no claim", page("<p>© 2031 Miller</p>"), set()),
    ("translated page keeps its facts", page("<p>Die Reparatur kostet 189 £.</p>", lang="de"), set()),
    ("script and hidden text are no claims", page('<script>var price = "£999";</script><p hidden>£998</p>'), set()),
]


def run_claim_cases(errors, tally):
    """Return the claim codes that were triggered. Failures are added to errors."""
    tool, triggered = "claim_check.py", set()

    def check(name, passed, detail=""):
        tally[tool] += 1
        if not passed:
            errors.append(f"{tool}: {name}: {str(detail)[:400]}")

    def run(*args, env=None):
        return subprocess.run([sys.executable, str(SCRIPTS / tool), *map(str, args)], capture_output=True, text=True, encoding="utf-8", env=env)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        def put(name, text):
            (tmp / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp / name).write_text(text, encoding="utf-8")
            return tmp / name

        def codes(result):
            found = {f["code"] for f in result["findings"]}
            triggered.update(found)
            return found
        known = put("known.txt", KNOWN)
        for sentence, expected in SENTENCES:
            result, _ = claim_check.examine(put("new.md", sentence), [known])
            check(sentence, codes(result) == expected, result["findings"] or "nothing reported")
        old = put("old/index.html", page("".join(f"<p>{line}</p>" for line in KNOWN.strip().splitlines())))
        for name, text, expected in PAGES:
            result, _ = claim_check.examine(put("page.html", text), [old])
            check(name, codes(result) == expected, result["findings"] or "nothing reported")

        # A new date on an old text, and facts that went missing.
        dated = ld(**{"@type": "Article"}, headline="Pumps", dateModified="2025-01-01")
        put("was/a.html", page("<p>Drain the pump before winter. Repair costs £189. Call 0113 496 0000.</p>", dated))
        put("fresh/a.html", page("<p>Drain the pump before winter. Repair costs £189. Call 0113 496 0000.</p>", dated.replace("2025", "2026")))
        put("edited/a.html", page("<p>Drain the pump and open the valve before winter. Call 0113 496 0000.</p>", dated.replace("2025", "2026")))
        check("new date, same text", codes(claim_check.examine(tmp / "fresh", [tmp / "was"])[0]) == {"FRESHENED"})
        result, _ = claim_check.examine(tmp / "edited", [tmp / "was"])
        check("price dropped with the rewrite", codes(result) == {"FACT_LOST"} and result["findings"][0]["claim"] == "£189", result)

        for name in ("SEAL", "PROMISE", "STUDY", "SUPERLATIVE", "GAP", "VAGUE", "MULTIPLE", "SHARE", "MANY", "COUNTED"):
            check(f"{name} needs a word to match", not getattr(claim_check, name).search("") and not getattr(claim_check, name).search("xq zv"))
        # The facts file.
        head = "| Fact | From | Date |\n| --- | --- | --- |\n"
        facts = put("facts.md", "# Facts\n\n" + head + "| Emergency call-out costs £320 | Owner, by phone | 2026-12-01 |\n| We reach Leeds within 4 hours \\| York within 6 hours | Price list | 12 May 2026 |\n")
        result, proofs = claim_check.examine(put("new.md", "An emergency call-out costs £320. York within 6 hours."), [], [facts])
        check("facts file proves a claim", not result["findings"] and {p["source"] for p in proofs} == {"Owner, by phone, 2026-12-01", "Price list, 12 May 2026"}, (result, proofs))
        result, _ = claim_check.examine(put("new.md", "Pump repair costs £320 including the first hour."), [known], [put("f2.md", head + "| Pump repair costs £320 including the first hour | Owner | 2026-12-01 |\n")])
        check("confirmed fact beats the old page", not result["findings"], result)
        for name, row in (("guess is no origin", "| Costs £5 | Estimated by Claude | 2026-12-01 |"), ("origin missing", "| Costs £5 |  | 2026-12-01 |"), ("date missing", "| Costs £5 | Owner | soon |"), ("no rows", "")):
            done = run(put("new.md", "Costs £5."), "--facts", put("bad.md", head + row + "\n"))
            check(name, done.returncode == 2 and "not completed" in done.stderr, done)

        # Command line.
        draft = put("draft.md", "Pump repair costs [confirm price]. We are on site within 48 hours.")
        check("open gap fails a page", run(draft, "--source", known).returncode == 1)
        check("open gap passes a draft", run(draft, "--source", known, "--draft").returncode == 0)
        done = run(put("lie.md", "Pump repair costs £99."), "--source", known, "--proof", tmp / "proof.md")
        check("unproven claim", done.returncode == 1 and "UNPROVEN: 1 fact" in done.stdout and "£189" in done.stdout, done)
        check("proof table", "| lie.md | £99 |" in (tmp / "proof.md").read_text(encoding="utf-8"))
        review = tmp / "proof.html"
        run(put("odd.html", page("<p>Pump repair costs £189 &amp; takes &lt;script&gt; 77 kg. Pump repair costs £189.</p>", '<meta name="description" content="Rated 4.8 out of 5 by 90 customers">')), "--source", known, "--proof", review)
        text = review.read_text(encoding="utf-8")
        check("proof page marks every fact", text.count('<mark class="ok">£189</mark>') == 2 and '<mark class="bad">77 kg</mark>' in text and "4.8 out of 5</mark>" in text, text[-1500:])
        run(put("de.md", "Wir backen seit 1952 Brot für die Stadt Kassel. Das Bauernbrot mit 1.000 g kostet 5,40 Euro."), "--source", put("alt.html", page("<p>Seit 1962 backen wir Brot in Kassel.</p><table><tr><td>Bauernbrot</td><td>1 kg</td><td>5,40 €</td></tr></table>")), "--proof", review)
        german = review.read_text(encoding="utf-8")
        check("proof page speaks the language of the text", '<html lang="de">' in german and "Woher jede Angabe stammt" in german, german[-1500:])
        check("proof page names the year in the source", "In der Quelle steht: “Seit 1962 backen wir" in german, german[-1500:])
        check("proof page shows the row of a cell", german.count("Bauernbrot 1 kg 5,40 €” · alt.html") == 2, german[-1500:])
        check("proof page runs no script", "<script" not in text and "&lt;script&gt;" in text, text[-1500:])
        summary = tmp / "summary.md"
        done = run(put("lie.md", "Pump repair costs £99 | 50% off for @someone."), "--source", known, "--github", env=dict(os.environ, GITHUB_STEP_SUMMARY=str(summary)))
        check("annotations for GitHub", done.stdout.count("::error title=") == 2 and "50%25" in done.stdout and "£99 \\| 50% off for @someone" in summary.read_text(encoding="utf-8"), done.stdout + summary.read_text(encoding="utf-8"))
        check("same page as its own source", run(tmp / "old", "--source", tmp / "old").returncode == 0)
        for name, args in (("no source named", [draft]), ("missing file", [tmp / "none.md", "--source", known]), ("unreadable type", [draft, "--source", put("a.pdf", "%PDF")]), ("empty folder", [draft, "--source", tmp / "nothing"])):
            (tmp / "nothing").mkdir(exist_ok=True)
            check(name, run(*args).returncode == 2)
    return triggered
