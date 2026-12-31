# What the tests cover

All tests run offline on invented data. Anyone can repeat them with Git and Python 3.9 or later.

```sh
python3 tools/check_examples.py
python3 tools/package.py
python3 tools/check_docs.py
```

## Offline cases

`package.py` builds the release ZIP, unpacks it into an empty folder and runs the 238 offline cases there. That tests the files users download, not only the working copy.

| Tool | Cases | Examples of what they check |
| --- | ---: | --- |
| `seo_audit.py` | 176 | noindex and page goals, canonical, hreflang, robots.txt groups, sitemaps, JSON-LD fields, empty JavaScript pages, unsafe ZIP paths, size limits |
| `gsc_compare.py` | 46 | English, German and French headers, conflicting filters, missing rows, duplicate columns, damaged ZIPs |
| `check_updates.py` | 16 | Feed dates, gaps in the history, unknown entries, damaged feeds |

The auditor can report 98 finding codes, and the suite fails if any of them is never triggered. Many cases come in pairs, one with the defect and one that must stay clean, because a false alarm costs as much trust as a missed problem.

The same run checks the skill itself: every local link, whether every guide is reachable from `SKILL.md`, the templates, and whether cited line numbers exist in the archived Google documents.

## Where they run

| Environment | What runs |
| --- | --- |
| Ubuntu 24.04, Python 3.9 and 3.14 | Examples, offline cases, documentation check |
| Windows Server 2025, Python 3.14 | The documented PowerShell commands, in a folder with a space in its name |
| Ubuntu 24.04, Chrome | Self-test of the browser inspector with a temporary local server |

[Current results](https://github.com/Paul030508/google-search-seo/actions/workflows/validate.yml)

## What the tests do not show

- **Ranking or traffic effects.** No test measures them, and the project claims none.
- **Claude’s behavior.** The suite tests the tools and files. It does not measure how often Claude triggers the skill, picks the right workflow or writes a correct answer.
- **Real websites.** The cases are small and synthetic. Unusual builds can still produce false positives. [Please report them](https://github.com/Paul030508/google-search-seo/issues/new?template=bug.yml).
- **The current state of Google’s rules.** The archive dates from December 2026. A valid citation proves that the passage exists in the archive, not that the rule still applies.
- **macOS.** It is not part of the automated runs.
