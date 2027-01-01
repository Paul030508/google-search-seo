# What the tests cover

All automated tests run offline on invented data. Anyone can repeat them with Git and Python 3.9 or later.

```sh
python3 tools/check_examples.py
python3 tools/package.py
python3 tools/check_docs.py
```

## Offline cases

`package.py` builds the release ZIP, unpacks it into an empty folder and runs the 905 offline cases there. That tests the files users download, not only the working copy.

| Tool | Cases | Examples of what they check |
| --- | ---: | --- |
| `seo_audit.py` | 176 | noindex and page goals, canonical, hreflang, robots.txt groups, sitemaps, JSON-LD fields, empty JavaScript pages, unsafe ZIP paths, size limits |
| `site_review.py` | 86 | Vague titles, competing pages, swapped town names, click depth, missing facts, late images, prices that differ between card, page and markup, phone links that dial another number, link suggestions, before and after comparison, damaged copies, language versions, error pages |
| `site_checks.py` | 115 | One page of thirty that breaks its template, sentences and cards with another figure, hidden and paid links, canonicals into redirects, soft 404, redirect chains, sitemap dates, blocked files, text written by scripts, markup against page, copied descriptions, contradicting facts, each with a harmless twin where a false alarm is likely |
| `site_read.py` | 8 | Templates, tables, own text without the repeated frame, promises with figures, search, limits |
| `keyword_map.py` | 12 | Keyword Planner files in UTF-16, ranges and thousands in two notations, topics, matching pages, no formulas in the output |
| `seo_report.py` | 5 | Escaped content, notes for unknown findings, no overwriting, Markdown |
| `link_profile.py` | 3 | Dead, redirected and closed targets, Search Console export, unusable files |
| `claim_check.py` | 167 | Numbers in digits and words, units, currencies, dates, quotes, seals, promises, names, the same words without a fact, facts files with guesses, English and German |
| `seo_guard.py` | 107 | Lost pages, noindex in HTML and `_headers`, robots.txt, canonicals, redirects in five formats, collapsed titles, broken variables, prices, images, changed numbers, address endings, hreflang, structured data, links, harmless edits, staging copies, damaged lock files |
| `log_review.py` | 17 | Real and fake Googlebot, IPv6, several hosts, text, W3C and JSON logs, errors, parameters, pages never requested, no visitor address in the output |
| `site_crawl.py` | 18 | robots.txt, redirects, refusals, bot checks, rate limits, partial copies, a test server that names its public address, against a temporary local server |
| `search_console_server.py` | 114 | Sign-in, expired access, refusals, lost answers, approval before every change, reports, the test for an effect, against an invented Google |
| `gsc_opportunities.py` | 15 | Own click rates, chance findings, decimal commas, brand queries, several pages per query, unusable exports |
| `gsc_compare.py` | 46 | English, German and French headers, conflicting filters, missing rows, duplicate columns, damaged ZIPs |
| `check_updates.py` | 16 | Feed dates, gaps in the history, unknown entries, damaged feeds |

The auditor, the site review, the guard and the claim check can report 245 finding codes, and the suite fails if any of them is never triggered. Many cases come in pairs, one with the defect and one that must stay clean, because a false alarm costs as much trust as a missed problem.

The same run checks the skill itself: every local link, whether every guide is reachable from `SKILL.md`, the templates, and whether cited line numbers exist in the archived Google documents.

**Known false alarms.** On the PostgreSQL 14 manual, 1,159 pages, `WORD_REPEATED` flags 21 reference pages that simply name their subject often, such as “materialized view”. Read this hint as a weak lead.

## Damaged inputs

`tools/fuzz.py` cuts, repeats and scrambles the files that the eight offline tools read, from HTML and lock files to logs, exports and redirect rules. A tool may report findings or refuse the file with a reason. An exception, a run over 20 seconds, a changed input or two answers for the same file count as a bug. 1,000 damaged inputs run on every change.

```sh
python3 tools/fuzz.py --rounds 5000 --seed 7
```

The first runs found real mistakes: a redirect rule with an odd placeholder and a foreign file given to `--compare` stopped the tools with a Python error, and a lock file with missing fields did so later. Endless rows such as “1,1,1,1” kept the new claim check busy for minutes, on a pull request that would have blocked the run. All are repaired. The last run before this version damaged 5,005 inputs without a problem.

