import importlib.util
from pathlib import Path
import tempfile
import unittest

import numpy as np

from terradelta.config import load_config
from terradelta.reference import otsu_threshold


class ContractTests(unittest.TestCase):
    def test_historical_calibration_metadata(self):
        path = Path(__file__).resolve().parents[1]/"scripts/prepare_public_data.py"
        spec = importlib.util.spec_from_file_location("prep", path)
        prep = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(prep)
        template = """<Product xmlns="urn:fake:test"><PRODUCT_START_TIME>2023-05-17T12:00:00Z</PRODUCT_START_TIME>
        <PRODUCT_URI>synthetic-test.SAFE</PRODUCT_URI><BOA_QUANTIFICATION_VALUE>10000</BOA_QUANTIFICATION_VALUE>
        <PROCESSING_BASELINE>{}</PROCESSING_BASELINE>{}</Product>"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            file = root/"MTD_MSIL2A.xml"
            file.write_text(template.format("03.01", ""))
            self.assertEqual(prep.metadata(root)[2]["B03"], (.0001, 0))
            file.write_text(template.format("04.00", ""))
            with self.assertRaisesRegex(ValueError, "missing BOA_ADD_OFFSET"):
                prep.metadata(root)
            offsets = "".join(f'<BOA_ADD_OFFSET band_id="{i}">-{i*100}</BOA_ADD_OFFSET>'
                              for i in (1, 2, 3, 7, 11))
            file.write_text(template.format("05.00", offsets))
            ident, when, factors = prep.metadata(root)
            self.assertEqual((ident, when), ("synthetic-test.SAFE", "2023-05-17"))
            self.assertEqual(factors["B11"], (.0001, -.11))

    def test_standalone_manifest(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as scratch:
            testroot = Path(scratch)
            cfg = testroot/"configs/demo.toml"
            cfg.parent.mkdir()
            cfg.write_bytes((root/"configs/demo.toml").read_bytes())
            data = testroot/"data/demo"
            data.mkdir(parents=True)
            for name in ("before.tif", "after.tif", "before_scl.tif", "after_scl.tif", "truth.tif"):
                (data/name).touch()
            parsed = load_config(cfg, root=testroot)
            self.assertEqual(parsed.before.bands["B11"].index, 5)
            self.assertEqual(parsed.after.date, "2020-01-11")
            self.assertEqual(parsed.snapshot()["before"]["bands"]["B11"]["path"], "../data/demo/before.tif")
            with self.assertRaisesRegex(ValueError, "outside project"):
                load_config(cfg, root=cfg.parent)
            cfg.write_text(cfg.read_text().replace("2020-01-11", "2019-01-01"))
            with self.assertRaisesRegex(ValueError, "precede"):
                load_config(cfg)

    def test_otsu_against_direct_rational_variance(self):
        from fractions import Fraction
        from itertools import product

        for counts in product(range(4), repeat=5):
            scores = []
            for cut in range(1, 5):
                left, right = sum(counts[:cut]), sum(counts[cut:])
                if left and right:
                    a = Fraction(sum(i*counts[i] for i in range(cut)), left)
                    b = Fraction(sum(i*counts[i] for i in range(cut, 5)), right)
                    scores.append((left*right*(a-b)**2, -cut))
            target = (-1+2*(-max(scores)[1])/5, False) if scores else (0., True)
            self.assertEqual(otsu_threshold(np.array(counts, dtype="uint64")), target)
