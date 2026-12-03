"""Run: python -m unittest test_engine. Hardware is not required."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from engine import Round, Processor, crop_right_eye, read_rgb
from PIL import Image


class RoundTests(unittest.TestCase):
    def test_options_are_cropped_from_enhanced_pixels_and_saved_losslessly(self):
        rng=np.random.default_rng(9)
        original=rng.integers(0,70,(400,400,3),dtype='uint8')
        enhanced=original+120
        points=[SimpleNamespace(x=.5,y=.5) for _ in range(478)]
        for i,x,y in [(33,.3,.4),(133,.5,.4),(159,.4,.375),(145,.4,.425)]:
            points[i]=SimpleNamespace(x=x,y=y)
        processor=Processor.__new__(Processor)
        processor.enhance=lambda rgb,mode:enhanced.copy()
        processor.landmarks=lambda rgb:[points]
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'input.png';Image.fromarray(original).save(source)
            prepared=processor.prepare(source,'Zero-DCE++')
            expected,_=crop_right_eye(enhanced,points)
            raw_crop,_=crop_right_eye(original,points)
            np.testing.assert_array_equal(prepared[2],expected)
            self.assertFalse(np.array_equal(prepared[2],raw_crop))
            r=Round(Path(d)/'round')
            pid=r.add('Example',prepared,'Zero-DCE++')
            np.testing.assert_array_equal(read_rgb(r.asset(pid)),expected)

    def test_tiny_eye_is_rejected_instead_of_enlarged(self):
        image=np.random.default_rng(6).integers(0,256,(400,400,3),dtype='uint8')
        points=[SimpleNamespace(x=.5,y=.5) for _ in range(478)]
        points[33]=SimpleNamespace(x=.3,y=.4)
        points[133]=SimpleNamespace(x=.375,y=.4)
        with self.assertRaisesRegex(ValueError,'only 30 pixels'):
            crop_right_eye(image,points)

    def test_shuffled_answers_survive_restart_and_score_by_id(self):
        with tempfile.TemporaryDirectory() as d:
            r = Round(d)
            pixels = np.zeros((40,80,3),dtype='uint8')
            for name in ['A','B','C','D']:
                r.add(name,(pixels,pixels,pixels,[1,2,3]),'Original')
            r.start()
            ids = [p['id'] for p in r.people]
            self.assertCountEqual(ids,r.order)
            r.submit(ids[0],ids[0])
            r.submit(ids[1],ids[0]) # duplicate choices are allowed
            r = Round.load(d)
            self.assertEqual(r.phase,'guess')
            self.assertEqual(len(r.answers),2)
            r.submit(ids[2],ids[2])
            with self.assertRaises(ValueError): r.submit(ids[2],ids[1])
            r.submit(ids[3],ids[3])
            restored = Round.load(d)
            self.assertEqual(restored.phase,'reveal')
            self.assertEqual(sum(k==v for k,v in restored.answers.items()),3)
            for pid in ids:
                self.assertTrue(restored.asset(pid,'original').exists())

    def test_names_and_start_validation(self):
        with tempfile.TemporaryDirectory() as d:
            r = Round(d)
            a = np.zeros((30,40,3),dtype='uint8'); prepared = (a,a,a,[])
            with self.assertRaises(ValueError): r.start()
            with self.assertRaises(ValueError): r.add(' ',prepared,'Original')
            r.add('Name',prepared,'Original')
            with self.assertRaises(ValueError): r.add('name',prepared,'Original')
            with self.assertRaises(ValueError): r.start()

    def test_eye_crop_and_rejection(self):
        rng = np.random.default_rng(4)
        image = rng.integers(0,256,(400,400,3),dtype='uint8')
        points = [SimpleNamespace(x=.5,y=.5) for _ in range(478)]
        points[33] = SimpleNamespace(x=.30,y=.4)
        points[133] = SimpleNamespace(x=.50,y=.4)
        points[159] = SimpleNamespace(x=.4,y=.375)
        points[145] = SimpleNamespace(x=.4,y=.425)
        eye,bounds = crop_right_eye(image,points)
        self.assertEqual(eye.shape,(66,132,3))
        self.assertAlmostEqual(bounds[2],80)
        points[159] = points[145]
        with self.assertRaisesRegex(ValueError,'closed'): crop_right_eye(image,points)


if __name__ == '__main__': unittest.main()
