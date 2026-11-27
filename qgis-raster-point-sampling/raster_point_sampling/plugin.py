from pathlib import Path
from qgis.PyQt.QtCore import QCoreApplication
from qgis.PyQt.QtGui import QAction, QIcon
from .dialog import SamplingDialog


class RasterPointSamplingPlugin:
    def __init__(self, iface):
        self.iface, self.dialog, self.action = iface, None, None

    def initGui(self):
        title = QCoreApplication.translate('RasterPointSamplingTool', 'Raster Point Sampling Tool')
        self.menu_title = title
        self.action = QAction(QIcon(str(Path(__file__).parent / 'resources' / 'icon.svg')), title, self.iface.mainWindow())
        self.action.triggered.connect(self.show_dialog)
        self.iface.addPluginToRasterMenu(title, self.action)
        self.iface.addToolBarIcon(self.action)

    def show_dialog(self):
        if self.dialog is None:
            self.dialog = SamplingDialog(self.iface)
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()

    def unload(self):
        if self.dialog and self.dialog.task:
            self.dialog.task.cancel()
            # Keep callback/dialog alive until QgsTask completes; no access to destroyed UI.
            self.dialog.task.callback = lambda result, error: None
        if self.dialog:
            self.dialog.hide()
            self.dialog.deleteLater()
            self.dialog = None
        if self.action:
            self.iface.removePluginRasterMenu(self.menu_title, self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action.deleteLater()
            self.action = None
