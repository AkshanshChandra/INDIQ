# ADR 0003: Do spatial work in PostGIS rather than GeoPandas

**Status:** accepted

Every spatial operation (district→state assignment, station→district joins, grid-cell→region membership, area checks, web simplification) runs in PostGIS next to the data, using GiST indexes. The backend therefore needs neither GeoPandas nor GDAL/Shapely wheels, which keeps the Docker image and dependency surface small. Grid aggregation uses NumPy/SciPy sparse matrices built from PostGIS cell memberships.
