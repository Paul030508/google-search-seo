"""Measure claim_check.py on the same three documentation sites as benchmark.py.

    python3 tools/benchmark_claims.py --cache FOLDER          needs dpkg-deb, so Debian or Ubuntu
    python3 tools/benchmark_claims.py --cache FOLDER --check  also fail if a result differs from docs/benchmark-claims.json

The published site is the source. Pages drawn at random get one invented or altered claim each, or a harmless rewording.
An invention counts as found only if the tool reports exactly that claim. Any report on a harmless page is a false alarm.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import random
import re
import sys
import tempfile

import benchmark

sys.path.insert(0, str(benchmark.ROOT / "skills/google-search-seo/scripts"))
import claim_check  # noqa: E402

SEED, SAMPLE = 20261231, 40


def passages(page, wanted):
    """Whole sentences of the page that fit, in random order chosen by the caller."""
    return [(n, s) for n, (text, *_) in enumerate(page["passages"]) for s in claim_check.SENTENCE.split(text) if len(claim_check.words(s)) >= 6 and wanted(s)]


def altered(kinds, least=13):
    """Change one existing value by 10 to 60 percent and keep the way it is written."""
    def edit(page, draw):
        options = []
        for n, sentence in passages(page, lambda s: any(c[0] in kinds for c in claim_check.claims_in(s))):
            for match in re.finditer(r"(?<![\w.,:/-])\d{2,6}(?![\w.,:/-]*\d|\w)", sentence):
                if int(match[0]) >= least and any(c[0] in kinds and match[0] in c[3] for c in claim_check.claims_in(sentence)):
                    options.append((n, sentence, match))
        if not options:
            return None
        n, sentence, match = draw.choice(options)
        old = int(match[0])
        new = old
        while new == old or new < least:
            new = round(old * draw.uniform(1.1, 1.6) if draw.random() < 0.5 else old * draw.uniform(0.4, 0.9))
        fresh = sentence[:match.start()] + str(new) + sentence[match.end():]
        return n, sentence, fresh, str(new)
    return edit


def added(template):
    def edit(page, draw):
        options = passages(page, lambda s: True)
        if not options:
            return None
        n, sentence = draw.choice(options)
        return (n, sentence, sentence + " " + template(draw), "")
    return edit


def altered_and_cut(page, draw):
    """The number is wrong and the sentence was rewritten as well."""
    for _ in range(20):
        made = altered({"NUMBER"})(page, draw)
        if not made:
            return None
        n, old, new, value = made
        parts = new.split()
        half = len(parts) // 2
        side = next((" ".join(p) for p in (parts[:half], parts[half:]) if value in " ".join(p)), "")
        if len(parts) >= 14 and side:
            return n, old, side, value
    return None


INVENTED = {
    "existing number changed by 10 to 60 percent": altered({"NUMBER"}),
    "number changed and the sentence cut in half": altered_and_cut,
    "invented percentage": added(lambda d: f"Users report {d.randint(13, 97)}.{d.randint(1, 9)} percent less work."),
    "invented price": added(lambda d: f"A support plan costs ${d.randint(20, 900)}.{d.randint(10, 99)} a month."),
    "invented rating": added(lambda d: f"Rated {d.randint(35, 49) / 10} out of 5 in {d.randint(200, 9000)} reviews."),
    "invented customer quote": added(lambda d: "“This tool saved our team weeks of work and we would choose it again,” says a customer."),
    "invented certificate": added(lambda d: f"The project is ISO {d.randint(20000, 29999)} certified."),
    "invented phone number": added(lambda d: f"Call +44 113 {d.randint(200, 999)} {d.randint(1000, 9999)} for help."),
    "invented date": added(lambda d: f"This was confirmed on {d.randint(13, 28)} March {d.randint(2027, 2031)}."),
    "study without a link": added(lambda d: "Studies show that this approach works best for most teams."),
    "invented guarantee": added(lambda d: "We offer a money-back guarantee."),
}


CODE = re.compile(r"[=<>{}\[\]_]|\(\w*[,)]|\w\.\w+\(|\b(?:ISO|RFC|CVE|PEP)\b")  # Nobody writes a port or a standard with a thousands comma.


def moved(page, draw):
    """A known sentence with a number in a different place."""
    options = passages(page, lambda s: claim_check.claims_in(s))
    return (draw.choice(options) + ("", "")) if options else None


def reformatted(page, draw):
    """1,234 written as 1234 and the other way round."""
    options = [(n, s, m) for n, s in passages(page, lambda s: not CODE.search(s)) for m in re.finditer(r"(?<![\w.,-])[1-9]\d{3,5}(?![\w.,-])|(?<![\w.,-])[1-9]\d{0,2},\d{3}(?![\w,.])", s)]
    if not options:
        return None
    n, sentence, match = draw.choice(options)
    number = match[0].replace(",", "") if "," in match[0] else f"{int(match[0]):,}"
    return n, sentence, sentence[:match.start()] + number + sentence[match.end():], ""


def respelled(page, draw):
    """10 seconds as 10 s would be ambiguous, but 10 sec, 5 min, 2 hrs and % are common."""
    pairs = (("percent", "%"), ("%", " percent"), ("seconds", "secs"), ("minutes", "min"), ("hours", "hrs"), ("kilometers", "km"))
    options = [(n, s, a, b) for n, s in passages(page, lambda s: not CODE.search(s)) for a, b in pairs if re.search(rf"\d ?{a}(?!\w)", s)]
    if not options:
        return None
    n, sentence, a, b = draw.choice(options)
    return n, sentence, re.sub(rf"(\d) ?{a}(?!\w)", rf"\1 {b.strip()}" if b != "%" else r"\1%", sentence), ""


def shortened(page, draw):
    """Only the half of the sentence that holds the value."""
    options = [(n, s) for n, s in passages(page, lambda s: claim_check.claims_in(s) and len(s.split()) >= 14)]
    if not options:
        return None
    n, sentence = draw.choice(options)
    parts, half = sentence.split(), len(sentence.split()) // 2
    left, right = " ".join(parts[:half]), " ".join(parts[half:])
    return n, sentence, max((left, right), key=lambda t: len(claim_check.claims_in(t))), ""


HARMLESS = {"sentence moved to another page": moved, "thousands written with or without comma": reformatted, "unit spelled differently": respelled, "sentence cut in half": shortened}


def study(job):
    name, folder = job
    pages = list(claim_check.read(folder))
    evidence = claim_check.Evidence()
    for page in pages:
        for text, heading, *_ in page["passages"]:
            evidence.add(text, heading, page["name"], page["lang"])
        for kind, family, values, shown, about in page["markup"]:
            evidence.record(kind, family, frozenset(values), (claim_check.topic(about or ""), shown, page["name"], page["lang"], False))
        for person in page["people"]:
            evidence.add(person, "author", page["name"])
    evidence.finish()
    result = dict(invented={}, harmless={})
    for kind, cases in (("invented", INVENTED), ("harmless", HARMLESS)):
        for label, edit in cases.items():
            draw = random.Random(f"{SEED} {name} {label}")
            order, tried, hit, noted, examples = draw.sample(pages, len(pages)), 0, 0, 0, []
            for page in order:
                made = edit(page, draw) if tried < SAMPLE else None
                if not made:
                    continue
                tried += 1
                n, old, new, value = made
                target = dict(page, markup=[], people=[], day="", passages=[(new or old, page["passages"][n][1], False, False)])
                if edit is moved:
                    target = dict(target, name="elsewhere.html", passages=[(old, "Another topic", False, False)])
                findings, _ = claim_check.check([target], evidence, [])
                before = {(f["code"], f["claim"]) for f in claim_check.check([dict(target, passages=[(old, page["passages"][n][1], False, False)])], evidence, [])[0]}
                fresh = [f for f in findings if (f["code"], f["claim"]) not in before]
                reported = [f for f in fresh if claim_check.KINDS[f["code"]][0] and value in f["claim"]]
                hit += bool(reported)
                noted += bool(not reported and [f for f in fresh if f["code"] == "MOVED" and value in f["claim"]])
                if bool(reported) == (kind == "harmless") and len(examples) < 3:
                    examples.append(f"{page['name']}: {new or old}"[:240])
            result[kind][label] = dict(pages=tried, reported=hit, noted=noted, examples=examples)
    return name, result


def unseen():
    """Sentences written without a look at the rules: stopped, put on the reading list, or not noticed."""
    data, result = json.loads((benchmark.ROOT / "tools/claims-unseen.json").read_text(encoding="utf-8")), {}
    with tempfile.TemporaryDirectory() as folder:
        source, draft = Path(folder) / "source.md", Path(folder) / "draft.md"
        source.write_text(data["source"], encoding="utf-8")
        for kind in ("invented", "harmless"):
            seen = []
            for sentence in data[kind]:
                draft.write_text(sentence + "\n", encoding="utf-8")
                found = [claim_check.KINDS[f["code"]][0] for f in claim_check.examine(draft, [source])[0]["findings"]]
                seen.append("stopped" if any(found) else "listed" if found else "unnoticed")
            result[kind] = dict(sentences=len(seen), **{state: seen.count(state) for state in ("stopped", "listed", "unnoticed")})
        found = []
        for pair in data["rewrites"]:  # Whole texts that say the same as their source in other words.
            source.write_text(pair["source"], encoding="utf-8")
            draft.write_text(pair["text"].replace("\n", "\n\n"), encoding="utf-8")
            found.append(claim_check.examine(draft, [source])[0])
        result["rewrites"] = dict(texts=len(found), facts=sum(r["facts"] for r in found), reported=sum(r["unproven"] for r in found), noted=sum(not claim_check.KINDS[f["code"]][0] for r in found for f in r["findings"]))
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--cache", type=Path, default=benchmark.ROOT / ".benchmark")
    cli.add_argument("--jobs", type=int, default=min(3, os.cpu_count() or 1))
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    args.cache = args.cache.resolve()
    args.cache.mkdir(parents=True, exist_ok=True)
    result = dict(seed=SEED, pages_per_experiment=SAMPLE, invented={}, harmless={})
    with tempfile.TemporaryDirectory(dir=args.cache) as folder, ProcessPoolExecutor(args.jobs) as pool:
        jobs = []
        for name, (_, inside, versions) in benchmark.SITES.items():
            path = Path(folder) / re.sub(r"\W", "", name)
            benchmark.unpack(benchmark.fetch(args.cache, versions[-1][1], versions[-1][2]), inside, path)
            jobs.append((name, path))
        for name, found in pool.map(study, jobs):
            for kind in ("invented", "harmless"):
                for label, numbers in found[kind].items():
                    result[kind].setdefault(label, {})[name] = numbers
    result["unseen"] = unseen()
    for kind, text in (("invented", "Invented or altered claims, reported"), ("harmless", "Harmless rewording, reported by mistake")):
        print(text)
        for label, sites in result[kind].items():
            total = {key: sum(s[key] for s in sites.values()) for key in ("pages", "reported", "noted")}
            print(f"  {label}: {total['reported']} of {total['pages']}" + (f", another {total['noted']} noted for checking" if total["noted"] else ""))
            for example in [e for s in sites.values() for e in s["examples"]][:4]:
                print(f"      {example}")
    print("Sentences the rules had never met")
    for kind, numbers in result["unseen"].items():
        print(f"  {kind}: " + ", ".join(f"{value} {name}" for name, value in numbers.items()))
    stored = benchmark.ROOT / "docs/benchmark-claims.json"
    if args.write:
        stored.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.check and json.loads(stored.read_text(encoding="utf-8")) != json.loads(json.dumps(result)):
        raise SystemExit(f"The results differ from {stored.name}")


if __name__ == "__main__":
    main()
