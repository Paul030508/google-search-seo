# Site changes and commerce

**Handbook procedure.** Before proposing a launch or change, record affected hosts and URLs, desired public state, authorizations, baseline responses, example pages and metrics. For deployment identify a rollback option and a stop condition such as new public 5xx responses or unintended exclusions. Do not mix unrelated changes into the release.

**Compare before the switch.** With both versions as builds or crawl folders, run the [guard](guard.md): `seo_guard.py NEW --base-url https://example.com/ --against OLD --redirects redirects.csv`. It lists every old public address that ends nowhere, on an excluded page or on a page that lost its text, markup or language links.

## Which change is happening?

### Same URLs, new host or CDN · G060, G063, G078–G079, G108, G180

1. Copy and test the new infrastructure. Compare responses, assets, certificates, robots files and indexing rules. Check Search Console verification continuity. Avoid exposing a duplicate test site. Identify test-only restrictions to remove at cutover.
2. G108 recommends reducing DNS TTL in advance, for example to a few hours at least a week ahead. Plan capacity for crawls and real visitors. A cold CDN cache can send the first request for each distinct URL through to the origin. Warm important and frequently crawled pages at a controlled pace within authorization.
3. Check CDN rules for inadvertent challenges to verified crawlers. Verify identity before exceptions. Switch the intended DNS records and monitor old and new logs, status codes, latency, cache misses and Googlebot access. For genuine overload see [Crawling](crawling.md).
4. Retire old infrastructure only when traffic has moved. Distinguish propagation or temporary crawl changes from persistent failures. A hosting-only move does not require Change of Address.

### New URLs · G055, G087, G107, G109, G131

1. Avoid simultaneous domain, CMS and design changes where possible. For a large site consider a less volatile pilot section during low traffic. Treat a clean pilot as evidence for those paths alone ([G109 L24–39](sources/G109-site-moves-and-migrations.md)). Inventory old addresses from sitemaps, links, logs and analytics, including images, documents and valuable deep links. Verify old and new properties and relevant host variants. Check a previously owned destination for outstanding actions and removals.
2. Map each old URL to its equivalent final destination. Redirect consolidated pages to the relevant combined page. For removed pages without a replacement return 404 or 410. Avoid mass redirects to an unrelated home page.
3. Prefer direct server-side 301 or 308 for permanent moves. Temporary moves use 302 or 307, with 303 also listed in G107. Immediate refresh is treated as permanent, delayed refresh as temporary. JavaScript redirects depend on rendering and are a fallback. If a direct redirect is impossible, G109 advises ideally no more than three hops and fewer than five ([G109 L193–201](sources/G109-site-moves-and-migrations.md)).
4. Update internal links, canonical and hreflang targets, sitemaps and media references. Remove unintended staging blocks. Test representative source URLs and each final destination separately. Check status, content equivalence, canonical, mobile access and accidental loops.
5. For a domain or subdomain change submit Change of Address from the old property when authorized. [G109 L221–242](sources/G109-site-moves-and-migrations.md) excludes protocol upgrades, www ↔ non-www on the same domain and same-domain path changes. For example, moving a section from `http://www.example.org/menu/` to `https://example.org/recipes/` combines these changes without changing the underlying domain. Handle that section through URL mapping and redirects. For a partial transfer to another domain the excerpt does not establish that a property-wide submission is appropriate. Verify scope first. For a domain move include all verified old variants even when inactive. Submit the new sitemap.
6. Retain redirects generally at least a year and longer for users as appropriate. Monitor old versus new impressions, clicks, indexing and server errors. Allow fluctuation during recrawling. There is no fixed transfer date. A permanent redirect itself does not cost PageRank. G109 describes completion per URL and requires Googlebot visits to every old and new URL at least once. Never infer completion from a sample.

**Release check, illustrative.** Record each mapping before extending the rollout.

| Old path and intent | Pass condition for deployment | Hold or investigate |
|---|---|---|
| `/coat` moved to `/winter/coat` | Direct permanent redirect, final public 200 with equivalent mobile content and intended canonical | Final URL carries staging `noindex`, loops or points back to the old canonical |
| Two pages combined | Both resolve to a page that covers both original purposes | One goes to unrelated home page or loses the corresponding content |
| Discontinued page with no equivalent | Crawlable 404 or 410, absent from active links and sitemap | Blanket redirect, error page with 200 or robots block hiding the removal ([G056 L262–264](sources/G056-troubleshoot-google-search-crawling-errors.md)) |

Report these deployment results separately from observed crawling, selected canonicals and traffic transfer.

### Temporary experiment or pause · G110–G111

- **Test.** Avoid crawler-specific variants. Check the no-cookie default. For alternate test URLs point canonicals to the original. Use 302 for a temporary redirect experiment. End when the test has served its purpose. Remove test links, redirects, scripts and variants, then verify the winning page directly.
- **Pause sales.** Prefer preserving useful pages, disabling checkout and updating availability, messaging, structured data and feeds. For an unavoidable 1–2 day shutdown [G111 L50–68](sources/G111-temporarily-pause-or-disable-website.md) describes a lightweight 503 page. Keep robots.txt accessible and crawling allowed. Check the actual status. Google cannot refresh page metadata from a 503. For a longer shutdown consider an informative indexable 200 home page. Never use blanket removal merely to show a closure notice.

## Store launch and product accuracy · G024, G037, G146–G154

1. Choose the exposure plan. Password-protected grand reveal trades secrecy for discovery delay. A public home page creates an early presence. A public catalog can show truthful unavailable inventory. A soft launch opens the working site before promotion. Verify what outsiders actually see at each stage.
2. Verify site ownership, link from home through categories to all intended products and check [pagination and variants](identity.md). For discovery use URL Inspection for a few pages or a sitemap at scale. Check indexing and purchase availability before relying on Merchant Center verification. Establish local business details when relevant.
3. Match content to the shopper's decision. Compare product details, categories, offers, availability, shipping, returns and support information. Use original reviews for comparison needs (G147, G151). Distinguish product, business and editorial markup. The required product and offer fields are in [feature fields](features.md).
4. Merchant Center participation is required for the Shopping tab in G148 and G150. Page structured data and feeds serve complementary purposes. Select a real variant and compare rendered price, currency and availability against its markup and matching feed record at the same time. Check last feed update, crawl lag and automatic item updates before assigning fault ([G148 L68–97](sources/G148-share-your-product-data-with-google.md)).
5. For Merchant Center AI-generated images G037 calls for IPTC `DigitalSourceType` and displays the label `TrainedAlgorithmicMedia`. Its linked identifier and G009 use `trainedAlgorithmicMedia`. Preserve the supplied identifier and verify the ingest format before emitting a literal value. AI-generated title and description attributes must be specified separately and labeled. Do not extend these feed-specific rules to every page.
6. Retest a purchasable product, an unavailable product, a variant, a deep category page and an invalid filter where applicable. Verify that changing one template did not suppress valid pages or advertise unavailable stock. Document measured results separately from feed acceptance and search eligibility.
