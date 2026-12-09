# syntax=docker/dockerfile:1
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG VITE_API_BASE=/api/v1
ENV VITE_API_BASE=$VITE_API_BASE
# Base map: an OpenMapTiles-schema TileJSON URL, or "none". Glyphs: a {fontstack}/{range} URL, or "none".
# If you change the host, update connect-src in nginx.conf.
ARG VITE_BASEMAP_TILEJSON=https://tiles.openfreemap.org/planet
ARG VITE_MAP_GLYPHS=https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf
ENV VITE_BASEMAP_TILEJSON=$VITE_BASEMAP_TILEJSON VITE_MAP_GLYPHS=$VITE_MAP_GLYPHS
RUN npx vite build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY security-headers.conf /etc/nginx/snippets/security-headers.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD wget -qO- http://localhost/ >/dev/null || exit 1
