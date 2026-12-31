# Make a whole site stronger

**Handbook procedure.** Use it for “make my site much better on Google”, “do everything” or a site that is indexed but brings few visitors. It turns a site into an ordered list of finished changes and proves which of them were made. For one page use [create or improve a page](improve.md). For a page that is missing from Google use the missing page workflow in the [skill entry](../SKILL.md) first.

Nobody can promise a ranking. What this procedure can promise is that every page gets a clear job, every weakness is found in a fixed order and every change is checked. [Evidence](evidence.md) states how strong the proof behind each step is.

## 1. Settle the goal

Infer from the site itself and mark it as an assumption. Ask only if the answer changes the plan.

- What does the owner sell or offer, to whom, where?
- Which three to five pages earn the money or the trust? They come first in every later step.
- Which pages must stay out of search?

## 2. Get the site and the numbers

Take the best source available. Files the user supplied beat a crawl.

```sh
# A build folder
python3 scripts/site_review.py /path/to/dist --base-url https://example.com/ --save before.json
# A public site the user owns or asked about, when network access is permitted
python3 scripts/site_crawl.py https://example.com/ /path/to/new-folder --max-pages 40
python3 scripts/site_review.py /path/to/new-folder --save before.json
# Search Console, if connected: status, then opportunities with site_folder. Otherwise an export
python3 scripts/gsc_opportunities.py queries.csv --brand "Miller" --site /path/to/new-folder
```

- [site_crawl.py](../scripts/site_crawl.py) copies pages of one host, one request at a time. It obeys robots.txt, waits between requests, sends no forms, skips cart and logout addresses and stops when the server refuses. Tell the user before you start it, how many pages it will fetch and at what pace. Never raise the limit to get around a refusal.
- [site_review.py](../scripts/site_review.py) includes the [technical audit](local-audit.md) and adds what one page cannot show: click depth, links between pages, pages that compete, texts that differ only by a name, missing facts, slow first images and sentences that should carry a link. `--gsc pages.csv` puts pages people already see first.
- Its [site checks](../scripts/site_checks.py), tested by [check_cases.py](../scripts/check_cases.py), look for contradictions: a canonical that leads into a redirect, a missing page that answers 200, markup that says “in stock” beside “sold out”, a description copied from another page, two limits for free delivery, a phone number with a slip. Start with **LOOK HERE FIRST**, then read every other line once. High, medium and low say how much harm a true finding does, not how certain it is.
- **The tools do not see everything.** On a small site also read every page yourself. On a large one read one page of each template, all money pages and every page the review names.
- **Search Console first.** Look for the tools described in [Connect](connect.md). With them call `opportunities` with the site folder and `inspect_urls` with the same folder. That shows in two steps where people already look and which pages Google leaves out. Not connected? Offer the set-up once, in one sentence, and go on without it.
- [gsc_opportunities.py](../scripts/gsc_opportunities.py) compares each query with the site's **own** click rates. It names queries close to the top, queries with unusually few clicks, topics, questions and, with both columns in the export, queries served by several pages. The click figures show the site's own averages. They are not a forecast.

Read the first line of the review. **PARTIAL copy** means missing pages prove nothing. If the pages are empty without JavaScript, stop and check [rendering](rendering.md), because the tools read delivered HTML only.

**Search terms.** Keyword Planner, Ahrefs, Semrush, Sistrix and others export CSV files. [keyword_map.py](../scripts/keyword_map.py) merges them into topics and shows for each one the page that answers it, a page that only mentions it, or none:

```sh
python3 scripts/keyword_map.py planner.csv other-tool.csv --site /path/to/new-folder --exclude jobs
```

Volumes come from the export or stay empty. A topic marked missing is a question to the owner, not an order to write: do they offer it? Without any export use the words of customers from step 5 and say that demand is unknown.

More than a few hundred pages from templates? Read [large sites](scale.md) first. There one repaired template beats a hundred repaired pages.

No network and no files? Ask for the page source of the home page and the most important page. That is enough for steps 3 to 5 on two pages.

## 3. Read before you judge

The tools find candidates. Open the home page and each money page and answer in one line each:

1. **Would a stranger know within five seconds** what is offered, for whom, where and at what price or on what terms?
2. **What could only this business have written?** If nothing, that is the main finding, whatever the tools say.
3. **What must a visitor still look up elsewhere** before deciding? Each answer is a missing section.
4. **What is the next step**, and does it work?

Drop every tool finding that the page contradicts. A contact page may be short. Two product names may differ by one word. A script may be needed early.

## 4. Decide the order

Work through the stages in this order. A later stage cannot repair an earlier one.

