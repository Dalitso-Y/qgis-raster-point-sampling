# Installation

## Requirements

- Target version: **QGIS 4.2.3**, with its bundled Python 3 and Qt6.
- QGIS native Processing algorithms, including `native:rastersampling`.
- GDAL and PyQGIS supplied by the QGIS installation.

No additional Python packages are required to use the plugin. `pytest` is only
needed for development tests. QGIS 3.x is not supported. Other versions and operating systems require
their own validation. The recorded tests used QGIS 4.2.3 on Windows;

## Obtain the plugin ZIP

Open this GitHub repository's **Releases**
page and download the plugin asset named `raster_point_sampling-<version>.zip`.


## Install from ZIP in QGIS 4.2.3

1. Open QGIS 4.2.3.
2. Select **Plugins → Manage and Install Plugins**.
3. Open **Install from ZIP**.
4. Browse to `raster_point_sampling-1.0.0.zip` and click **Install Plugin**.
5. In the **Installed** tab, enable **Raster Point Sampling Tool**.
6. Open **Raster → Raster Point Sampling Tool**, or click its toolbar icon.

Keep the plugin ZIP intact for this method. Its internal layout must be:

```text
raster_point_sampling/
├── __init__.py
├── metadata.txt
├── plugin.py
└── ...
```

`__init__.py` and `metadata.txt` must be directly inside the plugin directory.
Use the archive produced by `build_plugin.py` to obtain the correct layout.

## Manual installation

1. In QGIS, select **Settings → User Profiles → Open Active Profile Folder**.
2. Close QGIS.
3. Inside that profile, open or create `python/plugins`.
4. Copy the source repository's `raster_point_sampling` directory into it, or
   extract that directory from the installable plugin ZIP.
5. Confirm the resulting path is
   `<active-profile>/python/plugins/raster_point_sampling/metadata.txt`.
6. Restart QGIS and enable the plugin in the plugin manager's **Installed** tab.

Keep the directory name `raster_point_sampling`. Avoid nesting it inside a second
repository or package directory. Install into the active user profile rather
than the QGIS program installation directory.

## Build from source

Open a terminal in the repository root: the directory containing
`build_plugin.py`, `LICENSE` and `raster_point_sampling`.

The builder uses only the Python standard library. With Python 3 available:

```text
python build_plugin.py
```

On Windows, you can instead use the QGIS Python launcher. Adjust the installation
path if yours differs:

```powershell
& 'C:\Program Files\QGIS 4.2.3\bin\python-qgis.bat' build_plugin.py
```

For version 1.0.0, the generated archive is:

```text
dist/raster_point_sampling-1.0.0.zip
```

The builder reads the version from `raster_point_sampling/metadata.txt`, packages
the plugin and license, and checks the ZIP's integrity and top-level layout.
Tests, development dependencies and bytecode caches are excluded. `dist/` is
ignored by Git; upload the installable ZIP as a GitHub Release asset.

## First run

1. Add a numeric raster and a polygon or raster boundary layer to the QGIS project.
2. Open the tool and select a suitable projected output CRS.
3. Choose metres or international feet for the entered grid spacing.
4. Choose the sampling raster, boundary, sampling band and output field name.
5. Enter positive X and Y spacing and choose a `.shp` path in a writable directory.
6. Click **Generate Point Grid and Sample Raster** and review the completion counts.

The output loads into the project by default. See [USER_GUIDE.md](USER_GUIDE.md)
for boundary modes, band selection, NoData behavior and output field definitions.

## Upgrade or remove

Let active processing finish or cancel it and wait for cleanup before disabling
the plugin. To upgrade, install the newer plugin ZIP through the plugin manager
and restart QGIS if prompted. For a manual upgrade, close QGIS and replace only
the `raster_point_sampling` directory in the active profile.

To remove the plugin, use **Uninstall Plugin** in the plugin manager, or close
QGIS and remove its package directory from the active profile. Exported
Shapefiles are separate from the plugin installation.

## Troubleshooting

| Issue | Action |
|---|---|
| ZIP does not install or plugin is missing | Use the built plugin ZIP and check its package layout. For manual installation, confirm the active profile and package directory name. |
| Import error for `qgis` or Qt | Run the plugin inside QGIS. Run integration tests with QGIS's configured Python environment. |
| Native sampling algorithm is unavailable | Check that the QGIS installation includes native Processing algorithms. The plugin registers the bundled native provider when absent; no pip `processing` package is required. |
| Output CRS is rejected | Select a valid projected CRS with known linear units. Longitude/latitude degrees are not valid grid-distance units. |
| Coordinate transformation fails | Check the source CRS definitions, output CRS coverage and required datum grids. The plugin disables fallback for its explicit transformations. |
| Output cannot be written or replaced | Choose an existing writable directory. Close or remove layers using the existing destination before replacement. |
| Grid contains no points | Check polygon validity, boundary band and NoData coverage; reduce spacing if appropriate. |
| Many samples are NULL | Check raster coverage, selected band, NoData values and CRS definitions. NULL samples are retained by default. |
| Candidate count or storage use is too large | Increase spacing or reduce the boundary. Allow space for the temporary grid, all-band sampling output and final Shapefile. |

For detailed errors, open **View → Panels → Log Messages** and inspect the
**Raster Point Sampling Tool** and **Processing** entries where available.

## Development tests

These commands are for contributors, not required for installation. From the
repository root, using the QGIS 4.2.3 Python launcher on Windows:

```powershell
& 'C:\Program Files\QGIS 4.2.3\bin\python-qgis.bat' -m pip install --target .test_deps pytest
& 'C:\Program Files\QGIS 4.2.3\bin\python-qgis.bat' -u tools/run_tests.py
& 'C:\Program Files\QGIS 4.2.3\bin\python-qgis.bat' -u tools/probe_qgis.py
```

After building the plugin ZIP, check archive extraction and plugin loading with:

```powershell
& 'C:\Program Files\QGIS 4.2.3\bin\python-qgis.bat' -u tools/validate_archive.py
```

The tests generate deterministic rasters using bundled GDAL. `.test_deps/` and
test caches are ignored by Git. Archive loading uses an offscreen Qt application
with a test interface; it does not replace manual testing in a desktop project.
