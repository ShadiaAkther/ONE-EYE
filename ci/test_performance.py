
import time
import statistics
import unittest

import numpy as np

from engine import crop_right_eye
import test_eye_quality as eq


class PerformanceTest(unittest.TestCase):

    def test_eye_crop_performance(self):
        fixture = eq.EyeQuality()
        fixture.setUp()

        frame = fixture.frame
        points = eq.landmarks()

        warmup = 20
        iterations = 500
        threshold_ms = 10.0

        # Warm up the processing function
        for _ in range(warmup):
            crop_right_eye(frame, points)

        latencies = []

        # Measure processing time
        for _ in range(iterations):
            start = time.perf_counter()

            crop, _ = crop_right_eye(frame, points)

            elapsed = (time.perf_counter() - start) * 1000
            latencies.append(elapsed)

        self.assertEqual(crop.shape, (66, 132, 3))

        mean = statistics.mean(latencies)
        median = statistics.median(latencies)
        p95 = float(np.percentile(latencies, 95))
        throughput = 1000 / mean

        print("\nONE-EYE Performance Test")
        print("-" * 40)
        print(f"Iterations: {iterations}")
        print(f"Average latency: {mean:.4f} ms")
        print(f"Median latency: {median:.4f} ms")
        print(f"P95 latency: {p95:.4f} ms")
        print(f"Throughput: {throughput:.2f} crops/sec")
        print(f"P95 threshold: {threshold_ms:.2f} ms")

        self.assertLessEqual(
            p95,
            threshold_ms,
            "Performance threshold exceeded"
        )


if __name__ == "__main__":
    unittest.main()
