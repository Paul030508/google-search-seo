# What the tests cover

All automated tests run offline on invented data. Anyone can repeat them with Git and Python 3.9 or later.

```sh
python3 tools/check_examples.py
python3 tools/package.py
python3 tools/check_docs.py
```

## Offline cases

`package.py` builds the release ZIP, unpacks it into an empty folder and runs the 534 offline cases there. That tests the files users download, not only the working copy.

| Tool | Cases | Examples of what they check |
| --- | ---: | --- |
| `seo_audit.py` | 176 | noindex and page goals, canonical, hreflang, robots.txt groups, sitemaps, JSON-LD fields, empty JavaScript pages, unsafe ZIP paths, size limits |
| `site_review.py` | 70 | Vague titles, competing pages, swapped town names, click depth, missing facts, late images, markup prices that are not on the page, link suggestions, before and after comparison, damaged copies, language versions, error pages |
| `seo_guard.py` | 67 | Lost pages, noindex in HTML and `_headers`, robots.txt, canonicals, redirects in five formats, collapsed titles, broken variables, address endings, hreflang, structured data, links, harmless edits, staging copies, damaged lock files |
| `log_review.py` | 12 | Real and fake Googlebot, IPv6, several hosts, four log formats, errors, parameters, pages never requested, no visitor address in the output |
| `site_crawl.py` | 18 | robots.txt, redirects, refusals, bot checks, rate limits, partial copies, a test server that names its public address, against a temporary local server |
| `search_console_server.py` | 114 | Sign-in, expired access, refusals, lost answers, approval before every change, reports, the test for an effect, against an invented Google |
| `gsc_opportunities.py` | 15 | Own click rates, chance findings, decimal commas, brand queries, several pages per query, unusable exports |
| `gsc_compare.py` | 46 | English, German and French headers, conflicting filters, missing rows, duplicate columns, damaged ZIPs |
| `check_updates.py` | 16 | Feed dates, gaps in the history, unknown entries, damaged feeds |

The auditor, the site review and the guard can report 156 finding codes, and the suite fails if any of them is never triggered. Many cases come in pairs, one with the defect and one that must stay clean, because a false alarm costs as much trust as a missed problem.

The same run checks the skill itself: every local link, whether every guide is reachable from `SKILL.md`, the templates, and whether cited line numbers exist in the archived Google documents.

## Search Console connection

All 114 cases talk to a stand-in for Google that runs on the same computer. Beyond them, these checks were done by hand in December 2026.

| Check | Result |
| --- | --- |
| Official MCP client, two generations, with the server | Tools listed, approval question shown, a no changes nothing, a yes makes one change in the invented Google |
| Invented credentials sent to the real Google addresses | Google understood the signed request and answered “account not found”, as it should |
| Simulated changes without any effect, 1,500 per setting | 7% called clear, 10 to 13% if the page groups were already drifting apart |
| Simulated rise of 30%, 100 clicks a week | Found in 85% of 1,500 runs |

