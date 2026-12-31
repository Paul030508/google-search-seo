# How it works

`SKILL.md` stays small. It picks one workflow and loads only the guide that request needs. The tools are ordinary Python scripts that also run without Claude.

```mermaid
flowchart TD
    ask["Your request<br/>URL, HTML, website ZIP, log or export"] --> route{"SKILL.md picks<br/>one workflow"}
    route -->|"whole site"| review["site_crawl.py, site_review.py<br/>polite copy, six stages, comparison"]
    route -->|"new text"| claims["claim_check.py<br/>every fact needs a source"]
    route -->|"release"| audit["seo_audit.py, seo_guard.py<br/>check the files, compare with the last state"]
    route -->|"large site"| logs["log_review.py<br/>what Googlebot really requested"]
    route -->|"your numbers"| server["search_console_server.py<br/>reads, asks before a change"]
    route -->|"exports"| gsc["gsc_opportunities.py, gsc_compare.py"]
    route -->|"research, browser"| guides["Guides<br/>claim by claim, step by step"]
    review --> evidence["Evidence<br/>file, tag, row or URL"]
    audit --> evidence
    claims --> evidence
    logs --> evidence
    server --> evidence
    gsc --> evidence
    guides --> evidence
    docs[("170 archived Google<br/>documents, graded studies")] -->|"back up the rule"| evidence
    evidence --> answer["Answer<br/>decision, fix and retest"]
```

| Tool | Job |
| --- | --- |
| [site_review.py](../skills/google-search-seo/scripts/site_review.py) | Judges a whole site: topics, links, content, speed, trust. Suggests links in existing sentences |
| [claim_check.py](../skills/google-search-seo/scripts/claim_check.py) | Compares every fact in new text with the old pages and the owner’s answers. Writes a proof page for sign-off |
| [seo_guard.py](../skills/google-search-seo/scripts/seo_guard.py) | Saves what Google can see on every page and blocks a build that changes it |
| [seo_audit.py](../skills/google-search-seo/scripts/seo_audit.py) | Technical check of built files, also with a stated goal per page |
| [log_review.py](../skills/google-search-seo/scripts/log_review.py) | Reads server logs and separates real from fake Googlebot |
| [site_crawl.py](../skills/google-search-seo/scripts/site_crawl.py) | Copies pages of one public site, slowly and within robots.txt |
| [search_console_server.py](../skills/google-search-seo/scripts/search_console_server.py) | Local MCP server and command line for your Search Console |
| [gsc_opportunities.py](../skills/google-search-seo/scripts/gsc_opportunities.py), [gsc_compare.py](../skills/google-search-seo/scripts/gsc_compare.py) | Work with exported tables |
| [inspect_preview.cjs](../skills/google-search-seo/scripts/inspect_preview.cjs) | Compares server HTML with the rendered page on a local preview you trust |
| [check_updates.py](../skills/google-search-seo/scripts/check_updates.py) | Looks for newer Google documentation |

## Network and data

Everything runs offline except for these cases, and only when called that way.

| Tool | Contacts | Sends |
| --- | --- | --- |
| `site_crawl.py` | The one site you name | GET requests, at most one at a time. Stops when the server refuses |
| `log_review.py --ranges live` | developers.google.com | Nothing from the log, it only loads the public address list |
| `check_updates.py --online` | Two Google feeds | Nothing about you |
| `search_console_server.py` | Google, with your own sign-in | The query you ask for. It starts with the plugin but sends nothing before a tool is used |

There is no telemetry.

## Two more examples

### One tag, two verdicts

![Two pages carry the same noindex tag. Pricing should show in search, so the check reports PUBLIC_NOINDEX. The preview should stay out, so it reports EXPECTED_NOINDEX.](images/one-tag-two-verdicts.svg)

The HTML alone cannot tell which tag is a mistake. You state the goal for each page, and the check tells you which tag to remove and which to keep.

```console
$ python3 skills/google-search-seo/scripts/seo_audit.py examples/site --base-url https://example.com/ \
    --expect-indexable pricing/index.html --expect-noindex preview/index.html

INFO preview/index.html [EXPECTED_NOINDEX] Expected HTML exclusion observed. Keep it as a control.
ERROR pricing/index.html [PUBLIC_NOINDEX] Web noindex conflicts with the stated indexing goal.
```

### Lost clicks

In the [sample exports](../examples/traffic/) the totals suggest a collapse, while the only query present in both files grew.

| Rows compared | Clicks before | Clicks after | Change |
| --- | ---: | ---: | ---: |
| All exported rows | 100 | 15 | −85 |
| Only the query found in both files | 8 | 12 | +4 |

“coffee” had 92 clicks and is missing from the second export. Its new value is unknown, not zero. [Try both examples in your browser](https://paul030508.github.io/google-search-seo/).

[![The interactive demo comparing clicks in two sample exports](images/demo-search-console.png)](https://paul030508.github.io/google-search-seo/?demo=clicks)
