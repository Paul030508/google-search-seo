# Ranking, editorial review and spam

For the step-by-step improvement of a site use [grow](grow.md). For the strength of common claims use [evidence](evidence.md).

## Start with the page's job · G033–G037, G112–G113, G161–G163

For a fall in traffic establish the affected segments with [Measurement](measurement.md). For a planned page define the audience, intended decision and evidence required to satisfy it. For each page tested record the following.

1. **Purpose and relevance.** What task brought a reader here? Compare the actual query and page promise with the delivered answer, tool, product, media or discussion. Check whether a visitor must start searching again because a key step, fact or limitation is missing. Use words the audience uses naturally in the title, main heading, body, alt text and links where useful.
2. **Main content.** Identify what directly fulfills that purpose, including interactive functionality, relevant contributions and useful tabbed material. Test the tool or journey where permitted. Identify an original measurement, experience, analysis or explanation. Credit alone does not supply original effort. Compare the actual page against its claims and available sources.
3. **Who, how and why.** Show responsible authorship where expected, relevant experience, method, supporting evidence and why the page serves its audience. Check accuracy, skill and effort. For topics materially affecting health, finances, safety or well-being, scrutinize accuracy and expert consensus especially closely. Flag claims that cannot be verified.
4. **Trust.** Use experience, expertise, authoritativeness and trustworthiness (E-E-A-T) as a review lens. Trust is central. E-E-A-T itself is not a specific ranking factor. A useful page need not demonstrate every aspect. Identify the trust issue relevant to this task ([G035 L104–128](sources/G035-creating-helpful-reliable-people-first.md)). Rater assessments help evaluate systems and do not directly rank individual pages. Never invent credentials or a numerical E-E-A-T score.
5. **Specific repair.** Show the failing passage or behavior, its consequence for a user, an evidence-based revision and a test. Example — a comparison declares a winner without a method. Request or use actual measurements under comparable conditions, disclose trade-offs and narrow the recommendation to the tested use. Do not invent test results.

### Editorial reviews · G118, G151

Distinguish first-party standalone evaluation from customer ratings on a product page. The reviews system primarily evaluates review pages, with potential broader evaluation on review-heavy sites. Check the listed languages before asserting applicability ([G118 L15–39](sources/G118-google-search-s-reviews-system.md)). Use [G151 L15–34](sources/G151-how-to-write-reviews.md) as editorial recommendations. Look for reasons for a “best” claim, first-hand support, competing options, measurable differences where available, drawbacks, evolution and suitability for specific users. Ranked lists should be useful on their own. Qualify commercial links under G102.

### Experience · G014, G016–G017, G089, G131

Check the main task on mobile, secure delivery, readability, stability, distracting ads and obstructive dialogs. Use field data when available and label any diagnostic measurement separately. The [G016 L13–20](sources/G016-understanding-core-web-vitals-and-google.md) user-experience targets are LCP within 2.5 seconds, INP below 200 milliseconds and CLS below 0.1. Core Web Vitals are used in ranking, with no single page experience signal or guaranteed benefit from a perfect score ([G014 L41–76](sources/G014-understanding-google-page-experience.md)). Prefer a small banner for optional promotions. For mandatory overlays keep the underlying page at its own URL and avoid redirecting every request to one consent page.

## Reason about systems without inventing weights · G033, G042–G043, G112–G113

| Question | Bounded explanation |
|---|---|
| Must every exact phrase appear? | BERT, RankBrain and neural matching address meaning and concepts. Passage ranking can identify relevant sections. Use precise readable language. Avoid arbitrary density, word counts and heading quotas. |
| Should everything be refreshed? | Freshness matters for queries that call for it. Update facts and bylines when substantive changes occur. A new date alone is misleading. |
| Should we buy links or change domains? | PageRank is one part of link analysis. Exact-match domain systems limit undue credit. Avoid paid ranking links, meta keywords and forced domain rewrites. Subdomain versus directory depends on the site. |
| Is the whole site penalized? | Systems generally work at page level with some site-wide signals. Deduplication and site diversity can affect listings. Check Manual Actions and specific policy evidence before alleging a penalty. |
| Which update should we target? | G113 lists the helpful content system as incorporated into core systems in March 2024 and Hummingbird, Panda and Penguin under retired systems. MUM is described for specific uses. Avoid treating those names as standalone current optimization checklists. |

