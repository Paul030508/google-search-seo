# Priorities for a specific site

Use this for competing findings, a deadline or an industry-specific question. For a full plan of one site use [grow](grow.md). Preserve the user's requested format. An isolated copy request rarely needs an audit.

## Choose the next action

1. **Start with the intended outcome.** Which pages should be found, which should stay out, and which user journey matters? If the site is only a test fixture, evaluate the tool with an opposite control and report tool behavior only.
2. **Group by cause.** A wrong canonical pointing at a private preview and a sitemap contradiction may have one cause. Count confirmed files or URLs separately from repeated alerts. Check a second page before attributing a problem to a shared template. A common footer alone is weak evidence.
3. **Choose the order.** Resolve demonstrated conflicts with a critical goal first. For high-impact suspicions, verify the decisive fact before changing anything. Then weigh affected scope, confidence, reversibility and effort. A large number of minor advisories need not outrank a single blocked commercial page. Use measured traffic only when comparable data exists. Avoid invented reach, hours, revenue, scores or ranking effects.
4. **Fit the budget.** Give the first action, why it leads, who can do it if clear, the smallest useful retest and what can wait. If time is tight, reserve room for verification. Distinguish a suggested time allocation from a prediction of implementation effort. With no demonstrated defect, say so.

**Example.** A public launch page and an internal preview both carry HTML noindex. Check the template branch for the public page, keep the preview as a control, then compare the rebuilt HTML and applicable response headers. A missing preview description can wait. If only a static build was supplied, report production behavior as unknown. See [local checks](local-audit.md) and [controls](controls.md).

## Adapt the checks to the business

| Context | Evidence to compare | Decision and control |
|---|---|---|
| Online shop | Follow category links to an actual product without submitting a search. Compare the same variant, market, currency, availability and price across visible content, structured data and the supplied feed. | Establish the authoritative offer before editing. Check a second variant after the fix. A sitemap alone cannot demonstrate usable navigation. See [G153](sources/G153-ecommerce-website-navigation-structure.md), [G148](sources/G148-share-your-product-data-with-google.md) and [structured data](structured.md). |
| Local service | Verify which places are served, the service at each location and any evidence of real local differences. Check business details against supplied records. | Prefer a useful service-area page when location names are the only difference. Assess doorway risk from the whole journey. A shared form alone proves little. Never invent offices, reviews or response times. See [G163](sources/G163-spam-policies-for-google-web-search.md) and [G010](sources/G010-local-business-localbusiness-structured-data.md). |
| SaaS or software | Separate public features, pricing and documentation from sign-in, customer data, staging and private workspaces. Check unauthenticated content, plan facts and public links using authorized evidence. | Test an intended public page and a protected control. Preserve authentication. Noindex cannot protect confidential content. Confirm the software feature and its required data before proposing markup. See [G012](sources/G012-software-app-softwareapplication-schema.md) and [rendering](rendering.md). |

## Final check for difficult decisions

- Can one observation overturn the recommendation? State that condition. Keep local HTML, HTTP, rendered output, indexed state and observed search performance distinct.
- For a decline, show totals for comparable exports and shared rows separately. Recompute weighted CTR, check missing rows and identify a control segment. See [measurement](measurement.md).
- For a release, name the test that would change the verdict. For a test-only request, keep site-specific data out of reusable examples. See [verification](verification.md).
