#!/usr/bin/env python3
"""Turn a saved site review into one page to hand to an owner, a client or a developer.

Writes a single HTML file without scripts or outside files, or Markdown. It shows counts, never an invented score.

Usage:
    python3 scripts/site_review.py COPY --save review.json
    python3 scripts/seo_report.py review.json report.html [--notes notes.json] [--name "Example Ltd"]

notes.json holds what the reader needs in plain words, in the reader's language:
    {"summary": "…", "CANONICAL_TARGET": {"why": "…", "fix": "text or code to paste"}, "skip": ["TITLE_CUT"]}
"""
import argparse
import html
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

LEVELS = (("high", "Fix first"), ("medium", "Fix next"), ("low", "When there is time"))
STYLE = """
:root{color-scheme:light dark;--ink:#1c2430;--soft:#5b6675;--line:#d9dee5;--back:#fff;--card:#f6f8fa;--high:#b3261e;--medium:#8a5a00;--low:#3d6b4f}
@media(prefers-color-scheme:dark){:root{--ink:#e6eaf0;--soft:#a3adba;--line:#36404d;--back:#12171e;--card:#1b222c;--high:#ff8a80;--medium:#f0b95c;--low:#8fcfa8}}
body{margin:0;background:var(--back);color:var(--ink);font:16px/1.55 system-ui,sans-serif}main{max-width:860px;margin:auto;padding:2.5rem 1.25rem}
h1{font-size:1.8rem;margin:0 0 .3rem}h2{margin:2.4rem 0 .8rem;font-size:1.25rem}h3{margin:0 0 .4rem;font-size:1.02rem}p{margin:.4rem 0}
.soft{color:var(--soft)}.counts{display:flex;flex-wrap:wrap;gap:1.6rem;margin:1.4rem 0}.counts b{display:block;font-size:1.7rem;font-variant-numeric:tabular-nums}
article{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:1rem 1.15rem;margin:.8rem 0;break-inside:avoid}
.high b{color:var(--high)}.medium b{color:var(--medium)}.low b{color:var(--low)}ul{margin:.5rem 0;padding-left:1.15rem}li{overflow-wrap:anywhere;margin:.2rem 0}
code{font-size:.85em}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:var(--back);border:1px solid var(--line);border-radius:6px;padding:.7rem;font-size:.85rem}
table{border-collapse:collapse;width:100%;font-size:.9rem}td,th{text-align:left;padding:.4rem .5rem;border-bottom:1px solid var(--line);overflow-wrap:anywhere}.wide{overflow-x:auto}
@media print{body{font-size:11pt}article{border-color:#bbb}}
"""


def readable(code):
    return code.replace("_", " ").capitalize()


def load(path, kind):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} holds no {kind}.")
    return data


def prepare(review, notes):
    """Everything both formats need, checked once."""
    try:
        scope, hidden = review["scope"], set(notes.get("skip", ()))
        items = []
        for item in review["plan"]:
            if item["code"] in hidden:
                continue
            note = notes.get(item["code"], {})
            if not isinstance(note, dict):
                raise ValueError(f"The note for {item['code']} needs “why” or “fix”.")
            items.append(dict(level=item["priority"], title=str(note.get("title") or readable(item["code"])), code=item["code"], pages=int(item["pages"]), why=str(note.get("why", "")),
                              action=str(item["action"]), retest=str(item["retest"]), fix=str(note.get("fix", "")), impressions=item.get("impressions"),
                              examples=[(str(e["page"]), str(e["detail"])) for e in item["examples"]]))
        facts = dict(site=str(scope["base_url"]), pages=int(scope["pages"]), indexable=int(scope["indexable"]), complete=bool(scope["complete"]))
        links = [tuple(str(s[k]) for k in ("source", "words", "target")) for s in review.get("link_suggestions", ())]
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"This is no review saved with site_review.py --save ({error}).") from None
    unknown = set(notes) - {"summary", "skip"} - {item["code"] for item in review["plan"]}
    if unknown:
        raise ValueError(f"The notes name findings the review does not have: {', '.join(sorted(unknown))}.")
    return facts, items, links, str(notes.get("summary", "")), sorted(hidden)