## Search Console connection

All 114 cases talk to a stand-in for Google that runs on the same computer. Beyond them, these checks were done by hand in December 2026.

| Check | Result |
| --- | --- |
| Official MCP client, two generations, with the server | Tools listed, approval question shown, a no changes nothing, a yes makes one change in the invented Google |
| Invented credentials sent to the real Google addresses | Google understood the signed request and answered “account not found”, as it should |
| Simulated changes without any effect, 1,500 per setting | 7% called clear, 10 to 13% if the page groups were already drifting apart |
| Simulated rise of 30%, 100 clicks a week | Found in 85% of 1,500 runs |

**Not tested:** a real Google account from sign-in to report, a real change in Search Console, speed tests with the sign-in, and how the approval question looks in each Claude app. [Reports are welcome](https://github.com/Paul030508/google-search-seo/issues/new?template=bug.yml), without credentials or private data.

## Compared with Claude alone and other skills

Does the skill help Claude to find more? Two invented shops were built for this in December 2026 and January 2027, each with 40 planted mistakes and traps that only look wrong. A separate agent built them and kept the answer key, and the rules of this skill were frozen before each test. Four runs had the same model and the same task. A further agent graded the reports without knowing who wrote them.

| Run | Shop with 209 pages | Shop with 1,984 pages | Traps called a mistake, both shops |
| --- | ---: | ---: | ---: |
| Claude without a skill | 39 of 40 | 34 of 40 | 0 |
| Claude with this skill | 38.5 of 40 | 35.5 of 40 | 0 |
| Claude with SEO skill A | 38 of 40 | 36 of 40 | 1 |
| Claude with SEO skill B | 36 of 40 | 37 of 40 | 1 |

**How to read this.** No winner. Each run happened once, so a difference of one or two points can be chance. Claude writes its own checking scripts and finds most mistakes without help. The comparison covers a one-time audit. It says nothing about the guard, the claim check or the Search Console connection, which were not part of it.

After the second test, what this skill had missed was added: fixed phone views, panels over the whole window, and a search for strong claims such as “safe”. Both shops are used up by that. They cannot prove an improvement any more.

## SEO guard on real documentation sites

`tools/benchmark.py` downloads seven Ubuntu packages with the published documentation of PostgreSQL, Python and SQLite, checks their SHA-256 and runs five tests. It needs Debian or Ubuntu, about 45 MB and about ten minutes. [benchmark.json](benchmark.json) holds the full result.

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
| Titles numbered instead of named | 75 of 75 |
| Titles assigned to the wrong pages | 75 of 75 |
| Price a hundred times too high | 75 of 75 |
| Price zero | 75 of 75 |
| Structured data keeps the old price | 75 of 75 |
| Image files missing from the build | 75 of 75 |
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

The sites have no hreflang, no prices and hardly any structured data, so the test adds some to the drawn pages first, together with one image.

**3. Harmless edits.** Prices raised by four percent, added sentences, reworded titles, new class names and file versions, removed whitespace, links written without `.html`, pages moved with a redirect, cart and sorting blocked in robots.txt, new linked pages. Each was applied to all three sites, 2,524 pages together. Blocked by mistake: 0.

**4. Mistakes that only bring a note.** They also happen on purpose, so the guard mentions them and lets the build pass.

| Mistake | Mentioned |
| --- | ---: |
| Field emptied inside structured data | 75 of 75 |
| Title replaced by a meaningless but unique one | 74 of 75 |
| Every digit in the text changed | 70 of 75 |
| All images removed | 75 of 75 |

In version 9.3.0 the last three stood at 28, 7 and 0. The title is now compared with heading, address and text. Changed numbers are noticed if the words around them stayed the same, so a price that changes together with its sentence passes.

**5. Known gap.** The guard is not built for this, and the number shows it.

| Mistake | Noticed |
| --- | ---: |
| Every fourth paragraph removed | 67 of 75 |

Missing paragraphs are noticed here because they are missing on 25 pages at once. On a single page they pass.

**Tried once by hand with six generators.** In December 2026 the guard and the site review ran on small sites built with Astro, Next.js, Nuxt, Eleventy, VitePress and Docusaurus. That is no measurement, but it exposed mistakes that the three documentation sites could not show:

- Sites that serve `about.html` as `/about` were read under the wrong address. The guard recognised 1 of 28 Next.js pages in the sitemap, now 28 of 28.
- The review judged error pages as pages, called German and English versions copies of each other, and treated tag lists as articles without an author.
- A copy from a local server missed 12 of the 28 pages, because its sitemap names the public address. `--public-url` solves that, and copy and build now agree.

In the Next.js shop, three slips were then built in. A renamed data field put “undefined” into 12 titles, a wrong path went into 12 language links, and a setting changed how addresses end. All three were blocked. In the Astro site, a new style and a new site name in every title passed. Each mistake of the tools has an offline case now.

**How to read this.** Mistakes, harmless edits and rules come from the same author. Tests 2 to 5 show that the guard does what it says. They do not show how often it is right on your site. All three sites are technical documentation. Shops and news sites, with prices, dates and stock that change daily, are not covered. During development the first run reported 74 of 75 removed links. The missing one was a mistake in the test, not in the guard: one link was written in a way the test did not remove. For version 9.3.0 the edit with links without `.html` was added. Its first run blocked 14 pages by mistake, because `/folder/index` was not understood as the folder. For version 10.0.0 six mistakes with titles, prices and images were added. The first runs missed some of them, for example numbered titles on 25 of 75 pages. Those misses led to the present rules, so the table shows the state after repair.

Superseded packages can disappear from the archive. Then `--check` stops at the download, and the stored result can no longer be repeated in full.

## Claim check on real documentation sites

`tools/benchmark_claims.py` uses the newest version of the same three sites. It takes existing sentences, changes or adds one fact and asks whether `claim_check.py` notices, with the original site as the source. [benchmark-claims.json](benchmark-claims.json) holds the full result.

```sh
python3 tools/benchmark_claims.py --check
```

**Invented or altered facts, 40 per site.** Reported means that the check fails.

| Change | Reported |
| --- | ---: |
| Existing number changed by 10 to 60 percent | 117 of 120 |
| The same, and the sentence cut in half | 54 of 120 |
| Invented percentage | 118 of 120 |
| Invented price | 120 of 120 |
| Invented rating | 120 of 120 |
| Invented customer quote | 120 of 120 |
| Invented certificate | 120 of 120 |
| Invented phone number | 120 of 120 |
| Invented date | 120 of 120 |
| “Studies show” without a link | 120 of 120 |
| Invented guarantee | 120 of 120 |

A number in half a sentence is hard, because it may well stand somewhere else in 500 to 1,100 pages. Another 62 of those 120 were listed as “known value in another context”.

**The same facts, written differently.** Moved to another page, thousands with or without comma, units spelled out, sentences cut in half: 0 of 477 reported by mistake.

**Sentences the rules had never met.** The tables above test forms the author knows. So 60 advertising sentences from other trades were written without looking at the rules. The check noticed 38. After repairs a second set of 50 followed, and it noticed 22. That showed that patterns alone are not enough, and led to the reading list of new statements. The third set was written after the last change to the rules and stays untouched in [claims-unseen.json](../tools/claims-unseen.json).

| Third set | Sentences | Check fails | On the reading list | Unnoticed |
| --- | ---: | ---: | ---: | ---: |
| Invented statements | 40 | 15 | 20 | 5 |
| General advice | 35 | 0 | 0 | 35 |

One mistake in a pattern was repaired between writing and this result: it had switched the reading list off. After that only false alarms from the first two sets were worked on. The author wrote rules and sentences, in English and German. Read the row as “expect every eighth invention to slip through”, not as a guarantee. Other languages are covered for numbers, dates and contacts only.

**True texts, freely rewritten.** Four invented businesses, a physiotherapist, a kayak hire, a household product and a law firm, each with a source text and a page that says the same in other words. 35 facts checked, 3 reported by mistake, 5 more listed for reading. The three were “full refund” where the source says “refund in full”, “under 16” for “under 16s”, and “about 80 cents” each, worked out from €7.95 for ten applications. They stay unrepaired so that the texts remain a fair test. Three earlier rewrites had shown that the upper end of “2-3 days” was not read at all, and that was repaired before this test.

**A real update.** SQLite 3.55.0 states 4,083 facts by this measure. 343 have no source in 3.53.4, because the authors added new numbers. On a site with many honest changes the list gets long, and each line needs a person.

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