Third-party audit scores are tool measurements. Require the exact underlying defect, the corresponding supplied guidance and a reproducible check. For hiring, verify sample work, explanation of changes and realistic expectations. Prefer read-only Search Console access for an initial audit. Reject guaranteed placement or claims of privileged ranking access.

## AI content versus AI visibility · G035–G039, G177

- **Producing content.** Review AI-generated facts, title, description, alt text and structured data manually before publishing. Explain automation where useful to readers. Merchant Center has specific labeling rules in G037. Scaled, low-value production to manipulate rankings can be abusive regardless of how written. Check purpose and added value separately from the production method ([G037 L25–57](sources/G037-google-search-s-guidance-on-generative.md), [G163 L221–250](sources/G163-spam-policies-for-google-web-search.md)).
- **Appearing as a supporting link.** Confirm indexing, snippet eligibility and inclusion in Search generative features. Check [Controls](controls.md). Provide clear text, original first-hand information and relevant images or video. Maintain accurate product or business details. Related searches may be used for grounding. Never manufacture pages for every fan-out variation.
- **Reject unsupported shortcuts.** [G036 L118–130](sources/G036-google-s-guide-to-optimizing-for.md) gives no Search advantage for LLMS.txt or special AI Markdown, no special schema requirement, no mandatory tiny chunks and no need for artificial mentions. For attribution issues check each linked source and distinguish incorrect page content from a misattributed response (G039).

## Policy triage · G102, G117, G120, G131, G163

Read the matching G163 subsection and its exceptions before declaring a violation. Capture affected examples and scope. Inspect Manual Actions for confirmed actions. An automated change alone is insufficient evidence.

| Pattern | Distinguish |
|---|---|
| Cloaking, hidden text or sneaky redirects | Compare actual user and crawler outcomes and intent. Equivalent delivery, normal accessible tabs, legitimate redirects and appropriately implemented subscription access differ from deceptive substitution. |
| Doorways, expired domains, stuffing | Check whether near-identical locations funnel to the same destination, a repurposed domain exploits prior reputation or repeated terms lack natural purpose. |
| Scaled content, scraping, thin affiliation | Inspect whether pages add original value. Bulk transformations or merchant copies created to rank are risks. Research extraction by itself is distinct from manipulative republication. |
| Link spam or machine-generated traffic | Check payments, exchanges, automated links, ranking credit and link qualification. Do not send automated Search queries without express permission. |
| Site reputation | Determine whether third-party material principally exploits the host's established signals. Inspect authorship, integration, editorial contribution, consistency and duplicate distribution together. Freelancers, syndication or advertising alone do not decide it. |
| Hacked content, deceptive functionality, back button hijacking, scams, abusive UGC | Check embedded third parties and actual navigation effects. Route warnings through [Safety](safety.md). Consult G163 separately for removal-based demotions and policy circumvention. |

[G163 L292–300](sources/G163-spam-policies-for-google-web-search.md) distinguishes **where results are shown** for the site reputation policy. Outside the EEA affected pages may receive a manual action. Within the EEA they may be evaluated separately from the main domain without that manual-action impact. Check actual notices, reconsideration and applicable dispute routes ([G163 L392–438](sources/G163-spam-policies-for-google-web-search.md)). Do not generalize this distinction to other policies.

**Recovery.** For core changes use G116's site and page assessment. G033 describes outcomes ranging from hours to months and suggests allowing a few weeks to assess routine changes. G116 cautions that site-wide reassessment can take months. Avoid quick fixes and promised recovery dates. Treat deletion as a last resort for content that cannot be salvaged. For spam changes review the specific practice. Reassessment may take months and lost spam-link benefit cannot be reclaimed (G117). For significant announced changes G119–G120 describe verified-owner feedback with the actual completed-rollout hashtag, dates, query, locale, example URLs, performance evidence and user impact. Feedback is evaluated in aggregate. Distinguish feedback from reconsideration, security review and SafeSearch review. Never send without authorization.
