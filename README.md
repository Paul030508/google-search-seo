# Google Search SEO for Claude

**Find what holds a website back on Google, fix it with Claude, and stop the next release from breaking it.** By [Paul Gottschalk](https://github.com/Paul030508).

[![Validate skill](https://github.com/Paul030508/google-search-seo/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/Paul030508/google-search-seo/actions/workflows/validate.yml)
[![Latest release](https://img.shields.io/github/v/release/Paul030508/google-search-seo?label=release&color=143a33)](https://github.com/Paul030508/google-search-seo/releases/latest)
[![License: PolyForm Shield 1.0.0](https://img.shields.io/badge/license-PolyForm%20Shield%201.0.0-143a33)](#license-and-attribution)

[Install](#install) · [Guard for pull requests](#stop-seo-regressions-in-pull-requests) · [Measured results](#measured-on-real-sites) · [Live demo](https://paul030508.github.io/google-search-seo/) · [Limits](#limits)

![Terminal output of the SEO guard. It blocks a build because all four guides now carry noindex, one canonical points to staging and one renamed page has no redirect.](docs/images/guard-terminal.svg)

A Claude skill, a GitHub Action and a set of command line tools in plain Python. The site checks need no account, no API key and no packages.

| You want to | Say to Claude | You get |
| --- | --- | --- |
| Make a site stronger | “Make my website much stronger on Google.” | An ordered plan, finished titles and texts, link suggestions with the exact sentence, a before and after comparison |
| Keep it that way | “Make sure a release never breaks our SEO.” | A snapshot of every page and a check that fails the pull request |
| Understand your numbers | “Why did my clicks drop in May?” | Seen less or clicked less, by page, query, country and device, from [your own Search Console](#ask-your-own-search-console) |
| Run a large shop | “Which filter pages should Google crawl?” | One rule per page type and parameter, and what Googlebot really requested, from your server logs |

## Try it in one minute

Git and Python 3.9 or later, nothing to install. The commands check an invented company site and then a careless new version of it.

```sh
git clone --depth 1 https://github.com/Paul030508/google-search-seo.git && cd google-search-seo
python3 skills/google-search-seo/scripts/site_review.py examples/makeover/before --base-url https://example.com/
python3 skills/google-search-seo/scripts/seo_guard.py examples/guard/build --base-url https://example.com/ --against examples/guard/seo.lock.json
```

Then point `site_review.py` at the build folder of your own site. [Windows commands](examples/README.md#windows)

## Install

**Claude Code.** Run these one at a time, then start a new session in your project.

```text
/plugin marketplace add Paul030508/google-search-seo
/plugin install google-search-seo@google-search-seo
```

**Claude.ai.** [Download google-search-seo.zip](https://github.com/Paul030508/google-search-seo/releases/latest/download/google-search-seo.zip), turn on code execution and [upload the ZIP as a custom skill](https://support.claude.com/en/articles/12512180-use-skills-in-claude). Then attach a website ZIP or a Search Console export.

**GitHub Action.** See the next section. It works without Claude.

## Stop SEO regressions in pull requests

A noindex left over from staging, a renamed page without a redirect, a layout that lost its canonical. Each looks harmless in review, and it can take weeks until the damage shows in Search. The guard is a snapshot test for that.

Ask Claude to set it up, or build your site and run this in its folder, with the path to your clone.

```sh
python3 ../google-search-seo/skills/google-search-seo/scripts/seo_guard.py dist --base-url https://example.com/ --save seo.lock.json
```

Commit `seo.lock.json` and add the action after your build step.

```yaml
      - uses: Paul030508/google-search-seo@v9.3.0
        with:
          path: dist
          base-url: https://example.com/
```

It reads the built files, not a crawl of production, so it speaks up before the deployment. Errors appear as annotations on the pull request and in the job summary. Rewording, new pages and moves with a working redirect pass. You can [try four such changes in the browser](https://paul030508.github.io/google-search-seo/). An intended change is accepted by saving the lock again, which the reviewer then sees as a one-line diff per page. [Set-up, frameworks and what it cannot see](skills/google-search-seo/references/guard.md)

### Measured on real sites

The guard ran on the published documentation of PostgreSQL, Python and SQLite, taken from Ubuntu packages with fixed checksums.

| Test | Result |
| --- | --- |
| Four real updates of these sites, 3,282 pages compared | 6 pages blocked. All 6 had really disappeared or lost their text, for example SQLite's `asyncvfs.html`, to which its document list still links |
| 13 kinds of deployment mistakes, built into 75 pages each | 975 of 975 reported |
| 8 kinds of harmless edits, 2,524 pages each | 0 pages blocked |
| 2 kinds of mistakes that also happen on purpose | 103 of 150 mentioned, without blocking |
| 3 kinds of mistakes it is not built for | 72 of 225 noticed |

Every row but the first tests mistakes and rules by the same author, so read them as “does what it says”, not as an accuracy for your site. The first row is the one nobody could tune. [Every number and how to repeat it](docs/testing.md#seo-guard-on-real-documentation-sites)

## Make a whole site stronger

![The same invented page before and after. Before, a vague title and empty promises lead to four findings. After, the page names service, place, price and time, links to the next step and has no findings left.](docs/images/before-after.svg)

Claude copies or reads the site, works through six stages from access to trust, rewrites the most important page completely and asks you once for the facts only you know. It does not invent prices, reviews or numbers. Where a fact is missing you get a marked gap.

In the [example with 24 planted problems](examples/makeover/problems.json) a purely technical check finds 7, the site review all 24, and nothing on the repaired version. Example and checks were built together, so this shows coverage, not accuracy. On ten public sites the review also [made mistakes, which are listed](docs/testing.md#check-on-real-websites).

For shops and portals there is a [guide for large sites](skills/google-search-seo/references/scale.md) with rules per page type, filters, variants, sitemaps and logs. It starts from what Apple, Samsung and Amazon visibly do, and where they fall short.

## Ask your own Search Console

The Claude Code plugin brings a local server that talks to Google only, with an access you create yourself. Set-up takes about ten minutes once. Say “Connect my Search Console”.

- **Read** clicks, queries, index status, sitemaps and speed. The default sign-in cannot change anything.
- **Change** a sitemap or property only with a separate right and after you, not Claude, confirm each step in a dialog.
- **Measure** whether a change worked, against pages you left alone, with an honest “not proven” where that is the answer.

It has been tested against an invented Google, [not yet with a real account](docs/testing.md#search-console-connection). It does not run on Claude.ai. There, attach an export. [Set-up and tools](skills/google-search-seo/references/connect.md)

## Limits

- **No ranking promises.** Nobody has measured what this skill does to rankings, so nothing is claimed.
- **Findings are leads.** Expect some wrong hints, more on unusual sites. [False positives](https://github.com/Paul030508/google-search-seo/issues/new?template=bug.yml) are the most useful reports.
- **Delivered HTML only.** Content that appears after JavaScript runs is invisible to the tools.
- **No automated Google searches.** [Google's spam policies](https://developers.google.com/search/docs/essentials/spam-policies) prohibit them, so there is no rank tracker.
- **Read-only by default.** Files change only when you ask for a fix. [Which tools use the network](docs/how-it-works.md#network-and-data)

## How it is tested

| What is checked | Result | Reproduce it |
| --- | --- | --- |
| Offline cases for the nine Python tools | 534 of 534 pass | `python3 tools/package.py` |
| Finding codes triggered by a test | 156 of 156 | same command |
| Examples on this page, output and picture included | pass | `python3 tools/check_examples.py` |
| Guard on real sites | [table above](#measured-on-real-sites) | `python3 tools/benchmark.py` |
| Links and numbers in this documentation | checked on every change | `python3 tools/check_docs.py` |

The guides cite 170 archived Google documents by line and [studies graded by strength](skills/google-search-seo/references/evidence.md). What is only good practice is labelled as such. [What the tests leave open](docs/testing.md) · [How it works inside](docs/how-it-works.md)

## Contribute

Found a wrong or missing finding? [Report it](https://github.com/Paul030508/google-search-seo/issues/new?template=bug.yml), a few lines of invented HTML are enough. There are also forms for [outdated guidance](https://github.com/Paul030508/google-search-seo/issues/new?template=guidance.yml), [ideas](https://github.com/Paul030508/google-search-seo/issues/new?template=improvement.yml) and [questions](https://github.com/Paul030508/google-search-seo/issues/new?template=question.yml). To send a change read the [contribution guide](CONTRIBUTING.md), for a vulnerability the [security policy](SECURITY.md).

## License and attribution

Created and maintained by [Paul Gottschalk](https://github.com/Paul030508) under the [PolyForm Shield License 1.0.0 with additional permissions](LICENSE). It is source-available and does not meet the OSI definition of open source.

| You are welcome to | Not allowed |
| --- | --- |
| Use it privately, at work, in CI and in paid client projects | Selling or renting the skill, alone or in a bundle |
| Change it for your own needs | Releasing it under another name or as your own product |
| Publish a free fork with name, credit and link intact | Removing the copyright notice |

This table is a summary. The [license text](LICENSE) decides. If you share or mention the project, this line is enough:

> Google Search SEO for Claude by Paul Gottschalk, https://github.com/Paul030508/google-search-seo

Versions up to 8.2.3 were released under the MIT License and keep it. The archived Google documents stay under [Google's terms](skills/google-search-seo/references/attribution.md). This project is independent and is not affiliated with or endorsed by Google, Anthropic or any company named here.
