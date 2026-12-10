# Content strategy

INDIQ's articles exist to answer real questions about India with official data, and to lead readers to the data itself. Search traffic is a consequence of being useful, not the goal of a page.

## Who we write for

- **Curious readers and students** searching questions such as "which state has the highest per capita income". They need a clear answer with the period, the source and the caveats.
- **Journalists, researchers and policy staff** who need figures they can cite and the dataset behind them.
- **People new to Indian statistics** who need methods explained: GSDP vs NSDP, nominal vs real, survey vs census.

## Categories

| Category | Covers | Main INDIQ data |
|---|---|---|
| Indian Economy | GSDP, growth, per capita income, sectors, industry, employment | MoSPI state accounts, national accounts, ASI, PLFS |
| States and Districts | Development, population, literacy, living standards, poverty | NITI Aayog MPI (NFHS-5), NFHS-5 state factsheets, Census 2011 |
| Public Data and Research | What datasets measure, methods, quality and limits | Dataset passports and provenance |
| Data Stories | Patterns, outliers, long-run trends, correlations | Any, through rankings, outlier and relationship blocks |
| INDIQ Guides | How to compare states, explore districts and read maps | The product itself, with real examples |

## Editorial rules

1. **One real question per article**, answered in the first paragraphs. The headline states or asks it plainly, without exaggeration.
2. **Every figure has a source and a period**, in the text or in the data block next to it. Prefer data blocks, which carry both automatically. Cite primary government publications for anything INDIQ does not store.
3. **No figure without data.** If INDIQ or a credible primary source does not have it, write that it is not available. Never estimate. The figure check flags numbers that do not trace to the article's data.
4. **Observation first, interpretation labelled.** Write "This suggests…" or "One reading is…" for analysis, and do not claim causes from correlations.
5. **Say what the data cannot show**, in a short *Limitations* section (survey years, revisions, coverage gaps, current vs constant prices).
6. **Compare like with like.** Use the same period and unit; INDIQ blocks comparisons without a common basis.
7. **Write for people.** Use plain Indian English and short paragraphs, and explain each term once. Don't repeat keywords. One article per question: no near-duplicates written for different keywords.
8. **Link with purpose**: to the state, district and dataset pages the article discusses, and two or three related articles (added automatically). Avoid long link lists.
9. **AI drafts are drafts.** An editor checks every sentence against the data before publishing. The page discloses AI assistance.
10. **Keep articles current.** When a dataset is revised, reload the data blocks, reread the text and note the update. The *Updated* date then changes.

## SEO rules

These are checked in the editor:
- Search title of 20–65 characters, unique across INDIQ.
- Meta description of 70–160 characters that says what the reader learns.
- A readable slug of at most 75 characters.
- A standfirst, section headings, at least 300 words, a category and tags.
- A featured image with alt text.

The rest is automatic:
- canonical URL;
- Open Graph and Twitter tags;
- `article:*` properties;
- `Article` and `BreadcrumbList` JSON-LD, with `citation` and `isBasedOn` (the datasets used);
- server-rendered HTML with the full text and data tables;
- sitemap entries with `lastmod`;
- 404 for unknown or unpublished articles;
- a 301 from old slugs.

Category pages appear only once a category has three articles. An empty article listing is `noindex`.

## Analytics (GA4, when enabled)

| Event | When | Parameters |
|---|---|---|
| `view_article` | An article opens | article (slug), category, ai_assisted |
| `article_engagement` | The reader reaches 50 % and 90 % of the article | article, category, percent_read |
| `select_content` | A related article is opened | content_type `related_article`, item_id, article |
| `article_dataset_click` | A dataset link in an article is followed | article, dataset_id |
| `article_cta_click` | The closing call to action is used | article, cta (`explore` or `intelligence`) |
| `search` | The article search is used | search_term (first 60 characters), context `articles` |

No personal data is sent. To compare articles after publication, use GA4's page reports filtered on `/articles/` together with these events, and Search Console's performance report (queries, impressions, clicks) per article URL.

## Initial backlog (20 topics)

These topics are in the admin area (**Topic backlog**), each with a *Start draft* or *Draft with AI* button. Data availability was checked against what INDIQ stores. They are questions to research, not conclusions.

| # | Topic | Category | INDIQ data | Gaps to state |
|---|---|---|---|---|
| 1 | India's Economic Landscape: A State-Wise Analysis | Economy | GSDP, real growth, per capita NSDP, sector shares | Latest-year GSDP missing for some states |
| 2 | Which Indian States Have the Highest Per Capita Income? | Economy | Per capita NSDP | NSDP is income produced in the state, not household income |
| 3 | Maharashtra vs Gujarat: A Data-Driven Economic Comparison | Economy | GSDP, growth, per capita NSDP, industry share | Common periods only |
| 4 | Understanding District-Level Development in India | States and Districts | MPI, Census density and urbanisation | **Partial**: no district GDP |
| 5 | India's Regional Economic Inequality Explained | Economy | Per capita NSDP, MPI | Spread statistics are INDIQ calculations |
| 6 | State-Wise Literacy Rates in India | States and Districts | NFHS-5 literacy, women and men aged 15–49 | **Partial**: not the Census literacy rate |
| 7 | India's Population Distribution: A Geographic Analysis | States and Districts | Census 2011 population, density, urban share | 2011 is the latest census |
| 8 | How India's Districts Differ in Development | Data Stories | District MPI headcount and intensity | NFHS-5 (2019–21) reference period |
| 9 | Understanding the Multidimensional Poverty Index | Public Data | MPI, headcount, intensity | — |
| 10 | How to Compare Indian States Using Public Data | Guides | GSDP, per capita NSDP | — |
| 11 | India's Agricultural Landscape: A State-Wise Analysis | Economy | Agriculture GVA and sub-sectors, primary share | **Partial**: no crop production or yields |
| 12 | What Public Data Tells Us About India's Development | Public Data | NFHS-5 electricity, sanitation, clean fuel; MPI | — |
| 13 | India's Urban and Rural Development Divide | States and Districts | Urban share; PLFS rural and urban unemployment | **Partial**: no rural/urban split for income |
| 14 | Exploring India's District-Level Demographic Patterns | States and Districts | Census density, sex ratio, urban share | Census 2011 only |
| 15 | How Government Datasets Can Help Understand India | Public Data | Dataset catalogue | — |
| 16 | India's Infrastructure Development: Regional Patterns | States and Districts | NFHS-5 electricity, water, internet | **Partial**: no roads, rail or power capacity |
| 17 | How to Read and Interpret Economic Indicators | Public Data | GSDP current and constant, growth, per capita | — |
| 18 | Understanding Per Capita Income Across Indian States | Economy | Per capita NSDP at constant prices | Overlaps #2: keep this one about change over time |
| 19 | Exploring India's Development Through Interactive Maps | Guides | MPI maps | — |
| 20 | How INDIQ Makes India's Public Data Accessible | Guides | Catalogue and provenance | — |

Suggested order: begin with 2, 3, 9 and 10. They have complete data and clear search demand, and together they cover the economy, public data and guides categories. Continue with 1, 5, 8 and 17 to give the economy category three articles and its own page.
