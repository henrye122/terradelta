import unittest

import numpy as np

from terradelta import reference

try:
    from terradelta import _native as native
except ImportError:
    native = None


@unittest.skipIf(native is None, "native extension is not installed")
class ParityTests(unittest.TestCase):
    def test_indices_histogram_and_classes(self):
        rng = np.random.default_rng(11)
        g, x = (rng.normal(size=(47, 31)).astype("float32") for _ in range(2))
        v = rng.random(g.shape) > .1
        g[0, :4] = [np.nan, np.inf, 0, .3]
        x[0, :4] = [1., 1., 0., .1]
        for bins in (2, 7, 256, 1031):
            h, o = reference.histogram(g, v, bins)
            hh, oo = native.histogram(g, v, bins)
            np.testing.assert_array_equal(h, hh)
            self.assertEqual(o, oo)
            self.assertEqual(reference.otsu_threshold(h), native.otsu_threshold(h))
        original = g.copy()
        a, b = (m.normalized_difference(g, x, v) for m in (reference, native))
        np.testing.assert_allclose(a, b, rtol=1e-5, atol=1e-6, equal_nan=True)
        np.testing.assert_equal(g, original)
        for t in (0., .1, 1/7):
            a, b = (m.temporal_classify(g, x, v, t, .125) for m in (reference, native))
            np.testing.assert_array_equal(a, b)
        x = np.array([[0., .125, np.nextafter(np.float32(.125), np.float32(0))]], dtype="float32")
        for m in (native, reference):
            got = m.temporal_classify(np.zeros_like(x), x, np.ones_like(x, dtype=bool), 0., .125)
            np.testing.assert_array_equal(got, [[0, 2, 4]])

    def test_shapes_masks_and_overflow(self):
        x = np.zeros((3, 4), dtype="float32")
        v = np.ones_like(x, dtype="uint8")
        for m in (native, reference):
            for bad in (x.T, x[:1], x[:0]):
                with self.assertRaises(ValueError):
                    m.normalized_difference(x, bad, v)
            with self.assertRaises(TypeError):
                m.normalized_difference(x.astype("float64"), x, v)
            with self.assertRaises(ValueError):
                m.normalized_difference(x, x, v+1)
            with self.assertRaises(ValueError):
                m.otsu_threshold(np.array([2**63, 2**63], dtype="uint64"))
            with self.assertRaises(ValueError):
                m.label_components(v, 6)

    def test_morphology_regions_and_large_histograms(self):
        rng = np.random.default_rng(18)
        mask = rng.random((63, 39)) > .72
        v = (rng.random(mask.shape) > .13).astype("uint8")
        for fn in ("erode", "dilate"):
            np.testing.assert_equal(getattr(native, fn)(mask, v), getattr(reference, fn)(mask, v))
        for conn in (4, 8):
            for fn, args in (("label_components", (mask, conn)), ("filter_components", (mask, 5, conn))):
                a, ra = getattr(native, fn)(*args)
                b, rb = getattr(reference, fn)(*args)
                np.testing.assert_array_equal(a, b)
                self.assertEqual(ra, rb)
        for raw in ([0, 0, 0], [0, 3, 0], [2**31, 0, 0, 2**31], [23, 1, 1, 23]):
            h = np.array(raw, dtype="uint64")
            self.assertEqual(native.otsu_threshold(h, .22), reference.otsu_threshold(h, .22))
