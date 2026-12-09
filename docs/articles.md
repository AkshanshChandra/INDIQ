# Writing an article

Articles are reviewed JSON files in `backend/app/content/articles/`. Each change goes through a pull request; there is no CMS. Only files with `"published": true` are served, listed at `/articles` and added to the sitemap. Every figure in an article should come from a dataset in INDIQ or a cited official publication.

```json
{
  "slug": "largest-state-economies",
  "title": "Which Indian states have the largest economies?",
  "meta_title": "Largest State Economies in India by GSDP",
  "description": "GSDP by state from MoSPI's national accounts: the largest economies, how fast they grow and how per capita income compares.",
  "published_on": "2027-01-15",
  "updated_on": "2027-01-20",
  "author": "Your Name",
  "image": "/brand/og-image.png",
  "published": false,
  "body": [
    { "type": "p", "text": "Text with a [link to the data](/economy/states)." },
    { "type": "h2", "text": "Section heading" },
    { "type": "ul", "items": ["Point one", "Point two"] },
    { "type": "table", "caption": "GSDP, 2024-25 (₹ crore). Source: MoSPI.", "head": ["State", "GSDP"], "rows": [["…", "…"]] },
    { "type": "figure", "src": "/brand/…", "alt": "Describe the image", "caption": "Source: …" },
    { "type": "quote", "text": "…" }
  ],
  "references": [{ "title": "MoSPI National Accounts Statistics", "url": "https://esankhyiki.mospi.gov.in/macroindicators?product=nas" }]
}
```

Rules, enforced by `app/services/articles.py`:
- `slug` is lowercase words separated by hyphens.
- Dates use `YYYY-MM-DD`.
- Every reference has a title and an `https://` URL.
- Block types are limited to those shown above.
- Text is escaped; `[label](url)` links are allowed for `https://` and site-relative URLs only.

Article pages get `Article` structured data (headline, dates, author, publisher, image, citations) and the usual metadata.
