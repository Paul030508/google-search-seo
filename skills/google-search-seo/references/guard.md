# Protect what already works

**Handbook procedure.** Use it when a site is released regularly, before a relaunch, and as the last step of [make a whole site stronger](grow.md). A release can remove pages from Google without anyone noticing: a noindex from staging, a layout that drops the canonical, a renamed page without a redirect, a price field that suddenly holds cents. Such a change looks harmless in a code review, and its effect can take weeks to show in Search.

[seo_guard.py](../scripts/seo_guard.py), tested by [guard_cases.py](../scripts/guard_cases.py), works like a snapshot test. It writes down what Google can see on every page, and stops a build that changes this without anyone deciding it.

## Set it up

1. Build the site and save the present state. Do this on a state you have [reviewed](grow.md), otherwise the lock preserves the mistakes.
2. Commit `seo.lock.json`. It has one line per page, so a reviewer sees in the pull request which page changed and how.
3. Compare every new build with it.

```sh
python3 scripts/seo_guard.py dist --base-url https://example.com/ --save seo.lock.json
python3 scripts/seo_guard.py dist --base-url https://example.com/ --against seo.lock.json
```

Exit code 0 means nothing blocking, 1 at least one blocking change, 2 not completed. `--against` also takes the folder of an earlier build, then no lock file is needed.

**GitHub Actions.** The repository is also an action. It writes the findings into the checks page and the job summary.

```yaml
      - uses: Paul030508/google-search-seo@v10.1.0
        with:
          path: dist
          base-url: https://example.com/
```

`lock`, `redirects` and `allow` are optional. With `facts` or `source` the action also stops [facts without a source](proof.md#in-pull-requests). In any other CI run the second command above.

| Source of the site | Folder to check |
|---|---|
| Astro, Vite, Vue | `dist` |
| Next.js with `output: 'export'` | `out` |
| Hugo, Gatsby | `public` |
| Nuxt with `nuxt generate` | `.output/public` |
| Eleventy, Jekyll | `_site` |
| Docusaurus | `build` |
| VitePress | `docs/.vitepress/dist` |
| Rendered by a server on each request | Start the server in CI, copy it with `site_crawl.py http://127.0.0.1:3000/ copy --allow-local --public-url https://example.com/ --max-pages 5000`, then check `copy`. Without `--public-url`, pages that only the sitemap names are missed |
| Rendered only in the browser | The delivered HTML is empty, so there is nothing to protect. Settle [rendering](rendering.md) first. |

For a preview with its own address pass that address as `--base-url`. Take both states from the same kind of source. For `about.html` the guard takes the address your pages use themselves: `/about` if canonicals or most links say so, else `/about.html`. Error pages such as `404.html` are left out. Paths are compared, not hosts. A canonical that names the public site counts as correct on the preview as long as the path matches.

## What it blocks

| Blocking | Only a note |
|---|---|
| Page gone without a redirect, or redirected to nothing | A page that was private is now open |
| The same page under an address with another ending, such as `/about` and `/about/` | A field missing or empty in structured data that was filled before |
| noindex added in the HTML, or in a `_headers` file | Canonical, description or heading missing |
| robots.txt now blocks the page | More than half of the text gone, or at least 12% on five or more pages at once |
| Canonical points to another address | Fewer than half of the internal links left |
| More than four fifths of the text gone, as when content moves into JavaScript | Page two or more clicks further from the home page |
| Title empty, or one title for many pages that had their own | Page left the sitemap |
| Last internal link to a page removed | New page without any link |
| hreflang entries or rich result types missing | Title that no longer shares a word with an unchanged heading |
| hreflang entry that names a missing page or another host | |
| `undefined`, `[object Object]` or an unfilled placeholder in title, heading or description | Numbers changed in a text whose words are the same |
| Pages that now carry each other's titles | One main heading or one description for many pages that had their own |
| A price that became zero or changed by a factor of 100 or 1,000 | The only price on a page is gone |
| Structured data that states another price than the page | All images of a page are gone |
| Image files that a page uses but the build no longer holds | |
| Prices or images gone from most pages of a section at once | |

New wording, new titles, new pages, ordinary price changes and moved pages with a working redirect pass. The first line of the report counts pages whose prices changed, so a reviewer can compare that with the plan.

It reads redirects from `_redirects` in the build, from immediate meta refresh, from the crawl and from files given with `--redirects`: `vercel.json`, `netlify.toml`, `_redirects` or a CSV with `from,to`. Rules in Nginx, Apache or a CDN are invisible to it. Export them as CSV, otherwise every moved page counts as lost.

## When it blocks

1. Read the group, not the page list. “All 120 pages in /products/*” is one mistake in one template.
2. Repair it in the template and build again.
3. Was it intended? Save the lock again and commit it with the change. For a single exception use `--allow "PAGE_LOST:/old/*"`. Never save the lock just to turn the check green.
4. Save the lock after every planned larger change. Pages added since the last save are not protected yet.
5. Two branches changed the lock? Do not merge the lines by hand. Build the merged state and save it again.

## Limits

- It compares. It does not judge whether the first state was good. For that use the [release check](local-audit.md) and the [review](grow.md).
- It notices prices that are impossible or contradict each other, not a wrong price that looks normal. €49 instead of €59 on page and markup passes. The report counts it and names old and new value only if the words around it stayed the same. Missing paragraphs on fewer than five pages pass as well. For the facts in new text use the [claim check](proof.md).
- It checks whether image files exist in the build. Images from another host or behind an image service are not requested.
- A wrong value inside structured data passes unless it is a price that the page contradicts. The [benchmark](https://github.com/Paul030508/google-search-seo/blob/main/docs/testing.md#seo-guard-on-real-documentation-sites) measures these gaps as well.
- It reads files. Headers and redirects set by the server, CDN or firewall need a check after deployment: crawl a few pages, or use `inspect_urls`.
- Google may take weeks to notice a mistake and weeks to notice the repair. A green check says nothing about rankings.
