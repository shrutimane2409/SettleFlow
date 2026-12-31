import unittest
import numpy as np
from reliability import calibration, run

class ReliabilityTests(unittest.TestCase):
    def test_perfect_calibration(self):
        r=calibration([0,1],[0.,1.])
        self.assertAlmostEqual(r["brier"],0)
        self.assertAlmostEqual(r["ece"],0)
        self.assertEqual(sum(b["count"] for b in r["bins"]),2)
    def test_miscalibration(self):
        self.assertAlmostEqual(calibration([0,0],[.5,.5])["ece"],.5)
    def test_invalid_probability(self):
        with self.assertRaises(ValueError): calibration([1],[1.1])
    def test_stress_report(self):
        r=run(n=4000)
        self.assertEqual(r["natural_test"]["rows"],800)
        for k in ("natural_test","invented_shift"):
            self.assertEqual(r[k]["metrics"]["threshold"],r["threshold_selected_on_validation"])
            self.assertTrue(np.isfinite(r[k]["calibration"]["brier"]))
        self.assertGreater(r["invented_shift"]["feature_means"]["recent_payment_count"],
                           r["natural_test"]["feature_means"]["recent_payment_count"])

if __name__=="__main__":
    unittest.main()
