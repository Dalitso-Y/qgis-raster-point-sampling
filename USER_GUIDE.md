# User guide

## Parameters in workflow order

**Output CRS:** defaults to the project CRS. Select a valid projected CRS. The
tool shows its identifier and description; geographic degrees are rejected.
All final point geometries and X/Y values use this CRS. Source layers keep their
original CRS and are transformed using the project's transform context.

**Spacing units:** Metric means metres; Imperial means international feet.
QGIS's unit conversion API converts these into CRS map units, including US
survey feet. The displayed suffix describes the entered distance, not raster units.
Changing this choice changes the interpretation of the numbers; it does not
automatically preserve the previously entered physical distance.

**Input raster:** choose a loaded QGIS raster. The information line shows CRS,
extent, pixel dimensions, pixel resolution and band count. Numeric band values
are sampled directly; color ramps and display symbology are irrelevant.

**Boundary:** choose a polygon vector layer or a raster. All vector features are
used, regardless of selection; current edits are snapshotted. Layer subset filters
are honored. Multipart/disjoint polygons and holes are supported. Overlap does not
duplicate points. Invalid or empty polygon features require correction first.
Transformed polygon edges are densified before geometry transformation.

For raster boundaries choose **Full raster extent** or **Valid-data footprint**.
In valid-data mode select the boundary raster band. Each grid point is inverse
transformed into this raster and checked for NoData/invalid masks. A boundary
raster may differ from the sampling raster in source, resolution and CRS.

**Sampling band:** defaults to Band 1; names are supplied by the raster provider.
The native QGIS algorithm samples every band. The tool checks the generated
schema and maps the requested band by position and expected prefix/number.
Only this band's result reaches the final Shapefile. Changing a prefix does not
select a band.

**Output field:** 1–10 ASCII letters, digits or underscores, starting with a
letter. Names X, Y, FID and OGC_FID are reserved case-insensitively. Invalid names
are rejected rather than silently truncated. Examples: ELEVATION, HEIGHT, VALUE.

**X and Y spacing:** separate positive decimal distances. Candidate coordinates
are `xmin + i*dx`, `ymin + j*dy` for nonnegative integer indices, proceeding from
south to north, west to east. The origin is the transformed boundary bounding
box's lower-left, even if that corner lies outside the polygon. Boundary filtering
then removes candidates. Polygon edges and hole ring edges are included; hole
interiors are excluded. Floating point tolerance (1e-9 spacing or eight coordinate
ULPs) applies to axis counts; exact prepared intersection determines polygon membership.
Very small spacing relative to coordinate magnitude is rejected.

**Candidate warning threshold:** defaults to 1,000,000 and is saved in QGIS
settings. The estimate covers the whole bounding box, before clipping. Above the
threshold you can approve continuation or increase spacing. Two billion candidates
is the maximum accepted preflight estimate; practical Shapefile/disk limits are lower.

**Shapefile:** choose a path ending in `.shp` in an existing directory. Existing
datasets require explicit replacement confirmation. Remove a loaded destination
layer before overwriting. The tool stages all files, checks schema/CRS/count and
required components, then publishes. Temporary point Shapefiles and native sampling
outputs are removed on success, cancellation and reported failures.

**Add output layer:** enabled by default. Project changes occur on the GUI thread
after the task completes. Disabling this option writes files without loading them.

**Exclude NULL samples:** disabled by default. Points outside raster coverage,
at NoData pixels or at invalid provider sample locations retain NULL values.
NULL is never replaced with zero. When enabled these points are omitted from
export, but their count remains in the completion report. An all-NULL result may
therefore produce a valid empty final Shapefile.

## Output attributes

| Field | Meaning |
|---|---|
| X | Final point easting / X coordinate in selected CRS map units |
| Y | Final point northing / Y coordinate in selected CRS map units |
| User field | Actual selected raster band's numeric value or NULL |

These are double fields with 15 decimal places in DBF. Shapefile is a fixed-decimal
format and cannot preserve every IEEE double exactly; see README limitations.
No final ID or all-band sampling attributes are added. An intermediate-only
GRID_ID permits a valid temporary DBF and is dropped before final export.

## Example elevation survey

Load a numeric DEM and a valid survey polygon. Choose EPSG:32735 if suitable for
the location, metric units, the DEM, the survey boundary, Band 1, and field
ELEVATION. Enter X=5 and Y=10 for a rectangular grid. Select `survey_samples.shp`
and Generate. Review valid and NULL counts, verify a few sampled pixels and
confirm the DEM's vertical datum/units independently before using the values.

The progress display identifies boundary preparation, point generation, native
sampling and export. Cancel requests safe termination; cleanup may wait for the
current native/provider call. The completion report lists generated grid points,
valid and NULL samples, exported points, path, CRS and entered X/Y distances.
