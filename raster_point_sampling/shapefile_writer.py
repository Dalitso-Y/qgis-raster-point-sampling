"""Streaming writers and rollback-capable sidecar publication."""
import math
import os
import shutil
import tempfile
from pathlib import Path
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QMetaType
from qgis.core import (NULL, Qgis, QgsFeature, QgsField, QgsFields, QgsGeometry,
                       QgsVectorFileWriter, QgsVectorLayer, QgsVariantUtils)
from .validators import SamplingError, check_cancel

SIDECARS = {'.shp', '.shx', '.dbf', '.prj', '.cpg', '.qpj', '.sbn', '.sbx', '.qix', '.fix', '.shp.xml'}


def components(path):
    path = Path(path)
    return [p for p in path.parent.iterdir() if p.is_file()
            and p.name.lower().startswith(path.stem.lower() + '.')
            and p.name[len(path.stem):].lower() in SIDECARS]


def fields_for_output(name):
    fields = QgsFields()
    for n in ('X', 'Y', name):
        # DBF supports decimal text, not IEEE binary doubles: expose 15 decimal places.
        fields.append(QgsField(n, QMetaType.Type.Double, len=33, prec=15))
    return fields


def writer(path, fields, crs, context):
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName = 'ESRI Shapefile'
    options.fileEncoding = 'UTF-8'
    w = QgsVectorFileWriter.create(str(path), fields, Qgis.WkbType.Point, crs, context, options)
    if w is None or w.hasError() != QgsVectorFileWriter.WriterError.NoError:
        message = w.errorMessage() if w else 'writer unavailable'
        if w:
            sip.delete(w)
        raise SamplingError(f'Cannot create Shapefile: {message}')
    return w


def add(w, f):
    if not w.addFeature(f):
        raise SamplingError(f'Cannot write point: {w.lastError()}')


def finalize(w):
    if not w.flushBuffer():
        raise SamplingError(f'Cannot flush Shapefile: {w.lastError()}')
    w.finalize()
    if w.hasError() != QgsVectorFileWriter.WriterError.NoError:
        raise SamplingError(f'Shapefile writer error: {w.errorMessage()}')


def dbf_number(value):
    text = format(float(value), '.15f')
    if len(text) > 33 or not math.isclose(float(text), float(value), rel_tol=1e-14, abs_tol=0):
        raise SamplingError('A numeric value cannot be represented reliably in the Shapefile decimal fields (width 33, precision 15). Rescale the source values before export.')
    return value


def write_grid(path, coordinates, crs, context):
    fields = QgsFields()
    # A DBF cannot have zero fields. This intermediate-only ID is removed on export.
    fields.append(QgsField('GRID_ID', QMetaType.Type.LongLong))
    w = writer(path, fields, crs, context)
    count = 0
    try:
        for count, point in enumerate(coordinates, 1):
            f = QgsFeature(fields)
            f.setGeometry(QgsGeometry.fromPointXY(point))
            f.setAttributes([count])
            add(w, f)
        finalize(w)
    finally:
        sip.delete(w)
    if not count:
        raise SamplingError('No grid points satisfy the boundary. Reduce spacing or check the boundary band.')
    return count


def export_sampled(path, sampled, index, name, crs, context, feedback, exclude_null=False):
    fields = fields_for_output(name)
    w = writer(path, fields, crs, context)
    valid = nulls = exported = 0
    try:
        total = max(1, sampled.featureCount())
        for i, feature in enumerate(sampled.getFeatures()):
            if i % 256 == 0:
                check_cancel(feedback)
                feedback.setProgress(75 + 20 * i / total)
            value = feature[index]
            is_null = QgsVariantUtils.isNull(value) or not math.isfinite(float(value))
            nulls += int(is_null)
            valid += int(not is_null)
            if is_null and exclude_null:
                continue
            point = feature.geometry().asPoint()
            if not math.isfinite(point.x()) or not math.isfinite(point.y()):
                raise SamplingError('Sampled geometry contains nonfinite coordinates.')
            f = QgsFeature(fields)
            f.setGeometry(feature.geometry())
            f.setAttributes([dbf_number(point.x()), dbf_number(point.y()), NULL if is_null else dbf_number(value)])
            add(w, f)
            exported += 1
        finalize(w)
    finally:
        sip.delete(w)
    check_cancel(feedback)
    layer = QgsVectorLayer(str(path), 'Output integrity check', 'ogr')
    try:
        if (not layer.isValid() or layer.fields().names() != ['X', 'Y', name]
                or layer.featureCount() != exported or layer.crs() != crs or layer.wkbType() != Qgis.WkbType.Point):
            raise SamplingError('Output failed geometry/CRS/schema/count validation.')
        for suffix in ('.shp', '.shx', '.dbf', '.prj', '.cpg'):
            if not Path(path).with_suffix(suffix).exists():
                raise SamplingError(f'Missing output component {suffix}.')
    finally:
        sip.delete(layer)
    return valid, nulls, exported


def publish(staged, destination, overwrite=False):
    """Same-volume renames; restore the previous dataset if a sidecar move fails."""
    destination = Path(destination)
    existing = components(destination)
    if existing and not overwrite:
        raise SamplingError('Destination exists. Choose another name or approve replacement.')
    moved_old, moved_new = [], []
    backup = Path(tempfile.mkdtemp(prefix='.rps_backup_', dir=destination.parent))
    preserve_backup = False
    try:
        try:
            for old in existing:
                saved = Path(backup) / old.name
                os.replace(old, saved)
                moved_old.append((saved, old))
            for source in components(staged):
                target = destination.parent / (destination.stem + source.name[len(Path(staged).stem):])
                os.replace(source, target)
                moved_new.append(target)
        except OSError as exc:
            try:
                for p in moved_new:
                    p.unlink(missing_ok=True)
                for saved, old in reversed(moved_old):
                    os.replace(saved, old)
            except OSError as recovery:
                preserve_backup = True
                raise SamplingError(f'Publication and rollback failed. Recover the original components from {backup}. Error: {recovery}') from exc
            raise SamplingError(f'Cannot publish output; close layers using the destination and check directory permissions: {exc}') from exc
    finally:
        if not preserve_backup:
            shutil.rmtree(backup)
