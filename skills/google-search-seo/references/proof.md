# Nothing invented

**Handbook procedure.** Use it whenever you write or rewrite text for a real business: a new page, better copy, a relaunch, product data, structured data. Fluent text hides invented facts well. A price that “sounds about right”, a round number of customers or a certificate that every competitor has can cost the owner money, trust or a lawsuit. So every checkable claim needs a source that existed before you wrote the sentence.

Google asks for clear sourcing and no easily verified factual errors ([G035 L40–43](sources/G035-creating-helpful-reliable-people-first.md)), and warns against new dates on unchanged pages (L84). Markup may only describe what visitors can see, never fake reviews ([G027 L61–62](sources/G027-general-structured-data-guidelines.md)).

## The three places a fact may come from

1. **The present site**, or another document the owner wrote: price list, brochure, e-mail.
2. **The owner's answer** in this conversation, entered in `facts.md`.
3. **A public source** you link next to the claim, such as a study or a standard.

Your own knowledge of the trade is not on the list. Neither is another company's website, a typical market price or a calculation based on an assumption.

## The facts file

Keep one table per project, next to the source files and outside the published folder.

```markdown
| Fact | From | Date |
| --- | --- | --- |
| A repair visit costs £189 and includes the first hour | Price list 2026, page 1 | 2026-02-10 |
| On site usually within 48 hours, within 40 miles of Leeds | Owner, by phone | 2026-02-12 |
```

- **Enter only what a person said or a document states.** Quote it closely, with its conditions. “Usually within 48 hours” is not “within 48 hours”.
- **Never enter a fact yourself** to make the check pass, not even an obvious one. Show the owner the row first if you had to interpret the answer.
- The tool refuses a row without an origin or a date, and origins such as “estimated”.
- When an answer replaces an older one, change the row and its date. The tool prefers the facts file to the old page.

## Check every draft

```sh
# While writing: marked gaps such as [confirm price] are allowed
python3 scripts/claim_check.py draft.md --source /path/to/old-site --facts facts.md --draft
# Before publishing: no gap may be left, and the owner gets a page to sign off
python3 scripts/claim_check.py /path/to/new-build --source /path/to/old-site --facts facts.md --proof proof.html
```

[claim_check.py](../scripts/claim_check.py), tested by [claim_cases.py](../scripts/claim_cases.py), reads HTML, Markdown, text, CSV and JSON. `--source` can be repeated. A PDF or Word file has to be saved as text first. Exit code 0 means every fact has a source, 1 at least one has none or a gap is open, 2 not completed.

| It reports | Examples |
|---|---|
| Numbers without a source | Prices, amounts, durations, percentages, distances, dates, opening hours, phone numbers, also in words: “three out of four”, “seit drei Jahrzehnten” |
| Trust signals without a source | Ratings, customer quotes, certificates, awards, partners, press, guarantees, “free”, “climate-neutral”, named people |
| Borrowed authority | “Studies show” without a link |
| A fresh look without a change | `dateModified` moved forward on an unchanged text |
| Please check | A known number in another context, a superlative, a price or contact of the old site that is gone |
| New statements | Sentences with “we” or “our” that no source supports, such as “We plant a tree for every booking” |

It compares values, not spellings: 48 hours equal two days, £1,250.00 equals 1250 pounds, 3 May 2026 equals 03.05.2026. Units, headings and table rows decide what a number is about. English and German wording is covered. In other languages numbers, dates and contacts still count, but promises and seals are not recognised.

## In pull requests

Commit `facts.md` outside the published folder and give it to the [guard action](guard.md). A new price or promise then fails the pull request until someone adds a row that says where it comes from, and the reviewer sees that row in the diff.

```yaml
        with:
          path: dist
          base-url: https://example.com/
          facts: facts.md
          source: published
```

`source` is a folder with the pages already online, for example the build of the main branch or a copy made with `site_crawl.py`. Without it every fact on the site needs a row. In another CI run the second command above, exit code 1 stops the build. For a blog with many new facts per week this is too strict. Check drafts instead.

## Act on the result

1. **WITHOUT A SOURCE** — For each fact choose one of three ways. Ask the owner, mark the gap, or write the sentence without the claim. “We answer every inquiry” needs no number to be useful.
2. **The source says something else** — The line below the finding shows it. Take the value of the source, or ask which one is current.
3. **Known value in another context** — Read both sentences. £189 for the repair does not prove £189 for the maintenance.
4. **STATEMENT** — The reading list. Go through it sentence by sentence. Something the business does, owns, has or is needs a source like any number. “We look at the pump together” may stay.
5. **FACT_LOST** — Visitors may still need it. Put it back unless the owner dropped it.
6. **Then read the text once yourself** for claims without “we”: “The workshop is in its third generation”. No tool finds all of them.
7. Give the owner `proof.html`. It is in German if the text is German, otherwise in English. It shows the pages with every fact marked, the passage it comes from beside it and, on top, the facts to confirm. A name ending in `.md` gives a plain table. Their yes is the last check. The file names internal sources, so keep it out of the published folder.

## Limits

- It does not calculate. “About 80 cents each”, worked out from €7.95 for ten, is reported. Show the owner the calculation, then enter the result with their yes.
- It recognises claims by their form. In a test with 40 invented sentences it had never met, 15 stopped the check, 20 went to the reading list and 5 passed unnoticed. The exit code alone is no proof.
- A number that occurs somewhere in the sources can prove the wrong sentence. With many source pages this gets more likely. How often it happens is [measured](https://github.com/Paul030508/google-search-seo/blob/main/docs/testing.md#claim-check-on-real-documentation-sites).
- A source can be outdated or wrong. The tool proves where a fact comes from, not that it is true.
- Counting words such as “three steps” and whole numbers up to twelve without a unit are not checked, unless they count something the business has, such as “nine technicians”.
