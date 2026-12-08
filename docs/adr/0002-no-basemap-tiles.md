# ADR 0002: Render maps from sourced boundaries without third-party basemap tiles

**Status:** superseded in part by [ADR 0005](0005-basemap-without-borders.md) (a border-free base map and region labels are now drawn)

International basemap providers depict India's external boundaries in ways that differ from India's official position, and displaying such maps can be legally problematic in India. They also add an external runtime dependency and API keys.

CivicPulse renders only the boundary datasets it ingests (with their licences and attribution) on a themed background. It uses MapLibre GL for the interactive map and a lightweight SVG renderer for the landing page. Map text labels are replaced by tooltips and the region panel, which also avoids a glyph server.

**Consequences:** no streets or terrain context; the map is a data visualisation. A future version could add a self-hosted vector basemap that follows Survey of India boundaries.
