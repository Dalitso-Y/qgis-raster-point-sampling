"""CRS transformations and QGIS-based linear unit conversion."""
import math
from qgis.core import Qgis, QgsCoordinateTransform, QgsUnitTypes
from .validators import SamplingError, positive


def spacing_in_map_units(crs, value, units):
    if not crs.isValid() or crs.type() != Qgis.CrsType.Projected:
        raise SamplingError('Select a valid projected output CRS with linear units.')
    unit = crs.mapUnits()
    if unit in (Qgis.DistanceUnit.Unknown, Qgis.DistanceUnit.Degrees):
        raise SamplingError('Output CRS has unsupported map units.')
    source = {'metres': Qgis.DistanceUnit.Meters, 'feet': Qgis.DistanceUnit.Feet}.get(units)
    if source is None:
        raise SamplingError('Select metres or international feet.')
    factor = QgsUnitTypes.fromUnitToUnitFactor(source, unit)
    if not math.isfinite(factor) or factor <= 0:
        raise SamplingError('QGIS could not convert the selected linear units.')
    return positive(value) * factor


def transform(source, target, context):
    if not source.isValid() or not target.isValid():
        raise SamplingError('All input layers require a valid CRS; define it correctly before running.')
    tr = QgsCoordinateTransform(source, target, context)
    tr.setAllowFallbackTransforms(False)
    tr.setBallparkTransformsAreAppropriate(False)
    if not tr.isValid():
        raise SamplingError('Cannot construct coordinate transformation. Check CRS definitions and datum grids.')
    return tr
