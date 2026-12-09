# Economic Intelligence: sources, coverage and methodology

The Economic Intelligence module (v0.3.0) presents official economic and development statistics for India, every state and union territory and, where they are officially published, every district. This document records what was investigated, what is integrated, how each number is processed and what is not available.

## Principles

1. **Official sources only.** Every value comes from a government publication or API (MoSPI, NITI Aayog, the Census of India). Nothing is modelled, imputed or interpolated.
2. **No substitution between levels.** A district shows only figures published for that district. When none exist, the profile says *not published for districts*, names the levels that are published, gives the latest period and links the source. State and India figures appear only as labelled references.
3. **No allocation.** State totals are never split across districts. If allocation-based estimates are ever added, they will be stored as `value_kind = allocated_estimate`, labelled as estimates and documented here.
4. **Provenance on every number.** Each indicator has a passport (`GET /api/v1/economy/indicators/{id}`): dataset, organisation, original URL, source table, unit, price basis, base year, nature of the value, reporting periods, coverage, revision stages, version and validation results.
5. **Comparability is checked.** The Comparison Studio refuses comparisons it cannot support (see [Comparisons](#comparisons)).

## Data model

The module reuses the existing generic model rather than one table per metric:

| Concept | Table | Notes |
|---|---|---|
| Data source | `dataset_sources` | e.g. `mospi-esankhyiki`, `niti-aayog` |
| Dataset | `datasets` | e.g. `mospi-state-accounts`, `niti-mpi-2023`; methodology and caveats |
| Dataset version | `dataset_versions` | one per ingestion that changed data; checksum, archive path, validation report |
| Ingestion job / log | `ingestion_jobs`, `ingestion_logs` | every step logged |
| Indicator category | `indicator_categories` (migration 0003) | the six economic sections |
| Indicator | `indicators` | unit, comparability key, granularity, **category, price basis, base year, value kind, reference period, breakdown, source table** (0003) |
| Observation | `dataset_records` | indicator × region × period, value, quality flag, version; `attributes` carries the period label, revision stage and territory/boundary notes |
| Geographic region | `regions` | `country`, `state`, `district`, plus `former_state` for pre-reorganisation units |
| Data quality report | `datasets.quality`, `dataset_versions.validation` | |

Reference periods: `fiscal_year` (April–March, labelled `2023-24`), `agri_year` (PLFS July–June), `year` (calendar), `survey` (NFHS round, e.g. `NFHS-5 (2019-21)`), `census`.

Nature of a value (`value_kind`): `official_estimate` (national accounts, NITI MPI), `survey_estimate` (PLFS, ASI, NFHS), `census_count`, `derived` (computed by INDIQ), `allocated_estimate` (reserved, unused).

## Indicator availability matrix

Generated from `GET /api/v1/economy/availability` on 9 December 2026 against the development database. The live version is in the app under *Economic Intelligence → Sources and Coverage*.

| Indicator | Source | Coverage stored (regions) | Years | Frequency | Unit | Access | Status | Known limitations |
|---|---|---|---|---|---|---|---|---|
| **GDP and GSDP** (Economic performance) | [MoSPI National Accounts Statistics (eSankhyiki API), compiled from State DES estimates](https://esankhyiki.mospi.gov.in/macroindicators?product=nas) | India, 30 states/UTs | 2011-12 – 2025-26 | Annual (fiscal year, April–March) | ₹ crore | Public REST API (api.mospi.gov.in), no key | ✅ Integrated | State series use base year 2011-12. India's GDP moved to base 2022-23 in February 2026; states are expected to follow. Latest years are advance or provisional estimates and are revised. Assam, Haryana, Nagaland and Ladakh have GSVA but no GSDP rows in the API. |
| **GDP, new series (base 2022-23)** (Economic performance) | [MoSPI National Accounts Statistics (eSankhyiki API)](https://esankhyiki.mospi.gov.in/macroindicators?product=nas) | India | 2022-23 – 2025-26 | Annual | ₹ crore | Public REST API | ✅ Integrated | National only. Not comparable with the 2011-12 base state series; INDIQ keeps the two on separate comparability keys. |
| **Gross State Value Added** (Economic performance) | [MoSPI National Accounts Statistics](https://esankhyiki.mospi.gov.in/macroindicators?product=nas) | India, 34 states/UTs | 2011-12 – 2025-26 | Annual | ₹ crore (API publishes ₹ lakh; converted) | Public REST API | ✅ Integrated | Current prices only in INDIQ. Industry detail is not available for every state in every year. |
| **Net State Domestic Product** (Economic performance) | [MoSPI National Accounts Statistics](https://esankhyiki.mospi.gov.in/macroindicators?product=nas) | 30 states/UTs | 2011-12 – 2025-26 | Annual | ₹ crore | Public REST API | ✅ Integrated | No national NDP row in the state table; national NDP is not integrated. |
| **Per capita income (per capita NSDP)** (Economic performance) | [MoSPI National Accounts Statistics](https://esankhyiki.mospi.gov.in/macroindicators?product=nas) | 30 states/UTs | 2011-12 – 2025-26 | Annual | ₹ | Public REST API | 🟡 Partial | State level only. The API does not publish all-India per capita net national income, so a national comparison is not offered. |
| **Economic growth rates** (Economic performance) | [MoSPI National Accounts Statistics (published growth rates)](https://esankhyiki.mospi.gov.in/macroindicators?product=nas) | India, 30 states/UTs | 2012-13 – 2025-26 | Annual | % | Public REST API | ✅ Integrated | Growth rates are as published by MoSPI, not recomputed. They can differ slightly from growth computed from rounded levels. |
| **Sector-wise contribution and primary/secondary/tertiary composition** (Economic performance) | [Derived by INDIQ from MoSPI GSVA by industry (current prices)](https://esankhyiki.mospi.gov.in/macroindicators?product=nas) | India, 34 states/UTs | 2011-12 – 2025-26 | Annual | % of GSVA | Public REST API + INDIQ derivation | ✅ Integrated | A share is computed only when every industry is reported for that state and year; otherwise it is left empty. |
| **District Domestic Product (GDDP, NDDP, district per capita income)** (Economic performance) | [State Directorates of Economics and Statistics (district income publications); MoSPI uniform DDP guideline, base 2022-23 (June 2026)](https://www.mospi.gov.in/uploads/NssReports/Guideline%20for%20compilation%20of%20DDP%20estimates.pdf) | — | — | Annual, state-specific | ₹ lakh / ₹ crore | PDF publications per state | ⛔ Not integrated | No national, machine-readable DDP dataset exists. MoSPI's June 2026 guideline standardises compilation on base 2022-23, but DDP is still published by each state DES (26 states/UTs compile it), mostly as PDF tables with differing bases and vintages. INDIQ does not substitute state GSDP for districts and does not allocate state totals to districts. |
| **Registered factories, industrial employment, output and value added** (Industry and business) | [MoSPI Annual Survey of Industries (eSankhyiki API)](https://esankhyiki.mospi.gov.in/macroindicators?product=asi) | India, 36 states/UTs | 2008-09 – 2023-24 | Annual (fiscal year) | count / ₹ crore | Public REST API | ✅ Integrated | Covers factories registered under the Factories Act (organised manufacturing), not MSMEs or informal units. NIC-2008 series only. |
| **Manufacturing and industry value added** (Industry and business) | [MoSPI National Accounts Statistics](https://esankhyiki.mospi.gov.in/macroindicators?product=nas) | India, 34 states/UTs | 2011-12 – 2025-26 | Annual | ₹ crore | Public REST API | ✅ Integrated | Covers organised and unorganised activity; not comparable with ASI GVA. |
| **MSME activity** (Industry and business) | [Udyam registrations (Ministry of MSME)](https://udyamregistration.gov.in/) | — | — | Continuous | count | Dashboard only | ⛔ Not integrated | Registration counts are published on a dashboard without a documented public API or bulk download; registrations are not activity. |
| **Industrial clusters** (Industry and business) | No consolidated official dataset found | — | — | — | — | — | ⛔ Not integrated | No verified machine-readable list of industrial clusters with geography was found. |
| **State-wise exports** (Industry and business) | [RBI Handbook of Statistics on Indian States, Table 177 (DGCI&S)](https://www.rbi.org.in/Scripts/AnnualPublications.aspx?head=Handbook%20of%20Statistics%20on%20Indian%20States) | — | — | Annual | ₹ crore | PDF on rbidocs.rbi.org.in (bot-protected) | ⛔ Not integrated | RBI's document server answers automated requests with a JavaScript challenge, which INDIQ does not bypass. Planned once a reachable machine-readable copy exists. |
| **Investment indicators** (Industry and business) | [ASI fixed capital (registered factories) only](https://esankhyiki.mospi.gov.in/macroindicators?product=asi) | India, 36 states/UTs | 2008-09 – 2023-24 | Annual | ₹ crore | Public REST API | 🟡 Partial | No reliable state-wise investment series (e.g. FDI by state is reported by RBI regional office, not by state). Only factory fixed capital is shown. |
| **Agricultural value added (crops, livestock, forestry, fishing)** (Agriculture) | [MoSPI National Accounts Statistics](https://esankhyiki.mospi.gov.in/macroindicators?product=nas) | India, 34 states/UTs | 2011-12 – 2025-26 | Annual | ₹ crore | Public REST API | ✅ Integrated | Value added, not physical output. |
| **Crop production, area and yield** (Agriculture) | [Directorate of Economics & Statistics (DA&FW) — UPAg / data.desagri.gov.in; RBI Handbook Tables 58–88](https://data.desagri.gov.in/) | — | — | Annual / seasonal | tonnes, hectares, kg/ha | Portal (timed out during integration); RBI PDFs bot-protected | ⛔ Not integrated | data.desagri.gov.in did not respond during integration (December 2026). Planned. |
| **Irrigation coverage and land use** (Agriculture) | [Land Use Statistics (DA&FW); RBI Handbook Tables 53–57](https://www.rbi.org.in/Scripts/AnnualPublications.aspx?head=Handbook%20of%20Statistics%20on%20Indian%20States) | — | — | Annual | thousand hectares | PDF (bot-protected) | ⛔ Not integrated | No reachable machine-readable source found. |
| **Livestock statistics** (Agriculture) | [Livestock value added (NAS) only; Livestock Census counts not integrated](https://esankhyiki.mospi.gov.in/macroindicators?product=nas) | India, 34 states/UTs | 2011-12 – 2025-26 | Annual | ₹ crore | Public REST API | 🟡 Partial | Animal counts (20th/21st Livestock Census) and milk/egg production are not integrated. |
| **Labour force participation, worker population ratio, unemployment (rural/urban)** (Employment) | [MoSPI Periodic Labour Force Survey, annual calendar-year estimates (eSankhyiki API)](https://esankhyiki.mospi.gov.in/macroindicators?product=plfs) | India, 36 states/UTs | 2022 – 2025 | Annual (calendar year, from 2022) | % | Public REST API | ✅ Integrated | Usual status (principal + subsidiary), persons aged 15+. Sample survey: small states and UTs have wide sampling error. No district estimates. |
| **PLFS agricultural-year series (2017-18 to 2023-24)** (Employment) | [MoSPI Periodic Labour Force Survey, annual reports (July–June)](https://esankhyiki.mospi.gov.in/macroindicators?product=plfs) | India, 36 states/UTs | 2017-18 – 2023-24 | Annual (July–June) | % | Public REST API | ✅ Integrated | July–June reference years are not merged with calendar-year estimates; they are separate indicators. |
| **Organised and unorganised sector employment** (Employment) | [ASI persons engaged (registered factories) only](https://esankhyiki.mospi.gov.in/macroindicators?product=asi) | India, 36 states/UTs | 2008-09 – 2023-24 | Annual | persons | Public REST API | 🟡 Partial | Only registered manufacturing employment is integrated. PLFS informal-employment shares are not yet integrated. |
| **Electricity access** (Infrastructure) | [National Family Health Survey 4 and 5 (eSankhyiki API)](https://esankhyiki.mospi.gov.in/macroindicators?product=nfhs) | India, 34 states/UTs | NFHS-4 (2015-16) – NFHS-5 (2019-21) | Survey rounds (2015-16, 2019-21) | % of population | Public REST API | ✅ Integrated | Access, not availability or hours of supply. NFHS district fact sheets exist as PDFs and are not integrated. |
| **Drinking water and sanitation** (Infrastructure) | [National Family Health Survey 4 and 5](https://esankhyiki.mospi.gov.in/macroindicators?product=nfhs) | India, 34 states/UTs | NFHS-4 (2015-16) – NFHS-5 (2019-21) | Survey rounds | % | Public REST API | ✅ Integrated | State level only in the API. |
| **Internet and digital connectivity** (Infrastructure) | [National Family Health Survey 5 (adults 15–49 who ever used the internet)](https://esankhyiki.mospi.gov.in/macroindicators?product=nfhs) | India, 34 states/UTs | NFHS-5 (2019-21) | Survey round 2019-21 | % | Public REST API | 🟡 Partial | Ever-use of the internet by adults 15–49, not connections or network coverage. TRAI subscription data is by telecom circle, not state. |
| **Banking penetration** (Infrastructure) | [RBI Basic Statistical Returns; RBI Handbook Tables 148–159](https://www.rbi.org.in/Scripts/AnnualPublications.aspx?head=Handbook%20of%20Statistics%20on%20Indian%20States) | — | — | Quarterly / annual | branches, ₹ crore | DBIE portal / PDF (not reachable) | ⛔ Not integrated | dbie.rbi.org.in and rbidocs.rbi.org.in were not reachable for automated access during integration. |
| **Road and transport infrastructure** (Infrastructure) | [MoRTH Basic Road Statistics; RBI Handbook Tables 140–143](https://www.rbi.org.in/Scripts/AnnualPublications.aspx?head=Handbook%20of%20Statistics%20on%20Indian%20States) | — | — | Annual | km | PDF | ⛔ Not integrated | No machine-readable state road-length series found on a reachable official endpoint. |
| **Healthcare and educational infrastructure** (Infrastructure) | [Health Dynamics of India (MoHFW); UDISE+ (Ministry of Education)](https://udiseplus.gov.in/) | — | — | Annual | count | Portals; UDISE+ via eSankhyiki API | ⛔ Not integrated | Not integrated in this release. UDISE+ school data is available through the MoSPI API and is the next candidate. |
| **Multidimensional poverty (headcount, intensity, MPI)** (Living standards) | [NITI Aayog, National Multidimensional Poverty Index: A Progress Review 2023 (from NFHS-4 and NFHS-5)](https://www.niti.gov.in/sites/default/files/2023-08/India-National-Multidimentional-Poverty-Index-2023.pdf) | India, 699 districts, 36 states/UTs | NFHS-4 (2015-16) – NFHS-5 (2019-21) | Per NFHS round (2015-16, 2019-21) | % / index (0–1) | PDF tables, parsed by position and checked arithmetically | ✅ Integrated | District names are matched to current boundaries by name. In states that created districts after 2019-21 the surveyed district may be larger than today's district of the same name; such values carry a boundary note. New districts have no value. |
| **Literacy and schooling** (Living standards) | [National Family Health Survey 4 and 5](https://esankhyiki.mospi.gov.in/macroindicators?product=nfhs) | India, 34 states/UTs | NFHS-4 (2015-16) – NFHS-5 (2019-21) | Survey rounds | % | Public REST API | ✅ Integrated | Adults 15–49 (survey definition), not the Census literacy rate. |
| **Health indicators** (Living standards) | [National Family Health Survey 4 and 5](https://esankhyiki.mospi.gov.in/macroindicators?product=nfhs) | India, 34 states/UTs | NFHS-4 (2015-16) – NFHS-5 (2019-21) | Survey rounds | % | Public REST API | 🟡 Partial | Health insurance coverage only in this release. |
| **Urbanisation and population density** (Living standards) | [Census of India 2011, Table A-01 (already in INDIQ)](https://censusindia.gov.in/nada/index.php/catalog/42526) | India, 533 districts, 32 states/UTs | Census 2011 | Decennial | % / persons per km² | XLSX download | ✅ Integrated | 2011 figures. Districts redrawn since 2011 have no value. Census 2027 results are not yet published. |
| **Household amenities by district (Census 2011 HL-14)** (Living standards) | [Census of India 2011, Houselisting table HL-14](https://censusindia.gov.in/nada/index.php/catalog) | — | — | Decennial | % of households | One file per district on NADA | ⛔ Not integrated | The NADA catalogue lists HL-14 for 429 of 640 Census 2011 districts (e.g. 30 of 71 in Uttar Pradesh), so national district coverage would be incomplete. |

Stored observations at the time of writing: national accounts 12,816; PLFS 2,236; ASI 3,192; NFHS 614; NITI MPI 4,213. There are 62 economic indicators.

## Sources and how they are read

### MoSPI eSankhyiki API (`mospi-nas`, `mospi-plfs`, `mospi-asi`, `mospi-nfhs`)
- Public REST API at `https://api.mospi.gov.in`, documented by MoSPI's own OpenAPI files ([nso-india/esankhyiki-mcp](https://github.com/nso-india/esankhyiki-mcp)). No key is needed. Pages hold at most 200 records, and every page is fetched.
- Each product uses different state codes, so states are matched **by name** (`ingestion/sources/economy_common.py`), with aliases for spellings such as "Chattisgarh".
- **National accounts.** State tables (indicators 23–29) are on base 2011-12. GSVA is published in ₹ lakh and divided by 100 to give ₹ crore. National rows carry a revision stage; for each year INDIQ keeps the most advanced stage (First Advance < Second Advance < Provisional < First/Second/Third Revised < Final) and stores it with the value. Years without a value (not yet released) produce no row. Aggregate rows in the national table (e.g. "Financial, Real Estate & Professional Services") are skipped so nothing is counted twice.
- **PLFS.** The API needs one year per request. Headline rows are kept: persons aged 15+, usual status (PS+SS), and no religion, caste or education breakdown. Calendar-year and July–June series are separate indicators.
- **ASI.** The all-industry total row (`nic_code = 99999`), rural and urban combined, NIC-2008. Monetary values are converted from ₹ lakh to ₹ crore.
- **NFHS.** State fact-sheet indicators, rural and urban combined, for NFHS-4 and NFHS-5.

### NITI Aayog, National MPI 2023 (`niti-mpi-2023`)
- Published only as a PDF. The state table (annexe Table 1) is read line by line.
- District tables are read **by position**. Text fragments are grouped into rows by their y coordinate, so values attach to the district printed on the same line.
- Some pages contain a stray copy of another state's table (e.g. Assam's table appears again on Bihar's page). Its names are set at a different text size, which identifies it. Where a stray row shares a line with a real row, its values (known from its own page) are removed column by column.
- **Every row must satisfy MPI = H × A within rounding**, or it is rejected. Where the headcount is 0, intensity is undefined and is left empty.
- District names are matched to current boundaries within the state: exact name, the published alternative in parentheses, or a **reviewed alias list** (renamings and transliterations only). There is no fuzzy matching. Rows with only a 2015-16 value (districts split before NFHS-5) are not attached to any successor.
- Result: 699 current districts with NFHS-5 values. Unmatched: Charkhi Dadri (absent from the boundary layer) and Yanam (placed in Andhra Pradesh by the boundary layer). Andaman & Nicobar has charts but no district table.
- niti.gov.in answers INDIQ's honest User-Agent with HTTP 403. INDIQ does not disguise its requests. An administrator can save the PDF from the source URL and run `indiq ingest niti-mpi-2023 --param file=/path/to/report.pdf`.

### Census of India 2011
Urban share, population density and population (already in INDIQ) are listed under Living standards.

## Geographic rules

- **Jammu & Kashmir / Ladakh** (reorganised 31 October 2019). A J&K figure is attributed to today's UT only when the same source reports Ladakh separately for that period. Otherwise it is filed under *Jammu and Kashmir (2011)* (`in-2011-jk`, including Ladakh) with a note. Nothing is apportioned.
- **Dadra & Nagar Haveli and Daman & Diu** (merged January 2020). Separate pre-merger rows are not mapped to the merged UT, because they describe only part of it.
- **New districts.** In states that created districts after NFHS-5, a district's surveyed area may be larger than today's district of the same name. Those MPI values carry a boundary note, and new districts show *no value for this region*.

## Derived indicators

| Indicator | Formula | Guard |
|---|---|---|
| `share_primary` | (agriculture + mining) ÷ total GVA × 100 | every one of the 11 industries and the total are present, and the industries sum to the total within 0.5% |
| `share_secondary` | (manufacturing + utilities + construction) ÷ total GVA × 100 | same |
| `share_tertiary` | (trade & hotels + transport & communication + financial + real estate & professional + other services + public administration) ÷ total GVA × 100 | same |

Region-years that fail a guard are logged (`sector_share_incomplete`, `sector_sum_mismatch`) and have no share.

## Comparisons

`GET /api/v1/economy/compare` returns, per indicator, `status`:

- **blocked**: fewer than two regions have the indicator at their level (regions at unsupported levels are listed with the reason); totals (aggregation `sum`, e.g. GSDP, GVA, factories) compared across different levels; or no common reporting period.
- **caution**: comparable, with disclosed differences: different revision stages in the latest common period, territory or boundary notes, survey sampling error, regions left out.
- **ok**: comparable.

Indicators on different base years (e.g. state GSDP on 2011-12 and India's GDP on 2022-23) are never drawn on one axis; the response includes a cross-indicator note. Sector-composition comparisons use the latest year every selected region reports.

## Known limitations

- State accounts are on base 2011-12, while India's GDP moved to base 2022-23 in February 2026. State series on the new base are not yet in the API.
- Latest years are advance or provisional estimates and change with revisions.
- Survey estimates (PLFS, NFHS, ASI) have sampling error that the API does not publish.
- No District Domestic Product; no crop, banking, road, export or MSME series (see the matrix).
- District coverage is limited to NITI MPI (2015-16, 2019-21) and Census 2011.
