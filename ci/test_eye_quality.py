"""Test ONE-EYE's crop rules with generated pixels and synthetic landmarks."""

import unittest
from types import SimpleNamespace

import cv2
import numpy as np

from engine import crop_right_eye


def landmarks(width=80, gap=20, cx=110, cy=200):
    """Four points used by the real crop function, normalized to a 400px square."""
    def point(x, y):
        return SimpleNamespace(x=x / 400, y=y / 400)

    return {
        33: point(cx - width / 2, cy),
        133: point(cx + width / 2, cy),
        159: point(cx, cy - gap / 2),
        145: point(cx, cy + gap / 2),
    }


class EyeQuality(unittest.TestCase):
    def setUp(self):
        # The simulated right eye has red stripes. The other eye has green ones.
        self.frame = np.zeros((400, 400, 3), dtype=np.uint8)
        stripes = ((np.arange(180) // 4) % 2 * 210 + 20).astype(np.uint8)
        self.frame[:, 20:200, 0] = stripes
        self.frame[:, 200:380, 1] = stripes

    def test_crop_keeps_right_eye_and_excludes_other_marker(self):
        crop, _ = crop_right_eye(self.frame, landmarks())
        self.assertEqual(crop.shape, (66, 132, 3))
        self.assertGreater(float(crop[:, :, 0].std()), 30)
        self.assertEqual(int(crop[:, :, 1].max()), 0)

    def test_accept_exactly_40_pixels(self):
        crop, _ = crop_right_eye(self.frame, landmarks(width=40))
        self.assertEqual(crop.shape, (33, 66, 3))

    def test_reject_39_pixels(self):
        with self.assertRaisesRegex(ValueError, "only 39 pixels"):
            crop_right_eye(self.frame, landmarks(width=39))

    def test_reject_nearly_closed_eye(self):
        # 7 / 80 = 8.75 percent, below the game threshold of 10 percent.
        with self.assertRaisesRegex(ValueError, "closed"):
            crop_right_eye(self.frame, landmarks(gap=7))

    def test_reject_blur(self):
        blurred = cv2.GaussianBlur(self.frame, (41, 41), 7)
        with self.assertRaisesRegex(ValueError, "blurred"):
            crop_right_eye(blurred, landmarks())

    def test_reject_crop_crossing_frame_edge(self):
        with self.assertRaisesRegex(ValueError, "image edge"):
            crop_right_eye(self.frame, landmarks(cx=45))


if __name__ == "__main__":
    unittest.main()
