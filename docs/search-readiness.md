# DIA Search Readiness (offline)

This opt-in checker reads captured public HTTP responses. It never makes a network request, calls an AI provider, discovers URLs or changes the existing discovery API and opportunity score. It does not predict rankings, indexing, rich results, or AI citations.

1. Declare up to 16 exact public GET URLs from authorized domains, including a shop or site root, robots.txt, sitemap.xml, an intentionally nonexistent URL, and any consented product or localized page samples. Do not follow links from sampled pages or probe private routes. Confirm actual live product identity before setting the product flag. Use validated transport for capture; a separate, local, explicitly scoped capture task is not a public DIA fetch endpoint.
2. Record the actual response status, final URL, content type without parameters, all X-Robots-Tag values and UTF-8 decoded body. Cap each body at 2 MiB and set truncated if cut off. Use status null if not observed. Keep only public evidence in the input file; do not put captures in Git.
3. Declare public indexing intent. Use index_expected=false for deliberate noindex (for example, a live support page kept out of discovery). For intentional aliases, set expected_canonical to the absolute intended canonical rather than treating it as an accidental duplicate.
4. Run python -m client_discovery.search_readiness snapshots.json.

Example input (a synthetic missing page):

```json
[{"url":"https://shop.example/not-found-probe","status":404,"role":"missing"}]
```

Other supported roles are home, page, robots, sitemap, product, and faq. For a confirmed merchant product use product_verified=true; otherwise missing Product JSON-LD is not scored as a failure. The checker does not infer availability, pricing, eligibility, FAQs' search-result eligibility, or rendered content. A page / probe that cannot be verified remains unknown. A confirmed 404 on a declared page is observed evidence, not missing data.

Unweighted score = passing checks divided by observed applicable checks (pass + fail). Coverage = observed checks divided by all applicable checks including unknowns. A fully unknown sample has no score. Non-applicable checks are excluded. Do not compare the numbers as whole-site grades: the selected pages and indexing intent affect the score. The URL-by-URL evidence, category and tested denominator should travel with it.

Focused fixture verification: python -m unittest discover -s tests -p test_search_readiness.py -v.
