# Performance and traffic diagnosis

With the [connection](connect.md) start with `explain_change`. It compares equal periods, splits the change into seen less and clicked less, names pages, folders, queries, countries and devices, and lists Google updates of that time. For two comparable CSV or ZIP exports use the [local comparison](evidence-tools.md). For interactive steps use [Browser operations](browser.md). For ranking analysis read [Ranking](ranking.md). Use the actual report scope, including rollout availability. Record what you could access and which comparisons remain untested.

## Investigate a loss · G116–G120, G130–G133, G145

1. **Verify the event.** Establish the property, metric, date of onset, comparison period, source and recent changes. Distinguish fewer Search clicks from fewer Analytics sessions or conversions. Check for Search data anomalies, incomplete recent dates and known incidents before diagnosing a ranking change. Use a confirmed Search Status Dashboard entry if available. The files cannot confirm a live rollout.
2. **Choose comparable dates.** In Performance inspect the last 16 months where available for seasonal patterns. Compare the affected interval with a similar preceding interval and the same period a year earlier. For a core update, confirm completion, then wait at least a full week for post-rollout data and compare a week after completion with a week before rollout began. Investigate actual outages immediately ([G116 L39–76](sources/G116-google-search-s-core-updates.md), [G130 L147–217](sources/G130-debug-google-search-traffic-drops.md)).
3. **Segment before averaging.** Separate Web, Images, Video and News and inspect Discover independently where available. Check pages, queries where provided, country, device and appearance. Sort comparable page rows by click loss and identify site-wide, directory, template or single-page patterns. Compare representative losers and stable controls. Check for canonical reassignment and migration to new URLs.
4. **Test competing explanations.** Use the branches below. Compare significant lost queries in Trends Explore for matching geography, period, category and search property. Trends samples anonymized, aggregated searches. Compare topics versus specific terms consistently. Trending now is for emerging demand and approximate volume. Do not equate wider interest with site visits or publish unrelated topics because they trend.
5. **Report magnitude and confidence.** Include counts, periods and filters. Calculate CTR from comparable total clicks divided by total impressions. If the denominator is zero, mark undefined. Keep percentage-point and relative changes distinct. Use average position as supporting context. Record the next observation that would discriminate between causes.

| Pattern | Test next |
|---|---|
| Clicks and impressions fall together | Check scope, Page Indexing, Crawl Stats, server failures, robots or template changes, Security Issues and Manual Actions. Compare migration and rollout dates and external demand. |
| Impressions steady, clicks fall | Compare query mix and CTR by device. Inspect available result evidence for changed titles, snippets, competing rich elements or an answer that already satisfies the user. An opening-hours query may succeed without a click. |
| Small position shift on leading results | Avoid drastic changes to successful pages. Evaluate actual clicks and impressions over time. G116's examples are illustrations. |
| Sustained, broad position loss | Review the site and most affected pages against G035. Compare relevance, original evidence and page experience. Check update type and spam policy independently. |
| Analytics falls alone | Check tracking, consent, attribution, redirects, landing URLs and measurement coverage before recommending a content rewrite. |
| Discover or one format falls alone | Inspect that surface's eligibility, media and interest patterns. Do not infer a site-wide penalty from one surface. |

**Before totaling an export (handbook procedure).** Write down the property, report, surface, dates and time zone, filters, dimensions, completeness and units. For every comparison check that only the intended variable changed. Use the report total when available. Before combining rows confirm the same counting basis and disjoint coverage. Never add a total to its breakdown or a group to its component properties. If capped or missing rows prevent reconciliation, show the subset and total separately. Keep unavailable values distinct from observed zero.

**Calculation check.** Two disjoint days with 10 clicks from 100 impressions and 9 from 900 yield 19 ÷ 1,000 = 1.9% CTR. Averaging the two daily rates would give a misleading 5.5%.

**Worked comparison, illustrative.** At 10,000 impressions, 500 → 300 clicks means CTR went from 5% to 3%, down two percentage points or 40% relatively. Check whether a device or query mix changed before attributing the difference to a title.

**Overlapping changes.** If URLs move during an update, compare old and new paths across host variants in both periods. Use the same dimensions, avoid double counting overlapping properties, and check the combined series alongside an unaffected section. A fall on the old path can reflect a transfer. Overlap limits attribution even when the update comparison window is correct. G109, G116, G130, G133.

**Demand check.** G145 describes comparing up to five terms in Trends Explore, then Top versus Rising related queries. Match country and season. Check Search Console for existing interest before recommending translation or calendar changes.

**Opportunity analysis** (G132). For comparable queries plot CTR horizontally, average position vertically, clicks by size and device by color. Compare against that site's distribution. Protect high-performing queries. For high CTR at weaker positions inspect the relevant page for unanswered needs. For low CTR check intent and absolute traffic before acting. Avoid universal CTR targets.

## Did a change work? · G110, G130

**Handbook procedure.** Before and after alone proves nothing. A season, a Google update or plain chance moves clicks too. Compare the changed pages with unchanged pages of the same site.

**Strong: let chance choose.** For a change that fits many similar pages, such as titles of product pages, call `plan_test` with all of them. It pairs pages of similar size and draws one from each pair. Change only the drawn half, all on one day. Do not redraw because a favourite page landed in the wrong half.

**Usual: compare with the rest.** Call `log_release` on the day of the change with the changed addresses. Later call `measure_effect` with its number. Three full weeks are the minimum, six to eight are better.

| Verdict | Say |
|---|---|
| clear rise, clear fall | The gap is larger than the gaps this site shows anyway. Give the range, not only the middle. |
| not distinguishable from the usual ups and downs | No effect proven. Not the same as no effect. The range shows what is still possible. |
| unclear, already drifting apart | The groups moved apart before the change. Do not credit the change. |

