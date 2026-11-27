"""Compact Qt6 dialog with preflight validation and background processing."""
from pathlib import Path
from qgis.PyQt.QtCore import QCoreApplication, QSettings, pyqtSlot
from qgis.PyQt.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox,
    QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QProgressBar, QPushButton, QScrollArea, QSpinBox, QTextEdit, QVBoxLayout,
    QWidget)
from qgis.core import (Qgis, QgsApplication, QgsCoordinateReferenceSystem,
    QgsCoordinateTransformContext, QgsMapLayerProxyModel, QgsProject,
    QgsVectorLayerFeatureSource)
from qgis.gui import QgsMapLayerComboBox, QgsProjectionSelectionWidget
from .crs_utils import spacing_in_map_units, transform
from .grid_generator import dimensions
from .raster_sampler import ensure_algorithm
from .shapefile_writer import components
from .task import SamplingTask
from .validators import SamplingError, field_name, output_path


def tr(text):
    return QCoreApplication.translate('RasterPointSamplingTool', text)


class SamplingDialog(QDialog):
    def __init__(self, iface):
        super().__init__(iface.mainWindow())
        self.iface, self.task = iface, None
        self.setWindowTitle(tr('Raster Point Sampling Tool'))
        self.resize(590, 770)
        root = QVBoxLayout(self)
        self.parameters = QWidget()
        layout = QVBoxLayout(self.parameters)
        layout.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.parameters)
        root.addWidget(scroll)

        def group(title):
            box = QGroupBox(tr(title))
            form = QFormLayout(box)
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            layout.addWidget(box)
            return form

        form = group('1. Coordinate Reference System and Units')
        self.crs = QgsProjectionSelectionWidget()
        self.crs.setCrs(QgsProject.instance().crs())
        self.crs_info = QLabel()
        self.crs_info.setWordWrap(True)
        form.addRow(tr('Output CRS'), self.crs)
        form.addRow(self.crs_info)
        self.units = QComboBox()
        self.units.addItem(tr('Metric — metres'), 'metres')
        self.units.addItem(tr('Imperial — international feet'), 'feet')
        form.addRow(tr('Spacing units'), self.units)

        form = group('2. Input Raster')
        self.raster = QgsMapLayerComboBox()
        self.raster.setFilters(QgsMapLayerProxyModel.Filter.RasterLayer)
        form.addRow(tr('Raster layer'), self.raster)
        self.raster_info = QLabel()
        self.raster_info.setWordWrap(True)
        form.addRow(self.raster_info)

        form = group('3. Sampling Boundary')
        self.boundary = QgsMapLayerComboBox()
        self.boundary.setFilters(QgsMapLayerProxyModel.Filter.PolygonLayer | QgsMapLayerProxyModel.Filter.RasterLayer)
        form.addRow(tr('Boundary layer'), self.boundary)
        self.mode = QComboBox()
        self.mode.addItem(tr('Full raster extent'), 'extent')
        self.mode.addItem(tr('Valid-data footprint'), 'valid')
        self.boundary_band = QComboBox()
        form.addRow(tr('Raster boundary mode'), self.mode)
        form.addRow(tr('Boundary band'), self.boundary_band)

        form = group('4. Sampling Band and Output Field')
        self.band = QComboBox()
        self.field = QLineEdit('ELEVATION')
        self.field.setMaxLength(10)
        form.addRow(tr('Sampling band'), self.band)
        form.addRow(tr('Sample field (1–10 characters)'), self.field)

        form = group('5. Point Grid')
        self.dx, self.dy = QDoubleSpinBox(), QDoubleSpinBox()
        for spin in (self.dx, self.dy):
            spin.setDecimals(9)
            spin.setRange(0.000000001, 1e12)
            spin.setValue(10)
        form.addRow(tr('X spacing'), self.dx)
        form.addRow(tr('Y spacing'), self.dy)
        alignment = QLabel(tr('Alignment: lower-left of transformed boundary extent; includes polygon edges.'))
        alignment.setWordWrap(True)
        form.addRow(alignment)
        self.limit = QSpinBox()
        self.limit.setRange(1, 2_000_000_000)
        self.limit.setValue(int(QSettings().value('RasterPointSamplingTool/warningLimit', 1_000_000)))
        form.addRow(tr('Candidate warning threshold'), self.limit)

        form = group('6. Output')
        row = QHBoxLayout()
        self.output = QLineEdit()
        browse = QPushButton(tr('Browse…'))
        browse.clicked.connect(self.browse)
        row.addWidget(self.output)
        row.addWidget(browse)
        form.addRow(tr('Shapefile'), row)
        self.add_project = QCheckBox(tr('Add output layer to current project'))
        self.add_project.setChecked(True)
        self.exclude = QCheckBox(tr('Exclude points with NULL sampled values'))
        form.addRow(self.add_project)
        form.addRow(self.exclude)
        self.progress = QProgressBar()
        root.addWidget(self.progress)
        self.status = QTextEdit()
        self.status.setReadOnly(True)
        self.status.setMaximumHeight(95)
        root.addWidget(self.status)
        row = QHBoxLayout()
        self.run_button = QPushButton(tr('Generate Point Grid and Sample Raster'))
        self.cancel_button = QPushButton(tr('Close'))
        row.addWidget(self.run_button)
        row.addWidget(self.cancel_button)
        root.addLayout(row)
        self.run_button.clicked.connect(self.start)
        self.cancel_button.clicked.connect(self.reject)
        self.raster.layerChanged.connect(self.update_raster)
        self.boundary.layerChanged.connect(self.update_boundary)
        self.mode.currentIndexChanged.connect(self.update_boundary_mode)
        self.crs.crsChanged.connect(self.update_crs)
        self.units.currentIndexChanged.connect(self.update_units)
        self.update_crs()
        self.update_units()
        self.update_raster()
        self.update_boundary()

    def update_crs(self, *args):
        crs = self.crs.crs()
        self.crs_info.setText(f'{crs.authid()} — {crs.description()}')

    def update_units(self, *args):
        for spin in (self.dx, self.dy):
            spin.setSuffix(' m' if self.units.currentData() == 'metres' else ' ft')

    @staticmethod
    def populate_bands(combo, layer):
        combo.clear()
        if layer and layer.isValid():
            for n in range(1, layer.bandCount() + 1):
                combo.addItem(f'{n}: {layer.bandName(n)}', n)

    def update_raster(self, *args):
        layer = self.raster.currentLayer()
        self.populate_bands(self.band, layer)
        if layer and layer.isValid():
            e = layer.extent()
            self.raster_info.setText(f'{layer.crs().authid()} — {layer.crs().description()}\n'
                f'{layer.width()} × {layer.height()} pixels; {layer.bandCount()} bands; '
                f'pixel size {layer.rasterUnitsPerPixelX():.8g} × {layer.rasterUnitsPerPixelY():.8g}\n'
                f'Extent: {e.toString(3)}')
        else:
            self.raster_info.setText(tr('Select a valid numeric raster from the QGIS project.'))

    def update_boundary(self, *args):
        layer = self.boundary.currentLayer()
        raster = layer is not None and layer.type() == Qgis.LayerType.Raster
        self.mode.setEnabled(raster)
        self.populate_bands(self.boundary_band, layer if raster else None)
        self.update_boundary_mode()

    def update_boundary_mode(self, *args):
        self.boundary_band.setEnabled(self.mode.isEnabled() and self.mode.currentData() == 'valid')

    def browse(self):
        path, _ = QFileDialog.getSaveFileName(self, tr('Output Shapefile'), self.output.text(), 'ESRI Shapefile (*.shp)')
        if path:
            self.output.setText(path if path.lower().endswith('.shp') else path + '.shp')

    def start(self):
        try:
            ensure_algorithm()  # Initialize native provider on GUI thread before creating task.
            raster, boundary = self.raster.currentLayer(), self.boundary.currentLayer()
            if raster is None or not raster.isValid() or not raster.dataProvider().isValid():
                raise SamplingError('Select a valid input raster and provider.')
            if boundary is None or not boundary.isValid():
                raise SamplingError('Select a valid polygon or raster boundary.')
            crs = self.crs.crs()
            dx = spacing_in_map_units(crs, self.dx.value(), self.units.currentData())
            dy = spacing_in_map_units(crs, self.dy.value(), self.units.currentData())
            name = field_name(self.field.text())
            path = output_path(self.output.text())
            context = QgsCoordinateTransformContext(QgsProject.instance().transformContext())
            # Fast conservative estimate; worker uses actual densified polygon bounds.
            extent = transform(boundary.crs(), crs, context).transformBoundingBox(boundary.extent())
            nx, ny = dimensions(extent, dx, dy)
            candidates = nx * ny
            limit = self.limit.value()
            if candidates > limit:
                if candidates > 2_000_000_000:
                    raise SamplingError('More than two billion candidates. Increase spacing or reduce the boundary.')
                if QMessageBox.warning(self, tr('Large grid'), tr(f'Estimated {candidates:,} candidate positions. This may take substantial time and disk space. Continue?'),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    return
                limit = candidates
            overwrite = bool(components(path))
            if overwrite:
                # Loaded OGR providers can hold sidecar locks and stale cached data.
                for layer in QgsProject.instance().mapLayers().values():
                    if layer.type() == Qgis.LayerType.Vector and Path(layer.source().split('|')[0]).absolute() == path:
                        raise SamplingError('Remove the existing output layer from the project before replacing its files.')
                if QMessageBox.question(self, tr('Replace dataset'), tr(f'Replace the existing Shapefile and its sidecars?\n{path}'),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    return
            cfg = dict(crs=QgsCoordinateReferenceSystem(crs), units=self.units.currentData(), dx=self.dx.value(), dy=self.dy.value(),
                       field=name, output=str(path), band=self.band.currentData(), boundary_crs=boundary.crs(),
                       boundary_type='raster' if boundary.type() == Qgis.LayerType.Raster else 'vector',
                       boundary_mode=self.mode.currentData(), boundary_band=self.boundary_band.currentData() or 1,
                       candidate_limit=limit, overwrite=overwrite, exclude_null=self.exclude.isChecked(),
                       add_to_project=self.add_project.isChecked())
            QSettings().setValue('RasterPointSamplingTool/warningLimit', self.limit.value())
            # FeatureSource snapshots edits and is explicitly safe for background iteration.
            source = QgsVectorLayerFeatureSource(boundary) if cfg['boundary_type'] == 'vector' else boundary.clone()
            raster_copy = raster.clone()
            raster_copy.moveToThread(None)
            if cfg['boundary_type'] == 'raster':
                source.moveToThread(None)
            self.task = SamplingTask(cfg, raster_copy, source, context, self.completed)
            self.task.progressChanged.connect(self.update_progress)
            self.task.feedback.progressTextChanged.connect(self.status.setPlainText)
            self.parameters.setEnabled(False)
            self.run_button.setEnabled(False)
            self.cancel_button.setText(tr('Cancel'))
            self.status.setPlainText(tr('Starting…'))
            self.progress.setValue(0)
            QgsApplication.taskManager().addTask(self.task)
        except Exception as exc:
            self.status.setPlainText(str(exc))
            QMessageBox.warning(self, tr('Check inputs'), str(exc))

    @pyqtSlot(float)
    def update_progress(self, value):
        self.progress.setValue(round(value))

    def completed(self, result, error):
        self.task = None
        self.parameters.setEnabled(True)
        self.run_button.setEnabled(True)
        self.cancel_button.setEnabled(True)
        self.cancel_button.setText(tr('Close'))
        if result:
            self.progress.setValue(100)
            self.status.setPlainText(
                f"Grid points: {result['generated']:,}; valid samples: {result['valid']:,}; NULL: {result['nulls']:,}\n"
                f"Exported: {result['exported']:,}; CRS: {result['crs']}; spacing: {result['dx']} × {result['dy']} {result['units']}\n"
                f"{result['output']}" + (f'\n{error}' if error else ''))
        else:
            self.status.setPlainText(error or tr('Processing did not complete. See QGIS log.'))

    def reject(self):
        if self.task:
            self.task.cancel()
            self.cancel_button.setEnabled(False)
            self.status.setPlainText(tr('Cancelling; waiting for safe cleanup…'))
        else:
            super().reject()

    def closeEvent(self, event):
        if self.task:
            self.reject()
            event.ignore()
        else:
            event.accept()
