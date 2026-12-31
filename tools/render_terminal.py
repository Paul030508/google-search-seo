"""Draw a saved command and its real output as an SVG terminal. check_examples.py keeps output and drawing in step.

    python3 tools/render_terminal.py            write docs/images/guard-terminal.svg
"""
from html import escape
from pathlib import Path
import re
import textwrap

ROOT = Path(__file__).resolve().parents[1]
SOURCE, TARGET = ROOT / "examples/guard/output.txt", ROOT / "docs/images/guard-terminal.svg"
COMMAND = "python3 seo_guard.py build --base-url https://example.com/ --against seo.lock.json"
WIDTH, LINE, LEFT, TOP, COLUMNS = 1200, 29, 40, 104, 104


def colored(line):
    """Colour one line. The words stay exactly as the tool printed them."""
    if line.startswith("BLOCKED"):
        head, rest = line.split(":", 1)
        return f'<tspan class="bad">{escape(head)}:</tspan><tspan class="strong">{escape(rest)}</tspan>'
    match = re.match(r"(\s*)\[([A-Z_]+)\](.*)", line)
    if match:
        return f'{match[1]}<tspan class="code">[{match[2]}]</tspan><tspan class="strong">{escape(match[3])}</tspan>'
    if line.strip() == "BLOCKING":
        return f'<tspan class="bad">{line}</tspan>'
    if line.strip().startswith("Fix:"):
        return f'<tspan class="fix">{escape(line)}</tspan>'
    match = re.match(r"(\s+)(/\S*)(.*)", line)
    if match:
        return f'{match[1]}<tspan class="path">{escape(match[2])}</tspan>{escape(match[3])}'
    return escape(line)


def draw():
    lines = ["$ " + COMMAND, ""]
    for line in SOURCE.read_text(encoding="utf-8").rstrip().splitlines():
        indent = re.match(r"\s*", line)[0]
        lines += textwrap.wrap(line, COLUMNS, subsequent_indent=indent, break_long_words=False) or [""]
    height = TOP + LINE * len(lines) + 14
    rows = "\n".join(f'  <text x="{LEFT}" y="{TOP + LINE * n}">{colored(line)}</text>' for n, line in enumerate(lines) if line)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" role="img" aria-labelledby="t d">
  <title id="t">SEO guard stops a build</title>
  <desc id="d">{escape(SOURCE.read_text(encoding="utf-8").splitlines()[0])} Real output for the example in examples/guard.</desc>
  <style>
    text {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace; font-size: 17.5px; fill: #b9cdc6; white-space: pre }}
    .strong {{ fill: #fff }}
    .bad {{ fill: #ff9b8a; font-weight: 700 }}
    .code {{ fill: #ffd08a; font-weight: 700 }}
    .fix {{ fill: #9fe0b8 }}
    .path {{ fill: #fff }}
  </style>
  <rect width="{WIDTH}" height="{height}" rx="16" fill="#10251f"/>
  <path d="M0 16a16 16 0 0 1 16-16h{WIDTH - 32}a16 16 0 0 1 16 16v36H0z" fill="#1b3a32"/>
  <circle cx="30" cy="26" r="7" fill="#4d6f65"/><circle cx="54" cy="26" r="7" fill="#4d6f65"/><circle cx="78" cy="26" r="7" fill="#4d6f65"/>
  <text x="{WIDTH // 2}" y="32" text-anchor="middle">pull request, before merge</text>
{rows}
</svg>
"""


if __name__ == "__main__":
    TARGET.write_text(draw(), encoding="utf-8")
    print(f"Wrote {TARGET.relative_to(ROOT)}")
