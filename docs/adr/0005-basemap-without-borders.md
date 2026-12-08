# ADR 0005: A base map without third-party borders

**Status:** accepted. Supersedes the "no basemap tiles" part of [ADR 0002](0002-no-basemap-tiles.md).

## Context

ADR 0002 rendered only CivicPulse's own boundary datasets, so the map had no water, roads or towns for orientation. The concern behind that ADR still stands: third-party basemaps draw India's external boundaries in ways that differ from India's official position.

## Decision

* The base map uses **OpenMapTiles-schema vector tiles from [OpenFreeMap](https://openfreemap.org)** (OpenStreetMap data). It needs no API key or account, sets no cookies and has no view limits. Commercial use is permitted.
* CivicPulse ships **its own style** (`frontend/src/components/maps/mapStyle.ts`) and draws only water, rivers and canals, major and minor roads, sea names and town/city names from the base map.
* The style **never draws the tileset's `boundary` layer or its country, state or continent labels.** Every international and administrative line on the map comes from the boundary datasets CivicPulse ingests (DataMeet states, LGD districts via geoBoundaries), which follow India's official extent.
* State and district polygons are served by the API as **Mapbox Vector Tiles generated in PostGIS** (`/api/v1/geo/tiles/{level}/{z}/{x}/{y}.pbf`). Below z7 they use the pre-simplified web geometry; from z7 they use full-resolution polygons, clipped to the tile. Detailed geometry is therefore fetched only for the area in view.
* Attribution: `OpenFreeMap © OpenMapTiles Data from OpenStreetMap` and the boundary sources are always shown in the map's attribution control.

## Configuration and self-hosting

`VITE_BASEMAP_TILEJSON` and `VITE_MAP_GLYPHS` (build-time) point to the tileset and fonts. Set both to `none` to run without any third-party request. The map then falls back to the ADR 0002 rendering: boundaries and data, with no labels. OpenFreeMap publishes weekly planet extracts as PMTiles and MBTiles for anyone who wants to self-host. If you change the host, update `connect-src` in `frontend/nginx.conf`.

## Consequences

* The map now has a runtime dependency on a free public service with no SLA. If the base map fails, the page shows a notice and keeps working with boundaries and data.
* Town names come from OpenStreetMap and are in English where OSM has an English name.
