# Changelog

## 9.1.0

Claude can now work with your Google Search Console directly.

- Add a local MCP server that comes with the Claude Code plugin and also works on the command line. It reads search data, index status, sitemaps and page speed. [Set-up and tools](skills/google-search-seo/references/connect.md)
- Submit or remove sitemaps and add, verify or remove properties. The server asks the person before each change, sends it once and checks the result. The sign-in is read-only unless you choose otherwise.
- Explain a rise or fall: seen less or clicked less, by page, folder, query, country and device, next to Google updates and known data errors.
- Measure whether a change worked by comparing changed with unchanged pages, and plan a fair test beforehand. Error rates from simulations are [documented](docs/testing.md#search-console-connection).
- Add studies on AI Overviews, citations in AI answers and measuring effects to the [evidence page](skills/google-search-seo/references/evidence.md).
- Extend the suite from 321 to 435 offline cases. The connection has not been tested with a real Google account yet.

## 9.0.0

The skill now improves whole websites, not only single findings.

- Add a [workflow for the whole site](skills/google-search-seo/references/grow.md): settle the goal, copy, review, decide the order, ask the owner for facts once, change, compare.
- Add `site_review.py`. It checks click depth, internal links, competing and near-identical pages, vague titles, missing facts, the first image and trust signals, includes the technical audit, suggests links in existing sentences and compares two states.
- Add `site_crawl.py`, a slow and polite copy of one public site for use without the source files. It obeys robots.txt and stops when the server refuses.
- Add `gsc_opportunities.py`. It finds queries worth working on in one Search Console export, measured against the site's own click rates.
- Add [page blueprints](skills/google-search-seo/references/blueprints.md), a guide to [reputation outside the site](skills/google-search-seo/references/reputation.md) and an [evidence page](skills/google-search-seo/references/evidence.md) that grades studies by strength and names contradictions.
- Add the [makeover example](examples/makeover/) with 24 planted problems and its repaired version.
- Extend the suite from 238 to 321 offline cases and from 98 to 128 finding codes. Document a [manual check on real websites](docs/testing.md#check-on-real-websites), including the wrong hints.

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
