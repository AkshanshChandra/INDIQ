# Articles: writing, data blocks and publishing

Articles live in the database (`articles` table, migration 0005) and are managed in the admin area at **`/admin/articles`**. Published articles appear at `/articles/<slug>`, in the `/articles` listing and in the sitemap. Drafts and scheduled articles are never public. See [content-strategy.md](content-strategy.md) for what to write and the quality rules.

## Signing in

The admin area uses INDIQ's existing admin API keys, the same ones that protect ingestion:

```bash
# on the server, once
docker compose exec api python -m app.cli create-api-key editor-yourname   # prints the key once
```

Open `https://indiq.co.in/admin/articles` and paste the key. It is kept in that browser tab only (sessionStorage) and sent as `X-API-Key`. `ADMIN_TOKEN` from `deploy/.env` also works. Keys are stored hashed. `/admin` is `noindex` and blocked in robots.txt.

## Creating an article

1. **New article** creates a draft. **Start draft** on a backlog topic adds headings and data blocks for that topic. **Draft with AI** writes a first draft from the data you choose (see below).
2. Write in the editor. The **Preview** tab shows the page as readers will see it and updates as you type. **Full preview** opens the saved version full-page.
3. **Details**: URL slug, category, tags, featured flag, featured image (upload or URL) with alt text and caption, author, linked regions and datasets, and references.
4. **SEO**: search title, meta description, keywords, a search-result preview and internal-link suggestions. With Gemini configured, **Suggest with AI** proposes these fields; nothing is applied until you click **Use**.
5. **Checks & publish**: the SEO and quality checks. Items marked ✕ block publication. Items marked ⚠ are advice.
6. **Publish now**, or **Schedule** for a date and time. A scheduled article appears on its own at that time. Its page shows within 10 minutes and the sitemap entry within an hour (cache lifetimes).

After publication:
- Saving changes updates the page at once.
- **Unpublish** removes the article from the site and the sitemap. Its URL then returns 404.
- Changing the slug of a published article keeps the old URL working with a 301 redirect.
- Only drafts can be deleted; unpublish first.
- Two people editing the same article are protected: a save based on an older version is refused (409) instead of overwriting.

## Writing

The body is Markdown: `## headings` (they form the table of contents when there are three or more), `**bold**`, `_italic_`, lists, tables, `> quotes`, `![alt text](/api/v1/media/….webp)` images and `[links](/states/kerala)`. Raw HTML is not rendered. Links may point to `https://`, `http://`, `mailto:` or site paths only.

### Data blocks

Charts, maps, tables and statistics come from INDIQ's data, not from the text. Use **Data** in the toolbar to build one from pickers, or write it directly: a fenced block `indiq <kind>`, one `key: value` per line, lists separated by commas.

| Kind | Shows | Keys (required in bold) |
|---|---|---|
| `stats` | Highlight cards: value, period, rank, India's value | **region**, **indicators** (up to 6), title |
| `bar` | Ranking of states, districts or cities | **indicator**, **level** (state, district, city), within (a state id), period, order (highest, lowest), limit (3–40), title |
| `map` | Choropleth of states or a state's districts | **indicator**, **level**, within, period, title |
| `line` | Trend for 1–8 regions | **indicator**, **regions**, start, end, title |
| `table` | Comparison of 2–8 regions on 1–4 indicators | **regions**, **indicators**, title |
| `scatter` | Relationship between two indicators | **x**, **y**, **level**, within, title |
| `dataset` | Citation card for a dataset | **id** |
| `findings` | Key findings box (Markdown inside) | title |
| `note` | Methodology or caveat box (Markdown inside) | title |

````markdown
```indiq bar
indicator: pc_nsdp_current
level: state
limit: 10
```

```indiq table
regions: in-mh, in-gj
indicators: gdp_current, pc_nsdp_current
```
````

How data blocks work:
- Each block runs through the same controlled, read-only data tools as INDIQ Intelligence. Every value carries its dataset, publisher, period, coverage and stored version.
- INDIQ refuses comparisons it considers invalid: different levels, no common period, or totals across areas of very different size. The block then shows the reason in the editor and cannot be published.
- The loaded data is saved with the article, so **published figures do not change when a dataset is updated**. After an update, use **Reload data blocks** (Details tab) and reread the text.
- The data sources used appear automatically under *Sources and references*, with links to the dataset pages. The regions and datasets used are added to *Explore the data*.
- In the server-rendered HTML (search engines, no-JavaScript readers), each block is a table of its values with the period and source.

