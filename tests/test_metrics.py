import unittest

import numpy as np

from terradelta.metrics import evaluate_mask


class MetricTests(unittest.TestCase):
    def test_confusion_ignore(self):
        a = np.array([[0, 1, 1, 0, 255, 1]], dtype="uint8")
        b = np.array([[0, 1, 0, 1, 1, 255]], dtype="uint8")
        m, e = evaluate_mask(a, b, 400)
        self.assertEqual(m["confusion_matrix"], [[1, 1], [1, 1]])
        self.assertEqual(m["f1"], .5)
        self.assertEqual(m["iou"], 1/3)
        self.assertIsNone(m["area_error_m2"])
        np.testing.assert_array_equal(e, [[0, 1, 2, 3, 255, 255]])

    def test_undefined(self):
        a = np.zeros((2, 2), dtype="uint8")
        m, _ = evaluate_mask(a, a, 400)
        self.assertEqual(m["accuracy"], 1)
        self.assertIsNone(m["precision"])
        self.assertIn("iou", m["undefined_reasons"])
        self.assertEqual(m["area_error_m2"], 0)
        m, _ = evaluate_mask(a, a+255, 400)
        self.assertIsNone(m["accuracy"])
        self.assertIsNone(m["prevalence"])

    def test_unequal_shape_and_unknown_labels(self):
        a = np.zeros((1, 1), dtype="uint8")
        for other in (a.T+2, np.ones((2, 2))):
            with self.assertRaises(ValueError):
                evaluate_mask(a, other, 400)
