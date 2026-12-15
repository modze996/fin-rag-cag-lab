import unittest

from finlab.corpus import Chunk, base_id, split_long
from finlab.evaluate import score_one, validate_questions
from finlab.fetch.eurlex import parse_articles
from finlab.llm import Stub
from finlab.pipelines import CAG, RAG, cited_ids
from finlab.retrieval import BM25, Dense, rrf

CH = [
    Chunk("X:Art.1", "X", "Incident reporting", "Major incidents must be reported to the competent authority within four hours."),
    Chunk("X:Art.2", "X", "Testing", "Threat-led penetration testing is carried out at least every three years."),
    Chunk("X:Art.3", "X", "Governance", "The management body bears ultimate responsibility for ICT risk."),
]

class Core(unittest.TestCase):
    def test_bm25_ranks_relevant_first(self):
        self.assertEqual(BM25(CH).search("report incident authority", 1)[0][0].id, "X:Art.1")

    def test_dense_fallback_works_without_models(self):
        top = Dense(CH).search("penetration testing every three years", 1)[0][0]
        self.assertEqual(top.id, "X:Art.2")

    def test_rrf_prefers_items_ranked_high_in_both_lists(self):
        a, b, c = CH
        self.assertEqual(rrf([[a, b], [a, c]], k=1)[0].id, "X:Art.1")

    def test_split_long_and_base_id(self):
        c = Chunk("X:Art.9", "X", "t", "\n".join(["p" * 100] * 50))
        parts = split_long(c, 1000)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(base_id(p.id) == "X:Art.9" for p in parts))

    def test_cited_ids_parses_lists_and_ignores_other_brackets(self):
        self.assertEqual(cited_ids("See [X:Art.1, X:Art.2] and [note] and [X:Art.1#2]."), ["X:Art.1", "X:Art.2", "X:Art.1#2"])

    def test_rag_and_cag_answer_with_stub(self):
        self.assertEqual(RAG(CH, Stub()).answer("report incident").cited, ["X:Art.1"])
        a = CAG(CH, Stub()).answer("anything")
        self.assertEqual(len(a.retrieved), 3)
        self.assertEqual(a.cited, ["X:Art.1"])

    def test_abstention_is_scored(self):
        a = RAG(CH, Stub(abstain=True)).answer("report incident")
        self.assertTrue(score_one({"expect_abstain": True, "gold": []}, a, {c.id for c in CH})["abstain_ok"])
        self.assertFalse(score_one({"gold": ["X:Art.1"]}, a, {c.id for c in CH})["abstain_ok"])

    def test_invented_citations_are_flagged(self):
        a = RAG(CH, Stub()).answer("report incident")
        a.cited.append("X:Art.99")
        self.assertEqual(score_one({"gold": ["X:Art.1"]}, a, {c.id for c in CH})["bad_citations"], ["X:Art.99"])

    def test_validate_questions_reports_missing_gold(self):
        self.assertEqual(len(validate_questions([{"id": "q", "gold": ["X:Art.1", "X:Art.7"]}], {c.id for c in CH})), 1)

    def test_parse_articles_from_xhtml(self):
        x = ('<html><body><div class="eli-subdivision" id="art_1"><p class="oj-ti-art">Article 1</p><p class="oj-sti-art">Subject matter</p>'
             '<p>1. This Regulation lays down rules.</p></div><div class="eli-subdivision" id="art_2"><p>Article 2</p><p>Scope</p><p>Applies to banks.</p></div></body></html>')
        got = {c.id: c for c in parse_articles(x, "T")}
        self.assertEqual(set(got), {"T:Art.1", "T:Art.2"})
        self.assertIn("Subject matter", got["T:Art.1"].title)
        self.assertIn("lays down rules", got["T:Art.1"].text)

class Budget(unittest.TestCase):
    def test_fit_keeps_rank_order_and_budget(self):
        from finlab.corpus import Chunk
        from finlab.pipelines import fit
        cs = [Chunk(f"X:{i}", "X", "t", "a" * n, "regulation") for i, n in enumerate([300, 900, 200, 50])]
        out = fit(cs, 600)
        self.assertEqual([c.id for c in out], ["X:0", "X:2", "X:3"])   # the 900-char chunk does not fit and is skipped
        self.assertLessEqual(sum(len(c.render()) for c in out), 600)

    def test_fit_cuts_a_single_oversized_chunk(self):
        from finlab.corpus import Chunk
        from finlab.pipelines import fit
        out = fit([Chunk("X:1", "X", "t", "a" * 5000, "regulation")], 1000)
        self.assertEqual(len(out), 1)
        self.assertLessEqual(len(out[0].render()), 1000)

if __name__ == "__main__":
    unittest.main()
