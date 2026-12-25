"""SDK contract tests use a simulated binding; they do not verify physical hardware."""
import ctypes
import time
import unittest
from types import SimpleNamespace as NS
import numpy as np
from camera_sdk import SDKSession,CameraWorker


class FakeSDK:
    CAMERA_MEDIA_TYPE_MONO8=1
    CAMERA_MEDIA_TYPE_BGR8=3
    CAMERA_STATUS_NOT_SUPPORTED=-4
    CAMERA_STATUS_TIME_OUT=-12
    class CameraException(Exception):
        def __init__(self,code): self.error_code=code;super().__init__(str(code))
    def __init__(self,mono=False):
        self.mono=mono;self.exposure=500.;self.error=0;self.allocated={}
        self.released=0;self.closed=0;self.reject_exposure=False;self.fail_processing=False
    def CameraSdkInit(self,_): return 0
    def CameraEnumerateDevice(self):
        return [NS(GetProductName=lambda:'HT-test',GetSn=lambda:'TEST-001')]
    def CameraInit(self,*args): return 17
    def CameraGetCapability(self,*args):
        return NS(sIspCapacity=NS(bMonoSensor=self.mono),sResolutionRange=NS(iWidthMax=8,iHeightMax=4))
    def CameraGetExposureTimeRange(self,*args): return (10.,5000.,1.)
    def CameraSetIspOutFormat(self,*args): return 0
    def CameraSetTriggerMode(self,*args): return 0
    def CameraSetAeState(self,*args): return 0
    def CameraSetMirror(self,*args): return 0
    def CameraAlignMalloc(self,size,alignment):
        arr=(ctypes.c_ubyte*size)();p=ctypes.addressof(arr);self.allocated[p]=arr;return p
    def CameraAlignFree(self,p): del self.allocated[p]
    def CameraPlay(self,*args): return 0
    def CameraGetExposureTime(self,*args): return self.exposure
    def CameraSetExposureTime(self,handle,value):
        if self.reject_exposure: return -7
        self.exposure=round(value);return 0
    def GetLastError(self): return self.error
    def CameraGetImageBuffer(self,*args):
        time.sleep(.003)
        return 123,NS(iHeight=4,iWidth=8,uiExpTime=self.exposure)
    def CameraImageProcess(self,handle,raw,buffer,head):
        if self.fail_processing: return -2
        arr=self.allocated[buffer]
        for i in range(len(arr)): arr[i]=i%256
        return 0
    def CameraReleaseImageBuffer(self,*args): self.released+=1;return 0
    def CameraUnInit(self,*args): self.closed+=1;return 0


