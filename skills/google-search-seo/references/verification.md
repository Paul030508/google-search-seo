# Verification checklists

**Handbook procedure.** Use only the checks relevant to the deliverable. For each, record the target, actual observation, evidence location and outcome. Use **pass**, **fail**, **pending**, **unknown** or **out of scope**. A pending action needs a later observation. Unknown means the evidence is missing. Never count either as a pass.

## Visibility audit or release

- [ ] **Confirm intended state.** Which URLs should be public, fetchable, indexed, canonical and eligible for the requested feature? Include an intentionally excluded or invalid URL when testing broad rules. G057, G087, G101, G162.
- [ ] **Test discovery.** Trace an actual referring anchor to a deep target. Check generated sitemap membership and limits. For a list, load page two directly and verify the link onward. A product reached only through site search needs another discovery path. G047, G049, G153–G154.
- [ ] **Test fetch independently.** Check actual scheme, port, host, user agent group, specific rule and robots.txt response. Distinguish an error on the file from an error on the document. Trace redirects and verify the final status, type and usable body. G045, G065, G078.
- [ ] **Test rendering.** Compare initial directives and rendered mobile text, media and anchors without interaction. Investigate blocked resources, failed requests, invalid head elements, missing deep links and JS-only removals of `noindex`. G089, G094–G098.
- [ ] **Test URL selection.** Compare canonical annotation, selected canonical, internal links, pagination and sitemap. Test a valid locale pair in both directions and the default response if relevant. G087–G088, G152–G158.
- [ ] **Test the user's task.** Verify the page supplies the answer, original evidence or promised function. Check authorship and dates against visible content, actual claims and any applicable editorial or spam constraints. G018, G035, G118, G151, G163.
- [ ] **Trace every fact.** New or changed copy passes the [claim check](proof.md) without an open gap, and the owner has seen the result.
- [ ] **Test presentation separately.** Validate the right feature and its required fields against visible facts. Check eligibility, access and preview settings independently. Separate syntax success, owner report status and observed display. G021, G026–G027, G038, G100, G129.
- [ ] **Test scale and attribution.** For a move, verify a correctly mapped URL, a consolidated page and a truly removed URL where applicable. For a decline compare equal windows, surfaces and unaffected controls. Keep technical failures distinct from temporal correlations. G109, G116, G130.

## Research and extraction

- [ ] Is each statement tied to result evidence, a direct page passage, a file locator or an explicit calculation? Are unavailable destinations marked? G021, G028, G030, G039.
- [ ] Did the observation preserve actual URL, language, selection, period, units, headings, footnotes and revision? Do visible facts disagree with metadata or snippets? G005, G018, G027, G148, G152.
- [ ] Does the record count reconcile with overlaps and revisions? Was the boundary an actual end, a requested cap, a repeated page or a gate? G096 and G154 document page loading. The coverage check is procedural.
- [ ] Were supported operators used in the correct context? Have claims of rank, complete index coverage and proof by absence been removed? G136–G138, G163.

## Interaction and reporting

- [ ] Confirm destination, active property or account, selected object, authorization and expected effect. Check Google Search automation permission separately. G055, G131, G163.
- [ ] Reacquire after a transition. Verify input and active filters. Check confirmation scope against the user's instruction. Stop for unexpected account, access barrier or wider effect.
- [ ] Match receipt to the exact action and object. Verify durable state if available. Avoid duplicate submission after an uncertain result. Distinguish request receipt, processing and downstream effect.
- [ ] For exports, verify the period, dimensions, filters, sample rows and any missing data. Separate grouped topics, impressions, share, clicks and CTR. G133–G135, G176, G178–G179.
- [ ] Deliver change evidence, unresolved items and a specific retest. Never infer a live outcome from these documents.

## Decide what the evidence closes

| Observation | Can report | Still open |
|---|---|---|
| Redirect reaches the intended public 200 and annotations agree | Sample mapping works | Old and new URL recrawls, selection, rest of inventory (G109) |
| Initial HTML blocks indexing, browser later removes that directive | Deployed conflict | Whether Google rendered that version, last indexed state (G094, G100) |
| Markup parses, required field has no verified source | Syntax pass, field unsupported | Eligibility, truthfulness and actual display (G026–G027) |
| Same row key reappears with a different value | One entity, two observations | Which value applies now, completeness |
| Filter changed while prior rows remain | Selection changed | Refreshed data for the target filter |
| Desired state visible after timeout, no matching receipt | Current value verified | Who changed it and when. Do not repeat the write. |
| Report has no rows | Empty response under recorded scope | Eligibility, history, filters, zero versus unavailable data (G176, G179) |

## Example finding

**Affected set** — Mobile detail pages using the new template.  
**Observed** — The initial HTML for the sampled page contains `noindex`. The desktop browser removes it after fetching data. No indexed view was available.  
**Interpretation** — G094 § Use robots meta tags carefully warns that rendering may be skipped. This is a credible indexing blocker. The size of any traffic effect is unknown.  
**Action** — Remove the initial exclusion only on pages intended for indexing and check HTTP headers. Retain the exclusion on deliberately private or excluded routes as appropriate and enforce access controls for private content.  
**Retest** — Inspect the initial mobile response, live rendered text and a deliberately excluded control URL. Check the indexed view after recrawl. A clean live test closes the deployment check only.
