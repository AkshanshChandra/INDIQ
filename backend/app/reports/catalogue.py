"""Report templates: which indicators and sections a report of each kind starts from.

Templates are starting points; the planner keeps only indicators that INDIQ stores for the requested regions and
levels, and lists the rest as missing. Depth controls how much of the template is used.
"""

TEMPLATES: dict[str, dict] = {
    "economic": {"label": "Economic report", "category": "economic",
                 "state": ["gdp_current", "pc_nsdp_current", "gdp_growth_real", "share_primary", "share_secondary", "share_tertiary", "plfs_ur", "plfs_lfpr",
                           "asi_gva", "gva_manufacturing_current"],
                 "country": ["gdp_current_b2022", "gdp_growth_real_b2022", "share_primary", "share_secondary", "share_tertiary", "plfs_ur", "plfs_lfpr"],
                 "district": ["mpi_headcount", "urban_share", "population_density"]},
    "development": {"label": "Development report", "category": "development",
                    "state": ["mpi_headcount", "mpi_intensity", "nfhs_hh_electricity", "nfhs_improved_water", "nfhs_improved_sanitation", "nfhs_clean_fuel",
                              "nfhs_literacy_women", "nfhs_female_schooling", "nfhs_health_insurance", "urban_share"],
                    "country": ["mpi_headcount", "mpi_intensity", "nfhs_hh_electricity", "nfhs_improved_sanitation", "nfhs_clean_fuel", "nfhs_literacy_women"],
                    "district": ["mpi_headcount", "mpi_intensity", "mpi_index", "urban_share", "population_density", "sex_ratio"]},
    "environmental": {"label": "Environmental report", "category": "environmental",
                      "state": ["aqi", "pm25_subindex", "pm10_subindex", "rainfall_jjas", "rainfall_annual"],
                      "country": ["aqi", "pm25_subindex", "rainfall_jjas", "rainfall_annual"],
                      "district": ["aqi", "pm25_subindex", "rainfall_jjas", "rainfall_annual"]},
    "agriculture": {"label": "Agriculture report", "category": "economic",
                    "state": ["gva_agriculture_current", "gva_agri_crops_current", "gva_agri_livestock_current", "gva_agri_fishing_current", "share_primary",
                              "rainfall_jjas", "plfs_lfpr_rural"],
                    "country": ["gva_agriculture_current", "gva_agri_crops_current", "gva_agri_livestock_current", "share_primary", "rainfall_jjas"],
                    "district": ["rainfall_jjas", "rainfall_annual", "urban_share"]},
    "general": {"label": "Standard analytical report", "category": "general",
                "state": ["gdp_current", "pc_nsdp_current", "gdp_growth_real", "share_tertiary", "plfs_ur", "mpi_headcount", "nfhs_hh_electricity",
                          "nfhs_improved_sanitation", "nfhs_literacy_women", "rainfall_jjas", "aqi", "urban_share"],
                "country": ["gdp_current_b2022", "gdp_growth_real_b2022", "plfs_ur", "mpi_headcount", "nfhs_hh_electricity", "rainfall_jjas", "aqi"],
                "district": ["mpi_headcount", "mpi_intensity", "urban_share", "population_density", "sex_ratio", "rainfall_jjas"]},
}
# Report types offered in the UI map to a template and a depth.
REPORT_TYPES = {
    "executive": ("general", "summary"), "standard": ("general", "standard"), "detailed": ("general", "detailed"),
    "comparison": ("general", "standard"), "economic": ("economic", "standard"), "environmental": ("environmental", "standard"),
    "development": ("development", "standard"), "agriculture": ("agriculture", "standard"),
}
DEPTH_INDICATORS = {"summary": 5, "standard": 8, "detailed": 12}
SECTIONS = ["executive_summary", "scope_methodology", "regional_overview", "indicator_analysis", "comparison", "distribution", "key_findings",
            "conclusions", "limitations", "sources"]
SECTION_LABEL = {"executive_summary": "Executive summary", "scope_methodology": "Scope and methodology", "regional_overview": "Regional overview",
                 "indicator_analysis": "Indicator analysis", "comparison": "Comparison", "distribution": "Distribution across regions",
                 "key_findings": "Key findings", "conclusions": "Conclusions", "limitations": "Data limitations", "sources": "Sources and references"}
DEFAULT_SECTIONS = {
    "summary": ["executive_summary", "regional_overview", "key_findings", "limitations", "sources"],
    "standard": ["executive_summary", "scope_methodology", "regional_overview", "indicator_analysis", "comparison", "key_findings", "conclusions",
                 "limitations", "sources"],
    "detailed": SECTIONS,
}
KEYWORDS = [  # rule-based interpretation when Gemini is not available
    ("environmental", ("air", "pollution", "aqi", "pm2.5", "pm10", "rain", "monsoon", "climate", "environment")),
    ("agriculture", ("agricultur", "farm", "crop", "livestock", "fishing", "rural economy")),
    ("development", ("poverty", "development", "living standard", "sanitation", "electricity", "literacy", "mpi", "household")),
    ("economic", ("econom", "gdp", "gsdp", "income", "growth", "industry", "employment", "jobs", "unemployment")),
]