class CameraTests(unittest.TestCase):
    def test_auto_fps_selects_exposure_and_fastest_preset(self):
        sdk=FakeSDK();sdk.exposure=5000;state={'fps':0,'speed':0}
        def setfps(handle,v):state['fps']=v;return 0
        def setspeed(handle,v):state['speed']=v;return 0
        sdk.CameraSetFrameRate=setfps;sdk.CameraGetFrameRate=lambda h:state['fps']
        sdk.CameraSetFrameSpeed=setspeed;sdk.CameraGetFrameSpeed=lambda h:state['speed']
        s=SDKSession(sdk);s.open(sdk.CameraEnumerateDevice()[0])
        s.speed_options=[(0,'Low'),(1,'Normal'),(2,'High speed')]
        info=s.configure_for_fps(250)
        self.assertEqual(info['exposure_us'],3200)
        self.assertEqual(info['configured'],250)
        self.assertTrue(info['exact_supported'])
        self.assertEqual(state['speed'],2);s.close()

    def test_auto_fps_can_lower_target_and_lengthen_exposure(self):
        sdk=FakeSDK();state={'fps':500}
        def setter(handle,v):state['fps']=v;return 0
        sdk.CameraSetFrameRate=setter;sdk.CameraGetFrameRate=lambda h:state['fps']
        s=SDKSession(sdk);s.open(sdk.CameraEnumerateDevice()[0]);s.fps_target=500
        s.set_exposure(1600)
        info=s.configure_for_fps(200)
        self.assertEqual(info['exposure_us'],4000)
        self.assertEqual(state['fps'],200);s.close()

    def test_auto_fps_explicitly_reports_unsupported_exact_control(self):
        sdk=FakeSDK();sdk.CameraSetFrameRate=lambda *args:-4
        s=SDKSession(sdk);s.open(sdk.CameraEnumerateDevice()[0])
        info=s.configure_for_fps(500)
        self.assertFalse(info['exact_supported'])
        self.assertEqual(info['exposure_us'],1600)
        self.assertIsNone(s.fps_target);s.close()

    def test_exact_fps_is_manual_and_preserves_exposure(self):
        sdk=FakeSDK();rate={'value':0,'calls':0}
        def setter(handle,value): rate['value']=value;rate['calls']+=1;return 0
        sdk.CameraSetFrameRate=setter
        sdk.CameraGetFrameRate=lambda handle:rate['value']
        s=SDKSession(sdk);s.open(sdk.CameraEnumerateDevice()[0])
        self.assertEqual(rate['calls'],0)
        info=s.set_fps(400)
        self.assertEqual(info,dict(requested=400,configured=400))
        self.assertEqual(sdk.exposure,500)
        with self.assertRaisesRegex(ValueError,'Lower FPS first'):s.set_exposure(3000)
        self.assertEqual(sdk.exposure,500)
        with self.assertRaises(ValueError):s.set_fps(600)
        s.close()

    def test_long_exposure_rejects_fps_without_changing_camera(self):
        sdk=FakeSDK();sdk.exposure=5000
        sdk.CameraSetFrameRate=lambda *args:self.fail('Setter must not run for impossible exposure')
        s=SDKSession(sdk);s.open(sdk.CameraEnumerateDevice()[0])
        with self.assertRaisesRegex(ValueError,'Reduce exposure manually'):s.set_fps(500)
        self.assertEqual(sdk.exposure,5000);s.close()

    def test_unsupported_exact_fps_is_reported(self):
        sdk=FakeSDK();sdk.CameraSetFrameRate=lambda *args:-4
        s=SDKSession(sdk);s.open(sdk.CameraEnumerateDevice()[0])
        with self.assertRaisesRegex(ValueError,'does not support exact'):s.set_fps(300)
        self.assertIsNone(s.fps_target);s.close()

    def test_presets_use_reported_indices_and_validate_result(self):
        sdk=FakeSDK();preset={'value':0}
        def setter(handle,index):preset['value']=index;return 0
        sdk.CameraSetFrameSpeed=setter;sdk.CameraGetFrameSpeed=lambda handle:preset['value']
        s=SDKSession(sdk);s.open(sdk.CameraEnumerateDevice()[0])
        s.speed_options=[(0,'Low'),(2,'High')]
        self.assertEqual(s.set_speed(2),dict(index=2,name='High'))
        with self.assertRaises(ValueError):s.set_speed(1)
        s.close()

    def test_missing_range_does_not_block_connection_or_exposure(self):
        sdk=FakeSDK()
        sdk.CameraGetExposureTimeRange=lambda *args:(0.,0.,0.)
        s=SDKSession(sdk)
        limits,_=s.open(sdk.CameraEnumerateDevice()[0])
        self.assertIsNone(limits)
        self.assertEqual(s.set_exposure(250),250)
        self.assertEqual(s.read()[0].shape,(4,8,3))
        s.close()

    def test_capability_range_is_converted_from_lines_to_microseconds(self):
        sdk=FakeSDK()
        sdk.CameraGetExposureTimeRange=lambda *args:(float('nan'),0.,0.)
        base=sdk.CameraGetCapability
        def capability(*args):
            cap=base(*args);cap.sExposeDesc=NS(uiExposeTimeMin=2,uiExposeTimeMax=1000);return cap
        sdk.CameraGetCapability=capability
        sdk.CameraGetExposureLineTime=lambda *args:5.
        s=SDKSession(sdk)
        limits,_=s.open(sdk.CameraEnumerateDevice()[0])
        self.assertEqual(limits,(10,5000,5))
        s.close()

    def test_zero_minimum_with_valid_maximum_is_usable(self):
        sdk=FakeSDK();sdk.CameraGetExposureTimeRange=lambda *args:(0.,5000.,0.)
        s=SDKSession(sdk);limits,_=s.open(sdk.CameraEnumerateDevice()[0])
        self.assertEqual(limits,(.001,5000,1))
        self.assertEqual(s.set_exposure(100),100);s.close()

    def test_manual_exposure_and_readback(self):
        sdk=FakeSDK();s=SDKSession(sdk)
        limits,actual=s.open(sdk.CameraEnumerateDevice()[0])
        self.assertEqual(limits,(10,5000,1));self.assertEqual(actual,500)
        self.assertEqual(s.set_exposure(250.4),250)
        with self.assertRaises(ValueError): s.set_exposure(1)
        sdk.reject_exposure=True
        with self.assertRaises(sdk.CameraException): s.set_exposure(300)
        s.close();self.assertEqual(sdk.closed,1);self.assertFalse(sdk.allocated)

    def test_color_conversion_copy_flip_and_release(self):
        sdk=FakeSDK();s=SDKSession(sdk);s.open(sdk.CameraEnumerateDevice()[0])
        image,exposure=s.read()
        self.assertEqual(image.shape,(4,8,3));self.assertEqual(image[0,0].tolist(),[2,1,0])
        flipped,_=s.read(True);np.testing.assert_array_equal(flipped,image[::-1])
        s.close();self.assertEqual(sdk.released,2)

    def test_mono_and_release_after_processing_failure(self):
        sdk=FakeSDK(mono=True);s=SDKSession(sdk);s.open(sdk.CameraEnumerateDevice()[0])
        image,_=s.read();self.assertTrue(np.all(image[:,:,0]==image[:,:,1]))
        sdk.fail_processing=True
        with self.assertRaises(sdk.CameraException): s.read()
        self.assertEqual(sdk.released,2);s.close()

    def test_worker_applies_exposure_before_fresh_capture_and_stops(self):
        sdk=FakeSDK()
        w=CameraWorker(device_index=0,initial_exposure=250,flip_vertical=False,sdk=sdk)
        w.start()
        deadline=time.monotonic()+3
        while w.preview()[0] is None and time.monotonic()<deadline: time.sleep(.01)
        self.assertIsNotNone(w.preview()[0])
        w.set_exposure(1000)
        while w.preview()[2]!=1 and time.monotonic()<deadline: time.sleep(.01)
        self.assertEqual(w.preview()[2],1)
        self.assertEqual(sdk.exposure,1000)
        w.stop();self.assertTrue(w.wait(2000));self.assertEqual(sdk.closed,1);self.assertFalse(sdk.allocated)


if __name__=='__main__': unittest.main()
