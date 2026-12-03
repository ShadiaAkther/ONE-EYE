"""HuaTeng/MindVision SDK camera. Native calls stay on one acquisition thread."""
import ctypes
import importlib
import json
import math
import os
import queue
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import QThread, Signal

BASE = Path(__file__).resolve().parent
_dll_directories = []


class ExactFPSUnsupported(ValueError):
    pass


def load_sdk():
    if os.name != 'nt':
        raise RuntimeError('Direct HuaTeng capture requires Windows with the 64-bit HuaTeng SDK installed.')
    if ctypes.sizeof(ctypes.c_void_p) != 8:
        raise RuntimeError('Install 64-bit Python and the 64-bit HuaTeng SDK.')
    config = BASE / 'camera_config.json'
    selected = json.loads(config.read_text(encoding='utf-8')).get('sdk_dll') if config.exists() else None
    candidates = [Path(selected)] if selected else []
    candidates += [BASE/'sdk'/'MVCAMSDK_X64.dll',BASE/'MVCAMSDK_X64.dll',
                   Path(os.environ.get('WINDIR','C:/Windows'))/'System32'/'MVCAMSDK_X64.dll']
    for p in candidates:
        if p.is_file():
            _dll_directories.append(os.add_dll_directory(str(p.parent.resolve())))
            # Use the existing SDK binding unchanged. It reads this cached DLL object.
            ctypes.windll.MVCAMSDK_X64 = ctypes.WinDLL(str(p.resolve()))
            break
    try:
        return importlib.import_module('mvsdk')
    except (OSError,ImportError) as e:
        raise RuntimeError('Cannot load MVCAMSDK_X64.dll. Install the HuaTeng Windows SDK, '
                           'or click Locate SDK DLL and select its 64-bit MVCAMSDK_X64.dll. '
                           'Keep its companion DLLs in the same folder. Details: '+str(e)) from e


