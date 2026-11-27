"""Worker ownership and main-thread result publication to QgsProject."""
import traceback
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QThread
from qgis.core import (Qgis, QgsCsException, QgsMessageLog, QgsProcessingFeedback, QgsProject,
                       QgsTask, QgsVectorLayer)
from .engine import run_pipeline
from .validators import Cancelled, SamplingError


def load_result(path, enabled, project=None):
    if not enabled:
        return None
    layer = QgsVectorLayer(path, 'Raster point samples', 'ogr')
    if not layer.isValid():
        raise SamplingError('Output was saved, but could not be loaded into the project.')
    (project or QgsProject.instance()).addMapLayer(layer)
    return layer


class SamplingTask(QgsTask):
    def __init__(self, config, raster, boundary, context, callback):
        super().__init__('Raster Point Sampling Tool', QgsTask.Flag.CanCancel)
        self.config, self.raster, self.boundary = config, raster, boundary
        self.context, self.callback = context, callback
        self.feedback = QgsProcessingFeedback()
        self.feedback.progressChanged.connect(self.setProgress)
        self.result = self.error = None

    def cancel(self):
        self.feedback.cancel()
        super().cancel()

    def run(self):
        try:
            for layer in (self.raster, self.boundary if self.config['boundary_type'] == 'raster' else None):
                if layer is not None:
                    layer.moveToThread(QThread.currentThread())
            self.result = run_pipeline(self.config, self.raster, self.boundary, self.context, self.feedback)
            return True
        except Cancelled as exc:
            self.error = str(exc)
            return False
        except QgsCsException as exc:
            self.error = f'Coordinate transformation failed: {exc}. Check input CRSs, output CRS coverage and required datum grids.'
            QgsMessageLog.logMessage(traceback.format_exc(), 'Raster Point Sampling Tool', Qgis.MessageLevel.Critical)
            return False
        except Exception as exc:
            self.error = str(exc)
            QgsMessageLog.logMessage(traceback.format_exc(), 'Raster Point Sampling Tool', Qgis.MessageLevel.Critical)
            return False
        finally:
            # Destroy providers in their owning worker, before temporary files are removed.
            for layer in (self.raster, self.boundary if self.config['boundary_type'] == 'raster' else None):
                if layer is not None:
                    sip.delete(layer)
            self.raster = self.boundary = None

    def finished(self, success):
        # QgsTask.finished executes on the GUI thread.
        # A task cancelled while queued may never enter run().
        for layer in (self.raster, self.boundary if self.config['boundary_type'] == 'raster' else None):
            if layer is not None:
                sip.delete(layer)
        self.raster = self.boundary = None
        if success:
            try:
                load_result(self.result['output'], self.config['add_to_project'])
            except Exception as exc:
                self.error = f'File saved successfully. Project loading failed: {exc}'
        self.callback(self.result if success else None, self.error or (None if success else 'Operation cancelled.'))
