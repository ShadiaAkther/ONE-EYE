"""Organizer-only direct-camera preview and controls."""
import json
import os
import time
from pathlib import Path
import numpy as np

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QImage,QPixmap
from PySide6.QtWidgets import (QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,
    QLabel,QPushButton,QComboBox,QDoubleSpinBox,QFileDialog,QCheckBox,QLineEdit,QSpinBox,QScrollArea)
from camera_sdk import CameraWorker, BASE


def english_speed_name(name,index=None):
    """Translate known vendor labels; keep the SDK's numeric preset ID unchanged."""
    name=str(name).strip()
    for original,english in [('超高速','Ultra-high speed'),('低速','Low speed'),
                             ('中速','Medium speed'),('高速','High speed'),
                             ('普通','Normal'),('正常','Normal'),('标准','Standard'),
                             ('慢速','Slow'),('快速','Fast')]:
        if original in name: return english
    if any('\u3400'<=character<='\u9fff' for character in name):
        return f'Speed preset {index}' if index is not None else 'Selected speed preset'
    return name or (f'Speed preset {index}' if index is not None else 'Selected speed preset')


class CameraPanel(QMainWindow):
    def __init__(self,host):
        super().__init__(host)
        self.host=host
        self.worker=None
        self.connected=False
        self.scan=False
        self.waiting=False
        self.applying=False
        self.deadline=0
        self.ready_revision=0
        self.setWindowTitle('HuaTeng FPS camera — organizer only')
        self.resize(900,800)
        root=QWidget();layout=QVBoxLayout(root)
        title=QLabel('FPS camera • live preview');title.setObjectName('title');layout.addWidget(title)
        note=QLabel('Close the HuaTeng camera software first. This app opens the camera directly.');note.setWordWrap(True);layout.addWidget(note)
        row=QHBoxLayout();layout.addLayout(row)
        self.device=QComboBox();self.device.setMinimumWidth(320);row.addWidget(self.device,1)
        self.scan_button=QPushButton('Scan cameras');self.scan_button.clicked.connect(self.scan_cameras);row.addWidget(self.scan_button)
        self.connect_button=QPushButton('Connect');self.connect_button.clicked.connect(self.toggle_connection);row.addWidget(self.connect_button)
        row=QHBoxLayout();layout.addLayout(row)
        row.addWidget(QLabel('Participant name:'))
        self.name=QLineEdit();self.name.setPlaceholderText('Enter the next participant name or nickname')
        self.name.setText(host.name.text());row.addWidget(self.name,1)
        self.count=QLabel();row.addWidget(self.count)
        # Both views edit the same participant name. setText does not emit when
        # the text is unchanged, so these connections cannot recurse indefinitely.
        self.name.textChanged.connect(host.name.setText)
        host.name.textChanged.connect(self.name.setText)
        self.name.returnPressed.connect(self.capture_if_ready)
        self.preview=QLabel('Connect the FPS camera to see its live image here.')
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter);self.preview.setMinimumSize(640,300)
        self.preview.setStyleSheet('background:#182d25;color:#eef3eb;border-radius:8px;')
        layout.addWidget(self.preview,1)
        row=QHBoxLayout();layout.addLayout(row)
        row.addWidget(QLabel('Target FPS:'))
        self.fps=QSpinBox();self.fps.setRange(200,500);self.fps.setValue(250);self.fps.setSingleStep(25);row.addWidget(self.fps)
        self.fps_button=QPushButton('Apply FPS');self.fps_button.clicked.connect(self.apply_fps);row.addWidget(self.fps_button)
        self.configured_fps=QLabel('No FPS target applied yet. Enter a value, then click Apply FPS.');self.configured_fps.setWordWrap(True);layout.addWidget(self.configured_fps)
        self.measured_fps=QLabel('Measured receive FPS: waiting • App acquisition FPS: waiting');layout.addWidget(self.measured_fps)
        self.auto_fps=QCheckBox('Automatically set exposure and speed from FPS')
        self.auto_fps.setChecked(True);layout.addWidget(self.auto_fps)
        self.auto_note=QLabel('Apply FPS selects exposure at about 80% of the frame interval and the fastest reported speed preset.')
        self.auto_note.setWordWrap(True);layout.addWidget(self.auto_note)
        row=QHBoxLayout();layout.addLayout(row)
        row.addWidget(QLabel('Exposure time (µs):'))
        self.exposure=QDoubleSpinBox();self.exposure.setDecimals(3);self.exposure.setRange(.001,10000000)
        self.exposure.setValue(250);self.exposure.setSingleStep(50);row.addWidget(self.exposure)
        self.ms=QLabel();row.addWidget(self.ms)
        self.exposure.valueChanged.connect(self.update_units);self.update_units()
        self.apply_button=QPushButton('Apply exposure');self.apply_button.clicked.connect(self.apply_exposure);row.addWidget(self.apply_button)
        self.actual=QLabel('Actual camera exposure: not connected');layout.addWidget(self.actual)
        self.quick_buttons=[]
        presets=QHBoxLayout();layout.addLayout(presets)
        presets.addWidget(QLabel('Quick values:'))
        for value in [250,500,1000,2000,5000]:
            b=QPushButton(f'{value} µs');b.clicked.connect(lambda checked=False,v=value:self.exposure.setValue(v));presets.addWidget(b);self.quick_buttons.append(b)
        row=QHBoxLayout();layout.addLayout(row)
        row.addWidget(QLabel('Manual speed preset:'))
        self.speed=QComboBox();row.addWidget(self.speed,1)
        self.speed_button=QPushButton('Apply preset');self.speed_button.clicked.connect(self.apply_speed);row.addWidget(self.speed_button)
        self.flip=QCheckBox('Flip image vertically (use if preview is upside down)')
        self.flip.setChecked(os.name=='nt');self.flip.toggled.connect(self.update_flip);layout.addWidget(self.flip)
        self.capture_button=QPushButton('Capture participant');self.capture_button.clicked.connect(self.capture);layout.addWidget(self.capture_button)
        self.start_game_button=QPushButton('Start guessing')
        self.start_game_button.clicked.connect(self.host.start_game);layout.addWidget(self.start_game_button)
        self.status=QLabel('Click Scan cameras. No camera index is needed.');self.status.setWordWrap(True);layout.addWidget(self.status)
        self.locate_button=QPushButton('Locate SDK DLL (only if connection fails)')
        self.locate_button.clicked.connect(self.locate_dll);layout.addWidget(self.locate_button)
        self.content_scroll=QScrollArea()
        self.content_scroll.setWidgetResizable(True)
        self.content_scroll.setWidget(root)
        self.setCentralWidget(self.content_scroll)
        self.auto_fps.toggled.connect(self.refresh_controls)
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(50)
        self.refresh_controls()

    def update_units(self): self.ms.setText(f'= {self.exposure.value()/1000:g} ms')
    def update_flip(self,value):
        if self.worker: self.worker.flip_vertical=bool(value)

    def scan_cameras(self):
        if self.worker: return
        self.device.clear();self.scan=True
        self.status.setText('Looking for HuaTeng SDK cameras…')
        self.start_worker(CameraWorker())

    def start_worker(self,worker):
        self.worker=worker
        worker.devices_found.connect(self.devices_found)
        worker.connected.connect(self.on_connected)
        worker.exposure_applied.connect(self.on_applied)
        worker.fps_applied.connect(self.on_fps_applied)
        worker.speed_applied.connect(self.on_speed_applied)
        worker.fps_measured.connect(self.on_fps_measured)
        worker.captured.connect(self.on_capture)
        worker.failed.connect(self.on_error)
        worker.warning.connect(self.on_warning)
        worker.finished.connect(self.on_finished)
        worker.start();self.refresh_controls()

    def devices_found(self,names):
        self.device.addItems(names)
        self.status.setText('Select your camera and click Connect.' if names else
            'No SDK camera found. Check USB/power, install the HuaTeng driver, and close other camera applications.')

    def toggle_connection(self):
        if self.worker:
            self.worker.stop();self.status.setText('Disconnecting…');return
        if self.device.currentIndex()<0:
            self.scan_cameras();return
        self.scan=False;self.ready_revision=0
        self.status.setText('Connecting to the FPS camera…')
        self.start_worker(CameraWorker(device_index=self.device.currentIndex(),
            initial_exposure=self.exposure.value(),flip_vertical=self.flip.isChecked()))

    def on_connected(self,info):
        self.connected=True
        self.speed.clear()
        for index,name in info.get('speeds',[]): self.speed.addItem(english_speed_name(name,index),index)
        configured=info.get('configured_fps')
        if configured is None:
            self.configured_fps.setText('Camera FPS setting readback unavailable. No FPS target applied yet; click Apply FPS to request one.')
        elif configured==0:
            self.configured_fps.setText('Camera FPS limit: maximum speed. No FPS target applied in this session yet.')
        else:
            self.configured_fps.setText(f'Camera FPS setting: {configured:g} FPS. No new target applied in this session yet.')
        if info['range'] is not None:
            lo,hi,step=info['range']
            self.exposure.setRange(lo,hi)
            self.exposure.setSingleStep(max(step,.001))
            range_note=f'Supported range: {lo:g}–{hi:g} µs'
        else:
            # UI entry bounds are not advertised as the camera's hardware limits.
            self.exposure.setRange(.001,10000000)
            self.exposure.setSingleStep(50)
            range_note='Exposure range not reported; the camera validates each value'
        self.exposure.setValue(info['actual'])
        self.actual.setText(f"Actual camera exposure: {info['actual']:g} µs = {info['actual']/1000:g} ms\n{range_note} • Manual exposure")
        self.status.setText('Connected: '+info['name']+'. Enter the participant name above, then Capture participant.')
        self.name.setFocus()
        self.refresh_controls()

    def apply_exposure(self):
        if not self.connected or self.waiting: return
        self.applying=True
        self.status.setText('Applying exposure to the camera…')
        self.worker.set_exposure(self.exposure.value());self.refresh_controls()

    def apply_fps(self):
        if not self.connected or self.waiting: return
        self.applying=True
        self.status.setText('Configuring camera timing from FPS…' if self.auto_fps.isChecked() else 'Sending FPS target to the camera…')
        if self.auto_fps.isChecked(): self.worker.configure_for_fps(self.fps.value())
        else: self.worker.set_fps(self.fps.value())
        self.refresh_controls()

    def apply_speed(self):
        if not self.connected or self.waiting or self.speed.currentIndex()<0: return
        self.applying=True
        self.status.setText('Applying the selected camera speed preset…')
        self.worker.set_speed(self.speed.currentData());self.refresh_controls()

    def on_fps_applied(self,info):
        self.applying=False
        configured=info['configured']
        readback=('unavailable; check measured receive FPS' if configured is None else
                  'maximum speed (no fixed numeric limit)' if configured==0 else f'{configured:g} FPS')
        self.configured_fps.setText(f"Requested: {info['requested']} FPS • Camera setting readback: {readback}")
        if info.get('automatic'):
            self.ready_revision=info['revision']
            exposure=info['exposure_us'];self.exposure.setValue(exposure)
            self.actual.setText(f'FPS-based exposure applied: {exposure:g} µs = {exposure/1000:g} ms')
            if info.get('speed'):
                speed=info['speed'];index=self.speed.findData(speed['index'])
                if index>=0: self.speed.setCurrentIndex(index)
            if info['exact_supported']:
                self.status.setText('FPS timing setup applied automatically. Check the measured receive rate.')
            else:
                self.configured_fps.setText(f"Target: {info['requested']} FPS — exact FPS control unsupported; exposure and speed configured only.")
                self.status.setText('Exposure and speed are set. This camera cannot confirm the requested numeric FPS through this SDK; actual FPS may differ.')
        else:
            self.status.setText('FPS command accepted. Check measured receive FPS; exposure was not changed.')
        self.refresh_controls()

    def on_speed_applied(self,info):
        self.applying=False
        self.configured_fps.setText('Manual speed preset applied: '+english_speed_name(info['name'],info.get('index')))
        self.status.setText('Preset applied. This preset does not guarantee an exact numeric FPS; check the measured rate.')
        self.refresh_controls()

    def on_fps_measured(self,info):
        if not self.connected: return
        measured=f"{info['sdk']:.1f}" if info['sdk'] is not None else 'unavailable'
        self.measured_fps.setText(f"Measured receive FPS: {measured} • App acquisition FPS: {info['processed']:.1f}")

    def on_applied(self,actual):
        self.applying=False
        self.ready_revision+=1
        self.exposure.setValue(actual)
        self.actual.setText(f'Actual camera exposure: {actual:g} µs = {actual/1000:g} ms • Manual exposure')
        self.status.setText('Exposure confirmed by the camera. Waiting for a fresh frame…')
        self.refresh_controls()

    def capture(self):
        try:
            name=self.host.ready_name()
            frame,at,revision=self.worker.preview()
            if frame is None or time.monotonic()-at>2 or revision!=self.ready_revision:
                raise ValueError('Wait for a fresh camera image before capturing.')
            if self.host.busy() or self.host.armed or self.host.round.phase!='capture':
                raise ValueError('Finish the current operation before capturing.')
            self.waiting=True;self.deadline=time.monotonic()+12
            self.host.capture_waiting=True;self.host.refresh()
            self.worker.capture()
            self.status.setText('Capturing '+name+'…')
        except Exception as e: self.status.setText(str(e))
        self.refresh_controls()

    def capture_if_ready(self):
        if self.capture_button.isEnabled(): self.capture()

    def on_capture(self,payload):
        if not self.waiting: return
        self.waiting=False
        frame,info=payload
        self.host.camera_photo(frame,info)
        self.status.setText('Captured. Enhancing and cropping internally…')
        self.refresh_controls()

    def on_error(self,message):
        self.connected=False
        self.status.setText(message)
        self.cancel_capture()
        self.refresh_controls()

    def on_warning(self,message):
        self.applying=False
        self.status.setText(message)
        self.refresh_controls()

    def on_finished(self):
        old=self.worker;self.worker=None;self.connected=False;self.applying=False
        if old: old.deleteLater()
        self.cancel_capture()
        self.actual.setText('Actual camera exposure: not connected')
        self.measured_fps.setText('Measured FPS: disconnected')
        self.preview.clear();self.preview.setText('Camera disconnected. Scan cameras or reconnect.')
        self.refresh_controls()

    def cancel_capture(self):
        self.waiting=False;self.host.capture_waiting=False;self.host.refresh()

    def tick(self):
        if self.waiting and time.monotonic()>self.deadline:
            self.cancel_capture()
            # Stop acquisition rather than allow a delayed capture to enter a later round.
            if self.worker: self.worker.stop()
            self.status.setText('Capture timed out. Disconnecting; check the camera and reconnect.')
        if self.connected and self.worker:
            frame,at,revision=self.worker.preview()
            if frame is not None:
                if revision==self.ready_revision and self.status.text().startswith('Exposure confirmed by the camera.'):
                    self.status.setText('Exposure confirmed. Ready to capture the next participant.')
                a=np.ascontiguousarray(frame)
                image=QImage(a.data,a.shape[1],a.shape[0],a.strides[0],QImage.Format.Format_RGB888).copy()
                self.preview.setPixmap(QPixmap.fromImage(image).scaled(
                    max(640,self.preview.width()-12),max(300,self.preview.height()-12),
                    Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        self.refresh_controls()

    def refresh_controls(self):
        self.name.setEnabled(not self.waiting and not self.host.busy() and
            not self.host.armed and self.host.round.phase=='capture')
        self.count.setText(f'{len(self.host.round.people)} ready')
        self.start_game_button.setEnabled(len(self.host.round.people)>=2 and
            self.host.round.phase=='capture' and not self.host.busy() and
            not self.waiting and not self.applying and not self.host.armed)
        self.scan_button.setEnabled(self.worker is None)
        self.locate_button.setEnabled(self.worker is None)
        self.device.setEnabled(self.worker is None)
        self.connect_button.setEnabled(not self.scan or self.worker is None)
        self.connect_button.setText('Disconnect' if self.worker else 'Connect')
        manual=not self.auto_fps.isChecked()
        self.auto_fps.setEnabled(not self.applying and not self.waiting)
        self.apply_button.setEnabled(manual and self.connected and not self.applying and not self.waiting)
        self.fps_button.setEnabled(self.connected and not self.applying and not self.waiting)
        self.fps.setEnabled(not self.applying and not self.waiting)
        self.speed.setEnabled(manual and not self.applying and not self.waiting)
        self.speed_button.setEnabled(manual and self.connected and not self.applying and not self.waiting and self.speed.count()>0)
        self.exposure.setEnabled(manual and not self.waiting and not self.applying)
        for b in self.quick_buttons: b.setEnabled(manual and not self.waiting and not self.applying)
        fresh=False
        if self.connected and self.worker:
            frame,at,revision=self.worker.preview()
            fresh=frame is not None and time.monotonic()-at<2 and revision==self.ready_revision
        self.capture_button.setEnabled(fresh and not self.waiting and not self.applying and
            not self.host.busy() and not self.host.armed and self.host.round.phase=='capture')

    def locate_dll(self):
        p,_=QFileDialog.getOpenFileName(self,'Locate the HuaTeng 64-bit SDK DLL','','64-bit SDK (MVCAMSDK_X64.dll)')
        if p:
            (BASE/'camera_config.json').write_text(json.dumps({'sdk_dll':str(Path(p).resolve())}),encoding='utf-8')
            self.status.setText('SDK path saved. Click Scan cameras. If already loaded, restart the game first.')

    def closeEvent(self,event):
        if self.worker:
            self.worker.stop()
            if not self.worker.wait(1800):
                self.status.setText('Waiting for the camera driver to finish… Please close again shortly.')
                event.ignore();return
        self.connected=False;self.cancel_capture();event.accept()