class SDKSession:
    def __init__(self,sdk):
        self.sdk,self.handle,self.buffer = sdk,None,None
        self.capacity,self.channels,self.exposure = 0,3,None
        self.fps_target=None
        self.speed_options=[]

    def check(self,status):
        if status != 0:
            raise self.sdk.CameraException(status)

    def get(self,call,*args):
        value=call(*args)
        self.check(self.sdk.GetLastError())
        return value

    def open(self,device):
        s=self.sdk
        try:
            self.handle=s.CameraInit(device,-1,-1)
            cap=self.get(s.CameraGetCapability,self.handle)
            try:
                count=int(cap.iFrameSpeedDesc)
                if 0<count<=32:
                    self.speed_options=[(int(cap.pFrameSpeedDesc[i].iIndex),
                                         str(cap.pFrameSpeedDesc[i].GetDescription())) for i in range(count)]
            except AttributeError:
                pass
            self.channels=1 if cap.sIspCapacity.bMonoSensor else 3
            self.capacity=int(cap.sResolutionRange.iWidthMax)*int(cap.sResolutionRange.iHeightMax)*self.channels
            if self.capacity <= 0: raise RuntimeError('Camera reported invalid image dimensions.')
            self.check(s.CameraSetIspOutFormat(self.handle,s.CAMERA_MEDIA_TYPE_MONO8 if self.channels==1 else s.CAMERA_MEDIA_TYPE_BGR8))
            self.check(s.CameraSetTriggerMode(self.handle,0))
            self.check(s.CameraSetAeState(self.handle,0))
            # Avoid inherited horizontal mirroring where the camera supports this control.
            for direction in [0,1]:
                code=s.CameraSetMirror(self.handle,direction,0)
                if code not in (0,getattr(s,'CAMERA_STATUS_NOT_SUPPORTED',-4)):
                    self.check(code)
            self.buffer=s.CameraAlignMalloc(self.capacity,16)
            if not self.buffer: raise MemoryError('Could not allocate the camera image buffer.')
            self.range=None
            self.range_source='not reported; camera validates entered values'
            # Some SDK/model combinations report zero or unusable range values.
            # A missing range must not prevent acquisition or invent a hardware limit.
            try:
                lo,hi,step=self.get(s.CameraGetExposureTimeRange,self.handle)
                if math.isfinite(lo) and math.isfinite(hi) and 0 <= lo < hi and hi >= .001:
                    self.range=(max(.001,float(lo)),float(hi),
                                float(step) if math.isfinite(step) and step>0 else 1.)
                    self.range_source='camera range query'
            except (AttributeError,s.CameraException):
                pass
            if self.range is None:
                try:
                    # SDK capability limits are sensor lines, not microseconds.
                    line=float(self.get(s.CameraGetExposureLineTime,self.handle))
                    lo=float(cap.sExposeDesc.uiExposeTimeMin)*line
                    hi=float(cap.sExposeDesc.uiExposeTimeMax)*line
                    if math.isfinite(line) and line>0 and math.isfinite(lo) and math.isfinite(hi) and 0<=lo<hi and hi>=.001:
                        self.range=(max(.001,lo),hi,line)
                        self.range_source='sensor-line capability conversion'
                except (AttributeError,s.CameraException):
                    pass
            self.exposure=float(self.get(s.CameraGetExposureTime,self.handle))
            self.check(s.CameraPlay(self.handle))
            return self.range,self.exposure
        except Exception:
            self.close()
            raise

    def set_exposure(self,microseconds):
        value=float(microseconds)
        if not math.isfinite(value) or value<=0:
            raise ValueError('Exposure must be a positive number in microseconds.')
        if self.range is not None and not self.range[0] <= value <= self.range[1]:
            raise ValueError(f'Exposure must be within {self.range[0]:g}–{self.range[1]:g} µs.')
        if self.fps_target and value>1e6/self.fps_target:
            raise ValueError(f'{self.fps_target} FPS allows {1e6/self.fps_target:g} µs per frame. '
                             'Lower FPS first or choose a shorter exposure; exposure was not changed.')
        self.check(self.sdk.CameraSetAeState(self.handle,0))
        self.check(self.sdk.CameraSetExposureTime(self.handle,value))
        actual=float(self.get(self.sdk.CameraGetExposureTime,self.handle))
        if not math.isfinite(actual) or actual <= 0:
            raise RuntimeError('The camera returned an invalid exposure readback.')
        self.exposure=actual
        return actual

    def configured_fps(self):
        try:
            getter=getattr(self.sdk,'CameraGetFrameRate',None)
            if getter:
                value=int(self.get(getter,self.handle))
            else:
                getter=self.sdk._sdk.CameraGetFrameRate
                getter.argtypes=[ctypes.c_int,ctypes.POINTER(ctypes.c_int)]
                getter.restype=ctypes.c_int
                output=ctypes.c_int()
                self.check(getter(self.handle,ctypes.byref(output)))
                value=output.value
            return value if value>=0 else None
        except (AttributeError,self.sdk.CameraException):
            return None

    def set_fps(self,target):
        target=int(target)
        if not 200<=target<=500:
            raise ValueError('Choose a target between 200 and 500 FPS.')
        if self.exposure and self.exposure>1e6/target:
            raise ValueError(f'{target} FPS has {1e6/target:g} µs per frame. '
                             'Reduce exposure manually first; FPS was not changed.')
        try:
            setter=getattr(self.sdk,'CameraSetFrameRate',None)
            if setter:
                self.check(setter(self.handle,target))
            else:
                setter=self.sdk._sdk.CameraSetFrameRate
                setter.argtypes=[ctypes.c_int,ctypes.c_int]
                setter.restype=ctypes.c_int
                self.check(setter(self.handle,target))
        except AttributeError as e:
            raise ExactFPSUnsupported('Exact FPS command is unavailable in this SDK. Use a manual speed preset.') from e
        except self.sdk.CameraException as e:
            if e.error_code==getattr(self.sdk,'CAMERA_STATUS_NOT_SUPPORTED',-4):
                raise ExactFPSUnsupported('This camera does not support exact numeric FPS through this SDK. '
                                 'Use a manual speed preset and check measured SDK receive FPS.') from e
            raise
        self.fps_target=target
        return dict(requested=target,configured=self.configured_fps())

    def configure_for_fps(self,target):
        """Select exposure and a fast preset, then request native numeric FPS.

        This is a timing policy, not automatic image-brightness control.
        Unsupported numeric FPS remains explicitly unconfirmed.
        """
        target=int(target)
        if not 200<=target<=500: raise ValueError('Choose 200–500 FPS.')
        interval=1e6/target
        exposure=.8*interval
        if self.range:
            exposure=min(max(exposure,self.range[0]),self.range[1])
            if self.range[0]>interval:
                raise ValueError('The camera minimum exposure is too long for this FPS.')
        speed=None
        if self.speed_options:
            # SDK speed indices conventionally run low → normal → high.
            # Prefer explicit high-speed descriptions where available.
            def rank(item):
                index,name=item;text=name.lower()
                level=(4 if '超高速' in text or 'ultra' in text else
                       3 if '高速' in text or 'high' in text else
                       2 if any(word in text for word in ['normal','普通','正常','medium','中速']) else
                       1 if 'low' in text or '低速' in text else 0)
                return level,index
            index,_=max(self.speed_options,key=rank)
            speed=self.set_speed(index)
        # First shorten exposure when needed. When lowering FPS, request the
        # slower rate before lengthening exposure beyond an existing FPS limit.
        if self.exposure and exposure<self.exposure:
            self.set_exposure(exposure)
        exact=True
        try: result=self.set_fps(target)
        except ExactFPSUnsupported:
            exact=False;result=dict(requested=target,configured=self.configured_fps())
        if not exact and self.fps_target:
            exposure=min(exposure,.8e6/self.fps_target)
        self.set_exposure(exposure)
        result.update(automatic=True,exact_supported=exact,exposure_us=self.exposure,
                      speed=speed,frame_interval_us=interval)
        return result

    def set_speed(self,index):
        if index not in [i for i,_ in self.speed_options]:
            raise ValueError('Select a speed preset reported by the camera.')
        self.check(self.sdk.CameraSetFrameSpeed(self.handle,index))
        actual=int(self.get(self.sdk.CameraGetFrameSpeed,self.handle))
        return dict(index=actual,name=next((name for i,name in self.speed_options if i==actual),str(actual)))

    def valid_frame_count(self):
        try:
            return int(self.get(self.sdk.CameraGetFrameStatistic,self.handle).iCapture)
        except (AttributeError,self.sdk.CameraException):
            return None

    def read(self,flip_vertical=False):
        s=self.sdk
        raw,head=s.CameraGetImageBuffer(self.handle,200)
        try:
            h,w=int(head.iHeight),int(head.iWidth)
            count=h*w*self.channels
            if h <= 0 or w <= 0 or count > self.capacity:
                raise RuntimeError('Camera frame exceeds the allocated SDK buffer.')
            self.check(s.CameraImageProcess(self.handle,raw,self.buffer,head))
            # Copy before another acquisition reuses the SDK-owned buffers.
            data=(ctypes.c_ubyte*count).from_address(self.buffer)
            image=np.frombuffer(data,dtype=np.uint8).reshape(h,w,self.channels).copy()
            rgb=cv2.cvtColor(image[:,:,0],cv2.COLOR_GRAY2RGB) if self.channels==1 else cv2.cvtColor(image,cv2.COLOR_BGR2RGB)
            if flip_vertical: rgb=cv2.flip(rgb,0)
            return rgb, float(getattr(head,'uiExpTime',0))
        finally:
            self.check(s.CameraReleaseImageBuffer(self.handle,raw))

    def close(self):
        # Call only after acquisition stops; never free a buffer being used by a read.
        if self.handle is not None:
            h,self.handle=self.handle,None
            try: self.check(self.sdk.CameraUnInit(h))
            finally:
                if self.buffer:
                    p,self.buffer=self.buffer,None
                    self.sdk.CameraAlignFree(p)
        elif self.buffer:
            p,self.buffer=self.buffer,None
            self.sdk.CameraAlignFree(p)


