# Live page check

**Handbook procedure.** Use this for a public URL the user supplied or owns when network access is permitted. It checks what the server delivers. It cannot show Google's index, rankings or what Googlebot in particular receives.

## 1. Collect the response

Run each step for the exact URL. Keep the quotes. Do not imitate Googlebot's user agent, because sites may verify it and answer differently. Leave out URLs with session tokens or personal data.

```sh
URL='https://example.com/pricing/'
OUT=$(mktemp -d)
curl -sS -L --max-redirs 10 --max-time 20 --proto '=http,https' -D "$OUT/headers.txt" -o "$OUT/page.html" \
  -w 'status %{http_code}, redirects %{num_redirects}, final %{url_effective}, type %{content_type}\n' "$URL"
grep -iE '^(HTTP/|location:|x-robots-tag:|link:|content-type:)' "$OUT/headers.txt"
# Only after a successful HTML response. Use the actual installed skill path.
python3 "/path/to/google-search-seo/scripts/seo_audit.py" "$OUT/page.html" --json
```

Then check the origin of the **final** address. The output shows only the end of each file, so fetch the full file if a rule matters. The last line tests an assumed missing path. Confirm it is genuinely absent first. Skip the probe when only a specific URL is in scope.

```sh
ORIGIN='https://example.com'
curl -sS -L --proto '=http,https' --max-redirs 10 --max-time 20 -w '\nstatus %{http_code}, final %{url_effective}, type %{content_type}\n' "$ORIGIN/robots.txt" | tail -c 4000
curl -sS -L --proto '=http,https' --max-redirs 10 --max-time 20 -w '\nstatus %{http_code}, final %{url_effective}, type %{content_type}\n' "$ORIGIN/sitemap.xml" | tail -c 2000
curl -sS -o /dev/null --max-time 20 -w 'missing page: %{http_code}\n' "$ORIGIN/seo-check-does-not-exist-7f3a"
```

If `sitemap.xml` is missing, use the `Sitemap:` line in robots.txt. Without `curl`, use an available page fetch tool and record which of these observations it cannot give, usually headers and redirects.

## 2. Interpret in this order

| Observation | Meaning and next step |
|---|---|
| Status 000 or “could not resolve host” | The request did not yield an HTTP status. Inspect the client error and distinguish DNS, TLS and connection failures. Confirm the spelling and a second network before reporting an outage. |
| Page status is not 200, or the final address is unexpected | Solve this first. An extra `103` line is an early hint, not the page status. See [status and redirects](crawling.md). |
| 401, 403, 429 or a challenge page | Your request was refused. Googlebot may get through. Ask for a URL Inspection result instead of reporting a block. Do not try to evade it. |
| `x-robots-tag` contains noindex or none | Check which hop and which crawler it names. The HTML can look fine while the header excludes the page. See [controls](controls.md). |
| `Disallow` matches the path | Google cannot read the page or its noindex. Test the rule with the [robots logic](crawling.md). |
| `EMPTY_INITIAL_HTML` from the checker | The server sent an app shell. Google can render JavaScript, so this is a question, not yet a defect. Compare the visible page in a browser and see [rendering](rendering.md). |
| `NOINDEX_PRESENT`, `SNIPPET_BLOCKED`, canonical findings | Compare with the intended role of the page. |
| robots.txt or the sitemap comes back as HTML | A catch-all route or a redirect to a normal page answers instead of the file. Google extracts only valid rules, so HTML usually means no rules at all ([G065 L107–112](sources/G065-how-google-interprets-the-robots-txt.md)). Serve the real file, or a real 404. A redirect that ends at a real robots.txt is fine, because Google follows at least five hops. |
| robots.txt status is not 200 | 4xx except 429 means no crawl restrictions, so a missing file is no defect. 429 and 5xx can stop crawling of the whole site and come first ([G065 L82–91](sources/G065-how-google-interprets-the-robots-txt.md)). |
| Missing page returns 200, or 301/302 to the home page | Probable soft 404 setup. Confirm the text it shows ([G056](sources/G056-troubleshoot-google-search-crawling-errors.md)). |
| Everything passes | The delivery is sound. Continue with content through [improve a page](improve.md), with the [whole site](grow.md) or with [Search Console](search-console.md). |

## 3. Widen only as far as needed

- Repeat for the `http://` address and the variant with or without `www`. All should reach one preferred address with permanent redirects.
- For a whole site, take one page per template (home, category, detail, article) and one page that should be excluded. Follow a few internal links from the delivered HTML. Pause between requests and stop on 429 or 5xx. To improve the site as a whole, use the polite copy in [make a whole site stronger](grow.md) instead of fetching pages by hand.
- For speed use field data from Search Console or PageSpeed Insights supplied by the user. One lab run or a fast response on your connection is not a Core Web Vitals result. Targets are in [ranking](ranking.md).

Report the time of the check, the final address and which observations are missing. Say plainly that index status stays open until the owner checks Search Console.
