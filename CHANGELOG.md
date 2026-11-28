# Changelog

Changes are grouped by version. Version numbers match
`raster_point_sampling/metadata.txt`; dates use YYYY-MM-DD.

### Changed

- Expanded installation instructions for GitHub release assets, source builds,
  manual installation, upgrades, troubleshooting and contributor tests.
- Expanded `.gitignore` for Python environments, caches, packaging output,
  local GIS results and editor files while keeping QA evidence eligible for Git.

## [1.0.0] - 2026-11-27

### Added

- Initial Raster Point Sampling Tool implementation targeting QGIS 4.2.3,
  Python 3 and Qt6 through `qgis.PyQt`.
- QGIS-native dialog with CRS and layer selectors, band selection, output field
  validation, progress feedback and completion statistics.
- Projected output CRS validation and QGIS-based conversion from metres or
  international feet into CRS map units, including US survey feet.
- Deterministic grids with independent positive decimal X/Y spacing, integer
  grid indices and lower-left boundary alignment.
- Polygon boundary filtering supporting multiple features, multipart areas,
  holes, boundary edges and overlapping polygons without duplicate points.
- Raster boundary extent and selected-band valid-data modes, with NoData and
  GDAL mask checks and support for different input CRSs.
- Temporary point Shapefile creation followed by `native:rastersampling`, with
  runtime signature validation and checked mapping of the selected band.
- Final point Shapefiles containing exactly `X`, `Y` and the requested sample
  field, with output CRS and UTF-8 encoding.
- NULL sample retention by default, optional NULL exclusion and optional
  loading of the final layer into the QGIS project.
- Background processing with `QgsTask`, cooperative cancellation, streaming
  point writing, candidate-count warnings and temporary-file cleanup.
- Staged output verification and sidecar replacement with rollback on handled
  I/O failures and backup preservation if recovery fails.
- Automated PyQGIS/GDAL tests, API inspection tools, archive-loading checks,
  a reproducible plugin ZIP builder, user documentation and MIT license.

### Validation

- Recorded 11 passing automated tests using QGIS 4.2.3 and Qt 6.11 on Windows.
- Checked ZIP extraction, discovery, loading, dialog opening and unloading
  through QGIS's plugin loader in an offscreen Qt application with a test interface.

### Known limitations

- Shapefile DBF numeric precision is limited; exact IEEE double round trips
  are not guaranteed, and materially unrepresentable values are rejected.
- Transformed polygon edges use a limited densification approximation.
- Cancellation may wait for native/provider calls.
- Desktop installation clicks, large production datasets, other QGIS versions
  and Linux/macOS were not manually validated for this release.
- Plugin does not restore default parameters after use. 