**Not tested:** a real Google account from sign-in to report, a real change in Search Console, speed tests with the sign-in, and how the approval question looks in each Claude app. [Reports are welcome](https://github.com/Paul030508/google-search-seo/issues/new?template=bug.yml), without credentials or private data.

## SEO guard on real documentation sites

`tools/benchmark.py` downloads seven Ubuntu packages with the published documentation of PostgreSQL, Python and SQLite, checks their SHA-256 and runs five tests. It needs Debian or Ubuntu, about 45 MB and a few minutes. [benchmark.json](benchmark.json) holds the full result.

```sh
python3 tools/benchmark.py --check
```

**1. Real updates.** Two versions of the same site, compared as a pull request would be. The project had no influence on these changes.

| Site | From → to | Pages compared | Blocked |
| --- | --- | ---: | --- |
| PostgreSQL 14 | 14.2 → 14.25 | 1,134 | 0 |
| Python 3.12 | 3.12.3-1 → 3.12.3-1ubuntu0.19 | 517 | 0 |
| SQLite | 3.46.1 → 3.53.4 | 794 | 5 pages removed without a redirect in the package |
| SQLite | 3.53.4 → 3.55.0 | 837 | 1 page reduced from 2,476 words to a note of 71 |

All six were checked by hand and are real. The authors may well have wanted them. That is the point of the guard: it asks. The packages hold no server redirects, so the public website can differ.

**2. Mistakes built in on purpose.** On each site, 25 pages drawn at random with a fixed seed, so 75 per kind. A page counts only if it is reported under the right code.

| Mistake | Reported |
| --- | ---: |
| noindex in the layout | 75 of 75 |
| noindex sent by a `_headers` file | 75 of 75 |
| Canonical points to staging | 75 of 75 |
| Pages deleted without a redirect | 75 of 75 |
| Redirect to a missing page | 75 of 75 |
| Text only after JavaScript | 75 of 75 |
| Empty title | 75 of 75 |
| Same title on every page | 75 of 75 |
| Structured data dropped | 75 of 75 |
| Language version dropped | 75 of 75 |
| Language link to the wrong address | 75 of 75 |
| Broken variable in the title | 75 of 75 |
| All links to a page removed | 75 of 75 |

The sites have no hreflang and hardly any structured data, so the test adds some to the drawn pages first.

**3. Harmless edits.** Added sentences, reworded titles, new class names and file versions, removed whitespace, links written without `.html`, pages moved with a redirect, cart and sorting blocked in robots.txt, new linked pages. Each was applied to all three sites, 2,524 pages together. Blocked by mistake: 0.

**4. Mistakes that only bring a note.** Both also happen on purpose, so the guard mentions them and lets the build pass.

| Mistake | Mentioned |
| --- | ---: |
| Field emptied inside structured data | 75 of 75 |
| Title replaced by a meaningless but unique one | 28 of 75 |

The title is compared with the main heading. Where page and title never shared a word, or the page has no heading, nothing is said.

**5. Known gaps.** The guard is not built for these, and the numbers show it.

| Mistake | Noticed |
| --- | ---: |
| Every fourth paragraph removed | 65 of 75 |
| Every digit in the text changed | 7 of 75 |
| All images removed | 0 of 75 |

Missing paragraphs are noticed here because they are missing on 25 pages at once. On a single page they pass.

**Tried once by hand with six generators.** In December 2026 the guard and the site review ran on small sites built with Astro, Next.js, Nuxt, Eleventy, VitePress and Docusaurus. That is no measurement, but it exposed mistakes that the three documentation sites could not show:

- Sites that serve `about.html` as `/about` were read under the wrong address. The guard recognised 1 of 28 Next.js pages in the sitemap, now 28 of 28.
- The review judged error pages as pages, called German and English versions copies of each other, and treated tag lists as articles without an author.
- A copy from a local server missed 12 of the 28 pages, because its sitemap names the public address. `--public-url` solves that, and copy and build now agree.

In the Next.js shop, three slips were then built in. A renamed data field put “undefined” into 12 titles, a wrong path went into 12 language links, and a setting changed how addresses end. All three were blocked. In the Astro site, a new style and a new site name in every title passed. Each mistake of the tools has an offline case now.

**How to read this.** Mistakes, harmless edits and rules come from the same author. Tests 2 to 5 show that the guard does what it says. They do not show how often it is right on your site. All three sites are technical documentation. Shops and news sites, with prices, dates and stock that change daily, are not covered. During development the first run reported 74 of 75 removed links. The missing one was a mistake in the test, not in the guard: one link was written in a way the test did not remove. For version 9.3.0 the edit with links without `.html` was added. Its first run blocked 14 pages by mistake, because `/folder/index` was not understood as the folder. That is repaired.

Superseded packages can disappear from the archive. Then `--check` stops at the download, and the stored result can no longer be repeated in full.

## The makeover example

[Before](../examples/makeover/before/) holds [24 planted problems](../examples/makeover/problems.json), [after](../examples/makeover/after/) is the repaired site. `check_examples.py` verifies that the site review finds all 24, that the technical check alone finds 7, and that nothing is reported on the repaired version. Rules and example were written by the same author at the same time. The result documents coverage. It is no accuracy figure and no comparison with other products.

## Check on real websites

In December 2026 the crawler and the review ran on small copies of public websites. This is a manual check, not part of the automated runs, and the author of the rules judged the results.

| Round | Sites | Finding groups | Wholly or partly wrong | Suggested links | Unsuitable |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | hackage.haskell.org, plugins.gradle.org, wiki.nixos.org, www.cpan.org, pypi.org | 24 | 6 | 10 | 4 |
| 2, after repairs | bitbucket.org, discourse.nixos.org, documentation.ubuntu.com, services.gradle.org, ubuntu.com | 17 | 1 | 4 | 1 |

A finding group is one code on one site. It counted as right if the page really had the described property. Whether a late image stands in the first view was not measured. Codes of the older technical check are not counted. The mistakes became rules and offline cases, for example a bot check that had been judged as thin content. Five earlier sites served for development and are not counted. sourceforge.net, anaconda.org and jsr.io refused the crawler and archive.apache.org excludes it in robots.txt. It stopped each time.

Ten sites are too few for an error rate. Expect some wrong hints, more on unusual sites. That is why every line is a lead to verify.

A third round in December 2026 used complete documentation sites instead of small copies, the seven packages [named above](#seo-guard-on-real-documentation-sites). It was used to repair the review, so it yields no error rate. It exposed a run time of more than four minutes on 500 pages, now 13 to 40 seconds, and four mistakes: headings that were missed when the text stood in a nested element, chapter numbers suggested as link text, commands and release numbers reported as competing pages, and slogans taken for topics. Each has an offline case now.

15 pages of Apple and Samsung, read once by hand, produced no error in the technical check, only warnings. That test exposed the missed headings as well.

## Where they run

| Environment | What runs |
| --- | --- |
| Ubuntu 24.04, Python 3.9 and 3.14 | Examples, offline cases, documentation check |
| Windows Server 2025, Python 3.14 | The documented PowerShell commands and the Search Console cases, in a folder with a space in its name |
| Ubuntu 24.04 | The GitHub Action from this repository, once on a clean build and once on the broken example |
| Ubuntu 24.04, Chrome | Self-test of the browser inspector with a temporary local server |

[Current results](https://github.com/Paul030508/google-search-seo/actions/workflows/validate.yml)

## What the tests do not show

- **Ranking or traffic effects.** No test measures them, and the project claims none.
- **Claude’s behavior.** The suite tests the tools and files. It does not measure how often Claude triggers the skill, picks the right workflow or writes a correct answer.
- **Your website.** The real sites above are few and mostly technical. Shops, news sites and non-English sites are underrepresented, and unusual builds can still produce false positives. The tools read delivered HTML and cannot see content that only JavaScript creates. [Please report them](https://github.com/Paul030508/google-search-seo/issues/new?template=bug.yml).
- **The current state of Google’s rules.** The archive dates from December 2026. A valid citation proves that the passage exists in the archive, not that the rule still applies.
- **macOS.** It is not part of the automated runs.
