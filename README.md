# Raster Point Sampling Tool

A QGIS 4.x / Qt6 Python plugin for deterministic survey grids, native raster
sampling, and Shapefile export. Target runtime: QGIS 4.2.3.

## Features

- Projected output CRS with QGIS conversion from metres or international feet,
  including CRS definitions using US survey feet.
- Independent decimal X/Y intervals; lower-left alignment and integer indices.
- Polygon features, multipart areas, holes and overlapping boundaries.
- Raster extent or selected-band valid-data boundaries, independent of the DEM.
- Native `native:rastersampling`, checked at runtime, with explicit band mapping.
- Exactly `X`, `Y` and the requested sample field; NULL retained by default.
- Streaming point writing, prepared geometry index, background QgsTask,
  cancellation and staged output replacement with rollback on ordinary I/O errors.
- Optional project loading and completion counts.

## Requirements and installation

QGIS 4.2.3 with its bundled Python 3, Qt6, native Processing provider and GDAL.
There are no additional runtime Python dependencies. Install the ZIP under
`dist/` using **Plugins → Manage and Install Plugins → Install from ZIP**.
See [INSTALLATION.md](INSTALLATION.md).

## Quick start

1. Add the input raster and polygon/raster boundary to QGIS.
2. Open **Raster → Raster Point Sampling Tool** (or its toolbar icon).
3. Select output projected CRS, then metres or international feet.
4. Select the sampling raster, boundary, band and sample field name.
5. Set X and Y spacing, choose a Shapefile and click Generate.
6. Review generated, valid, NULL and exported counts. Output loads by default.

Example: a DEM in UTM zone 35S and a survey polygon can produce a 10 m × 10 m
elevation grid with fields `X`, `Y`, `ELEVATION` in EPSG:32735.

Numeric rasters readable by QGIS are supported. The provider must implement
point sampling; remote services may have additional latency or limitations.
Vector boundaries must contain valid polygons. Reprojected input layers are
transformed, never relabelled with another CRS.

## Development and validation

Run `tools/run_tests.py` using the target installation's `python-qgis` launcher;
pytest is a development dependency. `tools/probe_qgis.py` reports the installed
API signature. Run `build_plugin.py` with Python 3 to create the installable ZIP.
See [QA_REPORT.md](QA_REPORT.md) for actual checks and limitations.

## Limits

- Shapefile DBF stores fixed decimal text. Output doubles use width 33 with 15
  decimal places, subject to DBF limits; IEEE bit-for-bit round trips and very
  large/small scientific values cannot be guaranteed. Values beyond the field
  width or with more than 1e-14 relative fixed-decimal loss are rejected. Values are not deliberately
  cast to integers or rounded in Python. X/Y derive from the final geometry.
- Sampling is native nearest-pixel behavior, not interpolation. Raster edges
  follow provider conventions: the outer east/south edge can have NULL samples.
- Projected spacing is map-grid distance, not terrain or geodesic ground distance.
  Pick a suitable local projected CRS and verify vertical units separately.
- Transformed polygon edges are densified into 32 segments before transformation.
  This is a numerical approximation; dateline, polar or discontinuous projections
  and global survey extents should be preprocessed into suitable local boundaries.
- Polygon boundaries are included, including hole ring edges; hole interiors are excluded.
- Native raster sampling processes every band before the selected band is exported.
- GDAL boundary masks use affine georeferencing. Masked GCP/RPC/geolocation
  datasets must first be warped to a regular GeoTIFF; the tool rejects them with guidance.
- Boundary spatial indexing uses memory proportional to polygon geometry size.
  Point generation and export stream features; no coordinate mesh is allocated.
- A warning threshold defaults to one million candidates; an approved estimate
  becomes a strict worker limit. If transformed geometry exceeds that conservative
  estimate, the run stops safely; increase the threshold and rerun.
- Multi-file Shapefile replacement is rollback-capable on caught I/O failures,
  but cannot be atomic against power loss. Do not edit a destination concurrently.
- Work is cooperatively cancellable. Native/provider calls may take time to return.
