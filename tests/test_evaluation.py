from argparse import Namespace
import math
import unittest

import evaluation as ev


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.case = {
            "id": "test", "query": "Example?", "expected_source": "contract.pdf",
            "expected_doc_hints": ["contract"], "expected_text_terms": ["consent"],
            "expected_chunk_ids": ["a", "b"], "evidence_spans": ["free consent of parties"],
        }
        self.args = Namespace(role="public", firm_id=None, index_root="indexes",
                              expand=False, top_k=3, corpora="public")

    def chunk(self, key, text="consent", doc="contract.pdf"):
        return {"chunk_id": key, "text": text, "source_doc": doc, "corpus": "public"}

    def test_only_labeled_public_passages_count(self):
        for chunk in (self.chunk("wrong"), self.chunk("a", doc="other.pdf"),
                      dict(self.chunk("a"), corpus="firm")):
            self.assertEqual(ev.relevance_grade(chunk, self.case), 0)

    def test_duplicate_cannot_inflate_scores_or_compress_ranks(self):
        results = [self.chunk("wrong"), self.chunk("a"), self.chunk("a")]
        run = ev.run_retriever("test", lambda *a, **kw: results, self.case, self.args)
        m = run["metrics"]
        self.assertEqual(m["precision_at_k"], 1 / 3)
        self.assertEqual(m["recall_at_k"], 0.5)
        self.assertEqual(m["hit_at_k"], 1)
        self.assertEqual(m["mrr_at_k"], 0.5)
        discount = 1 / math.log2(3)
        self.assertAlmostEqual(m["ndcg_at_k"], discount / (1 + discount))

    def test_missing_and_short_results(self):
        for results in ([], [self.chunk("a")]):
            run = ev.run_retriever("test", lambda *a, **kw: results, self.case, self.args)
            self.assertEqual(run["metrics"]["precision_at_k"], len(results) / 3)
            self.assertEqual(run["metrics"]["recall_at_k"], len(results) / 2)

    def test_labels_follow_text_when_ids_are_reused(self):
        chunks = [self.chunk("a"), self.chunk("new", "Free\nconsent of parties."),
                  self.chunk("other", "free consent of parties", doc="other.pdf")]
        cases = ev.resolve_cases([self.case], chunks)
        self.assertEqual(cases[0]["expected_chunk_ids"], ["new"])
        with self.assertRaises(ValueError):
            ev.resolve_cases([self.case], [self.chunk("a")])

    def test_citations_need_a_real_reference(self):
        results = [self.chunk("a", doc="pakistan_contract_act_1872.pdf"),
                   self.chunk("b", doc="pakistan_penal_code.pdf")]
        self.assertEqual(ev.source_coverage("Pakistan [9]", results), 0)
        self.assertEqual(ev.source_coverage("Pakistan [2]", results), 0.5)
        self.assertEqual(ev.source_coverage("pakistan_contract_act_1872.pdf [2]", results), 1)

    def test_errors_cannot_be_reported_as_valid_misses(self):
        def broken(*args, **kwargs):
            raise FileNotFoundError("missing index")

        with self.assertRaises(FileNotFoundError):
            ev.run_retriever("test", broken, self.case, self.args)

    def test_ideal_ranking_is_capped_at_k(self):
        self.args.top_k = 1
        run = ev.run_retriever("test", lambda *a, **kw: [self.chunk("a"), self.chunk("b")],
                               self.case, self.args)
        self.assertEqual(run["metrics"]["ndcg_at_k"], 1.0)
        self.assertEqual(run["metrics"]["recall_at_k"], 0.5)
        self.assertEqual(run["metrics"]["result_count"], 1)

    def test_summary_distinguishes_misses_from_skipped_measurements(self):
        def record(rows):
            run = ev.run_retriever("bm25", lambda *a, **kw: rows, self.case, self.args)
            return ev.make_record(run, self.case, generate=None)

        records = [record([self.chunk("a")]), record([])]
        summary = ev.summarize_runs(records, "bm25")
        self.assertEqual(summary["queries"], 2)
        self.assertEqual(summary["hit_at_k"], 0.5)
        self.assertEqual(summary["recall_at_k"], 0.25)
        self.assertIsNone(summary["source_coverage"])
        self.assertIsNone(summary["generation_time_ms"])
        with self.assertRaises(ValueError):
            ev.summarize_runs(records, "missing-method")

    def test_duplicate_index_ids_are_rejected(self):
        with self.assertRaises(ValueError):
            ev.resolve_cases([self.case], [self.chunk("a", "free consent of parties"), self.chunk("a")])
