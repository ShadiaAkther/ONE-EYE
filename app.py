"""Can you recognize yourself from ONE eye? Local Windows retreat game."""
import os
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import Qt, QThread, Signal, QTimer, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QPixmap, QImage, QIcon
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QGridLayout, QLabel, QPushButton, QLineEdit, QComboBox,
    QListWidget, QFileDialog, QMessageBox, QScrollArea, QInputDialog, QGraphicsOpacityEffect)

from engine import BASE, Processor, Round
from camera_panel import CameraPanel
from reveal_widgets import OutcomeBanner

STYLE = '''
QWidget { background:#f7f3eb; color:#24352e; font-family:Segoe UI; font-size:15px; }
QLabel#title { font-size:32px; font-weight:700; }
QLabel#subtitle { color:#6b756c; font-size:17px; }
QPushButton { background:#275e4c; color:white; border:0; border-radius:8px;
 padding:12px 18px; font-weight:600; }
QPushButton:hover { background:#387a61; }
QPushButton:disabled { background:#b9c1b7; color:#ebeee9; }
QLineEdit,QComboBox,QSpinBox,QListWidget { background:white; border:1px solid #d7dbd0;
 border-radius:6px; padding:8px; }
QScrollArea { border:0; }
'''


def pixmap(value, width, height, allow_upscale=True):
    if isinstance(value, np.ndarray):
        a = np.ascontiguousarray(value)
        q = QImage(a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format.Format_RGB888).copy()
        p = QPixmap.fromImage(q)
    else:
        p = QPixmap(str(value))
    if not allow_upscale:
        width, height = min(width,p.width()), min(height,p.height())
    return p.scaled(width, height, Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation)


def label(text, object_name=None):
    q = QLabel(text)
    q.setWordWrap(True)
    if object_name:
        q.setObjectName(object_name)
    return q


def button(text, action, layout):
    b = QPushButton(text)
    b.clicked.connect(action)
    layout.addWidget(b)
    return b


class Prepare(QThread):
    ready = Signal(object)
    failed = Signal(str)
    def __init__(self, path, mode):
        super().__init__()
        self.path, self.mode = path, mode

    def run(self):
        processor = None
        try:
            processor = Processor()
            self.ready.emit(processor.prepare(self.path, self.mode))
        except Exception as e:
            traceback.print_exc()
            self.failed.emit(str(e))
        finally:
            if processor:
                processor.close()


