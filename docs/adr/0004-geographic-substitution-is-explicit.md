# ADR 0004: Geographic substitutions are always explicit

**Status:** accepted

Some indicators do not exist at the level a user asks for. Monitoring-network cities have no polygons, so their rainfall or population can only come from a containing district. Census 2011 districts may have been redrawn since.

Rules:
* City → the district containing most of its stations, with a `note` naming that district **and any other districts its stations span**.
* Census values attach to current regions only after an area check (±20%), with documented, cited overrides.
* The compare service flags missing data, non-overlapping time spans and totals across mismatched levels instead of silently plotting them.
