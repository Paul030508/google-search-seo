# Crawling and server diagnosis

## Localize the failure · G034, G056–G060, G078–G079, G131, G162

Collect the exact URL, intended crawler, time window, Page Indexing and Crawl Stats evidence, URL Inspection result and available server or CDN logs. G056 cautions that Search Console lacks crawl history filterable by individual URL or path. Use verified log requests for that history. [log_review.py](../scripts/log_review.py) reads the logs and separates real from fake Googlebot ([how to use it](scale.md)). Identify whether the failing request is for robots.txt, a document, a redirect target or a rendering resource. A successful visit in a signed-in browser establishes little about Googlebot.

1. If no server response exists, distinguish DNS lookup failure, connection reset, timeout and network or firewall rejection from an HTTP error. Compare host availability, DNS changes and logs. Inspect origin versus CDN behavior. G079 discusses propagation after recent DNS changes. Avoid inferring that a missing log entry proves the URL is unknown.
2. Check the exact origin's robots.txt using the branches below. Separately check resources on other hosts. Confirm the requester before treating a log entry as Googlebot.
3. For an ordinary page use the status table. For a working response inspect [rendered content](rendering.md), [directives](controls.md) and [canonical](identity.md). Public Googlebot access, HTTP 200 and supported, spam-compliant indexable content are the minimum Search checks in G162.

| Actual document response | Interpretation and next test |
|---|---|
| 200 with useful body | Eligible for further processing. Verify the mobile main content and supported type. G078's general 2xx processing does not make an empty 204 or a pending 202 equivalent to a working page. |
| 200 still showing an error or blank page after rendering | Suspect soft 404. A blank initial shell alone is inconclusive. If content exists repair resources or rendering. If gone with a close replacement use a permanent redirect. If gone without one return 404 or 410. Retest the affected template and a valid neighbor. |
| 301 or 308 / 302 or 307 | Permanent redirects strongly signal the new target. Temporary redirects are weak signals for processing and aim to retain the source in results. Trace every hop, loop and final response. Googlebot generally follows up to 10 hops for web content. For the URL Inspection live test see the [product-specific redirect caveat](search-console.md). Check each target explicitly. See G107. |
| 304 for unchanged content | Google can reuse the previous version. Check validators and whether the content actually changed. Return updated content with 200 when changed. G056, G058. |
| 4xx except 429 | Content ignored and already indexed URLs removed over time. Check whether denial or removal is deliberate. Do not throttle using 401 or 403. For permanently gone pages, 404 and 410 have the same indexing effect. Remove those URLs from sitemaps ([G056 L262–264](sources/G056-troubleshoot-google-search-crawling-errors.md)). |
| 429 or 5xx | Overload or server error can slow crawling and persistently failing URLs may drop out. Check timing, affected share, latency and infrastructure before changing SEO content. |

**Size check.** The [G058 L67–75](sources/G058-google-crawler-user-agent-overview.md) generic default is 15 MB. For Googlebot crawling for Search, [G057 L34–44](sources/G057-what-is-googlebot.md) gives the first **2 MB** of a supported non-PDF file and **64 MB** for a PDF, uncompressed. Referenced resources are fetched separately, each with its own limit. Check whether crucial text or markup falls beyond the relevant cutoff.

## Evaluate robots.txt · G064–G067, G080

Fetch the lowercase root path `/robots.txt` for the actual protocol, host and port. Default ports are equivalent to their implicit forms. A file at `/shop/robots.txt` cannot govern `/shop/`. Use the root file for every directory on that origin. Check sibling hosts, HTTP versus HTTPS and nonstandard ports separately ([G065 L46–73](sources/G065-how-google-interprets-the-robots-txt.md)). Review the **file response** before interpreting its contents.

| robots.txt outcome | Google behavior in [G065 L83–88](sources/G065-how-google-interprets-the-robots-txt.md) |
|---|---|
| 2xx | Parse the returned rules. Use UTF-8 plain text. Data after 500 KiB is ignored. |
| 3xx | Follows at least five redirect hops, then treats an unresolved chain as a missing file. Logical redirects such as JavaScript do not count. |
| 4xx except 429 | Assumes no valid file and no crawl restrictions, including on 401 and 403. |
| 5xx or 429 | First 12 hours stop site crawling while retrying. Then use the last good copy for up to 30 days while retrying, or stop crawling if none exists. After about 30 days, if the site is generally available, act as if the file is absent while checking again. With general availability problems stay stopped and recheck periodically. |
| DNS or network failure | Generally stop until resolved, generally without cached fallback. |