class CameraWorker(QThread):
    devices_found=Signal(object)
    connected=Signal(object)
    exposure_applied=Signal(float)
    fps_applied=Signal(object)
    speed_applied=Signal(object)
    fps_measured=Signal(object)
    captured=Signal(object)
    failed=Signal(str)
    warning=Signal(str)

    def __init__(self,device_index=None,initial_exposure=250,flip_vertical=True,sdk=None):
        super().__init__()
        self.device_index,self.initial_exposure,self.flip_vertical=device_index,initial_exposure,flip_vertical
        self.injected_sdk=sdk
        self.commands=queue.Queue()
        self.stop_event=threading.Event()
        self.lock=threading.Lock()
        self.latest=None
        self.latest_at=0.
        self.revision=0
        self.frame_revision=-1
        self.capture_pending=False

    def set_exposure(self,value): self.commands.put(('exposure',float(value)))
    def set_fps(self,value): self.commands.put(('fps',int(value)))
    def configure_for_fps(self,value): self.commands.put(('auto_fps',int(value)))
    def set_speed(self,index): self.commands.put(('speed',int(index)))
    def capture(self): self.commands.put(('capture',None))
    def stop(self): self.stop_event.set()

    def preview(self):
        with self.lock:
            return self.latest,self.latest_at,self.frame_revision

    def run(self):
        session=None
        try:
            sdk=self.injected_sdk or load_sdk()
            if hasattr(sdk,'CameraSdkInit'):
                code=sdk.CameraSdkInit(1)
                if code: raise sdk.CameraException(code)
            devices=sdk.CameraEnumerateDevice()
            names=[]
            for dev in devices:
                model=dev.GetProductName()
                serial=dev.GetSn()
                names.append(f'{model} — {serial}' if serial else str(model))
            if self.device_index is None:
                self.devices_found.emit(names); return
            if not 0 <= self.device_index < len(devices):
                raise RuntimeError('No camera found. Connect the FPS camera, close HuaTeng software, then Scan cameras.')
            session=SDKSession(sdk)
            limits,actual=session.open(devices[self.device_index])
            try: actual=session.set_exposure(self.initial_exposure)
            except Exception as e: self.warning.emit('Requested exposure not applied; keeping current camera value. '+str(e))
            self.connected.emit(dict(name=names[self.device_index],range=limits,actual=actual,
                                     range_source=session.range_source,speeds=session.speed_options,
                                     configured_fps=session.configured_fps()))
            settle=3; last_good=time.monotonic(); last_notice=0.
            stats_time=time.monotonic();stats_count=session.valid_frame_count();processed=0
            while not self.stop_event.is_set():
                now=time.monotonic()
                if now-stats_time>=1:
                    count=session.valid_frame_count();elapsed=now-stats_time
                    sdk_fps=(count-stats_count)/elapsed if count is not None and stats_count is not None and count>=stats_count else None
                    self.fps_measured.emit(dict(sdk=sdk_fps,processed=processed/elapsed))
                    stats_time=now;stats_count=count;processed=0
                while True:
                    try: command,value=self.commands.get_nowait()
                    except queue.Empty: break
                    if command=='exposure':
                        try:
                            actual=session.set_exposure(value)
                            self.revision+=1;settle=3
                            with self.lock: self.latest=None;self.latest_at=0
                            self.exposure_applied.emit(actual)
                        except Exception as e: self.warning.emit('Exposure was not applied: '+str(e))
                    elif command=='auto_fps':
                        try:
                            result=session.configure_for_fps(value)
                            actual=session.exposure
                            self.revision+=1;settle=3
                            with self.lock: self.latest=None;self.latest_at=0
                            result['revision']=self.revision
                            self.fps_applied.emit(result)
                        except Exception as e:
                            # A driver may have applied part of the setup before
                            # rejecting a later command. Keep capture metadata and
                            # the UI consistent with the last exposure readback.
                            actual=session.exposure
                            self.revision+=1;settle=3
                            with self.lock: self.latest=None;self.latest_at=0
                            self.exposure_applied.emit(actual)
                            self.warning.emit('Automatic FPS setup incomplete: '+str(e))
                    elif command=='fps':
                        try:
                            result=session.set_fps(value);settle=3
                            self.fps_applied.emit(result)
                        except Exception as e: self.warning.emit('FPS was not applied: '+str(e))
                    elif command=='speed':
                        try:
                            result=session.set_speed(value);settle=3
                            self.speed_applied.emit(result)
                        except Exception as e: self.warning.emit('Speed preset was not applied: '+str(e))
                    elif command=='capture': self.capture_pending=True
                try: image,frame_exposure=session.read(self.flip_vertical)
                except sdk.CameraException as e:
                    if e.error_code != sdk.CAMERA_STATUS_TIME_OUT: raise
                    if time.monotonic()-last_good > 3 and time.monotonic()-last_notice > 3:
                        self.warning.emit('Waiting for camera frames. Check the USB cable and close other camera software.')
                        last_notice=time.monotonic()
                    continue
                last_good=time.monotonic()
                processed+=1
                if settle:
                    settle-=1;continue
                # Avoid using queued frames from before an exposure change.
                if frame_exposure > 0 and abs(frame_exposure-actual)>max(2,actual*.03):
                    continue
                with self.lock:
                    self.latest=image;self.latest_at=time.monotonic();self.frame_revision=self.revision
                if self.capture_pending:
                    self.capture_pending=False
                    self.captured.emit((image.copy(),dict(exposure_us=actual,frame_exposure_us=frame_exposure,
                                                         requested_fps=session.fps_target,
                                                         camera=names[self.device_index])))
        except Exception as e:
            self.failed.emit(str(e))
        finally:
            if session:
                try: session.close()
                except Exception as e: self.warning.emit('Camera cleanup: '+str(e))
