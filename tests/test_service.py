import os
import unittest

os.environ["FINLAB_BACKEND"] = "stub"

try:
    from fastapi.testclient import TestClient
    from finlab.service import Core, Metrics, create_app
    from finlab.corpus import DATA
    HAVE = (DATA / "corpus.jsonl").exists()
except ImportError:
    HAVE = False

class Svc(unittest.TestCase):
    def test_metrics_render(self):
        from finlab.service import Metrics
        m = Metrics(); m.observe("rag", 0.7, {"input_tokens": 10}, 0.01, True)
        out = m.render()
        self.assertIn('finlab_requests_total{pipeline="rag",status="ok"} 1', out)
        self.assertIn('finlab_request_seconds_bucket{pipeline="rag",le="1"} 1', out)

    @unittest.skipUnless(HAVE, "needs fastapi and data/corpus.jsonl")
    def test_http(self):
        c = TestClient(create_app())
        self.assertEqual(c.get("/health").json()["status"], "ok")
        r = c.post("/ask", json={"question": "How often must threat-led penetration testing be carried out?", "pipeline": "rag"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(c.post("/ask", json={"question": "x", "pipeline": "nope"}).status_code, 400)
        self.assertIn("finlab_requests_total", c.get("/metrics").text)

if __name__ == "__main__":
    unittest.main()
