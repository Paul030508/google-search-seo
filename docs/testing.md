# What the tests cover

All automated tests run offline on invented data. Anyone can repeat them with Git and Python 3.9 or later.

```sh
python3 tools/check_examples.py
python3 tools/package.py
python3 tools/check_docs.py
```

## Offline cases

`package.py` builds the release ZIP, unpacks it into an empty folder and runs the 435 offline cases there. That tests the files users download, not only the working copy.

| Tool | Cases | Examples of what they check |
| --- | ---: | --- |
| `seo_audit.py` | 176 | noindex and page goals, canonical, hreflang, robots.txt groups, sitemaps, JSON-LD fields, empty JavaScript pages, unsafe ZIP paths, size limits |
| `site_review.py` | 51 | Vague titles, competing pages, swapped town names, click depth, missing facts, late images, link suggestions, before and after comparison, damaged copies |
| `site_crawl.py` | 17 | robots.txt, redirects, refusals, bot checks, rate limits, partial copies, against a temporary local server |
| `search_console_server.py` | 114 | Sign-in, expired access, refusals, lost answers, approval before every change, reports, the test for an effect, against an invented Google |
| `gsc_opportunities.py` | 15 | Own click rates, chance findings, decimal commas, brand queries, several pages per query, unusable exports |
| `gsc_compare.py` | 46 | English, German and French headers, conflicting filters, missing rows, duplicate columns, damaged ZIPs |
| `check_updates.py` | 16 | Feed dates, gaps in the history, unknown entries, damaged feeds |

The auditor and the site review can report 128 finding codes, and the suite fails if any of them is never triggered. Many cases come in pairs, one with the defect and one that must stay clean, because a false alarm costs as much trust as a missed problem.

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

## Where they run

| Environment | What runs |
| --- | --- |
| Ubuntu 24.04, Python 3.9 and 3.14 | Examples, offline cases, documentation check |
| Windows Server 2025, Python 3.14 | The documented PowerShell commands and the Search Console cases, in a folder with a space in its name |
| Ubuntu 24.04, Chrome | Self-test of the browser inspector with a temporary local server |

[Current results](https://github.com/Paul030508/google-search-seo/actions/workflows/validate.yml)

## What the tests do not show

- **Ranking or traffic effects.** No test measures them, and the project claims none.
- **Claude’s behavior.** The suite tests the tools and files. It does not measure how often Claude triggers the skill, picks the right workflow or writes a correct answer.
- **Your website.** The real sites above are few and mostly technical. Shops, news sites and non-English sites are underrepresented, and unusual builds can still produce false positives. The tools read delivered HTML and cannot see content that only JavaScript creates. [Please report them](https://github.com/Paul030508/google-search-seo/issues/new?template=bug.yml).
- **The current state of Google’s rules.** The archive dates from December 2026. A valid citation proves that the passage exists in the archive, not that the rule still applies.
- **macOS.** It is not part of the automated runs.