| Stage | Ask | Do | Guide |
|---|---|---|---|
| 1 Access | Can Google fetch, read and index the money pages? | Remove wrong noindex, blocks, broken links and wrong canonicals. | [crawling](crawling.md), [controls](controls.md), [identity](identity.md) |
| 2 Clear topic | Does each page have exactly one job? | Rewrite vague titles. Merge competing pages. Merge pages that only swap a name. | [improve](improve.md) |
| 3 Internal links | Do related pages lead to the money pages from their text? | Add the suggested links. Pull important pages up to three clicks or fewer. | [discovery](discovery.md) |
| 4 Useful content | Does the page answer, prove and lead on? | Rebuild the page with a [blueprint](blueprints.md) and real facts. | [blueprints](blueprints.md) |
| 5 Speed | Does the first view appear quickly on a phone? | Load the first image early, defer scripts, reserve space. | [rendering](rendering.md) |
| 6 Trust and appearance | Is it clear who stands behind this? | Show the people, the company and valid markup. | [features](features.md) |
| 7 Reputation | Does anyone else mention this business? | Work outside the website. | [reputation](reputation.md) |

Within a stage take money pages first, then pages with impressions, then the rest. One cause in a template counts as one task, however many pages it touches.

**Shortcuts by situation**

| What you see | Most likely lever |
|---|---|
| Many impressions, position 4 to 20 | Stages 3 and 4 on exactly that page. Google already considers it relevant. |
| Good position, clearly fewer clicks than the site's own average | Title, description and the promise. Then check whether Google answers the query itself. |
| Several pages for one query | Merge or separate their jobs before writing anything new. |
| Indexed, hardly any impressions | Demand or content. Check that people search for this at all, then stage 4 and 7. |
| New site, everything clean | Stage 4 depth on a few pages, then stage 7. Technical polish will not help further. |
| Only brand queries bring clicks | Pages for the problems customers have before they know the brand. |

## 5. Ask for the facts once

Good pages need facts only the owner has. Collect every gap from all pages first, then send **one** short list instead of asking page by page. Pick what fits:

- Price or price range, and what is included?
- How long does it take, from first contact to finished?
- Where do you work, and where not?
- Which cases do you decline, and why?
- What do customers ask before buying? What do they complain about elsewhere?
- What goes wrong most often, and how do you prevent it?
- Numbers you can prove: years, jobs, staff, measured results?
- Which photos of real work, people or places exist?
- Who answers for the content, with what training or experience?
- What would an expert tell a friend that no competitor writes on their site?

Write each answer with its origin and date into the [facts file](proof.md). Until the answers arrive, deliver the pages with marked gaps such as `[confirm price]`. Never fill a gap with a plausible guess.

## 6. Make the changes

An audit alone changes nothing. When the user asked for improvement and gave access to the files, edit them. Otherwise deliver finished text and code per page.

- Finish one money page completely and show it. It sets the pattern and exposes wrong assumptions early.
- Then roll out: templates first, then page by page.
- When merging pages, choose the surviving address by traffic, links and fit, move the unique facts over, redirect the others permanently and update every internal link. See [site changes](changes.md).
- Leave pages that already perform well alone, apart from defects. `protect` in the opportunity report lists them.
- Do not publish new pages in bulk. Ten pages with real facts beat a hundred that repeat each other, and mass production without added value breaks the [spam policy](ranking.md).

## 7. Prove it

```sh
python3 scripts/site_review.py /path/to/changed-build --base-url https://example.com/ --compare before.json
python3 scripts/claim_check.py /path/to/changed-build --source /path/to/original --facts facts.md --proof proof.html
```

- **Every fact has a source** or it goes. `claim_check.py` compares prices, numbers, names, reviews, certificates and promises with the original pages and the owner's answers. Settle each line as described in [nothing invented](proof.md) and give the owner `proof.html`.
- `resolved` is work done. `page removed` counts findings that vanished only because a page is gone, so check its redirect. `new` must be empty or explained.
- Read the money pages once more as a stranger. A page can pass every check and still say nothing.
- On the day of release call `log_release` with the changed addresses, or note date and addresses. If the sitemap changed, offer to submit it. After six to eight weeks `measure_effect` says whether the changed pages gained more than the others ([measurement](measurement.md)). Without the connection compare equal periods for both groups. Google itself advises waiting a few weeks ([G033 L41–43](sources/G033-seo-starter-guide-the-basics.md)).
- **Something to hand over.** [seo_report.py](../scripts/seo_report.py) turns a saved review into one HTML page for the owner or a Markdown checklist for a developer. Put the reason and the ready fix for the important findings into `notes.json`, in the reader's language, and list findings you checked and dropped under `skip`. It counts findings and gives no score, because no score of this kind says anything about Google.

```sh
python3 scripts/seo_report.py after.json report.html --notes notes.json
```

- Offer to keep it that way: the [guard](guard.md) saves the finished state and stops a release that breaks it.
- A clean review proves that the defects are gone. It says nothing about rankings.

## Answer format

1. **The verdict in two sentences.** What holds this site back most, and what is already good.
2. **The three changes that matter most**, each finished and ready to use, with the page, the reason and the retest.
3. **The full plan** in stage order, short.
4. **Before and after** from `--compare`, if changes were made.
5. **The facts.** What the owner still has to confirm, and `proof.html` with the source of everything else.
6. **What stays open**, such as index status, field speed and competitors, and the one observation that would settle most of it.
