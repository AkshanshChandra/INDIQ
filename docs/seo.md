# Search engines, structured data and analytics

## How pages are served

INDIQ's web app is a client-rendered React SPA. So that search engines and link previews see real content, nginx sends every **page** request (anything that is not a static file) to the API:

```
GET /states/maharashtra  ──▶ nginx (web) ──▶ /api/v1/seo/render/states/maharashtra ──▶ index.html filled for that page
```

The renderer (`backend/app/services/seo.py`) takes the built `index.html` from the web container and fills in:

- a unique `<title>`, meta description, canonical URL (always `https://indiq.co.in` + path, never query parameters), a `robots` directive, and Open Graph/Twitter tags;
- JSON-LD in a single `@graph`: `WebPage` and `BreadcrumbList` on every page, `Organization` and `WebSite` on the home page, `Dataset` on dataset pages (with `license` as a `CreativeWork` naming the publisher's verified licence or terms; see the README's *Dataset licence metadata*), `Article` on articles, and an `about` place (`Country` or `AdministrativeArea`) on India, state and district pages;
- a readable HTML version of the page inside `#root`: one `<h1>`, sections as `<h2>`, tables of the actual values with their period, rank and source, and plain links to related pages. React replaces it when it starts, and without JavaScript it stays visible;
- the right HTTP status: **404** for unknown states, districts, datasets, insights, articles and paths, and **301** from `/economy/regions/<id>` to the region's canonical URL.

If the API is unavailable, nginx serves the plain SPA instead, so the site keeps working. Rendered pages are cached for 10 minutes and cleared after every ingestion. The cache key includes a hash of `index.html`, so a deploy never serves old asset URLs.

In the browser, `SeoHead` (`frontend/src/seo/SeoHead.tsx`) applies the same metadata (`GET /api/v1/seo/meta?path=`) after client-side navigation.

## URL structure

| URL | Page | Indexed |
|---|---|---|
| `/` | Home | yes |
| `/india` | India's economic profile | yes |
| `/states`, `/states/<state>` | All states; one state or UT (e.g. `/states/maharashtra`) | yes |
| `/states/<state>/<district>`, `/districts` | One district (e.g. `/states/maharashtra/pune`); all districts | **only districts with district-level data** (NITI Aayog MPI or Census 2011): 704 of 735. The 31 with only gridded rainfall are `noindex` and left out of the sitemap |
| `/economy`, `/economy/<section>` | Economic Intelligence sections | yes |
| `/datasets`, `/datasets/<id>` | Catalogue and dataset passports | yes (integrated datasets) |
| `/insights`, `/insights/<id>` | Rule-based insights | yes |
| `/articles`, `/articles/<slug>` | Articles (published only; drafts and scheduled articles are 404) | yes once at least one article is published (empty listing: `noindex`). Old slugs redirect (301) |
| `/articles/category/<slug>` | Category page | only once the category has 3 published articles; otherwise 404 |
| `/admin/...` | Article admin | `noindex,nofollow`, blocked in robots.txt |
| `/explore`, `/compare`, `/developers`, `/dashboard` | Tools | yes |
| `/regions/<id>` | Environment dashboard | `noindex`, canonical → the region page |
| `/settings` | Settings | `noindex,nofollow` |

District slugs are the district part of the region id (`in-mh-pune` → `pune`), so they are unique within a state. Trailing slashes redirect (301) to the URL without one.

## sitemap.xml and robots.txt

- `https://indiq.co.in/sitemap.xml` is generated from the database (`GET /api/v1/seo/sitemap.xml`). It lists the home page, sections, India, every state, indexable districts, integrated datasets, insights and published articles and category pages with enough articles. `lastmod` is set where a real date exists: for region pages, the last update of the economic datasets; for datasets, the last ingestion; for insights, when they were generated; for articles, the last content update (or publication).
- `robots.txt` allows everything except `/api/v1/ingestion/`, `/api/v1/export/`, `/settings`, `/admin` and the private AI and report URLs. The public API stays crawlable because Google renders the app, which reads data from it. API responses carry `X-Robots-Tag: noindex`, so they never appear in results. The sitemap is the exception: it is served through the API but sends `X-Robots-Tag: all`, as do article images and rendered pages.

