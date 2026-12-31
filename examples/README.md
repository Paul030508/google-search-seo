# Running the examples

Six small, invented cases that show what the checks report and why. To try four of them without installing anything, open the [live demo](https://paul030508.github.io/google-search-seo/).

| Example | Shows | Exit code |
| --- | --- | --- |
| [Site makeover](#a-whole-site-before-and-after) | An invented company site with 24 problems and its repaired version | 0 |
| [Invented facts](#a-draft-that-invents) | A fluent draft with 13 facts nobody confirmed, and a version in which every fact has a source | 1, because the text must not go out |
| [Release guard](#a-release-that-breaks-something) | A new version of that site with three mistakes in six pages | 1, because the build must stop |
| [Same tag, two goals](#windows) | A `noindex` that is wrong on one page and right on the other | 1, because a stated goal is violated |
| [Missing hreflang link](#a-missing-hreflang-return-link) | A warning on the German page that is fixed in the English file | 0, because it is a warning |
| [Search Console exports](#french-query-exports) | 85 clicks lost in the totals, four gained for the shared query | 0 |

The files use example.com and fictional query counts. Run the commands from a new directory with Git and Python 3.9 or later.

## Windows

In PowerShell, check that `python --version` shows Python 3.9 or newer. Keep the quotes around the folder name.

```powershell
git clone https://github.com/Paul030508/google-search-seo.git "SEO examples"
Set-Location -LiteralPath 'SEO examples'
python ./tools/check_examples.py
```

## macOS and Linux

```sh
git clone https://github.com/Paul030508/google-search-seo.git "SEO examples"
cd "SEO examples"
python3 tools/check_examples.py
```

## Expected output

```text
PASS: all examples matched the expected results
```

The example runner exits with code 0 when the findings match the expected results. It makes changes only in a temporary directory.

To see the original indexing conflict, run the underlying audit in PowerShell.

```powershell
python ./skills/google-search-seo/scripts/seo_audit.py ./examples/site --base-url https://example.com/ --expect-indexable pricing/index.html --expect-noindex preview/index.html --summary
$LASTEXITCODE
```

Here, **1 is expected**. Both pages have `noindex`. The pricing page should be searchable and the preview should stay excluded. The test above removes the pricing tag from a temporary copy, checks that the preview still has its tag and verifies the click totals in [the two exports](traffic/).

## A whole site, before and after

[Before](makeover/before/) is a site full of common mistakes, [after](makeover/after/) the same business with clear pages. All names, prices and times are invented. Review the first version, save the result and compare.

```sh
python3 skills/google-search-seo/scripts/site_review.py examples/makeover/before --base-url https://example.com/ --save before.json
python3 skills/google-search-seo/scripts/site_review.py examples/makeover/after --base-url https://example.com/ --compare before.json
```

The comparison lists 64 findings before and none after. It keeps findings that disappeared because a page was merged apart from those that were repaired. [problems.json](makeover/problems.json) names each planted problem.

## A draft that invents

[draft.md](claims/draft.md) reads well and is full of inventions: a rating, a customer quote, a certificate, a guarantee, a study. Compare it with what the company really said, the [old pages](makeover/before/) and the [facts file](makeover/facts.md).

```sh
python3 skills/google-search-seo/scripts/claim_check.py examples/claims/draft.md --source examples/makeover/before --facts examples/makeover/facts.md --proof proof.html
```

13 of 18 facts have no source, and the exit code is 1. The [saved proof page](claims/proof.html) is compared with the real one on every change, and the [live demo](https://paul030508.github.io/google-search-seo/?demo=facts) shows it. [checked.md](claims/checked.md) says the same without inventions and passes.

## A release that breaks something

[guard/build](guard/build/) is a later version of the repaired site. Someone renamed the rental page, copied a header rule from staging and left a staging address in one canonical. [seo.lock.json](guard/seo.lock.json) is the state before.

```sh
python3 skills/google-search-seo/scripts/seo_guard.py examples/guard/build --base-url https://example.com/ --against examples/guard/seo.lock.json
```

The [saved output](guard/output.txt) is compared with the real one on every change, and the picture in the README is drawn from it. The new title of the home page is not reported, because rewording is normal. Try the repair: write `/compressor-rental/ /compressor-hire/ 301` into a file named `_redirects` in the build, and the lost page disappears from the list.

## A missing hreflang return link

[German](hreflang/de/index.html) and [English](hreflang/en/index.html) versions of a walking map each list both language URLs. From the repository root, run the command below. In PowerShell, use `python` in place of `python3`.

```sh
python3 skills/google-search-seo/scripts/seo_audit.py examples/hreflang --base-url https://example.com/ --summary
```

All four alternate links resolve to files in the build. There are no warnings. In **`examples/hreflang/en/index.html`** remove this one line and rerun the command.

```html
<link rel="alternate" hreflang="de" href="https://example.com/de/">
```

The warning `HREFLANG_RETURN` points to **`de/index.html`**. That is where the checker followed the link to English and found the return link missing. Fix the English page by restoring the line. The warning disappears. The audit exits with 0 in both cases because a missing return link is a warning. The launch example above exits with 1 because it conflicts with an explicit indexing requirement.

## French query exports

[The French sample](traffic/before.fr.csv) contains the same two queries as [the English one](traffic/before.csv). Only the headers and optional metrics differ. The labels follow the [French Search Console export format](https://rogala.pro/fr/blog/quick-wins-seo-positions-11-20/). All counts are fictional.

```sh
python3 skills/google-search-seo/scripts/gsc_compare.py examples/traffic/before.fr.csv examples/traffic/after.csv
```

Compare the two click deltas. The exported rows lose 85 clicks. The single query in both files gains four. You can substitute the English file to check that the results agree. The comparison reads the French query table only. Check filters and dates separately.
