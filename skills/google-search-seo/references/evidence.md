# Evidence behind the advice

**Handbook note.** `site_review.py` prints E1 to E6 next to its findings. This page says what stands behind each, how strong it is and where it ends. “Google” marks a point backed by Google's own documentation in the [source map](index.md). “Practice” marks ordinary craft without a study.

**How it was checked.** Collected in December 2026. The study pages and Google's help pages outside the archive could not be opened in full from the working environment, so the figures come from search excerpts of these pages. Open the link before you quote a figure to a client. Archived Google documents were read in full.

| Grade | Meaning |
|---|---|
| **A** | Google documents it |
| **B** | Controlled test on real traffic or with real users. Many come from one site and a test vendor, which also decides what to publish |
| **C** | Correlation in a large data set. Shows what goes together, not what causes it |
| **D** | Laboratory setup, survey or expert opinion |

No figure here is a forecast for another site. SearchPilot, the source of most controlled tests, itself reports that most tests end without a clear gain.

## E1 Titles · A, C

- Google builds title links from several sources and recommends unique, descriptive text ([G184](sources/G184-title-links-best-practices.md)).
- [Zyppy](https://zyppy.com/seo/google-title-rewrite-study/) compared 80,959 titles. Google changed 61.6%. Titles of 51 to 60 characters were changed least often, at 39 to 42%, and a matching main heading went along with fewer changes. Others counted 33% to 76% with different definitions, so only the direction is usable.
- Title tests move traffic **both ways**. In [SearchPilot tests](https://www.searchpilot.com/resources/case-studies/expanding-your-title-tag-testing-strategy) prices in titles helped in one form and hurt in others.

**Use it.** Name the topic, let title and heading agree, keep the core in the first 50 characters. Change titles that work only for a reason.

## E2 Internal links · A, B, C

- Google finds pages through links and wants every important page linked from at least one other ([G047](sources/G047-seo-link-best-practices-for-google.md)).
- A [grocery site](https://searchpilot.com/resources/case-studies/impact-of-internal-linking-seo) gained an estimated 25% organic traffic on second and third level category pages after adding category links. [Links to nearby locations](https://www.searchpilot.com/resources/case-studies/seo-split-test-lessons-nearby-location-links) brought 7% on the linked pages. In a test of related articles only the linking pages clearly gained.
- [Zyppy](https://zyppy.com/seo/seo-study/), 23 million links on about 1,800 sites: pages with more incoming internal links had more clicks, up to about 40 to 44 links, then the relation turned. Important pages also get more links because they matter, so read it as a hint.

**Use it.** Link from related text to the pages that count. Do not add links just to reach a number.

## E3 Link text · A, C

- Google asks for descriptive, concise and relevant link text ([G047 L120–124](sources/G047-seo-link-best-practices-for-google.md)).
- In the same Zyppy data, pages with **varied** link texts did better, and pages with at least one link in the exact words of the topic had roughly 50% more traffic. Correlation only.

**Use it.** Take the words that already stand in the sentence. Vary naturally.

## E4 Specific content in the delivered HTML · A, B

- Google asks for original, substantial information and names no preferred word count ([G035 L81](sources/G035-creating-helpful-reliable-people-first.md)).
- A shop gained 8% (90% confidence) when [product information moved out of script-driven tabs](https://www.searchpilot.com/resources/case-studies/product-information-out-of-tabs) into the page. An earlier test had shown 12%.
- A travel site gained an estimated [18% on listing pages](https://www.searchpilot.com/resources/case-studies/how-we-increased-organic-pdp-traffic-by-18-percent) with specific descriptions that the server delivered. Both changed at once, so the share of each is unknown.

**Use it.** Add what a visitor needs to decide, in plain HTML. Length for its own sake does nothing.

## E5 Facts instead of claims · A, D

- Google recommends content with a unique point of view over a summary of what exists ([G036 L40–50](sources/G036-google-s-guide-to-optimizing-for.md)).
- [Nielsen Norman Group](https://www.nngroup.com/articles/concise-scannable-and-objective-how-to-write-for-the-web/) measured 124% better usability for text that was concise, scannable and free of promotional language. The study is from 1997, small and about usability, not ranking.
- **Contradictory for AI answers.** The [GEO paper](https://arxiv.org/abs/2311.09735) reported up to 40% more visibility from added quotations and statistics in its own setup. [C-SEO Bench](https://arxiv.org/abs/2506.11097) later found most such methods largely ineffective and position far more important.

**Use it.** Write facts because they convince people. Do not sprinkle statistics for machines.

## E6 Speed of the first view · A, B

- Google uses Core Web Vitals in ranking, names 2.5 seconds as the target for the largest element and says that a good score guarantees nothing ([G016](sources/G016-understanding-core-web-vitals-and-google.md), [G014](sources/G014-understanding-google-page-experience.md)). Images visible at once should not load lazily ([G096 L19](sources/G096-fix-lazy-loaded-website-content.md)).
- [Vodafone](https://web.dev/case-studies/vodafone) made the largest element appear 31% sooner and sold 8% more in an A/B test. It used paid traffic, so it shows sales, not ranking.
- According to the [Web Almanac 2025](https://almanac.httparchive.org/en/2025/performance) about one page in six delays its largest image by lazy loading. It is a common mistake and quickly repaired.

**Use it.** Fix the first image and blocking scripts. Do not chase the last point of a lab score.

## Clicks and AI answers · B, C, D

- A [field experiment](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6513059) by Agarwal and Sen gave about 1,000 people a browser extension that showed or hid AI Overviews by chance for two weeks. When an overview appeared, clicks on normal results fell by roughly 40% and searches without any click rose by roughly a third. Working paper, 2026. The figures differ slightly between versions.
- For [English Wikipedia](https://arxiv.org/abs/2602.18455) Khosravi and Yoganarasimhan estimate about 5% less monthly search traffic compared with the German and French editions. An earlier version of the paper said about 15% with another comparison. Read both as the order of magnitude for one very unusual site.

- [Pew](https://www.pewresearch.org/short-reads/2025/07/22/google-users-are-less-likely-to-click-on-links-when-an-ai-summary-appears-in-the-results/) followed 900 US adults in March 2025. They clicked a normal result in 8% of searches with an AI summary and 15% without. Queries with a summary differ from those without, so the summary is not the only cause.
- [Ahrefs](https://ahrefs.com/blog/ai-overview-brand-correlation/), 75,000 brands: correlation with AI Overview visibility was 0.66 for web mentions and 0.22 for backlinks. Well-known brands have more of everything.

**Use it.** A loss of clicks at a stable position need not be a ranking problem. `explain_change` separates seen less from clicked less, and `search_analytics` with `generativeAi` shows the site's own clicks inside these features ([connect](connect.md)).

## Being cited in AI answers · D

- [What Gets Cited](https://arxiv.org/abs/2605.25517) ran 252,000 comparisons of two sources in six language models. Matching the topic and standing higher in the list mattered most. A stated price and a recent date helped consistently. Pure formatting changes did next to nothing. It was a laboratory with product reviews, not a live search engine.
- [Measuring Google AI Overviews](https://arxiv.org/abs/2605.14021) looked at 55,393 queries over 40 days. About 30% of the cited domains did not appear on the first page of results for the same query. So a citation without a top position happens, but the study cannot say what earned it.

**Use it.** Answer the exact question on the page that is about it, state the price and keep dates honest. Do not buy a special format “for AI”.

## Measuring an effect · A, D

- The page comparison in [measurement](measurement.md) uses the test of [Chernozhukov, Wüthrich and Zhu](https://arxiv.org/abs/1712.09089), published in the Journal of the American Statistical Association in 2021. Google's own [CausalImpact](https://research.google/pubs/inferring-causal-impact-using-bayesian-structural-time-series-models/) rests on the same idea and names the same condition: the comparison group must not be touched by the change.
- Google leaves rare queries out of tables but counts them in totals ([Search Central blog](https://developers.google.com/search/blog/2022/10/performance-data-deep-dive)). Sums of query rows are therefore always too low.

**Use it.** Trust a result from the user's own site only with a comparison group. State the range.

## Popular advice without support

| Claim | State of the evidence |
|---|---|
| “Google wants 2,000 words” | Google denies a preferred length ([G035 L81](sources/G035-creating-helpful-reliable-people-first.md)). |
| “You need an llms.txt” | Google Search does not use it, and it neither helps nor harms ([G036 L122–127](sources/G036-google-s-guide-to-optimizing-for.md)). |
| “E-E-A-T is a ranking score” | Google calls it a concept, not a specific factor ([G035 L104–128](sources/G035-creating-helpful-reliable-people-first.md)). |
| “Update the date to look fresh” | Google warns against it without a real change ([G035 L84](sources/G035-creating-helpful-reliable-people-first.md)). A [SearchPilot test](https://www.searchpilot.com/resources/case-studies/six-seo-test-results-that-stood-out-in-2026) gained about 20% by removing the old publish date and keeping an honest “last updated”. One site, 18 days. |
| “This tool submits your pages to the index” | Google's Indexing API is for job postings and livestreams ([Google](https://developers.google.com/search/apis/indexing-api/v3/quickstart)). For other pages there is only the button in Search Console and the sitemap. |
| “Position 1 gets X% of clicks” | Depends on query and result page. Use the site's own rates. |

## When sources disagree

Google's documentation decides what is allowed. A test on the user's own site beats every study here. Then follows a controlled test on a similar site, then correlation, then opinion. Say which of these you are relying on.