## Google Search Console (manual, once)

1. Open [Search Console](https://search.google.com/search-console) → **Add property** → **Domain** → `indiq.co.in`, and verify with the DNS TXT record it shows (add it at your registrar). This covers `www` and `https`.
   Alternatively, use a **URL-prefix** property for `https://indiq.co.in/` with the **HTML tag** method: put the token (the `content` value only) in `GOOGLE_SITE_VERIFICATION` in `deploy/.env`, then redeploy.
2. **Sitemaps** → submit `https://indiq.co.in/sitemap.xml`.
3. **URL inspection** → test a few pages (`/states/maharashtra`, `/datasets/niti-mpi-2023`) → *Request indexing*.
4. Check structured data with the [Rich Results Test](https://search.google.com/test/rich-results) and the [Schema Markup Validator](https://validator.schema.org/) (for example on a dataset page). Dataset pages are eligible for Google Dataset Search.

Bing Webmaster Tools can import the Search Console property, or use `BING_SITE_VERIFICATION`.

ChatGPT business profile verification: put the token (the `content` value of the `business-profile-verification` meta tag) in `BUSINESS_PROFILE_VERIFICATION` in `deploy/.env`, then redeploy. The tag is added to every page, including the homepage.

## Google Analytics 4 (optional)

Analytics is **off** unless you configure it. To enable it:

1. Create a GA4 property and a web data stream for `https://indiq.co.in`, and copy the measurement ID (`G-…`).
2. Set `GA4_MEASUREMENT_ID=G-…` in `deploy/.env` and run `./deploy/deploy.sh`. No rebuild of the frontend is needed: the ID is injected into each page at request time.

**Microsoft Clarity (heatmaps and session recordings, optional).** Set `CLARITY_PROJECT_ID` (the id in `clarity.ms/tag/<id>`) in `deploy/.env` and run `./deploy/deploy.sh`. The standard Clarity snippet is then added to every page at request time, except `/admin` and `/settings`, so admin keys and preferences are never recorded. The site's Content-Security-Policy allows `*.clarity.ms` and `c.bing.com` for this. Clarity masks typed input by default; keep that setting.

Configuration: Google signals and ad personalisation are off, and ad storage is denied by default. Events:

| Event | When | Parameters |
|---|---|---|
| `page_view` | each page, including client-side navigation | path, title |
| `view_dataset` | a dataset page opens | dataset id, category |
| `file_download` | CSV/JSON export or a chart CSV | dataset id or file name, extension |
| `search` | command-palette search (3+ characters) | search term (first 60 characters) |
| `map_select_region` | a region is selected on a map | region id, map, indicator |
| `view_article`, `article_engagement`, `select_content`, `article_dataset_click`, `article_cta_click` | article reading (see [content-strategy.md](content-strategy.md#analytics-ga4-when-enabled)) | article slug, category, percent read, dataset id |

No names, emails or other personal details are sent. Check whether your use of analytics requires a consent notice under India's DPDP Act (and the GDPR for EU visitors); INDIQ does not include a consent banner.

## Articles

See [articles.md](articles.md) for writing and publishing, and [content-strategy.md](content-strategy.md) for topics, rules and article analytics events. Article pages add `Article` JSON-LD (author, dates, section, word count, keywords, `citation` and `isBasedOn` for the datasets used), Open Graph `article:*` tags, the full text and each data block as an HTML table. Publishing, unpublishing and edits clear the page and sitemap caches at once.

## Checking a page

```bash
curl -s https://indiq.co.in/states/kerala | grep -E '<title>|rel="canonical"|name="robots"'
curl -s https://indiq.co.in/sitemap.xml | head
curl -sI https://indiq.co.in/states/atlantis | head -1     # HTTP/2 404
```
