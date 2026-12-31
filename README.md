# Google Search SEO for Claude

**A Claude skill that makes a whole website stronger for Google. It finds what holds the site back, rewrites and links the pages in a sensible order, and proves what changed.** By [Paul Gottschalk](https://github.com/Paul030508).

[![Validate skill](https://github.com/Paul030508/google-search-seo/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/Paul030508/google-search-seo/actions/workflows/validate.yml)
[![Latest release](https://img.shields.io/github/v/release/Paul030508/google-search-seo?label=release&color=143a33)](https://github.com/Paul030508/google-search-seo/releases/latest)
[![License: PolyForm Shield 1.0.0](https://img.shields.io/badge/license-PolyForm%20Shield%201.0.0-143a33)](#license-and-attribution)

[Install](#install) · [Live demo](https://paul030508.github.io/google-search-seo/) · [Examples](examples/README.md) · [Test results](#tested-not-promised) · [Contribute](#contribute-and-get-in-touch)

![The same invented page before and after. Before, a vague title and empty promises lead to four findings. After, the page names service, place, price and time, links to the next step and has no findings left.](docs/images/before-after.svg)

Tell Claude “Do SEO for my site” and point it at a folder, a ZIP or a public address. You get a verdict, the three changes that matter most as finished text or code, the full plan, and one short list of facts only you can supply.

In Claude Code it can also [connect to your Google Search Console](#connect-your-search-console), read your real numbers, submit a sitemap after your yes, and measure weeks later whether a change worked.

**435 offline cases** run on every change, and each of the 128 finding codes is triggered by at least one of them. The site checks need no account, no API key and no packages. Only the optional Search Console connection needs a Google sign-in.

## What it helps with

| Area | Ask for something like | You get |
| --- | --- | --- |
| **The whole site** | “Make my website much stronger on Google.” | An ordered plan, finished pages, link suggestions with the exact sentence, and a before and after comparison |
| | “Here is my Search Console export. What should I work on?” | Queries close to the top, queries with unusually few clicks, and the page each one belongs to |
| **Your Search Console** | “Why did my clicks drop in May?” | Seen less or clicked less, by page, query, country and device, next to the Google updates of that time |
| | “Which of my pages does Google leave out, and why?” | The stored index status of each page and the fix that fits |
| | “Did the new titles help?” | A comparison with pages you left alone, with a range and an honest “not proven” where that is the answer |
| **Single questions** | “Check `dist/` before release. Pricing should be searchable, the preview should not.” | The file, the conflicting tag, the fix and how to retest it |
| | “Why did we lose clicks? Here are two Search Console exports.” | A comparison that separates real changes from rows missing in one export |
| **Web research and extraction** | “Does this page really say support is included in every plan?” | Each claim marked supported, contradicted or unverified, with the source location |
| | “Pull this product table into a CSV with units and variants.” | Raw values with their source, and a note on anything incomplete |
| **Browser steps** | “Check in Search Console why this URL is not indexed. Change nothing.” | Observed status, step by step, with nothing submitted without your go-ahead |

The Search Console questions need the [connection](#connect-your-search-console). With exported files you get a simpler version of the first one. Browser steps use the browser tools your Claude session already has. The skill supplies the procedure and the safeguards.

## Install

### Claude Code

Run these one at a time, then start a new session in your project.

```text
/plugin marketplace add Paul030508/google-search-seo
/plugin install google-search-seo@google-search-seo
```

### Claude.ai

1. [Download google-search-seo.zip](https://github.com/Paul030508/google-search-seo/releases/latest/download/google-search-seo.zip). GitHub’s “Source code” archive holds the whole repository, not the skill on its own.
2. Turn on code execution and [upload the ZIP as a custom skill](https://support.claude.com/en/articles/12512180-use-skills-in-claude).
3. Attach an HTML file, a website ZIP or two Search Console exports and ask your question.

### Without Claude

The checks are plain Python 3.9 or later and run offline after cloning. [Windows commands](examples/README.md#windows)

```sh
git clone https://github.com/Paul030508/google-search-seo.git
cd google-search-seo
python3 tools/check_examples.py
```

## Connect your Search Console

The Claude Code plugin brings its own local MCP server. It is written in plain Python, has no dependencies and talks to Google only. Say “Connect my Search Console” and Claude guides you through the set-up, which takes about ten minutes once. You create your own free access in Google Cloud, so no third party sits in between. [Set-up, tools and limits](skills/google-search-seo/references/connect.md)

| You can | How it is protected |
| --- | --- |
| Read clicks, queries, pages, AI features, index status, sitemaps and speed | Read-only sign-in by default, stored on your computer. The results become part of your conversation with Claude. |
| Submit or remove a sitemap, add, verify or remove a property | Needs a separate right, and the server asks **you** in a dialog each time. The question goes to you, not to Claude. Without a yes nothing changes. [What this does not protect against](SECURITY.md#safe-use) |
| Measure whether a change worked | Changed pages are compared with unchanged ones, with a statistical test and a range. |

Google offers no interface for requesting the indexing of ordinary pages, for the live test or for removals. Claude gives you the direct link to the page instead. The server does not run on claude.ai. There, attach an export or use a Search Console connector you already have.

The sign-in and the reports are tested against an invented Google, not yet with a real account. [What that leaves open](docs/testing.md#search-console-connection)

## See it work

### A whole site

The [makeover example](examples/makeover/) is an invented company site with [24 planted problems](examples/makeover/problems.json) and a repaired version. Real output, shortened.

```console
$ python3 skills/google-search-seo/scripts/site_review.py examples/makeover/before --base-url https://example.com/

2. CLEAR TOPIC
  [GENERIC_TITLE] 3 pages. Write a title that names this page's topic first, then what sets it apart. (E1)
      https://example.com/compressor-repair/: “Miller Ltd” names no topic
4. USEFUL CONTENT
  [NO_FACTS] 1 page. Add facts only this business can state: figures, prices, limits, photos, examples, sources. (E5)
      https://example.com/compressor-repair/: 146 words without a figure, table, source or second image
LINKS TO ADD, the words are already in the text
  https://example.com/compressor-maintenance/
      “compressor noise” → https://example.com/guides/compressor-noise/
```

| Check on the same 24 problems | Found |
| --- | ---: |
| Technical file check alone, the only site check up to version 8.3.0 | 7 |
| Site review, since version 9.0.0 | 24 |
| Findings left on the repaired version | 0 |

The example and the checks were built together, so this shows what is covered, not how accurate the checks are on your site. [Results on real websites, including the mistakes](docs/testing.md#check-on-real-websites)

### One tag, two verdicts

![Two pages carry the same noindex tag. Pricing should show in search, so the check reports PUBLIC_NOINDEX. The preview should stay out, so it reports EXPECTED_NOINDEX.](docs/images/one-tag-two-verdicts.svg)

The HTML alone cannot tell which tag is a mistake. You state the goal for each page, and the check tells you which tag to remove and which to keep. This is the output for the [sample site](examples/site/), shortened to the findings.

```console
$ python3 skills/google-search-seo/scripts/seo_audit.py examples/site --base-url https://example.com/ \
    --expect-indexable pricing/index.html --expect-noindex preview/index.html

INFO preview/index.html [EXPECTED_NOINDEX] Expected HTML exclusion observed. Keep it as a control.
ERROR pricing/index.html [PUBLIC_NOINDEX] Web noindex conflicts with the stated indexing goal.
```

### Lost clicks

The same care applies to traffic. In the [sample exports](examples/traffic/), the totals suggest a collapse, while the only query present in both files grew.

| Rows compared | Clicks before | Clicks after | Change |
| --- | ---: | ---: | ---: |
| All exported rows | 100 | 15 | −85 |
| Only the query found in both files | 8 | 12 | +4 |

“coffee” had 92 clicks and is missing from the second export. Its new value is unknown, not zero. [Try both examples in your browser](https://paul030508.github.io/google-search-seo/).

[![The interactive demo comparing clicks in two sample exports](docs/images/demo-search-console.png)](https://paul030508.github.io/google-search-seo/?demo=clicks)

## How it works

```mermaid
flowchart TD
    ask["Your request<br/>URL, HTML, website ZIP or export"] --> route{"SKILL.md picks<br/>one workflow"}
    route -->|"whole site"| crawl["site_crawl.py<br/>polite copy, if no files exist"]
    crawl --> review["site_review.py<br/>six stages, links, comparison"]
    route -->|"what to work on"| chances["gsc_opportunities.py<br/>one export"]
    route -->|"your Search Console"| server["search_console_server.py<br/>reads, asks before a change"]
    route -->|"release or missing page"| audit["seo_audit.py<br/>checks the built files"]
    route -->|"lost clicks"| gsc["gsc_compare.py<br/>compares two exports"]
    route -->|"research or extraction"| research["Research guide<br/>claim by claim"]
    route -->|"browser steps"| browser["Browser guide<br/>one verified step at a time"]
    review --> evidence
    chances --> evidence
    server --> evidence
    audit --> evidence["Evidence<br/>file, tag, row or URL"]
    gsc --> evidence
    research --> evidence
    browser --> evidence
    docs[("170 archived Google<br/>documents")] -->|"back up the rule"| evidence
    evidence --> answer["Answer<br/>decision, fix and retest"]
```

`SKILL.md` stays small and loads only the guide a request needs. Two optional helpers cover special cases: [`inspect_preview.cjs`](skills/google-search-seo/scripts/inspect_preview.cjs) compares server HTML with the rendered page on a trusted local preview, and [`check_updates.py`](skills/google-search-seo/scripts/check_updates.py) looks for newer Google documentation.

**Built-in limits**

- Audits are read-only. Files change only when you ask for a fix.
- It does not run automated Google searches or scrape results, because [Google’s spam policies](https://developers.google.com/search/docs/essentials/spam-policies) prohibit that without permission.
- It does not invent prices, reviews or search volumes, and it does not promise rankings or indexing.
- Three tools can use the network, and only when called that way. `site_crawl.py` copies pages of one site. It obeys robots.txt, waits between requests and stops when the server refuses. `check_updates.py --online` reads two Google feeds. `search_console_server.py` talks to Google and starts with the plugin, but sends nothing before a tool is used. Everything else runs offline.
- Studies are [graded by strength](skills/google-search-seo/references/evidence.md), with their limits and contradictions. None of them is a promise for your site.

## Tested, not promised

| What is checked | Result | Reproduce it |
| --- | --- | --- |
| Offline cases for the seven Python tools | 435 of 435 pass | `python3 tools/package.py` |
| Finding codes triggered by a test | 128 of 128 | same command |
| Worked examples, including the site makeover, repair and retest | pass | `python3 tools/check_examples.py` |
| Python versions | 3.9 and 3.14 on Linux, 3.14 on Windows for the examples | [workflow runs](https://github.com/Paul030508/google-search-seo/actions/workflows/validate.yml) |
| Archived Google documents with original link | 170 | [source list](skills/google-search-seo/references/attribution.md) |
| Links and numbers in this documentation | checked on every change | `python3 tools/check_docs.py` |

These numbers describe the tools. Ranking gains and how often Claude picks the ideal workflow have not been measured, so nothing is claimed about them. [What the tests cover and what they leave open](docs/testing.md)

## Contribute and get in touch

False positives are the most useful reports. A few lines of invented HTML are enough.

| I want to | Go here |
| --- | --- |
| Report a wrong or missing finding | [Bug report](https://github.com/Paul030508/google-search-seo/issues/new?template=bug.yml) |
| Point out outdated Google guidance | [Guidance report](https://github.com/Paul030508/google-search-seo/issues/new?template=guidance.yml) |
| Suggest an improvement | [Idea](https://github.com/Paul030508/google-search-seo/issues/new?template=improvement.yml) |
| Ask a question, including about licensing | [Question](https://github.com/Paul030508/google-search-seo/issues/new?template=question.yml) |
| Send a change | [Contribution guide](CONTRIBUTING.md) |
| Report a vulnerability privately | [Security policy](SECURITY.md) |
| Find the author | [@Paul030508](https://github.com/Paul030508) on GitHub |

## License and attribution

Created and maintained by [Paul Gottschalk](https://github.com/Paul030508). The source is open to read, use and improve under the [PolyForm Shield License 1.0.0 with additional permissions](LICENSE). It is source-available and does not meet the OSI definition of open source.

| You are welcome to | Not allowed |
| --- | --- |
| Use it privately, at work and in paid client projects | Selling or renting the skill, alone or in a bundle |
| Change it for your own needs | Releasing it under another name or as your own product |
| Publish a free fork with name, credit and link intact | Removing the copyright notice |

This table is a summary. The [license text](LICENSE) decides. If you share or mention the project, this line is enough:

> Google Search SEO for Claude by Paul Gottschalk, https://github.com/Paul030508/google-search-seo

Versions up to 8.2.3 were released under the MIT License and keep it. The archived Google documents stay under [Google’s terms](skills/google-search-seo/references/attribution.md). This project is independent and is not affiliated with or endorsed by Google or Anthropic.
