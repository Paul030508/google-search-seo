"""Feed damaged input to every offline tool. None may crash, hang or change its input.

    python3 tools/fuzz.py                       about a minute, always the same 1,000 inputs
    python3 tools/fuzz.py --rounds 20000 --seed 7

A tool may report findings (exit 0 or 1) or refuse the input with a reason (exit 2). Everything else is a bug: an exception,
a run over 20 seconds, output that is no JSON, or a different answer for the same input.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import contextlib
import importlib
import io
import json
import os
from pathlib import Path
import random
import shutil
import signal
import sys
import tempfile
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/google-search-seo/scripts"))
BASE = "https://example.com/"
SECONDS = 20
LOG = '66.249.66.1 - - [{d:02d}/Dec/2026:10:00:00 +0000] "GET {p} HTTP/1.1" {s} 512 "-" "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"\n'
NASTY = [b"", b"\x00", b"<", b">", b"\"", b"'", b"\xff\xfe", b"\xed\xa0\x80", b"\xef\xbb\xbf", b"&#xD800;", b"&#99999999999;", b"&", b"<!--", b"-->", b"<![CDATA[", b"</", b"<svg>", b"</main>", b"<body>", b"<template>",
         b"9" * 400, b"9" * 5000, b"1e999", b"-0", b"NaN", b"null", b"[]", b"{}", b"true", b"[[", b"}}", b"${x}", b"{{", b"%", b"%00", b"%zz", b"//", b"///", b"http://[", b"http://[::1", b"https://\xc3\xa4.example:99999/", b"javascript:", b"data:,",
         b"../../..", b"?", b"#", b"\r", b"\n\n", b"\t", b" " * 50, "\u202e".encode(), "٣٤٥".encode(), "²".encode(), "€".encode(), b",", b";", b"|", b"\\", b"<div>" * 3000, b"[" * 3000, b"<table><tr><td>", b"hreflang=", b" hidden ", b"@type",
         b"\"@graph\":", b"<script type=\"application/ld+json\">", b"</script>", b"0000-00-00", b"99/99/9999", b"24:99", b"+49 (0) ", b"(((((((((", b"a" * 30000, b"*", b"$", b":path*", b":", b"(?P<x>", b"[confirm x]"]
# A pattern that backtracks takes minutes on these.
ENDLESS = [part * (40_000 // len(part)) for part in (b"1,", b"1.1.", b"1 ", b"a.b.", b"a@b.", b"\"a ", b"a-", b"&a", b"<a ", b"< ", b"[a](", b"{{", b"%{", b"${a", b"1:1:", b"+49 1 ", "€ 1 ".encode(), b"/a", b"a | ", b"a=", b"\\\"", b":a", b"*/")]


def spoil(data, draw):
    """One to four changes anywhere in the file."""
    for _ in range(draw.choice((1, 1, 2, 4))):
        at = draw.randrange(len(data) + 1)
        upto = min(len(data), at + draw.choice((1, 3, 20, 200, 2000)))
        way = draw.randrange(7)
        if way == 0:
            data = data[:at] + data[upto:]
        elif way == 1:
            data = data[:at]
        elif way == 2:
            data = data[:at] + data[at:upto] * draw.choice((2, 5, 30)) + data[upto:]
        elif way == 3:
            data = data[:at] + bytes(draw.randrange(256) for _ in range(draw.randrange(1, 12))) + data[upto:]
        else:
            data = data[:at] + draw.choice(ENDLESS if draw.random() < 0.15 else NASTY) + data[at if way < 6 else upto:]
    return data


def spoil_json(data, draw):
    """Valid JSON with values of the wrong kind."""
    tree = json.loads(data)
    places, pending = [], [tree]
    while pending:
        node = pending.pop()
        for key in (list(node) if isinstance(node, dict) else range(len(node))):
            places.append((node, key))
            if isinstance(node[key], (dict, list)):
                pending.append(node[key])
    for _ in range(draw.choice((1, 2, 5))):
        node, key = draw.choice(places)
        node[key] = draw.choice((None, "", "x", -1, 1e308, [], {}, [None], {"@type": None}, True, "https://[", ["a", 3], {"@type": ["Product", 5]}, "9" * 400))
    return json.dumps(tree).encode()


def corpus(folder):
    """A small set of valid inputs to start from. Returns [(tool, arguments, folder or file to damage)]."""
    makeover = ROOT / "examples/makeover"
    shutil.copytree(makeover / "before", folder / "old")
    shutil.copytree(makeover / "after", folder / "new")
    shutil.copy(makeover / "facts.md", folder / "facts.md")
    shutil.copy(ROOT / "examples/claims/draft.md", folder / "draft.md")
    for name in ("before.csv", "after.csv"):
        shutil.copy(ROOT / "examples/traffic" / name, folder / name)
    (folder / "new/_redirects").write_text("/old/* /services/:splat 301\n/a /b 302!\n")
    (folder / "new/_headers").write_text("/private/*\n  X-Robots-Tag: noindex\n")
    (folder / "rules").mkdir()
    (folder / "rules/vercel.json").write_text('{"redirects":[{"source":"/blog/:slug","destination":"/articles/:slug","permanent":true},{"source":"/docs/:path*","destination":"/manual/:path*"}]}')
    (folder / "rules/netlify.toml").write_text('[[redirects]]\n  from = "/old/*"\n  to = "/new/:splat"\n  status = 301\n')
    (folder / "rules/map.csv").write_text("from,to\n/a,/b\nhttps://example.com/x,/y/\n")
    (folder / "logs").mkdir()
    (folder / "logs/access.log").write_text("".join(LOG.format(d=1 + n % 28, p=p, s=s) for n, (p, s) in enumerate([("/", 200), ("/services/", 200), ("/old/", 404), ("/x?sort=a", 200), ("/a", 301)] * 8)))
    (folder / "logs/json.log").write_text("".join(json.dumps(dict(ts=1764583200 + n, request=dict(client_ip="66.249.66.1", host="example.com", uri=u, headers={"User-Agent": ["Googlebot/2.1"]}), status=200)) + "\n" for n, u in enumerate(["/", "/services/", "/%c3%bc/?a=1"])))
    run("seo_guard", [folder / "new", "--base-url", BASE, "--save", folder / "lock.json"])
    run("site_review", [folder / "new", "--base-url", BASE, "--save", folder / "review.json"])
    new, old = folder / "new", folder / "old"
    return [
        ("seo_guard", [new, "--base-url", BASE, "--against", folder / "lock.json", "--json"], new),
        ("seo_guard", [new, "--base-url", BASE, "--against", folder / "lock.json", "--json"], folder / "lock.json"),
        ("seo_guard", [new, "--base-url", BASE, "--against", folder / "lock.json", "--json", *[x for f in ("vercel.json", "netlify.toml", "map.csv") for x in ("--redirects", folder / "rules" / f)]], folder / "rules"),
        ("claim_check", [new, "--source", old, "--facts", folder / "facts.md", "--proof", folder / "proof.html", "--json"], new),
        ("claim_check", [new, "--source", old, "--facts", folder / "facts.md", "--json"], old),
        ("claim_check", [folder / "draft.md", "--source", old, "--facts", folder / "facts.md", "--proof", folder / "proof.html"], folder / "draft.md"),
        ("claim_check", [folder / "draft.md", "--source", old, "--facts", folder / "facts.md", "--json"], folder / "facts.md"),
        ("site_review", [new, "--base-url", BASE, "--json"], new),
        ("site_read", [new, "--base-url", BASE, "--facts"], new),
        ("site_read", [new, "--base-url", BASE, "--table", "*"], new),
        ("site_review", [new, "--base-url", BASE, "--compare", folder / "review.json", "--json"], folder / "review.json"),
        ("seo_audit", [new, "--base-url", BASE, "--json"], new),
        ("gsc_compare", [folder / "before.csv", folder / "after.csv"], folder / "after.csv"),
        ("gsc_opportunities", [folder / "after.csv", "--brand", "Miller", "--site", new, "--base-url", BASE], folder / "after.csv"),
        ("log_review", [folder / "logs", "--site", new, "--base-url", BASE, "--json"], folder / "logs"),
    ]


class TooSlow(Exception):
    pass


def run(tool, args):
    """(exit code, output, errors) of the tool, called in this process because starting Python 1,000 times is slow."""
    module, out, err = importlib.import_module(tool), io.StringIO(), io.StringIO()
    before, sys.argv = sys.argv, [tool, *map(str, args)]
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = module.main()
            except SystemExit as end:
                code = end.code
    finally:
        sys.argv = before
    return (code if isinstance(code, int) else 0 if code is None else 2), out.getvalue(), err.getvalue()


def batch(job):
    seed, rounds = job
    draw, problems = random.Random(seed), []

    def late(*_):
        raise TooSlow
    if hasattr(signal, "SIGALRM"):
        signal.signal(signal.SIGALRM, late)
    with tempfile.TemporaryDirectory() as folder:
        cases = corpus(Path(folder))
        for number in range(rounds):
            tool, args, target = cases[number % len(cases)]
            files = [target] if target.is_file() else sorted(p for p in target.rglob("*") if p.suffix in {".html", ".json", ".toml", ".csv", ".log", ".txt", ".xml", ""} and p.is_file())
            file = draw.choice(files)
            original = file.read_bytes()
            damaged = spoil_json(original, draw) if file.suffix == ".json" and draw.random() < 0.7 else spoil(original, draw)
            file.write_bytes(damaged)
            wrong, said = "", ""
            try:
                if hasattr(signal, "SIGALRM"):
                    signal.alarm(SECONDS)
                code, said, error = run(tool, args)
                if code not in (0, 1, 2):
                    wrong = f"exit code {code}"
                elif code == 2 and not error.strip() and "READ_ERROR" not in said:
                    wrong = "exit 2 without a reason"
                elif code != 2 and not said.strip():
                    wrong = "no output"
                elif code != 2 and said.lstrip().startswith("{"):
                    json.loads(said)
                if not wrong and number % 10 == 0 and run(tool, args)[:2] != (code, said):
                    wrong = "another answer for the same input"
                if not wrong and file.read_bytes() != damaged:
                    wrong = "the tool changed its input"
            except TooSlow:
                wrong = f"more than {SECONDS} seconds"
            except Exception:  # noqa: BLE001  Whatever escapes from a tool is what this script looks for.
                wrong = traceback.format_exc(limit=-3)
            finally:
                if hasattr(signal, "SIGALRM"):
                    signal.alarm(0)
            if wrong:
                keep = Path(tempfile.gettempdir()) / f"fuzz-{tool}-{seed}-{number}{file.suffix or '.txt'}"
                keep.write_bytes(damaged)
                problems.append((tool, file.name, wrong, str(keep)))
            file.write_bytes(original)
    return rounds, problems


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--rounds", type=int, default=1000)
    cli.add_argument("--seed", type=int, default=20261231)
    cli.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1))
    args = cli.parse_args()
    size = 65  # A multiple of the cases, so that each of them gets the same share.
    jobs = [(args.seed * 1000 + n, size) for n in range(-(-args.rounds // size))]
    with ProcessPoolExecutor(args.jobs) as pool:
        results = list(pool.map(batch, jobs))
    problems, seen = [p for _, found in results for p in found], set()
    for tool, name, wrong, keep in problems:
        last = wrong.strip().splitlines()[-1]
        if (tool, last[:60]) not in seen:
            seen.add((tool, last[:60]))
            print(f"{tool}, damaged {name}, input kept as {keep}\n    " + wrong.strip().replace("\n", "\n    "))
    print(f"{'FAILED' if problems else 'PASS'} — {sum(n for n, _ in results)} damaged inputs, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
