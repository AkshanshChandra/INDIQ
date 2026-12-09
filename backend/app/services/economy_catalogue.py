"""Static reference for the Economic Intelligence module.

* ``CATEGORIES``: the thematic sections (stored in ``indicator_categories`` by the economy adapters).
* ``SECTOR_GROUPS``: how INDIQ groups MoSPI's GSVA industries into primary / secondary / tertiary sectors.
* ``AVAILABILITY``: the indicator availability matrix. One entry per indicator family the module was asked
  to cover, with the source investigated, what it publishes and whether INDIQ integrates it. Coverage, years
  and observation counts for integrated entries are filled in live from the database by
  ``app.services.economy.availability``; nothing here is a statistic.

Every "not integrated" row records why (no machine-readable source, access blocked, partial coverage) so the
UI can show an explicit unavailable state instead of substituting another level's data.
"""

CATEGORIES = [
    {"id": "econ-performance", "name": "Economic performance",
     "description": "Domestic product, value added, per capita income, growth and sector composition (MoSPI National Accounts Statistics)."},
    {"id": "econ-industry", "name": "Industry and business",
     "description": "Registered factories, industrial employment, output and value added (Annual Survey of Industries) and industry value added."},
    {"id": "econ-agriculture", "name": "Agriculture",
     "description": "Value added by agriculture, crops, livestock, forestry and fishing (National Accounts)."},
    {"id": "econ-employment", "name": "Employment",
     "description": "Labour force participation, worker population ratio and unemployment, rural and urban (Periodic Labour Force Survey)."},
    {"id": "econ-infrastructure", "name": "Infrastructure and development",
     "description": "Household electricity, drinking water, sanitation and internet use (National Family Health Survey)."},
    {"id": "econ-living", "name": "Living standards",
     "description": "Multidimensional poverty (NITI Aayog), literacy, health and household amenities (NFHS), population and urbanisation (Census 2011)."},
]
CATEGORY_IDS = {c["id"] for c in CATEGORIES}

# MoSPI GSVA industry codes (NAS API industry_code) -> INDIQ indicator slug, label and broad sector.
# Grouping follows the convention used in MoSPI/RBI state tables: primary = agriculture + mining;
# secondary = manufacturing + utilities + construction; tertiary = all services.
INDUSTRIES = [
    (1, "agriculture", "Agriculture, livestock, forestry and fishing", "primary"),
    (2, "mining", "Mining and quarrying", "primary"),
    (3, "manufacturing", "Manufacturing", "secondary"),
    (4, "utilities", "Electricity, gas, water supply and other utilities", "secondary"),
    (5, "construction", "Construction", "secondary"),
    (7, "trade_hotels", "Trade, repair, hotels and restaurants", "tertiary"),
    (8, "transport_comm", "Transport, storage and communication", "tertiary"),
    (10, "financial", "Financial services", "tertiary"),
    (11, "real_estate", "Real estate, ownership of dwellings and professional services", "tertiary"),
    (14, "other_services", "Other services", "tertiary"),
    (18, "public_admin", "Public administration", "tertiary"),
]
SECTOR_GROUPS = {
    "primary": {"label": "Primary", "industries": [s for _, s, _, g in INDUSTRIES if g == "primary"]},
    "secondary": {"label": "Secondary", "industries": [s for _, s, _, g in INDUSTRIES if g == "secondary"]},
    "tertiary": {"label": "Tertiary", "industries": [s for _, s, _, g in INDUSTRIES if g == "tertiary"]},
}
# Agriculture sub-industries (NAS subindustry_code under industry 1).
AGRI_SUBINDUSTRIES = [(1, "crops", "Crops"), (2, "livestock", "Livestock"), (3, "forestry", "Forestry and logging"), (4, "fishing", "Fishing and aquaculture")]

VALUE_KIND_LABEL = {
    "official_estimate": "Official estimate",
    "survey_estimate": "Survey estimate",
    "census_count": "Census enumeration",
    "derived": "Derived by INDIQ",
    "allocated_estimate": "Allocated estimate",
    "observed": "Observed",
}

MOSPI_API = "https://api.mospi.gov.in"
NAS_SOURCE = "https://esankhyiki.mospi.gov.in/macroindicators?product=nas"
PLFS_SOURCE = "https://esankhyiki.mospi.gov.in/macroindicators?product=plfs"
ASI_SOURCE = "https://esankhyiki.mospi.gov.in/macroindicators?product=asi"
NFHS_SOURCE = "https://esankhyiki.mospi.gov.in/macroindicators?product=nfhs"
MPI_SOURCE = "https://www.niti.gov.in/sites/default/files/2023-08/India-National-Multidimentional-Poverty-Index-2023.pdf"
DDP_GUIDELINE = "https://www.mospi.gov.in/uploads/NssReports/Guideline%20for%20compilation%20of%20DDP%20estimates.pdf"
RBI_HANDBOOK = "https://www.rbi.org.in/Scripts/AnnualPublications.aspx?head=Handbook%20of%20Statistics%20on%20Indian%20States"

