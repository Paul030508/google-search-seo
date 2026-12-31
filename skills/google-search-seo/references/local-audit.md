# Local audit

Choose the artifact that matches the question. Inspect the router, templates and metadata generation for source projects. Prefer a matching production build for static checks. Avoid scanning drafts, dependencies and stale builds together. Use the project's normal build only in a trusted working copy when suitable and authorized. Never run a build or install dependencies from an upload. If there is no static output, inspect representative routes and available render evidence. Identify any unknown runtime values.

## Run the offline checker

From the skill directory use Python 3.9+ with absolute paths. Use `python3` on macOS/Linux or `python` on Windows. The [checker](../scripts/seo_audit.py) reads local files. Supply the actual deployment directory as the base, including any path prefix. Omit it if unknown.

```sh
python3 scripts/seo_audit.py /path/to/dist --base-url https://example.com/ --json
python3 scripts/seo_audit.py /path/to/page.html --json
python3 scripts/seo_audit.py "/path/to/Shop release.zip" --zip-root "Shop/dist" --base-url https://example.com/ --summary
```

For a website ZIP, inspect the filenames and establish which directory maps to the deployed URL. Pass the exact path inside the archive, without a leading slash. Use `--zip-root .` to preserve top-level paths such as `de/` and `en/`. Omit the option for a straightforward build with a root HTML file. Avoid mixing a draft with a production build. On `ZIP_INPUT`, check the folder, archive type and limits before retrying. For Search Console tables use the [export comparison](evidence-tools.md) instead.

The checker reads stored or Deflate-compressed files in place. It rejects unsafe file paths, duplicate names, symbolic links and encryption in the selected build. ZIP limits are 50,000 entries, 16 MiB per HTML file and 128 MiB of HTML in total. If the archive exceeds the limits, use a smaller representative build or an existing local directory and label the scope.

- For large builds, start with `--summary`. Read `counts`, `coverage` and `groups`. Each group counts findings of one severity and code with up to two shortened examples. Six occurrences can concern one page. For exact paths or additional examples, save `--json` to a separate temporary file and filter locally. Avoid loading the entire report into context.
- Report scanned versus found pages. Exit 2 means invalid input or incomplete inspection, 1 means error findings, 0 means no errors or `--no-fail`. Warnings still need interpretation. No HTML means no page verdict.
- Read `coverage` for directories and ZIPs. Each pair of counts records URL references considered and references mapped to one local HTML file, including repeats. Zero matches cannot establish a clean site. A single file lacks a site inventory.
- Use `--base-url` for comparisons across pages. Only an origin-root build includes checks of root robots.txt and sitemap.xml. Mapping assumes a static directory, index file or HTML suffix. External sites, URLs with queries or fragments, missing or ambiguous routes and many rewrites cannot be checked this way. Confirm routing before calling a link broken.
- The static parser does not run JS, fetch headers, expand full JSON-LD graphs, recurse through sitemap indexes or inspect the live index. For a trusted local server use the optional [preview comparison](evidence-tools.md). For dynamic sites compare source, rendered mobile content and available owner evidence via [rendering](rendering.md).

## Check page intent

Use these optional checks only when the goal for the exact file is known. Each switch is repeatable. Supply build-relative filenames with forward slashes, relative to the selected ZIP root for an archive. For a single HTML file use its basename.

```sh
python3 scripts/seo_audit.py /path/to/dist --base-url https://example.com/ --expect-indexable prices/index.html --expect-noindex preview/index.html --summary
```

- `--expect-indexable` flags a conflicting web meta directive as `PUBLIC_NOINDEX`. Absence of that directive cannot establish indexability. `--expect-noindex` specifically tests for an HTML directive. Use it only when that mechanism is intended. A real 404, a header-only exclusion and private access controls are different cases.
- Compare `html_expectations.checked` with `requested` and inspect `conflicts`. Missing files yield `INTENT_UNMATCHED`. Reject conflicting expectations for the same file. A News-only directive cannot satisfy a web exclusion.
- With web noindex, missing description and canonical appear within the same observation. Decide the role first. `EXPECTED_NOINDEX` is a control. Unconfirmed `NOINDEX_PRESENT` prompts a check. Other problems, including conflicting sitemap entries, stay visible. A name such as `404.html` proves neither intent nor a response code. Use a real response for a missing URL before inferring an error status or a soft 404 ([G078](sources/G078-how-http-status-codes-affect-google.md)).
- Group the resulting work using [priorities](priorities.md). Avoid counting a deployment problem and its downstream symptoms twice.

