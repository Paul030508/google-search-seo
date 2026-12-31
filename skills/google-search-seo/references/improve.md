# Create or improve a page

**Handbook procedure**, with Google rules cited where they apply. Use it for one new page or weak copy. For a whole site start with [grow](grow.md). First make sure the page can appear at all. A blocked page does not benefit from better text, so run the [live page check](live-page.md) or [local audit](local-audit.md) when in doubt.

## 1. Settle one job for the page

Write one sentence: *who* searches, in *which situation*, wants to *do or know what*, and what *next step* should follow. If the user has not said, infer it from the site and mark it as an assumption.

- **Find the real wording.** Prefer Search Console queries for this page, then customer emails, sales questions and support terms, then Google Trends for comparing words. Never invent search volumes. Without data call the list a hypothesis.
- **One intent, one page.** Group queries that the same answer would satisfy. Compare the group with existing pages before writing a new one. If two pages answer the same need, strengthen one and merge or redirect the other after checking its traffic and links. Do not create a page per keyword or town with only the name swapped. That risks [doorway or scaled content](ranking.md).
- **Match the kind of page.** Someone comparing needs differences and prices. Someone with a fault needs steps. Someone ready to buy needs offer, trust and contact.

## 2. Work where the data points

With Search Console data, choose pages by the pattern. [gsc_opportunities.py](../scripts/gsc_opportunities.py) does the sorting. Compare against the site's own distribution, not universal CTR targets ([G132](sources/G132-how-to-create-a-search-console.md)).

| Pattern | Likely work |
|---|---|
| Many impressions, position just below the leaders, fitting intent | Close content gaps, add evidence, link from strong related pages. |
| Good position, low CTR for that position | Check whether title and description state the actual benefit. Rule out a query that is answered on the results page. |
| Impressions for a need the page barely covers | Add a real section, or a separate page if the intent differs. |
| Several pages alternate for one query | Clarify roles, merge or relink. |
| No impressions | Return to indexing and demand before editing text. |

## 3. Write the elements

- **Title.** Specific topic first, then what sets it apart, then a short brand. Accurate, unique and in the page's language. Google states no character limit, but long titles are cut off, so put the essential words first ([G184](sources/G184-title-links-best-practices.md)). Offer two or three real alternatives if the user is choosing.
- **Meta description.** One or two sentences with concrete facts such as service, place, price range or delivery time. Write it to earn the click. Google often shows text from the page instead ([G185](sources/G185-snippets-meta-descriptions.md)).
- **Main heading and opening.** One dominant heading that keeps the title's promise. Answer the main question within the first lines, then give detail.
- **Body.** Take the [blueprint](blueprints.md) for the page type. Headings a reader could navigate by. Add what others cannot copy, such as own measurements, photos, prices, examples, limits and mistakes to avoid. State who wrote it and on what basis where that matters ([G035](sources/G035-creating-helpful-reliable-people-first.md)). There is no required word count or keyword density. Cut paragraphs that would fit any competitor.
- **Links.** Link from related pages with words describing the target, using real `<a href>` links ([G047](sources/G047-seo-link-best-practices-for-google.md)). Link onward to the next step.
- **Images.** Real `<img>` elements with useful alt text and a stable file address. See [media](appearance.md).
- **Markup.** Only when a supported feature matches the visible content. See [feature fields](features.md).

**Example, illustrative.**

| | Before | After |
|---|---|---|
| Title | Home – Miller Ltd – Your partner for quality | Compressor repair in Leeds: visit within 48 h \| Miller |
| Description | Welcome to our website. | Maintenance and repair for compressed-air systems of all brands in and around Leeds. Fixed price from £189, emergency service on Saturdays too. |
| Heading | A warm welcome | Compressor maintenance and repair in Leeds |

“48 h”, “£189”, “all brands” and “Saturdays” may only appear if the business confirmed them. Otherwise deliver the text with a marked gap such as `[confirm price]`.

## 4. Deliver and check

Read the page against the final test in the [blueprints](blueprints.md). Give finished text or a code change, not advice about text. Check the text with [claim_check.py](proof.md) against the old page and add a short list of the facts to confirm and the assumptions made. When editing files, keep the project's style and change only the agreed pages.

After release, note date and change. Compare the same queries and equal periods after recrawling, typically after a few weeks, and keep an unchanged page as a control ([measurement](measurement.md)). Change one thing at a time where you want to learn what worked.