# status: integrated | partial | not_integrated
AVAILABILITY: list[dict] = [
    # ---------------------------------------------------------------- A. economic performance
    {"key": "gsdp", "family": "GDP and GSDP", "category": "econ-performance", "indicators": ["gdp_current", "gdp_constant"],
     "source": "MoSPI National Accounts Statistics (eSankhyiki API), compiled from State DES estimates", "source_url": NAS_SOURCE,
     "levels": ["country", "state"], "frequency": "Annual (fiscal year, April–March)", "unit": "₹ crore", "access": "Public REST API (api.mospi.gov.in), no key",
     "status": "integrated",
     "limitations": "State series use base year 2011-12. India's GDP moved to base 2022-23 in February 2026; states are expected to follow. "
                    "Latest years are advance or provisional estimates and are revised. Assam, Haryana, Nagaland and Ladakh have GSVA but no GSDP rows in the API."},
    {"key": "gdp_2022", "family": "GDP, new series (base 2022-23)", "category": "econ-performance", "indicators": ["gdp_current_b2022", "gdp_constant_b2022", "gdp_growth_real_b2022"],
     "source": "MoSPI National Accounts Statistics (eSankhyiki API)", "source_url": NAS_SOURCE, "levels": ["country"],
     "frequency": "Annual", "unit": "₹ crore", "access": "Public REST API", "status": "integrated",
     "limitations": "National only. Not comparable with the 2011-12 base state series; INDIQ keeps the two on separate comparability keys."},
    {"key": "gsva", "family": "Gross State Value Added", "category": "econ-performance", "indicators": ["gva_total_current"],
     "source": "MoSPI National Accounts Statistics", "source_url": NAS_SOURCE, "levels": ["country", "state"], "frequency": "Annual",
     "unit": "₹ crore (API publishes ₹ lakh; converted)", "access": "Public REST API", "status": "integrated",
     "limitations": "Current prices only in INDIQ. Industry detail is not available for every state in every year."},
    {"key": "nsdp", "family": "Net State Domestic Product", "category": "econ-performance", "indicators": ["nsdp_current", "nsdp_constant"],
     "source": "MoSPI National Accounts Statistics", "source_url": NAS_SOURCE, "levels": ["state"], "frequency": "Annual", "unit": "₹ crore",
     "access": "Public REST API", "status": "integrated", "limitations": "No national NDP row in the state table; national NDP is not integrated."},
    {"key": "pcnsdp", "family": "Per capita income (per capita NSDP)", "category": "econ-performance", "indicators": ["pc_nsdp_current", "pc_nsdp_constant"],
     "source": "MoSPI National Accounts Statistics", "source_url": NAS_SOURCE, "levels": ["state"], "frequency": "Annual", "unit": "₹",
     "access": "Public REST API", "status": "partial",
     "limitations": "State level only. The API does not publish all-India per capita net national income, so a national comparison is not offered."},
    {"key": "growth", "family": "Economic growth rates", "category": "econ-performance", "indicators": ["gdp_growth_real", "gdp_growth_nominal"],
     "source": "MoSPI National Accounts Statistics (published growth rates)", "source_url": NAS_SOURCE, "levels": ["country", "state"],
     "frequency": "Annual", "unit": "%", "access": "Public REST API", "status": "integrated",
     "limitations": "Growth rates are as published by MoSPI, not recomputed. They can differ slightly from growth computed from rounded levels."},
    {"key": "sectors", "family": "Sector-wise contribution and primary/secondary/tertiary composition", "category": "econ-performance",
     "indicators": ["share_primary", "share_secondary", "share_tertiary"],
     "source": "Derived by INDIQ from MoSPI GSVA by industry (current prices)", "source_url": NAS_SOURCE, "levels": ["country", "state"],
     "frequency": "Annual", "unit": "% of GSVA", "access": "Public REST API + INDIQ derivation", "status": "integrated",
     "limitations": "A share is computed only when every industry is reported for that state and year; otherwise it is left empty."},
    {"key": "ddp", "family": "District Domestic Product (GDDP, NDDP, district per capita income)", "category": "econ-performance", "indicators": [],
     "source": "State Directorates of Economics and Statistics (district income publications); MoSPI uniform DDP guideline, base 2022-23 (June 2026)",
     "source_url": DDP_GUIDELINE, "levels": ["district"], "frequency": "Annual, state-specific", "unit": "₹ lakh / ₹ crore", "access": "PDF publications per state",
     "status": "not_integrated",
     "limitations": "No national, machine-readable DDP dataset exists. MoSPI's June 2026 guideline standardises compilation on base 2022-23, but DDP is "
                    "still published by each state DES (26 states/UTs compile it), mostly as PDF tables with differing bases and vintages. "
                    "INDIQ does not substitute state GSDP for districts and does not allocate state totals to districts."},
    # ---------------------------------------------------------------- B. industry and business
    {"key": "asi", "family": "Registered factories, industrial employment, output and value added", "category": "econ-industry",
     "indicators": ["asi_factories", "asi_workers", "asi_persons_engaged", "asi_output", "asi_gva", "asi_fixed_capital"],
     "source": "MoSPI Annual Survey of Industries (eSankhyiki API)", "source_url": ASI_SOURCE, "levels": ["country", "state"],
     "frequency": "Annual (fiscal year)", "unit": "count / ₹ crore", "access": "Public REST API", "status": "integrated",
     "limitations": "Covers factories registered under the Factories Act (organised manufacturing), not MSMEs or informal units. NIC-2008 series only."},
    {"key": "industry_gva", "family": "Manufacturing and industry value added", "category": "econ-industry",
     "indicators": ["gva_manufacturing_current", "gva_mining_current", "gva_construction_current", "gva_utilities_current"],
     "source": "MoSPI National Accounts Statistics", "source_url": NAS_SOURCE, "levels": ["country", "state"], "frequency": "Annual", "unit": "₹ crore",
     "access": "Public REST API", "status": "integrated", "limitations": "Covers organised and unorganised activity; not comparable with ASI GVA."},
    {"key": "msme", "family": "MSME activity", "category": "econ-industry", "indicators": [], "source": "Udyam registrations (Ministry of MSME)",
     "source_url": "https://udyamregistration.gov.in/", "levels": ["state", "district"], "frequency": "Continuous", "unit": "count",
     "access": "Dashboard only", "status": "not_integrated",
     "limitations": "Registration counts are published on a dashboard without a documented public API or bulk download; registrations are not activity."},
    {"key": "clusters", "family": "Industrial clusters", "category": "econ-industry", "indicators": [], "source": "No consolidated official dataset found",
     "source_url": None, "levels": [], "frequency": "—", "unit": "—", "access": "—", "status": "not_integrated",
     "limitations": "No verified machine-readable list of industrial clusters with geography was found."},
    {"key": "exports", "family": "State-wise exports", "category": "econ-industry", "indicators": [], "source": "RBI Handbook of Statistics on Indian States, Table 177 (DGCI&S)",
     "source_url": RBI_HANDBOOK, "levels": ["state"], "frequency": "Annual", "unit": "₹ crore", "access": "PDF on rbidocs.rbi.org.in (bot-protected)",
     "status": "not_integrated",
     "limitations": "RBI's document server answers automated requests with a JavaScript challenge, which INDIQ does not bypass. Planned once a reachable machine-readable copy exists."},
    {"key": "investment", "family": "Investment indicators", "category": "econ-industry", "indicators": ["asi_fixed_capital"],
     "source": "ASI fixed capital (registered factories) only", "source_url": ASI_SOURCE, "levels": ["country", "state"], "frequency": "Annual", "unit": "₹ crore",
     "access": "Public REST API", "status": "partial",
     "limitations": "No reliable state-wise investment series (e.g. FDI by state is reported by RBI regional office, not by state). Only factory fixed capital is shown."},
    # ---------------------------------------------------------------- C. agriculture
    {"key": "agri_gva", "family": "Agricultural value added (crops, livestock, forestry, fishing)", "category": "econ-agriculture",
     "indicators": ["gva_agriculture_current", "gva_agri_crops_current", "gva_agri_livestock_current", "gva_agri_forestry_current", "gva_agri_fishing_current"],
     "source": "MoSPI National Accounts Statistics", "source_url": NAS_SOURCE, "levels": ["country", "state"], "frequency": "Annual", "unit": "₹ crore",
     "access": "Public REST API", "status": "integrated", "limitations": "Value added, not physical output."},
    {"key": "crops", "family": "Crop production, area and yield", "category": "econ-agriculture", "indicators": [],
     "source": "Directorate of Economics & Statistics (DA&FW) — UPAg / data.desagri.gov.in; RBI Handbook Tables 58–88", "source_url": "https://data.desagri.gov.in/",
     "levels": ["state", "district"], "frequency": "Annual / seasonal", "unit": "tonnes, hectares, kg/ha", "access": "Portal (timed out during integration); RBI PDFs bot-protected",
     "status": "not_integrated", "limitations": "data.desagri.gov.in did not respond during integration (December 2026). Planned."},
    {"key": "irrigation", "family": "Irrigation coverage and land use", "category": "econ-agriculture", "indicators": [],
     "source": "Land Use Statistics (DA&FW); RBI Handbook Tables 53–57", "source_url": RBI_HANDBOOK, "levels": ["state"], "frequency": "Annual",
     "unit": "thousand hectares", "access": "PDF (bot-protected)", "status": "not_integrated", "limitations": "No reachable machine-readable source found."},
    {"key": "livestock", "family": "Livestock statistics", "category": "econ-agriculture", "indicators": ["gva_agri_livestock_current"],
     "source": "Livestock value added (NAS) only; Livestock Census counts not integrated", "source_url": NAS_SOURCE, "levels": ["country", "state"],
     "frequency": "Annual", "unit": "₹ crore", "access": "Public REST API", "status": "partial",
     "limitations": "Animal counts (20th/21st Livestock Census) and milk/egg production are not integrated."},
    # ---------------------------------------------------------------- D. employment
    {"key": "plfs", "family": "Labour force participation, worker population ratio, unemployment (rural/urban)", "category": "econ-employment",
     "indicators": ["plfs_lfpr", "plfs_wpr", "plfs_ur", "plfs_lfpr_rural", "plfs_lfpr_urban", "plfs_ur_rural", "plfs_ur_urban", "plfs_wpr_rural", "plfs_wpr_urban", "plfs_lfpr_female"],
     "source": "MoSPI Periodic Labour Force Survey, annual calendar-year estimates (eSankhyiki API)", "source_url": PLFS_SOURCE, "levels": ["country", "state"],
     "frequency": "Annual (calendar year, from 2022)", "unit": "%", "access": "Public REST API", "status": "integrated",
     "limitations": "Usual status (principal + subsidiary), persons aged 15+. Sample survey: small states and UTs have wide sampling error. No district estimates."},
    {"key": "plfs_ay", "family": "PLFS agricultural-year series (2017-18 to 2023-24)", "category": "econ-employment",
     "indicators": ["plfs_lfpr_ay", "plfs_wpr_ay", "plfs_ur_ay"], "source": "MoSPI Periodic Labour Force Survey, annual reports (July–June)", "source_url": PLFS_SOURCE,
     "levels": ["country", "state"], "frequency": "Annual (July–June)", "unit": "%", "access": "Public REST API", "status": "integrated",
     "limitations": "July–June reference years are not merged with calendar-year estimates; they are separate indicators."},
    {"key": "organised", "family": "Organised and unorganised sector employment", "category": "econ-employment", "indicators": ["asi_persons_engaged"],
     "source": "ASI persons engaged (registered factories) only", "source_url": ASI_SOURCE, "levels": ["country", "state"], "frequency": "Annual", "unit": "persons",
     "access": "Public REST API", "status": "partial",
     "limitations": "Only registered manufacturing employment is integrated. PLFS informal-employment shares are not yet integrated."},
    # ---------------------------------------------------------------- E. infrastructure
    {"key": "electricity", "family": "Electricity access", "category": "econ-infrastructure", "indicators": ["nfhs_hh_electricity"],
     "source": "National Family Health Survey 4 and 5 (eSankhyiki API)", "source_url": NFHS_SOURCE, "levels": ["country", "state"],
     "frequency": "Survey rounds (2015-16, 2019-21)", "unit": "% of population", "access": "Public REST API", "status": "integrated",
     "limitations": "Access, not availability or hours of supply. NFHS district fact sheets exist as PDFs and are not integrated."},
    {"key": "water_sanitation", "family": "Drinking water and sanitation", "category": "econ-infrastructure", "indicators": ["nfhs_improved_water", "nfhs_improved_sanitation", "nfhs_clean_fuel"],
     "source": "National Family Health Survey 4 and 5", "source_url": NFHS_SOURCE, "levels": ["country", "state"], "frequency": "Survey rounds", "unit": "%",
     "access": "Public REST API", "status": "integrated", "limitations": "State level only in the API."},
    {"key": "internet", "family": "Internet and digital connectivity", "category": "econ-infrastructure", "indicators": ["nfhs_internet_women", "nfhs_internet_men"],
     "source": "National Family Health Survey 5 (adults 15–49 who ever used the internet)", "source_url": NFHS_SOURCE, "levels": ["country", "state"],
     "frequency": "Survey round 2019-21", "unit": "%", "access": "Public REST API", "status": "partial",
     "limitations": "Ever-use of the internet by adults 15–49, not connections or network coverage. TRAI subscription data is by telecom circle, not state."},
    {"key": "banking", "family": "Banking penetration", "category": "econ-infrastructure", "indicators": [], "source": "RBI Basic Statistical Returns; RBI Handbook Tables 148–159",
     "source_url": RBI_HANDBOOK, "levels": ["state", "district"], "frequency": "Quarterly / annual", "unit": "branches, ₹ crore", "access": "DBIE portal / PDF (not reachable)",
     "status": "not_integrated", "limitations": "dbie.rbi.org.in and rbidocs.rbi.org.in were not reachable for automated access during integration."},
    {"key": "roads", "family": "Road and transport infrastructure", "category": "econ-infrastructure", "indicators": [], "source": "MoRTH Basic Road Statistics; RBI Handbook Tables 140–143",
     "source_url": RBI_HANDBOOK, "levels": ["state"], "frequency": "Annual", "unit": "km", "access": "PDF", "status": "not_integrated",
     "limitations": "No machine-readable state road-length series found on a reachable official endpoint."},
    {"key": "health_infra", "family": "Healthcare and educational infrastructure", "category": "econ-infrastructure", "indicators": [],
     "source": "Health Dynamics of India (MoHFW); UDISE+ (Ministry of Education)", "source_url": "https://udiseplus.gov.in/", "levels": ["state", "district"],
     "frequency": "Annual", "unit": "count", "access": "Portals; UDISE+ via eSankhyiki API", "status": "not_integrated",
     "limitations": "Not integrated in this release. UDISE+ school data is available through the MoSPI API and is the next candidate."},
    # ---------------------------------------------------------------- F. living standards
    {"key": "mpi", "family": "Multidimensional poverty (headcount, intensity, MPI)", "category": "econ-living",
     "indicators": ["mpi_headcount", "mpi_intensity", "mpi_index"],
     "source": "NITI Aayog, National Multidimensional Poverty Index: A Progress Review 2023 (from NFHS-4 and NFHS-5)", "source_url": MPI_SOURCE,
     "levels": ["country", "state", "district"], "frequency": "Per NFHS round (2015-16, 2019-21)", "unit": "% / index (0–1)", "access": "PDF tables, parsed by position and checked arithmetically",
     "status": "integrated",
     "limitations": "District names are matched to current boundaries by name. In states that created districts after 2019-21 the surveyed district may be larger "
                    "than today's district of the same name; such values carry a boundary note. New districts have no value."},
    {"key": "literacy", "family": "Literacy and schooling", "category": "econ-living", "indicators": ["nfhs_literacy_women", "nfhs_literacy_men", "nfhs_female_schooling"],
     "source": "National Family Health Survey 4 and 5", "source_url": NFHS_SOURCE, "levels": ["country", "state"], "frequency": "Survey rounds", "unit": "%",
     "access": "Public REST API", "status": "integrated", "limitations": "Adults 15–49 (survey definition), not the Census literacy rate."},
    {"key": "health", "family": "Health indicators", "category": "econ-living", "indicators": ["nfhs_health_insurance"],
     "source": "National Family Health Survey 4 and 5", "source_url": NFHS_SOURCE, "levels": ["country", "state"], "frequency": "Survey rounds", "unit": "%",
     "access": "Public REST API", "status": "partial", "limitations": "Health insurance coverage only in this release."},
    {"key": "urbanisation", "family": "Urbanisation and population density", "category": "econ-living", "indicators": ["urban_share", "population_density"],
     "source": "Census of India 2011, Table A-01 (already in INDIQ)", "source_url": "https://censusindia.gov.in/nada/index.php/catalog/42526",
     "levels": ["country", "state", "district"], "frequency": "Decennial", "unit": "% / persons per km²", "access": "XLSX download", "status": "integrated",
     "limitations": "2011 figures. Districts redrawn since 2011 have no value. Census 2027 results are not yet published."},
    {"key": "amenities_district", "family": "Household amenities by district (Census 2011 HL-14)", "category": "econ-living", "indicators": [],
     "source": "Census of India 2011, Houselisting table HL-14", "source_url": "https://censusindia.gov.in/nada/index.php/catalog", "levels": ["district"],
     "frequency": "Decennial", "unit": "% of households", "access": "One file per district on NADA", "status": "not_integrated",
     "limitations": "The NADA catalogue lists HL-14 for 429 of 640 Census 2011 districts (e.g. 30 of 71 in Uttar Pradesh), so national district coverage would be incomplete."},
]