1. Strip comments beginning with `#`. Check `user-agent`, `allow`, `disallow` and `sitemap`. Empty paths are ignored. Unsupported fields such as `crawl-delay` or `noindex` cannot implement those controls. `Sitemap` is independent of group selection.
2. Choose the most specific applicable agent case-insensitively. Combine repeated groups for that agent. Do not merge a specific group with `*`. Check the product's actual matching tokens in G071–G073.
3. Match paths case-sensitively from the start. `*` matches a sequence, `$` anchors the end. Include relevant query strings when testing. The most specific matching rule by path length wins. On equal specificity prefer the least restrictive rule. Without a matching rule allow crawling.
4. Check positive and negative examples before changing anything. Re-fetch the deployed file and verify the crawler's view. Google generally caches it up to 24 hours, sometimes longer. G066 describes requesting a refresh.

```text
User-agent: *
Disallow: /internal/

User-agent: Googlebot
Disallow: /shop/
Allow: /shop/public/
```

**Parser traps.** Adjacent agent declarations preceding the rules share a group. Even a `Sitemap` line between them does not split it ([G065 L343–364](sources/G065-how-google-interprets-the-robots-txt.md)). Test both `/fish` and `/fish/`. A `/fish` prefix also matches `/fishheads`, while `/fish/` misses the bare path. `/*.php$` misses `/x.php?id=1`. Raw and percent-encoded UTF-8 paths can express the same rule. Compare both forms against [G065 L366–402](sources/G065-how-google-interprets-the-robots-txt.md). For identical allow and disallow paths the allow wins ([G065 L404–421](sources/G065-how-google-interprets-the-robots-txt.md)).

**Worked check.** Googlebot can fetch `/internal/a` because its specific group replaces the wildcard group. It cannot fetch `/shop/a` but can fetch `/shop/public/a` and `/Shop/a`. If the intent was to restrict `/internal/` for Googlebot too, repeat that rule in its group. For confidentiality use access controls.

## Identify the requester · G057–G062, G071–G077, G080

- Treat the user-agent string as a claim. Use G060's reverse DNS → exact expected domain or subdomain boundary → forward lookup matching the original IP, or the appropriate published IP list. Check the class as well as Google ownership. A copied string alone justifies no firewall exception.
- Common crawlers observe robots.txt for automatic crawling. Googlebot Smartphone and Desktop share the Googlebot robots token. G071 distinguishes `Google-InspectionTool` access for tests from actual Search crawling. Compare rules for both if a test and crawl disagree. `Googlebot-News` preferences apply to the Google News product, excluding the Search News tab (G080). `Googlebot-Image` restrictions can affect Discover and favicons too. G072 covers special cases such as AdsBot, which can ignore the global group. Check the current section versus retired entries. G080 records a correction to Storebot's listing. Verify `Storebot-Google` against special-case ranges.
- User-triggered fetchers generally ignore robots.txt. Check the individual description. For webhook notifications check subscriptions (G074), for Feedfetcher check subscriptions and feed responses (G075), for Read Aloud use `<meta name="google" content="nopagereadaloud">` (G077). None describes the agent's access rights.
- For Google-Agent confirm the header contains `Google-Agent`, use G062's dedicated `user-triggered-agents.json` range and verify signatures where present under G061. Web Bot Auth is experimental and signing incomplete. Keep the IP fallback. Check rule ordering, shared-IP limits and refreshed ranges. Do not broadly allow a cloud network. Google-Extended is a product token, covered in [Controls](controls.md).

## Crawl budget and emergency response · G056, G058–G059, G063, G068–G070, G180

Investigate budget when many URLs are “Discovered - currently not indexed” or inventory changes at scale. G068 gives rough examples of a million pages changing weekly or 10,000 changing daily. Capacity is shared across crawlers per hostname. Demand varies by crawler and inventory, popularity and staleness. G069 explicitly separates crawl rate from ranking. More crawling alone does not ensure indexing.

- Compare crawl history, latency, host availability, errors and actual requests for useful versus duplicate paths. Consolidate duplicates, limit unneeded facets, repair soft 404s and long chains, avoid blocking essential resources, and enable accurate conditional caching. Use `noindex` when exclusion is the goal even though it requires fetching. Blocking another path does not automatically redirect budget.
- During a genuine overload identify the crawler and triggering change. If needed, short-lived 429 or 503 responses to affected crawl requests can reduce hostname-wide pressure. [G063 L37–71](sources/G063-reduce-google-crawl-rate.md) also lists 500 and describes `Retry-After` for 503 or 429 as a retry indication in seconds or an absolute UTC date and time. Stop serving the emergency errors as soon as the crawl rate drops ([G056 L318–328](sources/G056-troubleshoot-google-search-crawling-errors.md)). Treat hours to 1–2 days as an emergency example. G056 warns of index loss beyond two days. Check logs and monitor indexing. Do not adopt errors as routine traffic management.
