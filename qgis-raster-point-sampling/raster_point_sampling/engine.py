"""Synchronous pipeline called inside a QgsTask or integration tests."""
import math
import tempfile
from pathlib import Path
from qgis.PyQt import sip
from qgis.core import QgsVectorLayer, QgsProcessingFeedback, QgsGeometry, Qgis, QgsCsException
from .boundary_handler import RasterBoundary, VectorBoundary
from .crs_utils import spacing_in_map_units, transform
from .grid_generator import points
from .raster_sampler import sample
from .shapefile_writer import write_grid, export_sampled, publish, components
from .validators import SamplingError, check_cancel, field_name, output_path


class SamplingFeedback(QgsProcessingFeedback):
    def __init__(self, parent):
        super().__init__()
        self.parent_feedback = parent
        self.progressChanged.connect(lambda n: parent.setProgress(45 + n * 0.30))

    def isCanceled(self):
        return self.parent_feedback.isCanceled() or super().isCanceled()

    def reportError(self, message, fatalError=False):
        self.parent_feedback.reportError(message, fatalError)


def checked_coordinates(coordinates, crs_transform):
    for point in coordinates:
        try:
            p = crs_transform.transform(point)
            if not math.isfinite(p.x()) or not math.isfinite(p.y()):
                raise SamplingError('A grid point transforms to nonfinite sampling coordinates.')
        except QgsCsException as exc:
            raise SamplingError(f'Point-to-raster coordinate transformation failed: {exc}') from exc
        yield point


def run_pipeline(config, raster, boundary_input, transform_context, feedback):
    crs = config['crs']
    dx = spacing_in_map_units(crs, config['dx'], config['units'])
    dy = spacing_in_map_units(crs, config['dy'], config['units'])
    name = field_name(config['field'])
    destination = output_path(config['output'])
    if components(destination) and not config.get('overwrite', False):
        raise SamplingError('Destination exists. Choose another name or approve replacement.')
    try:
        with tempfile.TemporaryFile(dir=destination.parent):
            pass
    except OSError as exc:
        raise SamplingError(f'Output directory is not writable: {exc}') from exc
    if not raster.isValid() or not raster.dataProvider().isValid() or not raster.crs().isValid():
        raise SamplingError('Input raster/provider or CRS is invalid.')
    if not 1 <= config['band'] <= raster.bandCount():
        raise SamplingError('Select an available sampling band.')
    check_cancel(feedback)
    feedback.setProgressText('Preparing boundary and coordinate transformations')
    if config['boundary_type'] == 'vector':
        boundary = VectorBoundary(boundary_input, config['boundary_crs'], crs, transform_context, feedback)
    else:
        boundary = RasterBoundary(boundary_input, crs, transform_context,
                                  config.get('boundary_mode', 'extent'), config.get('boundary_band', 1))
    footprint = QgsGeometry.fromRect(raster.extent()).densifyByCount(31)
    if footprint.transform(transform(raster.crs(), crs, transform_context)) != Qgis.GeometryOperationResult.Success:
        raise SamplingError('Sampling raster extent transformation failed.')
    if not boundary.overlaps(footprint):
        raise SamplingError('Sampling raster and boundary do not overlap in the output CRS.')
    grid = sampled = None
    # Stage beside destination for same-volume publication; hidden temp directory is always removed.
    with tempfile.TemporaryDirectory(prefix='.rps_stage_', dir=destination.parent) as stage:
        with tempfile.TemporaryDirectory(prefix='rps_grid_') as work:
            try:
                feedback.setProgressText('Generating temporary point Shapefile')
                coordinates = points(boundary.extent, dx, dy, boundary, feedback, config.get('candidate_limit', 1_000_000))
                coordinates = checked_coordinates(coordinates, transform(crs, raster.crs(), transform_context))
                generated = write_grid(Path(work) / 'grid.shp', coordinates, crs, transform_context)
                grid = QgsVectorLayer(str(Path(work) / 'grid.shp'), 'Temporary grid', 'ogr')
                if not grid.isValid():
                    raise SamplingError('Temporary point Shapefile could not be reopened.')
                feedback.setProgressText('Running native:rastersampling (all raster bands)')
                child = SamplingFeedback(feedback)
                feedback.canceled.connect(child.cancel)
                sampled, index = sample(grid, raster, config['band'], Path(work) / 'sampled.gpkg', transform_context, child)
                feedback.setProgressText('Calculating X/Y and exporting selected raster band')
                staged = Path(stage) / destination.name
                valid, nulls, exported = export_sampled(staged, sampled, index, name, crs, transform_context,
                                                       feedback, config.get('exclude_null', False))
            finally:
                if sampled is not None:
                    sampled.dataProvider().reloadData()
                    sip.delete(sampled)
                if grid is not None:
                    grid.dataProvider().reloadData()
                    sip.delete(grid)
        check_cancel(feedback)
        publish(staged, destination, config.get('overwrite', False))
    feedback.setProgress(100)
    return dict(generated=generated, valid=valid, nulls=nulls, exported=exported,
                output=str(destination), crs=crs.authid() or crs.description(), dx=config['dx'],
                dy=config['dy'], units=config['units'])