def as_html(facts, items, links, summary, hidden, name):
    e = html.escape
    out = [f"<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><meta name=\"robots\" content=\"noindex\">"
           f"<title>SEO review: {e(name)}</title><style>{STYLE}</style></head><body><main><h1>SEO review: {e(name)}</h1>"
           f"<p class=\"soft\">{e(facts['site'])} · {facts['pages']} pages read, {facts['indexable']} open to Google" + ("" if facts["complete"] else " · partial copy, so missing pages prove nothing") + "</p>"]
    if summary:
        out.append("".join(f"<p>{e(part)}</p>" for part in summary.split("\n\n")))
    out.append("<div class=\"counts\">" + "".join(f"<div class=\"{level}\"><b>{sum(i['level'] == level for i in items)}</b>{label}</div>" for level, label in LEVELS) + "</div>")
    for level, label in LEVELS:
        chosen = [i for i in items if i["level"] == level]
        if chosen:
            out.append(f"<h2>{label}</h2>")
        for i in chosen:
            out.append(f"<article class=\"{level}\"><h3>{e(i['title'])} <span class=\"soft\">· {i['pages']} page{'s' if i['pages'] != 1 else ''}"
                       + (f", {i['impressions']} impressions" if i["impressions"] is not None else "") + "</span></h3>" + (f"<p>{e(i['why'])}</p>" if i["why"] else "") + "<ul>"
                       + "".join(f"<li><code>{e(urlsplit(page).path or page)}</code> {e(detail)}</li>" for page, detail in i["examples"]) + "</ul>"
                       + f"<p><strong>Do:</strong> {e(i['action'])}</p>" + (f"<pre>{e(i['fix'])}</pre>" if i["fix"] else "") + f"<p class=\"soft\">Done when: {e(i['retest'])}</p></article>")
    if links:
        out.append("<h2>Internal links to add</h2><div class=\"wide\"><table><tr><th>On</th><th>Link these words</th><th>To</th></tr>"
                   + "".join(f"<tr><td>{e(urlsplit(a).path)}</td><td>{e(b)}</td><td>{e(urlsplit(c).path)}</td></tr>" for a, b, c in links) + "</table></div>")
    out.append("<p class=\"soft\">Every line is a lead found in the delivered pages, to be checked before a change. It says nothing about Google's index, rankings or traffic."
               + (f" Left out on purpose: {e(', '.join(hidden))}." if hidden else "") + "</p></main></body></html>\n")
    return "".join(out)


def as_markdown(facts, items, links, summary, hidden, name):
    def clean(text):
        return " ".join(text.split()).replace("|", "\\|").replace("<", "&lt;")
    out = [f"# SEO review: {clean(name)}", f"{facts['site']} · {facts['pages']} pages read, {facts['indexable']} open to Google" + ("" if facts["complete"] else " · partial copy")]
    if summary:
        out.append(summary)
    for level, label in LEVELS:
        chosen = [i for i in items if i["level"] == level]
        if chosen:
            out.append(f"## {label}")
        for i in chosen:
            fence = "`" * max(3, 1 + max((len(run) for run in "".join(c if c == "`" else " " for c in i["fix"]).split()), default=0))
            out.append(f"### {clean(i['title'])} ({i['pages']})\n\n" + (clean(i["why"]) + "\n\n" if i["why"] else "")
                       + "\n".join(f"- [ ] `{(urlsplit(page).path or page).replace('`', '')}` {clean(detail)}" for page, detail in i["examples"])
                       + f"\n\n**Do:** {i['action']}" + (f"\n\n{fence}\n{i['fix']}\n{fence}" if i["fix"] else "") + f"\n\nDone when: {i['retest']}")
    if links:
        out.append("## Internal links to add\n\n| On | Words | To |\n|---|---|---|\n" + "\n".join(f"| {clean(a)} | {clean(b)} | {clean(c)} |" for a, b, c in links))
    if hidden:
        out.append(f"Left out on purpose: {', '.join(hidden)}.")
    return "\n\n".join(out) + "\n"


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("review", type=Path)
    cli.add_argument("output", type=Path, help="New file ending in .html or .md")
    cli.add_argument("--notes", type=Path)
    cli.add_argument("--name", help="Name shown in the heading, default the host")
    args = cli.parse_args()
    if args.output.suffix.lower() not in {".html", ".md"}:
        cli.error("End the output name in .html or .md")
    try:
        parts = prepare(load(args.review, "review"), load(args.notes, "notes") if args.notes else {})
        write = as_html if args.output.suffix.lower() == ".html" else as_markdown
        with open(args.output, "x", encoding="utf-8") as target:
            target.write(write(*parts, args.name or urlsplit(parts[0]["site"]).netloc))
    except FileExistsError:
        print(f"Report not written: {args.output} exists. Choose a new name.", file=sys.stderr)
        return 2
    except (OSError, ValueError, RecursionError) as error:
        print(f"Report not written: {error}", file=sys.stderr)
        return 2
    print(f"Wrote {args.output} with {len(parts[1])} findings. The reader sees it without any tool.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