How it works: weekly clicks of both groups become one ratio per week. The weeks after the release are compared with every other block of the same length, a [moving block permutation test](https://arxiv.org/abs/1712.09089). A verdict must also survive when the trend from before the release is taken out. In simulations with 26 weeks before and 6 after, 7 of 100 changes without any effect were called clear, and 10 to 13 of 100 when the groups drifted apart by 0.5 to 2% a week. With 100 clicks a week a real rise of 30% was found in 85 of 100 cases, a rise of 20% in 59 and one of 10% in 25. With 20 clicks a week a rise of 30% was found in 56. Small sites need large effects or more pages. The range assumes that the groups did not drift.

**What breaks it.** The changed pages also got a campaign. The unchanged pages were edited too. The changed pages took clicks from the unchanged ones, or link to them. The whole site changed, so nothing is left to compare. Name these limits with the result. Of ten measured changes without any effect, one can still look like a success, so do not celebrate the only one that worked.

A test that shows **visitors** two versions of the same page is something else. Google asks for no cloaking, a canonical to the original, temporary redirects and an end once the result is in ([G110](sources/G110-a-b-testing-best-practices-for.md)).

## Reconcile measurement sources · G088, G133, G135

- Search Console measures appearances and clicks on Google. Analytics measures site behavior. For the comparison in G133 filter sessions to source `google` and medium `organic`. Compare trends before raw totals. Check tagging coverage, consent or blockers, attribution, Pacific Time versus the Analytics time zone, recent data lag, bot handling, non-HTML files and traffic categories.
- Map Analytics landing URLs to the Search canonical for comparison while retaining the raw landing addresses. Check other properties if Google chose an external canonical. Missing rows do not necessarily mean zero visits.
- In logs count landing requests separately from assets. Match G135's origin or app referrers. A shared origin can cover Images or Discover. `Referer` can be blank or replaced after redirects and normally lacks the query. The [G135 L73–103](sources/G135-identify-google-search-traffic-in-analytics.md) parameter `googsrc=ai-uk` applies to UK organic Search generative AI feature clicks, including applicable Discover clicks. Test parameter preservation. Absence cannot rule out AI traffic.

## Specialized reporting in the snapshot · G036, G134, G176, G178, G179, G183

Check the date, actual property eligibility and exposed fields before offering any of these. Do not invent parameters from UI names. Record the report actually shown. G131 uses Index Coverage wording while G162 uses Page Indexing. Match the report by purpose without claiming a particular menu label.

| Request | Documented route and limits |
|---|---|
| Search AI or Discover AI performance | G178 (Dec 1, 2026) describes adding clicks and CTR to impressions. Compare pages, countries, devices or dates. [G176 L16–44](sources/G176-search-analytics-api-for-generative-ai.md) (Dec 9) describes `scope` set to `generativeAi` for Web text, Web multimodal and Discover, history back to May 18, 2026. No individual queries or average position. With no AI impressions for the period the response omits rows ([G176 L83–84](sources/G176-search-analytics-api-for-generative-ai.md)). The reverse inference needs more evidence. |
| Topics in AI results | The [G178 L33–73](sources/G178-deeper-insights-into-your-search-generative.md) Insights card groups similar queries, with top and trending groups. Impression share measures the fraction of AI responses in that group containing at least one link to the property. It is shown in 20-point bands for groups with **more than 100 impressions**. Initial rollout to a subset. Never infer exact prompts or exact shares. |
| Image-led query | G183 distinguishes multimodal inputs such as Lens, Android Circle to Search and uploads from the Images results surface. [G179 L33–45](sources/G179-new-filtering-and-reporting-capabilities-in.md) gives `type` of `webMultimodal`. Verify deployment and available data. |
| Brand or multi-filter analysis | G179 describes `brandedClassification` for eligible properties and `filterLists` for countries or devices. Ineligible properties can return no rows. Full combinations are outside the supplied API examples. |
| Social or video property | G134 and G176 cover verified supported platforms and their Google performance, separate from in-platform views. Use the returned `sc-creator-profile:` site identifier. History starts at verification. G176 does not support adding or deleting these properties via that API. |
| Combined brand | G178 describes automatically formed groups initially for at least two related verified properties including a platform property, with gradual rollout. Keep combined totals separate from their component properties. |

**Authorized read example from G176.** With the [connection](connect.md) call `search_analytics` with the same fields. Otherwise use it only with a real permitted Search Analytics integration and the selected property. Replace the illustrative dates with available dates. This example supplies `type` for Web only. Verify the supported request for any other surface before adapting it. This top-ten request cannot establish exhaustive coverage.

```json
{
  "startDate": "2026-11-01",
  "endDate": "2026-11-30",
  "type": "web",
  "scope": "generativeAi",
  "dimensions": ["page"],
  "rowLimit": 10
}
```

**Interpret the band.** A group with 180 property impressions and a 20–40% impression share does not imply 36–72 clicks. The denominator for share is all AI responses in the group. Read actual clicks from the corresponding performance report. Page totals cannot recover individual prompts or attribute clicks to that group.

**When an export is empty.** Verify the property, verification date, available history, scope, type, period and filters against the visible report. Compare the same unfiltered totals where supported before adding a page dimension or eligibility-dependent filter. Separate an explicit error from a successful empty response. If the report and export still conflict, retain both observations and identify the unresolved difference.

Check response keys against the chosen dimensions and record empty or unsupported responses without manufacturing metrics. For a reporting request with no access, specify the report, filters and export needed. Do not automate result scraping as a fallback.
