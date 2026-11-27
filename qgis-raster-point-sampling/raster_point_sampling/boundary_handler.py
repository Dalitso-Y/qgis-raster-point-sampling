"""Polygon index and inverse-transformed raster boundary tests."""
import math
from osgeo import gdal
from qgis.core import (Qgis, QgsFeature, QgsGeometry, QgsPointXY, QgsRectangle,
                       QgsSpatialIndex, QgsWkbTypes)
from .crs_utils import transform
from .validators import SamplingError, check_cancel


def valid_value(provider, point, band):
    value, ok = provider.sample(point, band)
    return (ok and math.isfinite(value)
            and not (provider.sourceHasNoDataValue(band) and provider.useSourceNoDataValue(band)
                     and value == provider.sourceNoDataValue(band))
            and not provider.userNoDataValuesContains(band, value))


class VectorBoundary:
    def __init__(self, source, source_crs, crs, context, feedback):
        self.index = QgsSpatialIndex()
        self.geometries = {}
        self.engines = {}
        self.extent = QgsRectangle()
        self.extent.setNull()
        tr = transform(source_crs, crs, context)
        for feature in source.getFeatures():
            check_cancel(feedback)
            g = QgsGeometry(feature.geometry())
            if g.isEmpty() or QgsWkbTypes.geometryType(g.wkbType()) != Qgis.GeometryType.Polygon:
                raise SamplingError(f'Boundary feature {feature.id()} is empty or is not a polygon.')
            if not g.isGeosValid():
                raise SamplingError(f'Boundary feature {feature.id()} is invalid. Run Fix geometries first.')
            if source_crs != crs:
                # 32 subdivisions per edge retain curved transformed boundaries more faithfully.
                g = g.densifyByCount(31)
                if g.transform(tr) != Qgis.GeometryOperationResult.Success:
                    raise SamplingError('Boundary geometry transformation failed.')
            if g.area() <= 0 or not g.isGeosValid():
                raise SamplingError('Transformed boundary has zero area or invalid geometry. Use an appropriate local CRS.')
            f = QgsFeature()
            f.setId(feature.id())
            f.setGeometry(g)
            self.index.addFeature(f)
            self.geometries[f.id()] = g
            engine = QgsGeometry.createGeometryEngine(g.constGet())
            engine.prepareGeometry()
            self.engines[f.id()] = engine
            self.extent.combineExtentWith(g.boundingBox())
        if not self.geometries:
            raise SamplingError('Boundary contains no polygon features.')

    def accepts(self, point):
        g = QgsGeometry.fromPointXY(point)
        box = QgsRectangle(point.x(), point.y(), point.x(), point.y())
        return any(self.engines[fid].intersects(g.constGet()) for fid in self.index.intersects(box))

    def overlaps(self, geometry):
        return any(self.engines[fid].intersects(geometry.constGet())
                   for fid in self.index.intersects(geometry.boundingBox()))


class RasterBoundary:
    def __init__(self, layer, crs, context, mode='extent', band=1):
        if not layer.isValid() or not layer.dataProvider().isValid():
            raise SamplingError('Boundary raster/provider is invalid.')
        if not 1 <= band <= layer.bandCount():
            raise SamplingError('Select a valid boundary raster band.')
        self.layer, self.mode, self.band = layer, mode, band
        self.mask_ds = self.mask_band = self.inverse = None
        if mode == 'valid' and layer.providerType() == 'gdal':
            # QGIS GDAL provider sample() does not honor separate RFC15 masks.
            # Use bundled GDAL only for mask validity; actual values still come from QGIS.
            self.mask_ds = gdal.OpenEx(layer.source(), gdal.OF_RASTER | gdal.OF_READONLY)
            if self.mask_ds is None:
                raise SamplingError('Cannot read boundary raster masks through GDAL.')
            data_band = self.mask_ds.GetRasterBand(band)
            if not data_band.GetMaskFlags() & gdal.GMF_ALL_VALID:
                if self.mask_ds.GetGCPCount() or self.mask_ds.GetMetadata('RPC') or self.mask_ds.GetMetadata('GEOLOCATION'):
                    raise SamplingError('Valid-data masks require an affine-georeferenced boundary raster. Warp this GCP/RPC/geolocation raster to a regular GeoTIFF first.')
                self.mask_band = data_band.GetMaskBand()
                self.inverse = gdal.InvGeoTransform(self.mask_ds.GetGeoTransform())
                if self.inverse is None:
                    raise SamplingError('Boundary raster has a noninvertible geotransform.')
        self.to_source = transform(crs, layer.crs(), context)
        self.extent = transform(layer.crs(), crs, context).transformBoundingBox(layer.extent())
        self.footprint = QgsGeometry.fromRect(layer.extent()).densifyByCount(31)
        if self.footprint.transform(transform(layer.crs(), crs, context)) != Qgis.GeometryOperationResult.Success:
            raise SamplingError('Boundary raster extent transformation failed.')
        if layer.extent().isEmpty():
            raise SamplingError('Boundary raster has zero area.')

    def accepts(self, point):
        p = self.to_source.transform(point)
        if not self.layer.extent().contains(p):
            return False
        if self.mode == 'extent':
            return True
        if not valid_value(self.layer.dataProvider(), p, self.band):
            return False
        if self.mask_band is not None:
            col, row = gdal.ApplyGeoTransform(self.inverse, p.x(), p.y())
            col, row = math.floor(col), math.floor(row)
            if not (0 <= col < self.mask_ds.RasterXSize and 0 <= row < self.mask_ds.RasterYSize):
                return False
            value = self.mask_band.ReadRaster(col, row, 1, 1, buf_type=gdal.GDT_Byte)
            return value is not None and value[0] != 0
        return True

    def overlaps(self, geometry):
        return self.footprint.intersects(geometry)
