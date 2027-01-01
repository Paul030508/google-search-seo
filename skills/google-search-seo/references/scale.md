# Large sites and shops

**Handbook procedure.** Use it for shops, catalogues, marketplaces, portals and international sites, roughly from a few hundred pages that come from templates. On such a site nobody can polish pages one by one. What counts is that every template keeps a promise, that Google spends its visits on real pages, and that a release cannot break either.

**Below that size** most of this is ballast. G068 starts the topic of crawl budget at roughly 10,000 pages that change daily or a million that change weekly. A site with 80 pages gains more from [step 4 and 5 of the plan](grow.md).

## What the largest shops actually do

Observed by hand on 31 December 2026, a few public files and pages each. An observation shows what they do, not that it causes rankings. Amazon asks Claude in robots.txt to stay away, so only that file was read.

| Observation | What to take from it |
|---|---|
| Apple's shop has one sitemap per country, and below it one per page type: product, variant (`buy`), category, filter page, accessories, refurbished and more. | A sitemap per template makes Search Console show which template has the problem. |
| Apple lists 5,839 filter pages in the US shop, each under a clean path such as `/shop/mac/accessories/gaming/macbook-neo`, with its own title and canonical. | Filter pages are chosen and built like landing pages. They are not whatever a visitor clicks together. |
| Apple gives each purchasable variant its own address, canonical, title with size and colour, and a Product with price, shipping and returns. The overview page carries the price range. | Variant or parent is a decision per product line. Then address, title, canonical and markup must all follow it. |
| Apple's `/iphone/` and `/de/iphone/` name the same 138 language versions. Samsung lists its versions in a sitemap: 283 pages, 25,685 entries. | With many countries, generate hreflang from one table. Both ways are allowed, one is enough. |
| Samsung's robots.txt blocks addresses for search, comparison, sessions, tests and previews. Amazon's blocks cart, sign-in, wish lists and the form for writing a review. | Functions are kept out of crawling, content is not. |
| Unknown addresses answer with a real 404 at both Apple and Samsung. | An error page with status 200 is still a page to Google. |

**They have gaps too.** The heading of the Apple filter page above exists only inside `noscript`, and its product list is built by a script. A Samsung accessory page delivers 91 words and 10 links before scripts run. Pages of both still carry FAQPage markup, for which Google [no longer shows a rich result](structured.md). A brand that people search for by name can afford this. A smaller shop should do better, not copy it.

## Audit a large site

Nobody reads 2,000 pages, and a sample misses the one page that is wrong. So let the tools read everything and spend your own reading where they point.

1. **Copy all of it.** On the owner's test server: `site_crawl.py URL copy --allow-local --max-pages 5000 --public-url https://www.example.com/`. Without `--public-url` the sitemaps and canonicals of a test server point past the copy. Open the addresses that it lists as not opened by hand. On a public site at most 500 pages, or better the build. If the copy is partial, say so.
2. **Run the review.** `python3 scripts/site_review.py copy --save review.json`. On a large site read these codes first. They come from [site_patterns.py](../scripts/site_patterns.py), which learns what nearly all pages of a template share and names the few that break it:

   | Code | Says |
   |---|---|
   | `TEMPLATE_RULE` | A statement holds for the siblings and not here, such as “the price in the markup also stands in the text” |
   | `TEMPLATE_GAP`, `TEMPLATE_EXTRA` | Something all others have is missing, or only this page has it |
   | `TEMPLATE_VALUE` | A value with another shape or size than its siblings |
   | `SENTENCE_DIFFERS` | The same sentence with another figure |
   | `CARD_DIFFERS` | The list says another figure than the page it leads to |

   They know no rule about SEO. An exception can be deliberate, so open each page beside a sibling. A mistake that **every** page of a template has does not show up here. For that, read step 3.
3. **Read one page of every template in full**, HTML and markup included. [site_read.py](../scripts/site_read.py) without options lists the templates.
4. **Look for contradictions.** `site_read.py copy --facts` prints every promise with a figure once, with the number of pages that make it. Compare delivery, returns, warranty, address, phone and hours line by line. Follow each promise with `--find "warranty|guarantee"`.
5. **Read what needs judgement.** `site_read.py copy --text "/guides/*"` prints only the text that belongs to each page, without the repeated frame. Read all guides, help pages and single pages. Ask of each: is a claim wrong, outdated or refuted by a product page? Do two pages answer one question? Does the title promise what the text lacks? Check product facts in guides with `--table "/shop/*/*"`, one line per product.
6. **Check strong claims against the data.** The most harmful mistakes are wrong statements about safety, electricity, doses, age or compatibility. `--find "\bsafe\b|harmless|no need|cannot|can't|never|always|every|all our|guaranteed"` shows them. Compare each with the specification on the same page, and on a category page with the products listed there. Work through the category texts with `--text "/shop/*/*"`, and compare news with the products or branches they name.
7. **Report by cause.** One broken template is one finding with a number of pages, not 400 findings. Name what the copy did not contain.