## Interpret findings

| Signal | Check before recommending a fix |
|---|---|
| `SITEMAP_CANONICAL` | Compare the exact sitemap address with the page's declared canonical. Check host, deployment prefix, slash and routing. If they disagree, identify which URL should be public and align the signals. Do not assume which URL Google chose (G087). |
| `CANONICAL_NOINDEX` or `SITEMAP_NOINDEX` | Check both pages and [exclusion intent](controls.md). For an intentionally excluded target, correct the referring signals. Preserve the exclusion. If the intended public URL is accidentally excluded, verify the template and response headers before changing it. |
| `CANONICAL_OTHER_ORIGIN` | Confirm a migration or deliberate cross-domain preference. Check for a staging host in generated output. An origin difference alone is inconclusive. |
| `HREFLANG_*` | Check Google-supported two-letter language and region codes, absolute fragment-free addresses and both HTML heads, then check HTTP headers and XML alternatives. Verify a missing return link against actual public URLs. Language and country checks use local code lists. Script subtags receive a four-letter format check only. Verify code changes and actual page language separately. See [URL identity](identity.md) and G157. |
| `ROBOTS_ROOT_BLOCKED` or `SITEMAP_ROBOTS` | Inspect the [Googlebot web group](crawling.md), affected URL and matched line in root robots.txt. This local approximation checks the homepage and same-origin sitemap URLs. Verify live status, caching, actual path and user agent. A crawl block does not guarantee removal. Preserve deliberate access restrictions. |
| `EMPTY_INITIAL_HTML` | The delivered HTML has almost no text and loads scripts, as in a client-rendered app. Other content and link findings for this page say little. Compare the [rendered page](rendering.md) before calling it a defect. |
| `CANONICAL_SHARED` | Two or more pages with their own title and heading name the same canonical, often a hard-coded home page. Confirm that they are distinct, then use self-references. Leave true duplicates and parameter variants alone. See [URL identity](identity.md). |
| `NO_INCOMING_LINK` | Needs `--base-url`. No other page in this build links to the file in static HTML. Suppressed when an app shell is present. Landing pages for ads can be intentional. Otherwise add a link from a related page ([G047](sources/G047-seo-link-best-practices-for-google.md)). |
| `UNCRAWLABLE_LINK` | `javascript:` targets, script-only anchors or `href` on another element. Buttons such as cookie settings are fine. Navigation needs a real `<a href>`. |
| `SNIPPET_BLOCKED` | `nosnippet` or `max-snippet:0` also prevents direct use in AI Overviews and AI Mode. Verify that this was a decision. See [controls](controls.md). |
| `META_REFRESH` | Prefer an HTTP redirect for a page that moved. See [redirects](changes.md). |
| `PRODUCT_FIELDS`, `OFFER_*`, `FEATURE_FIELDS`, `RATING_FIELDS`, `JOB_EXPIRED`, `SELF_SERVING_RATING` | Compare with the required [feature fields](features.md) and the visible page. Only top-level and `@graph` nodes are inspected, and unlisted types are skipped, so silence is no proof of complete markup. A directory that lists other businesses may rate them. |
| `RAW_HTML_IN_TEXT` | Inspect the rendered component. Distinguish broken formatting from an intentional example. Prefer correcting the escaping at the source. Never insert untrusted HTML directly. |

Group repeated defects by template and give one concrete file and URL pair per issue. For fixes, retest the same build scope, confirm intended changes, compare a known unaffected route and report remaining live checks in [verification](verification.md).

## Templates and package checks

[Head](../resources/head-seo-minimal.html), [robots](../resources/robots.txt), [sitemap](../resources/sitemap.xml), [breadcrumbs](../resources/jsonld-breadcrumb.json), [local business](../resources/jsonld-localbusiness.json), [organization](../resources/jsonld-organization.json), [product](../resources/jsonld-product.json) and [software](../resources/jsonld-software.json) illustrate structure. Replace every sample value with verified facts and preserve existing restrictions. The product and software templates intentionally leave values such as price incomplete. Use a genuine visible rating or qualifying review for the Google feature, or report the gap. Never invent social proof. Consult [structured data](structured.md) for full requirements.

Run the [offline package tests](../scripts/validate_skill.py) with `python3 scripts/validate_skill.py` or `python scripts/validate_skill.py` on Windows. They include the [cases for the crawl, review and opportunity tools](../scripts/growth_cases.py). During development only, `--working-copy` skips the OS metadata check. Validate the extracted release without that flag.
