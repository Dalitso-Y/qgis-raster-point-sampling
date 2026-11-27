"""Execute the installed native algorithm; map bands using its output schema."""
from qgis.PyQt import sip
from qgis.core import QgsApplication, QgsProcessingContext, QgsVectorLayer
from qgis.analysis import QgsNativeAlgorithms
from .validators import SamplingError, check_cancel


def ensure_algorithm():
    registry = QgsApplication.processingRegistry()
    if registry.providerById('native') is None:
        registry.addProvider(QgsNativeAlgorithms())
    alg = registry.algorithmById('native:rastersampling')
    expected = {'INPUT': 'source', 'RASTERCOPY': 'raster', 'COLUMN_PREFIX': 'string', 'OUTPUT': 'sink'}
    if alg is None or {p.name(): p.type() for p in alg.parameterDefinitions()} != expected:
        raise SamplingError('Installed native:rastersampling signature is unsupported. Install QGIS 4.2.3 with native Processing enabled.')
    return alg


def sample(grid, raster, band, destination, transform_context, feedback):
    check_cancel(feedback)
    if not 1 <= band <= raster.bandCount():
        raise SamplingError('Sampling band is outside the raster band range.')
    algorithm = ensure_algorithm().create()
    context = QgsProcessingContext()
    context.setTransformContext(transform_context)
    params = {'INPUT': grid, 'RASTERCOPY': raster, 'COLUMN_PREFIX': 'RPS_', 'OUTPUT': str(destination)}
    layer = None
    try:
        ok, message = algorithm.checkParameterValues(params, context)
        if not ok:
            raise SamplingError(f'Raster sampling parameters: {message}')
        result, ok = algorithm.run(params, context, feedback)
        check_cancel(feedback)
        if not ok:
            raise SamplingError('Native raster sampling failed. See Processing log for details.')
        layer = QgsVectorLayer(str(result['OUTPUT']), 'Sampled grid', 'ogr')
        if not layer.isValid():
            raise SamplingError('Native raster sampling did not produce a valid point layer.')
        names = layer.fields().names()
        # GeoPackage adds its own fid column. Do not count it as a raster band.
        expected = [f'RPS_{n}' for n in range(1, raster.bandCount() + 1)]
        added = [n for n in names if n not in grid.fields().names() and n.lower() != 'fid']
        if added != expected:
            raise SamplingError(f'Unexpected native band schema {added}; expected {expected}.')
        return layer, layer.fields().indexFromName(f'RPS_{band}')
    except Exception:
        if layer is not None:
            sip.delete(layer)
        raise
    finally:
        # Native algorithms cache feature sources and provider clones. Release them
        # explicitly even if an exception traceback retains this Python frame.
        sip.delete(algorithm)
        sip.delete(context)
