"""Streaming deterministic grid, anchored at the boundary lower-left."""
import math
from qgis.core import QgsPointXY
from .validators import SamplingError, positive, check_cancel


def axis_count(low, high, spacing):
    spacing = positive(spacing)
    if not all(math.isfinite(v) for v in (low, high)) or high <= low:
        raise SamplingError('Boundary must have a finite, positive-area extent.')
    tolerance = max(spacing * 1e-9, 8 * max(math.ulp(low), math.ulp(high)))
    if tolerance >= spacing * 1e-3:
        raise SamplingError('Spacing is too small relative to coordinate magnitude.')
    ratio = (high - low + tolerance) / spacing
    if not math.isfinite(ratio):
        raise SamplingError('Grid dimensions overflow. Increase spacing.')
    return math.floor(ratio) + 1


def dimensions(extent, dx, dy):
    return (axis_count(extent.xMinimum(), extent.xMaximum(), dx),
            axis_count(extent.yMinimum(), extent.yMaximum(), dy))


def points(extent, dx, dy, boundary, feedback, approved_limit):
    nx, ny = dimensions(extent, dx, dy)
    total = nx * ny
    if total > approved_limit:
        raise SamplingError(f'Grid has {total:,} candidate positions; approved limit is {approved_limit:,}. Increase spacing or approve a larger grid.')
    for j in range(ny):
        for i in range(nx):
            n = j * nx + i
            if n % 256 == 0:
                check_cancel(feedback)
                feedback.setProgress(5 + 40 * n / total)
            p = QgsPointXY(extent.xMinimum() + i * dx, extent.yMinimum() + j * dy)
            if boundary.accepts(p):
                yield p