class Audience(QMainWindow):
    changed = Signal()
    def __init__(self, host):
        super().__init__()
        self.host, self.selection, self.reveal_index = host, None, 0
        self.reveal_stage='eye'
        self.countdown=3
        self.reveal_round=None
        self.reveal_timer=QTimer(self)
        self.reveal_timer.setInterval(650)
        self.reveal_timer.timeout.connect(self.countdown_tick)
        self.photo_animation=None
        self.setWindowTitle('ONE EYE — Game screen')
        self.resize(1100, 800)
        self.render()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_F11:
            self.showNormal() if self.isFullScreen() else self.showFullScreen()
        elif event.key() == Qt.Key.Key_Escape:
            self.showNormal()
        else:
            super().keyPressEvent(event)

    def render(self):
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(30,25,30,25)
        layout.setSpacing(16)
        layout.addWidget(label('Can you recognize yourself\nfrom ONE eye?', 'title'))
        r = self.host.round
        if r.phase == 'capture':
            layout.addWidget(label('Look closer. You know this person.', 'subtitle'))
            layout.addStretch()
            msg = label(f'{len(r.people)} participants ready\n\nYour photos stay hidden until the reveal.')
            msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
            msg.setStyleSheet('font-size:26px;')
            layout.addWidget(msg)
            layout.addStretch()
        elif r.phase == 'guess':
            current = next(p for p in r.people if p['id'] not in r.answers)
            layout.addWidget(label(f"{current['name']}, which eye is yours?", 'subtitle'))
            layout.addWidget(label(f'Guess {len(r.answers)+1} of {len(r.people)} • Answers revealed together'))
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            tiles = QWidget()
            grid = QGridLayout(tiles)
            for i, pid in enumerate(r.order):
                tile = QPushButton(f'  {i+1}  ')
                eye_preview=pixmap(r.asset(pid),420,210,allow_upscale=True)
                tile.setIcon(QIcon(eye_preview))
                from PySide6.QtCore import QSize
                tile.setIconSize(QSize(eye_preview.width(),eye_preview.height()))
                tile.setMinimumSize(460,255)
                if self.selection == pid:
                    tile.setStyleSheet('background:#bd7b3b; border:4px solid #694522;')
                tile.clicked.connect(lambda checked=False, p=pid: self.select(p))
                grid.addWidget(tile,i//2,i%2)
            scroll.setWidget(tiles)
            layout.addWidget(scroll,1)
            confirm = button('Confirm my choice', self.submit, layout)
            confirm.setEnabled(self.selection is not None)
        elif r.phase == 'reveal':
            if self.reveal_index < len(r.people):
                p = r.people[self.reveal_index]
                selected = r.answers[p['id']]
                correct = selected == p['id']
                layout.addWidget(label(f"{p['name']}, let's see your choice…", 'subtitle'))
                if self.reveal_stage!='result':
                    layout.addStretch()
                    choice=label(f'You chose eye #{r.order.index(selected)+1}')
                    choice.setAlignment(Qt.AlignmentFlag.AlignCenter);layout.addWidget(choice)
                    eye=QLabel();eye.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    eye.setPixmap(pixmap(r.asset(selected),680,340,allow_upscale=False));layout.addWidget(eye)
                    layout.addStretch()
                    if self.reveal_stage=='countdown':
                        number=label(str(self.countdown))
                        number.setAlignment(Qt.AlignmentFlag.AlignCenter)
                        number.setStyleSheet('font-size:52px; font-weight:bold; color:#bd7b3b;')
                        layout.addWidget(number)
                    else:
                        button('Reveal the photo!',self.begin_reveal,layout)
                else:
                    layout.addWidget(OutcomeBanner(correct))
                    photos=QWidget();row=QHBoxLayout(photos)
                    for title,pid in [('Your choice',selected),('This is you',p['id'])]:
                        col=QVBoxLayout()
                        col.addWidget(label(title+' — '+r.person(pid)['name']))
                        eye=QLabel();eye.setPixmap(pixmap(r.asset(pid),300,150,allow_upscale=False));col.addWidget(eye)
                        photo=QLabel();photo.setPixmap(pixmap(r.asset(pid,'enhanced'),410,280));col.addWidget(photo)
                        row.addLayout(col)
                    layout.addWidget(photos,1)
                    effect=QGraphicsOpacityEffect(photos);photos.setGraphicsEffect(effect)
                    self.photo_animation=QPropertyAnimation(effect,b'opacity',photos)
                    self.photo_animation.setDuration(700)
                    self.photo_animation.setStartValue(0.)
                    self.photo_animation.setEndValue(1.)
                    self.photo_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
                    self.photo_animation.start()
                    button('Next reveal' if self.reveal_index+1 < len(r.people) else 'See results',self.next_reveal,layout)
            else:
                score = sum(k == v for k,v in r.answers.items())
                layout.addWidget(label(f'{score} / {len(r.people)} recognized themselves!', 'subtitle'))
                for p in r.people:
                    correct = r.answers[p['id']] == p['id']
                    layout.addWidget(label(f"{'✓' if correct else '✗'}  {p['name']}"))
                layout.addStretch()
                layout.addWidget(label('Ready for another round? Ask the organizer.'))
        self.setCentralWidget(root)

    def select(self, pid):
        self.selection = pid
        self.render()

    def submit(self):
        r = self.host.round
        current = next(p for p in r.people if p['id'] not in r.answers)
        try:
            r.submit(current['id'], self.selection)
        except Exception as e:
            QMessageBox.warning(self,'Could not save answer',str(e)); return
        self.selection = None
        self.render()
        self.changed.emit()

    def next_reveal(self):
        if self.reveal_stage!='result': return
        self.reveal_timer.stop()
        self.reveal_index += 1
        self.reveal_stage='eye'
        self.render()

    def reset_reveal(self):
        self.reveal_timer.stop()
        self.reveal_index=0;self.reveal_stage='eye';self.reveal_round=None

    def begin_reveal(self):
        if self.host.round.phase!='reveal' or self.reveal_stage!='eye': return
        self.reveal_round=self.host.round
        self.reveal_stage='countdown';self.countdown=3
        self.render();self.reveal_timer.start()

    def countdown_tick(self):
        if self.reveal_round is not self.host.round or self.host.round.phase!='reveal' or self.reveal_stage!='countdown':
            self.reveal_timer.stop();return
        self.countdown-=1
        if self.countdown<=0:
            self.reveal_timer.stop();self.reveal_stage='result'
        self.render()

    def closeEvent(self,event):
        self.reveal_timer.stop()
        if self.reveal_stage=='countdown': self.reveal_stage='eye'
        event.accept()


class Organizer(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('ONE EYE')
        self.resize(720,750)
        self.round = self.make_round()
        self.worker = None
        self.watch_folder, self.baseline, self.stable = None, {}, {}
        self.armed = False
        self.camera = None
        self.capture_waiting = False
        self.pending_capture_info = None
        self.pending_name, self.pending_mode = '', ''
        root = QWidget(); layout = QVBoxLayout(root)
        layout.setContentsMargins(25,25,25,25)
        layout.addWidget(label('ONE EYE','title'))
        layout.addWidget(label('1 Capture → 2 Guess → 3 Reveal','subtitle'))
        layout.addWidget(label('Capture individually with the FPS camera. Enhancement and eye cropping happen internally.'))
        # Keep the synchronized name state, with entry only in the camera window.
        self.name = QLineEdit(self); self.name.hide()
        self.camera_button = button('Open HuaTeng FPS camera',self.open_camera,layout)
        self.mode = QComboBox(); self.mode.addItems(['Zero-DCE++','Brightness fallback','Original']); layout.addWidget(self.mode)
        layout.addWidget(label('Live preview, exposure time and Capture are inside the FPS camera window.'))
        optional = QWidget(); optional_layout=QVBoxLayout(optional)
        toggle=QPushButton('Other options: photo import / capture folder')
        toggle.setCheckable(True);toggle.toggled.connect(optional.setVisible);layout.addWidget(toggle)
        layout.addWidget(optional);optional.setVisible(False)
        row = QHBoxLayout(); optional_layout.addLayout(row)
        self.import_button = button('Import photo',self.import_photo,row)
        self.watch_button = button('Choose camera save folder',self.choose_folder,row)
        self.folder_label = label('Fallback only: select the folder where external camera software saves snapshots.'); optional_layout.addWidget(self.folder_label)
        self.arm_button = button('Arm next snapshot',self.arm,optional_layout)
        self.people = QListWidget(); layout.addWidget(self.people,1)
        self.remove_button = button('Remove selected participant / retake',self.remove_person,layout)
        self.status = label('Ready. Open the FPS camera to enter a name and capture.'); layout.addWidget(self.status)
        self.start_button = button('Start guessing',self.start_game,layout)
        row = QHBoxLayout(); layout.addLayout(row)
        button('Show game window',self.show_game,row)
        button('New round',self.new_round,row)
        button('Resume saved round',self.resume,row)
        layout.addWidget(label('Game window: move it to the projector; press F11 for fullscreen.\nRound photos and answers are saved locally in rounds/.'))
        self.setCentralWidget(root)
        self.audience = Audience(self); self.audience.changed.connect(self.refresh)
        self.timer = QTimer(self); self.timer.timeout.connect(self.scan_folder); self.timer.start(750)
        self.refresh()

    def make_round(self):
        import uuid
        return Round(BASE/'rounds'/(datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:6]))

    def busy(self):
        return self.worker is not None

    def ready_name(self):
        name = self.name.text().strip()
        if not name: raise ValueError('Enter the participant name in the camera window first.')
        if any(p['name'].casefold() == name.casefold() for p in self.round.people):
            raise ValueError('This name is already captured. Use another nickname or remove their previous capture.')
        if len(self.round.people) >= 12: raise ValueError('This version supports up to 12 people per round.')
        return name

    def import_photo(self):
        if not self.ensure_fallback_name(): return
        try: self.ready_name()
        except ValueError as e: self.status.setText(str(e)); return
        p,_ = QFileDialog.getOpenFileName(self,'Choose one participant photo','','Images (*.png *.jpg *.jpeg *.bmp *.tif *.tiff)')
        if p: self.armed = False; self.process(p)

    def process(self,path,capture_info=None):
        if self.busy() or self.round.phase != 'capture': return
        self.pending_capture_info = capture_info
        try: self.pending_name = self.ready_name()
        except ValueError as e: self.status.setText(str(e)); return
        self.pending_mode = self.mode.currentText()
        self.status.setText('Enhancing and cropping internally… Please wait.')
        self.worker = Prepare(path,self.pending_mode)
        self.worker.ready.connect(self.prepared)
        self.worker.failed.connect(self.failed)
        self.worker.finished.connect(self.finished)
        self.worker.start(); self.refresh()

    def prepared(self,result):
        try:
            pid=self.round.add(self.pending_name,result,self.pending_mode)
            if self.pending_capture_info:
                self.round.person(pid)['capture'] = self.pending_capture_info
                self.round.save()
            self.status.setText(f'{self.pending_name} is ready. Full photo hidden. Enter the next name.')
            self.name.clear()
        except Exception as e: self.status.setText(str(e))
        finally:
            # The temporary SDK capture is not a separate saved participant.
            (self.round.folder/'_capture.png').unlink(missing_ok=True)
        self.audience.render()

    def failed(self,message):
        self.status.setText(message + '\nNo participant was added. Retake or import another photo.')
        (self.round.folder/'_capture.png').unlink(missing_ok=True)

    def finished(self):
        worker = self.worker
        self.worker = None
        if worker: worker.deleteLater()
        self.refresh()
        if self.camera:
            self.camera.status.setText(self.status.text())
            self.camera.refresh_controls()
            if self.round.phase=='capture': self.camera.name.setFocus()

    def files_snapshot(self):
        result = {}
        if self.watch_folder:
            for p in self.watch_folder.iterdir():
                if p.suffix.lower() in {'.png','.jpg','.jpeg','.bmp','.tif','.tiff'}:
                    try:
                        s = p.stat(); result[str(p)] = (s.st_mtime_ns,s.st_size)
                    except OSError: pass
        return result

    def choose_folder(self):
        p = QFileDialog.getExistingDirectory(self,'HuaTeng snapshot save folder')
        if p:
            self.watch_folder = Path(p)
            self.folder_label.setText(str(p)); self.armed = False; self.refresh()

    def arm(self):
        if self.armed:
            self.armed = False; self.status.setText('Snapshot cancelled.'); self.refresh(); return
        if not self.ensure_fallback_name(): return
        try:
            self.ready_name()
            if not self.watch_folder: raise ValueError('Choose the camera save folder first.')
            self.baseline = self.files_snapshot(); self.stable = {}; self.armed = True
            self.status.setText('Armed. Now take ONE Snapshot in the HuaTeng software. Waiting for a new image…')
        except Exception as e: self.status.setText(str(e))
        self.refresh()

    def scan_folder(self):
        if not self.armed or self.busy(): return
        try:
            now = self.files_snapshot()
            changed = [(p,s) for p,s in now.items() if s != self.baseline.get(p) and s[1] > 0]
            for p,s in sorted(changed,key=lambda item:item[1][0],reverse=True):
                old = self.stable.get(p)
                if old and old[0] == s and time.monotonic()-old[1] >= 1.2:
                    # Decode once to ensure a complete supported image, including TIFF.
                    from engine import read_rgb
                    try: read_rgb(p)
                    except Exception: continue
                    self.armed = False; self.process(p); return
                if not old or old[0] != s: self.stable[p] = (s,time.monotonic())
        except OSError as e:
            self.armed = False; self.status.setText('Camera folder unavailable: '+str(e)); self.refresh()

    def open_camera(self):
        if self.camera is None:
            self.camera=CameraPanel(self)
        self.camera.show();self.camera.raise_()

    def ensure_fallback_name(self):
        if self.name.text().strip(): return True
        name,ok=QInputDialog.getText(self,'Participant name','Name or nickname for this photo:')
        if not ok or not name.strip(): return False
        self.name.setText(name.strip())
        return True

    def camera_photo(self,frame,info):
        from PIL import Image
        path=self.round.folder/'_capture.png'
        try:
            Image.fromarray(frame).save(path)
            self.capture_waiting=False
            self.process(path,capture_info=info)
        except Exception as e:
            self.capture_waiting=False
            self.status.setText('Could not capture: '+str(e))
            self.refresh()

    def remove_person(self):
        i = self.people.currentRow()
        if i < 0 or self.round.phase != 'capture': return
        p = self.round.people.pop(i)
        self.round.save()
        for suffix in ['original','enhanced','eye']:
            self.round.asset(p['id'],suffix).unlink(missing_ok=True)
        self.name.setText(p['name']); self.refresh(); self.audience.render()

    def start_game(self):
        if not self.can_switch(): return
        try: self.round.start()
        except Exception as e: self.status.setText(str(e)); return
        self.armed = False
        if self.camera: self.camera.close()
        self.audience.selection = None; self.audience.reset_reveal()
        self.show_game(); self.refresh()

    def show_game(self):
        self.audience.render(); self.audience.show(); self.audience.raise_()

    def can_switch(self):
        if self.busy() or self.armed or self.capture_waiting:
            self.status.setText('Wait for capture/processing or cancel the armed snapshot first.'); return False
        return True

    def new_round(self):
        if not self.can_switch(): return
        if self.round.people and QMessageBox.question(self,'New round','Start a new round? The current round remains saved.') != QMessageBox.StandardButton.Yes: return
        if self.camera: self.camera.close()
        self.round = self.make_round(); self.name.clear()
        self.audience.selection = None; self.audience.reset_reveal()
        self.status.setText('New round. Open the FPS camera to enter the first name.')
        self.refresh(); self.audience.render()

    def resume(self):
        if not self.can_switch(): return
        p,_ = QFileDialog.getOpenFileName(self,'Select saved session',str(BASE/'rounds'),'Round session (session.json)')
        if not p: return
        try:
            r = Round.load(Path(p).parent)
            for person in r.people:
                for suffix in ['original','enhanced','eye']:
                    if not r.asset(person['id'],suffix).exists(): raise ValueError('Round has missing photo files.')
            if self.camera: self.camera.close()
            self.round = r; self.audience.selection = None; self.audience.reset_reveal()
            self.refresh(); self.audience.render(); self.status.setText('Saved round restored.')
        except Exception as e: self.status.setText('Could not resume: '+str(e))

    def refresh(self):
        self.people.clear()
        for p in self.round.people:
            self.people.addItem(p['name'] + (' — answer saved' if p['id'] in self.round.answers else ' — ready'))
        capture = self.round.phase == 'capture' and not self.busy() and not self.capture_waiting
        for w in [self.import_button,self.watch_button,self.remove_button,self.camera_button,self.mode]:
            w.setEnabled(capture and not self.armed)
        self.name.setEnabled(capture and not self.armed)
        self.arm_button.setEnabled(capture)
        self.arm_button.setText('Cancel waiting for snapshot' if self.armed else 'Arm next snapshot')
        self.start_button.setEnabled(capture and not self.armed and len(self.round.people)>=2)

    def closeEvent(self,event):
        if self.busy():
            self.status.setText('Please wait for image processing before closing.'); event.ignore(); return
        if self.camera:
            self.camera.close()
            if self.camera.isVisible(): event.ignore(); return
        self.audience.close(); event.accept()


if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setStyle('Fusion'); app.setStyleSheet(STYLE)
    window = Organizer(); window.show()
    sys.exit(app.exec())
