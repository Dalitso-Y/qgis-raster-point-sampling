"""QGIS plugin entry point."""


def classFactory(iface):
    from .plugin import RasterPointSamplingPlugin
    return RasterPointSamplingPlugin(iface)
