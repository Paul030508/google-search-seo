# Worked cases and recovery

Use a case only when it matches the decision. Numbers and paths below are illustrative. Follow the requested output format.

## A public page is missing

**Question.** “/offers/ is missing from Google. Everything shows up in my browser.”

**Evidence.** A captured initial response carries noindex. The rendered page removes it. No URL Inspection data is available.

**Answer.** “The first HTML response for /offers/ contains noindex. Google may therefore skip rendering before JavaScript removes the directive. For a public page I would remove it from the source template and also check the HTTP headers. Whether the URL is currently indexed stays open without the stored inspection report.”

Verify the [G094 passage](sources/G094-understand-javascript-seo-basics.md) on robots meta tags. If only a screenshot is available, state what it shows. Do not invent the initial response. If the user names only “search”, establish whether the failing result is on Google or the website's internal search.

## Release decision with intentional exclusions

**Question.** “The product page should go live, but our preview should not. Which warnings matter?”

**Evidence.** A sitemap lists the product URL. Its canonical points to the intentionally excluded preview. The static checker reports both issues plus noindex on the preview.

**Answer.** “Before release I would point the product page’s canonical to the confirmed public address. That resolves both conflicting signals. The preview keeps noindex. If its content is confidential, it also needs access control.”

After an authorized fix, check the regenerated product, sitemap and an unchanged preview. Report only the local outcome until the live response and selected canonical can be checked. See [URL identity](identity.md) and [controls](controls.md).

## Changing export coverage

**Question.** “Clicks are down. Is it because of my new titles?”

**Evidence.** Total clicks across the provided rows declined. On shared pages impressions fell while the click rate rose. A previously prominent URL has no row in the later export.

**Answer.** “The comparable rows show fewer impressions and a higher click-through rate. That does not show the titles made things worse. First check whether the missing URL moved or the export cut off its row. Compare the report totals under the same filters.”

State actual numbers and period labels when available. For ranking or demand hypotheses compare the affected segment to an unchanged one. See [measurement](measurement.md).

## When a tool cannot finish

| Symptom | Next useful action |
|---|---|
| A package path cannot be found | Resolve the script relative to the installed skill. Pass the website or export as an absolute input. Never run a similarly named file from the audited site. |
| ZIP contains drafts and a build | Inspect filenames. Select the confirmed deployed directory with `--zip-root` in the [local audit](local-audit.md). Preserve any locale or deployment prefix. If the mapping is unclear, give file-level findings and defer cross-page claims. |
| No Python or no HTML build | Read representative templates, routing and response samples. Label sample size and unresolved runtime facts. |
| Missing browser dependency or unreachable local preview | Use an existing permitted render, static artifacts or captured headers. Report which views were available. Do not install dependencies or start unfamiliar code just to complete a read-only audit. |
| Several plausible tables or no matching keys | Verify the requested dimension, encoding, filters and migrations. If the choice affects the outcome and remains unresolved, ask for that choice only. |
| An archive, API or live report is unavailable | Finish supported work. Identify the exact missing source and what decision it would change. For an uncertain write, check durable state before acting again. |
