"""Small arithmetic and topology examples, runnable with unittest or pytest."""

import unittest

import numpy as np

from terradelta import reference as ref
from terradelta.config import Parameters
from terradelta.demo_data import scene_arrays
from terradelta.engine import detect, indices


class ReferenceTests(unittest.TestCase):
    def test_index(self):
        a = np.array([[.3, 1, 1, .3, np.inf, 0, 2]], dtype="float32")
        b = np.array([[.1, -1, -.5, .1, 1, 0, 1]], dtype="float32")
        valid = np.ones_like(a, dtype=bool)
        valid[0, 3] = False
        got = ref.normalized_difference(a, b, valid)
        np.testing.assert_allclose(got, [[.5, np.nan, 3, np.nan, np.nan, np.nan, 1/3]],
                                   rtol=1e-5, atol=1e-6, equal_nan=True)

    def test_histogram_edges_tie_fallback(self):
        x = np.array([[-1, 1, .5, 7, np.nan, -2]], dtype="float32")
        counts, outside = ref.histogram(x, np.ones_like(x, dtype=bool), 4)
        self.assertEqual((counts.tolist(), outside), ([1, 0, 0, 2], 2))
        self.assertEqual(ref.otsu_threshold(counts), (-.5, False))
        for h in ([0, 0], [3, 0]):
            self.assertEqual(ref.otsu_threshold(np.array(h, dtype="uint64"), .2), (.2, True))
        self.assertEqual(ref.otsu_threshold(np.ones(3, dtype="uint64")), (-1+2/3, False))

    def test_boundaries(self):
        a = np.array([[0, -.1, 1, 0, 0, 1, np.nan]], dtype="float32")
        b = np.array([[.125, .001, 0, 0, .01, 1, 0]], dtype="float32")
        got = ref.temporal_classify(a, b, np.ones_like(a, dtype=bool), 0, .125)
        np.testing.assert_array_equal(got, [[2, 4, 3, 0, 4, 1, 255]])

    def test_morphology(self):
        x = np.zeros((5, 5), dtype="uint8")
        x[1:4, 1:4] = 1
        valid = np.ones_like(x)
        output = ref.erode(x, valid)
        self.assertEqual(output.sum(), 1)
        np.testing.assert_array_equal(ref.dilate(output, valid), x)
        valid[2, 2] = 0
        self.assertFalse(ref.erode(x, valid).any())
        self.assertEqual(ref.dilate(x, valid)[2, 2], 0)
        self.assertEqual(ref.erode(np.ones_like(x), np.ones_like(x)).sum(), 9)

    def test_components(self):
        x = np.eye(3, dtype="uint8")
        _, rows = ref.label_components(x, 4)
        self.assertEqual(len(rows), 3)
        labels, rows = ref.filter_components(x, 2, 8)
        self.assertEqual(rows, [[1, 3, 0, 0, 2, 2]])
        np.testing.assert_array_equal(labels, x)
        self.assertFalse(ref.filter_components(x, 2, 4)[0].any())

    def test_exact_count_area_and_noisy_geometry(self):
        for noisy in (False, True):
            (a, sa), (b, sb), truth = scene_arrays(noisy=noisy)
            valid = np.isin(sa, [2, 4, 5, 6]) & np.isin(sb, [2, 4, 5, 6])
            idx = indices(ref, a, b, valid, 1e-6)
            classes, rows, _ = detect(ref, idx.mndwi, idx.valid, Parameters(), 400)
            np.testing.assert_array_equal(classes == 2, truth == 1)
            self.assertEqual(rows, [[1, 768, 24, 32, 71, 47]])
            self.assertEqual(int((classes == 2).sum())*400, 307200)
            self.assertEqual(classes[48, 72], 4)
            self.assertEqual(int((classes == 255).sum()), 97)

    def test_closing_never_adds_ineligible(self):
        a = np.full((9, 9), -1, dtype="float32")
        b = -a
        b[4, 4] = -1
        classes, _, _ = detect(ref, (a, b), np.ones_like(a, dtype=bool),
                               Parameters(closing=True), 400)
        self.assertEqual(classes[4, 4], 0)
        self.assertEqual(classes[0, 0], 4)

    def test_reject_bad_inputs(self):
        x = np.zeros((4, 4), dtype="float32")
        v = np.ones_like(x, dtype=bool)
        for args in [(x.T, x, v), (x, x, v[:2]), (x, x, v, 0), (x[:0], x[:0], v[:0])]:
            with self.assertRaises(ValueError):
                ref.normalized_difference(*args)
        with self.assertRaises(TypeError):
            ref.normalized_difference(x.astype("float64"), x, v)
        with self.assertRaises(ValueError):
            ref.dilate(np.full((2, 2), 255, dtype="uint8"), v)
        with self.assertRaisesRegex(ValueError, "no jointly valid"):
            indices(ref, dict.fromkeys(("B03", "B08", "B11"), x),
                    dict.fromkeys(("B03", "B08", "B11"), x), v, 1e-6)
