# Changelog

## 10.1.0

Finds the one wrong page among thousands.

- Site review: it now learns what nearly all pages of a template share and names the few that differ, such as one product whose text shows another price than its markup. It needs no rule about SEO for that. [Audit a large site](skills/google-search-seo/references/scale.md#audit-a-large-site)
- Site review, more than 50 further checks, most of them for contradictions: canonicals that lead into redirects, missing pages that answer 200, markup against page, promises with two values, copied descriptions, two guides for one question, hidden text and links, paid links without a mark, passed dates, panels over the whole window.
- Add `site_read.py`. It prints a large site without its repeated text: templates, tables, own text, every promise once, strong claims.
- Add `seo_report.py` for a report to hand over, `keyword_map.py` to match search terms with pages, and `link_profile.py` for backlink exports.
- `site_crawl.py`, repaired: products such as “planting basket” and guides such as “remove algae” were skipped because the address looked like a cart or a delete link. It also names what it did not open, and says when a test server needs `--public-url`.
- The suite grew from 762 to 905 offline cases and from 185 to 245 finding codes.
- Two blind comparisons with Claude alone and with two other SEO skills. This skill did not win either of them. [Results](docs/testing.md#compared-with-claude-alone-and-other-skills)

## 10.0.0

Text written by an AI now has to prove its facts.

- Add `claim_check.py`. It compares prices, numbers, dates, ratings, quotes, certificates, promises, names and appeals to studies in new text with the old pages and the owner’s answers. What has no source fails the check. New statements about the business go on a reading list. [How it works and what it misses](skills/google-search-seo/references/proof.md)
- A proof page shows the finished text with every fact marked and its source beside it, for the person who signs off. German text gets a German page. The [live demo](https://paul030508.github.io/google-search-seo/?demo=facts) has one.
- The GitHub Action can stop a pull request that adds facts without a source. Set `facts`, `source` or both.
- Guard, new and blocking: impossible price jumps, prices that differ between page and structured data, missing image files, prices or images gone from a whole section, titles numbered or swapped between pages.
- Guard, new as notes: changed numbers in unchanged words, a page that lost its price or images, headings and descriptions that became the same everywhere. Meaningless titles are now noticed on 74 of 75 test pages instead of 28.
- Guard: these checks need a lock saved with this version. Older locks still work for everything else. A damaged lock is refused with the place of the damage.
- Site review, new: a card that names another price than the page it leads to, and a phone or mail link that opens something other than it shows.
- Log review reads JSON logs as written by Caddy, Cloudflare Logpush and Nginx. Addresses with special characters no longer count as never visited because of `%c3` instead of `%C3`.
- Opportunities: exports with many brand queries are ranked in a fraction of the time.
- Add `tools/fuzz.py`, which damages the inputs of every offline tool. It found crashes on odd redirect rules, foreign comparison files and incomplete locks. They are repaired.
- Claude now runs the claim check before it hands over text for a real business.
- **Why a new major version:** the guard can stop builds that passed before.
- The suite grew from 534 to 762 offline cases and from 156 to 185 finding codes.

## 9.3.0

Built and tested with real site generators. Next.js, Nuxt, Eleventy, VitePress and Docusaurus exposed mistakes that documentation sites could not. [What was tried](docs/testing.md#seo-guard-on-real-documentation-sites)

- Guard, new and blocking: language links to a missing page or another host, broken variables such as “undefined” in titles, headings and descriptions, and addresses whose ending changed.
- Guard, new as notes: fields missing or empty in structured data, titles that no longer match their heading, and text missing on many pages at once.
- Guard: read redirects from `netlify.toml`. The lock now also holds language links and structured data fields. Old locks still work, but the new checks need a lock saved with this version.
- Guard and review, repaired: sites that serve `about.html` as `/about` were read under the wrong address, and error pages counted as pages.
- Guard, repaired: a link to `/folder/index` did not count as a link to that folder, and a moved page with a working redirect was called unlinked.
- Site review, repaired: language versions are no longer called duplicates, tag and author lists are no longer called articles or doorway pages, and invisible characters in headings no longer hide the topic. Link suggestions come from the original post instead of its preview in a list.
- `site_crawl.py --public-url` copies a site from your own test server under its public address. Before, pages that only the sitemap names were missed there. On your own server it no longer pauses and copies up to 5,000 pages.
- The [live demo](https://paul030508.github.io/google-search-seo/) shows what the guard says to four changes in one pull request. Its texts are real output, which a test compares on every change.
- The suite grew from 507 to 534 offline cases and from 150 to 156 finding codes.

## 9.2.0

What was repaired now stays repaired.

- Add `seo_guard.py`, a snapshot test for SEO. It saves what Google can see on every page and blocks a build that loses pages, adds noindex, moves canonicals, empties pages or drops titles, links, hreflang or structured data. [Set-up and limits](skills/google-search-seo/references/guard.md)
- The repository is now also a GitHub Action that runs the guard on pull requests.
- Add `log_review.py`. It shows what Googlebot really requested, removes fakes with Google's address list and finds errors, wasted requests and pages never visited.
- Add a [guide for large sites and shops](skills/google-search-seo/references/scale.md): rules per page type, filters, variants, sitemaps, logs, with dated observations from Apple, Samsung and Amazon.
- Add a [benchmark on real documentation sites](docs/testing.md#seo-guard-on-real-documentation-sites), including the mistakes the guard does not see.
- Site review: report markup prices that are not on the page, say in which folders a finding occurs, and give a concrete action for every code. Copies may now have 5,000 pages, and sites of 500 to 1,100 pages take under a minute instead of more than four.
- Site review, repaired: main headings with nested elements were missed. Fewer false alarms for competing pages, link texts and link suggestions.
- Shorter README. Details moved to [How it works](docs/how-it-works.md). The suite grew from 435 to 507 offline cases and from 128 to 150 finding codes.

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
