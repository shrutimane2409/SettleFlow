import unittest
from prometheus_evidence import collect, timestamp

META = {"started_utc":"2026-01-01T10:00:00+00:00",
        "finished_utc":"2026-01-01T10:01:00+00:00","status":"passed","git_revision":"fixture"}
END=timestamp(META["finished_utc"])+10

class PrometheusEvidenceTests(unittest.TestCase):
    def test_queries_bound_to_run(self):
        calls=[]
        def get(endpoint,params):
            calls.append((endpoint,params))
            return {"resultType":"vector","result":[{"value":[END,"1"]}]}
        result=collect(META,END,get)
        self.assertEqual(len(calls),5)
        self.assertEqual(calls[0][1]["step"],"5s")
        self.assertIn("[70s]",calls[2][1]["query"])
        self.assertTrue(all(q["status"]=="available" for q in result["queries"].values()))
    def test_missing_is_not_zero(self):
        result=collect(META,END,lambda *_:{"result":[]})
        self.assertTrue(all(q["status"]=="no_series" for q in result["queries"].values()))
    def test_nonfinite_is_not_measured(self):
        result=collect(META,END,lambda *_:{"result":[{"value":[END,"NaN"]}]})
        self.assertTrue(all(q["status"]=="no_finite_samples" for q in result["queries"].values()))
    def test_failure_is_recorded(self):
        def get(*_): raise OSError("private detail")
        result=collect(META,END,get)
        self.assertTrue(all(q["status"]=="unavailable" for q in result["queries"].values()))
        self.assertNotIn("private detail",str(result))
    def test_excessive_window_rejected(self):
        with self.assertRaises(ValueError): collect(META,END+3600,lambda *_:None)

if __name__=="__main__":
    unittest.main()
