# Reputation outside the site

**Handbook procedure.** Stage 7 of [make a whole site stronger](grow.md). A website cannot vouch for itself. Once the pages are sound, being known, mentioned and linked is often the larger lever, and it takes the owner's time. Claude can prepare the material but must not post, email or register anything without the owner's go-ahead.

## What the evidence allows

- Google uses links and warns against buying them ([G163](sources/G163-spam-policies-for-google-web-search.md)).
- In a study of 75,000 brands, mentions across the web went along with visibility in AI Overviews more closely than links did. That is a correlation, and famous brands get both. See [evidence](evidence.md).
- Google says that seeking inauthentic mentions does not help as much as it may seem ([G036 L129](sources/G036-google-s-guide-to-optimizing-for.md)).

So the goal is to be worth mentioning, not to place mentions.

## In this order

1. **Make the facts agree.** Same name, address, phone and offer on the website, the Google Business Profile, directories and social profiles. List the contradictions you can see.
2. **Local businesses: complete the Business Profile.** Exact main category, services, hours, area and own photos. In an expert survey the main category, distance and reviews ranked at the top. That is opinion, not measurement.
3. **Ask real customers for reviews.** Every customer, right after the job, with a direct link. No reward, no filter for happy ones, no invented review. Answer the critical ones with facts.
4. **Use existing relations.** Suppliers, associations, training partners, customers with a reference page, local clubs. Ask whether a link to the fitting page makes sense for **their** readers.
5. **Publish one thing worth citing.** Something only this business can have: prices over the years, failure causes from 200 repairs, a measured comparison, a free calculator. One solid page beats a series.
6. **Offer expertise.** Trade press, local paper, podcasts, forum answers under the real name. Write the pitch around their readers and one new fact.
7. **Reclaim what is already there.** Pages that name the business without a link, links to old addresses that now answer 404. The Links report in Search Console shows part of it. [link_profile.py](../scripts/link_profile.py) reads that export, or one from Bing Webmaster Tools, Ahrefs, Semrush or Majestic, and names every linked address that is missing, closed to Google or redirected to the home page:

   ```sh
   python3 scripts/link_profile.py links.csv --site /path/to/copy
   ```

   A 301 to the page that answers the same question brings such a link back. It is often the quickest gain in this whole stage.

## Deliver

- A list of ten realistic contacts by type, with the reason each would care. Name a specific person or site only if you found them in a source you can cite.
- One finished pitch of at most 120 words and one review request.
- The outline of the page worth citing, with the data the owner has to supply.

## AI answers

Google's AI features draw on the normal index, so the same work counts ([G036](sources/G036-google-s-guide-to-optimizing-for.md)). An llms.txt file or special wording for AI has shown no reliable effect. Expect fewer clicks for simple questions that are answered on the results page. Put the effort into pages that people need after the answer: prices, tools, comparisons, booking, real cases.

## Leave out

Bought links, link exchanges, mass guest posts, private networks, fake reviews, invented experts and comments with links. They risk a manual action and cost trust.
