import unittest
import numpy as np
from train import generate, evaluate, choose_threshold, run

class ExperimentTests(unittest.TestCase):
    def test_seed_reproducibility(self):
        x1,y1=generate(1000,42)
        x2,y2=generate(1000,42)
        np.testing.assert_array_equal(x1,x2)
        np.testing.assert_array_equal(y1,y2)
    def test_threshold_uses_expected_predictions(self):
        labels=np.array([0,0,1,1])
        scores=np.array([.1,.2,.7,.9])
        t=choose_threshold(labels,scores)
        self.assertEqual(evaluate(labels,scores,t)["f1"],1.0)
    def test_report_contains_held_out_metrics_and_scope(self):
        r=run(1000,42)
        self.assertEqual(sum(v["rows"] for v in r["split"].values()),1000)
        self.assertEqual(len(r["data_sha256"]),64)
        self.assertIn("synthetic-only",r["scope"])
        for m in r["models"].values():
            self.assertTrue(0 <= m["average_precision"] <= 1)
            self.assertEqual(sum(map(sum,m["confusion_matrix"])),200)
    def test_tiny_dataset_rejected(self):
        with self.assertRaises(ValueError): run(2,42)
if __name__=="__main__":
    unittest.main()
