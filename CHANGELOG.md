# Changelog

## 8.3.0

**License change.** This version moves from the MIT License to the [PolyForm Shield License 1.0.0 with additional permissions](LICENSE). Using, changing and sharing the skill for free stays allowed, including in paid client work. Selling it or releasing it under another name does not. Versions 8.2.3 and earlier keep the MIT License.

- Test every finding code. The suite grew from 209 to 238 offline cases and now fails if a code has no case that triggers it. Before this version, 26 of the 98 codes had none.
- Route source checks, data extraction and browser steps to their guides directly from the skill.
- Provide the HTML and JSON-LD templates and the worked cases in English.
- Pin the workflow to `ubuntu-24.04`. The Python 3.9 job had failed before running any test because the newer default image has no Python 3.9.
- Run the browser inspector self-test, and check links and numbers in the documentation on every change.

## 8.2.3

- Read French query CSVs and ZIPs alongside English and German exports. Reject repeated CTR and position columns before comparing counts.
- Add a [two-language site](examples/hreflang/) to reproduce a missing return link and a [PowerShell quick start](examples/README.md#windows).
- Include the author in the standalone skill metadata and check the package credits at build time.

## 8.2.2

First public release from this repository. The Claude Code plugin and the standalone Claude.ai ZIP share one skill folder.

- Treat embedded JSON and import maps as data when checking for empty JavaScript pages. A fallback heading inside `noscript` no longer hides an otherwise empty app.
- Avoid false missing-price and missing-rating warnings on typed JSON-LD references. Detect empty offer objects and incorrectly formatted currency codes.
- Distinguish invalid date strings from expired offers and recognize older `.htm` entry pages.
- Preserve the original source archive. Add offline examples, package verification and 12 regression cases for 200 offline cases in total.

## 8.2.1

The pre-publication version added page creation and live review workflows, product and event checks, a source attribution index and a Claude Code marketplace manifest.