## 1. Write one contract per template

List the templates, usually five to ten, and agree on what each page of a type always has. Put the table into the repository. It is the definition of done for developers and the yardstick for the review.

| Template | Always | Never |
|---|---|---|
| Product | Name with the property that decides, price and availability in the delivered HTML, own text on fit and limits, Product markup equal to the visible offer, link to category and to real alternatives | Manufacturer text alone, a review score without visible reviews, 404 while the product is only out of stock |
| Variant with its own demand | Own address, title and picture, canonical to itself, listed in the sitemap | A copy that differs only by a parameter |
| Category | One sentence on what belongs here, products as normal links in the HTML, numbered further pages, links to subcategories | Empty category open to Google, products only after scrolling |
| Chosen filter page | Clean path, title that names the filter, enough products, a link from the category | Free combination of filters, sorting, session |
| Guide | Answer first, author, date, links to matching products | Text without a link to anything sold |
| Search, cart, account, comparison | Kept out of search, see step 2 | Links from navigation with parameters |

Then take **one page per template**, check it by hand with the [release check](local-audit.md) and the [blueprint](blueprints.md), and repair the template. Only then run the whole site.

## 2. Decide every filter once · G070, G068

For each filter or parameter answer two questions: do people search for this, and are there enough products? Search Console shows the first, the shop's own data the second.

| Decision | Do | Check |
|---|---|---|
| People search for it (“red running shoes”) | Build a page with a clean path, own title and a normal link | In the sitemap, canonical to itself |
| Useful for visitors only (sorting, price slider, combinations) | Block in robots.txt, or keep the state behind `#` | Parameter disappears from the logs over the following weeks |
| Already indexed and unwanted | First `noindex`, crawlable. Block only after the pages are gone | Google must fetch a page to see its noindex |
| No product matches | Answer 404, do not redirect (G070) | Status of an invented combination |
| Further pages of a list | Leave open, each with a canonical to itself (G154) | Products on page 5 are reachable |

Do not block everything with `?`. That also cuts off further pages of a list, and with them the products.

## 3. Look at what Googlebot really does · G060, G068

Server logs answer what Search Console shows only in samples: which addresses Google fetches, how often and with what result. Ask for logs of 30 days, or the CDN's.

```sh
python3 scripts/log_review.py access.log access.log.1.gz --ranges live
python3 scripts/log_review.py logs/ --ranges common-crawlers.json --site dist --base-url https://example.com/
```

- [log_review.py](../scripts/log_review.py) reads Apache, Nginx, IIS, CloudFront, Caddy and Cloudflare logs, compressed or not. `--ranges live` loads Google's [list of addresses](https://developers.google.com/static/crawling/ipranges/common-crawlers.json) and removes programs that only call themselves Googlebot. Offline use a saved copy.
- Logs contain personal data. Work on the owner's machine, never send them anywhere. The report shows no visitor address, but it shows requested addresses, which can contain tokens.
- Work through the findings in this order: robots.txt errors, server errors, public pages never requested, then redirects and parameters.
- If all of Googlebot is “fake”, the log probably shows the address of a CDN. Then log the client address or use the CDN's log.
- Freed crawling does not move to other pages by itself. G068 says so for robots.txt. The gain is a faster server and fresher important pages, not a ranking.

## 4. Split the sitemap by template

One file per template and country, under an index, with only final, indexable addresses. Give `lastmod` the date of the last real change, or leave it out. A date that is always today makes the whole field useless ([discovery](discovery.md)). Then filter the page report in Search Console by sitemap. A low share of indexed filter pages next to a high share of products points at one template. One number for the whole site points nowhere.

## 5. Keep it that way

One changed line in a template changes thousands of pages. Save the present state and check every build with the [guard](guard.md). It reports by folder, so a broken template appears as one line, not as 4,000.

## Answer format

1. Which template or address type costs the most, with the number of pages and the evidence.
2. The contract for that template and the finished template change.
3. The filter table with a decision per parameter.
4. What the logs show, or which log is missing.
5. What was not checked, such as other countries, the app or pages behind a login.