Region ids look like `in` (India), `in-mh` (a state) and `in-up-lucknow` (a district). The search box in the Data picker finds them. Indicator ids come from the indicator list (`GET /api/v1/indicators`).

### Figure check

The **Every figure traces to a data block** check compares each number in the text, standfirst and meta description with the values the article's data blocks loaded, allowing for rounding and lakh or crore conversions. Years, periods and small counts are skipped. A figure it cannot trace is not necessarily wrong: it may come from a reference. Make sure each such figure has a cited source and period.

## AI-assisted drafting (optional)

Available when `GEMINI_API_KEY` is set. **Draft with AI** takes a topic, a category, 1–4 indicators, optional regions and a brief.

1. INDIQ chooses data blocks for that selection and loads them.
2. Gemini is shown only those values. It is told to use no other figures, to give the period and source of each figure, to label interpretation as interpretation, to state the data's limits, and to write no citations or links of its own.
3. INDIQ assembles the draft and keeps only the internal links it offered. External links written by the model are removed.
4. The figure check runs. Figures it cannot trace are listed in the editor.
5. The draft is saved **unpublished** and marked AI-assisted. It cannot be published until an editor ticks *I have checked every statement, figure, period and source*.

The public page says that the article was drafted with AI assistance and reviewed. Without a key, everything else works as before.

## Images

Upload PNG, JPEG or WebP (at least 600 px wide, up to 8 MB; 1200 px or wider for sharp link previews). Images are:
- decoded and checked with Pillow;
- resized to at most 1600 px wide;
- stripped of metadata (EXIF and GPS);
- re-encoded to WebP;
- served from `/api/v1/media/<hash>.webp` with long-lived caching.

In Docker they are stored in the `media` named volume, which survives container rebuilds and redeploys. Only `docker compose down -v` or `docker volume rm` would delete it. `deploy/backup.sh` saves the volume nightly next to the database dump (`indiq-media-<date>.tar.gz`). To restore it:

```bash
docker compose -f docker-compose.yml -f deploy/compose.prod.yml --env-file deploy/.env exec -T api \
  tar -C /app/data -xzf - < /var/backups/indiq/indiq-media-YYYY-MM-DD.tar.gz
```

Alt text is required whenever there is a featured image.

## Categories

Indian Economy, States and Districts, Public Data and Research, Data Stories, and INDIQ Guides (`app/articles/catalogue.py`). A category gets its own indexable page (`/articles/category/<slug>`) only once it has **3** published articles. Until then, the topic filter on `/articles` uses a query parameter, and no thin pages are created.

## Importing JSON articles

Articles written in the earlier file format (`backend/app/content/articles/*.json`) can be imported:

```bash
docker compose exec api python -m app.cli import-articles
```

Each file is validated, and its body blocks are converted to Markdown. The article with the same slug is created or updated. Files with `"published": true` are published with their `published_on` date.

## API

Public:
- `GET /api/v1/articles`: published articles, with `q`, `category`, `tag`, `page` and `per_page`.
- `GET /api/v1/articles/categories`
- `GET /api/v1/articles/{slug}`: answers `{ "redirect": … }` for an old slug.
- `GET /api/v1/seo/articles` and `GET /api/v1/seo/articles/{slug}`: kept for compatibility.

Admin (`X-API-Key`):
- `GET /api/v1/admin/articles/meta`
- `GET` and `POST /api/v1/admin/articles`
- `POST /api/v1/admin/articles/preview`
- `GET` and `PUT /api/v1/admin/articles/{id}`
- `POST /api/v1/admin/articles/{id}/publish`, which takes `publish_at` and `confirm_reviewed`
- `POST /api/v1/admin/articles/{id}/unpublish`
- `POST /api/v1/admin/articles/{id}/refresh-data`
- `DELETE /api/v1/admin/articles/{id}`
- `POST /api/v1/admin/articles/media`
- `POST /api/v1/admin/articles/ai-draft`
- `POST /api/v1/admin/articles/{id}/ai-seo`
