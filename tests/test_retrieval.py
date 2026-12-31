"""Retrieval boundaries with synthetic passages. No model download or private files."""

import unittest
from unittest.mock import Mock, patch

from core import retriever as r
from core.generator import generate_answer
from core.provisions import ProvisionLookup


def passage(key, **kwargs):
    return dict({"chunk_id": key, "text": "Synthetic text", "source_doc": "sample.pdf",
                 "corpus": "public", "law_title": "Sample Act 1900", "firm_id": None,
                 "section_hint": "Section 1", "access_level": "public", "_position": 0,
                 "combined_score": 1.0}, **kwargs)


class RetrievalTests(unittest.TestCase):
    def test_legacy_entry_points_use_production_functions(self):
        import retriever
        self.assertIs(retriever.retrieve_chunks, r.retrieve_chunks)

    def test_best_rank_per_channel_and_raw_scores_survive(self):
        a = passage("a", faiss_score=.8)
        b = passage("b", bm25_score=29)
        also_a = passage("a", bm25_score=20)
        fused = r._fuse([("faiss", [a]), ("bm25", [b, also_a]), ("faiss", [a])])
        self.assertEqual([x["chunk_id"] for x in fused], ["a", "b"])
        self.assertEqual((fused[0]["faiss_score"], fused[0]["bm25_score"]), (.8, 20))
        self.assertEqual(fused[0]["bm25_rank"], 2)
        self.assertAlmostEqual(fused[0]["combined_score"], 1 + 11 / 12)
        self.assertNotIn("bm25_score", a)
        self.assertEqual(r._fuse([("bm25", [passage("z", bm25_score=0)])]), [])

    def test_tied_heading_scores_use_document_order(self):
        a = passage("a", provision_score=.5, _position=1)
        b = passage("b", provision_score=.5, _position=2)
        for rows in ([a, b], [b, a]):
            fused = r._fuse([("provision", rows)])
            self.assertEqual([x["chunk_id"] for x in fused], ["a", "b"])

    def test_heading_quoted_definition_and_law_scope(self):
        chunks = [passage("a", text="1. Transfers: ..."),
                  passage("b", text='(a) "sample permit" means an authorisation.'),
                  passage("c", law_title="Other Act", text="1. Transfers: ...")]
        lookup = ProvisionLookup(chunks)
        self.assertEqual(lookup.search("Explain transfers under the Sample Act", chunks), {0: 1})
        self.assertEqual(lookup.search("What is a sample permit under the Sample Act?", chunks), {1: 1})
        self.assertEqual(lookup.search("Section 1 of the Other Act", chunks), {2: 1})

    def test_raw_score_gate_is_independent_of_tail(self):
        top = passage("a", rerank_score=6, faiss_rank=2, bm25_rank=3)
        weak = passage("b", rerank_score=-2)
        rejected = passage("c", rerank_score=-10, provision_score=1)
        self.assertEqual(r._filter_by_relevance([rejected]), [])
        self.assertEqual(r._filter_by_relevance([dict(top, rerank_score=float("nan"))]), [])
        strong = r._filter_by_relevance([top])
        mixed = r._filter_by_relevance([top, weak, rejected])
        self.assertEqual(strong[0], mixed[0])
        self.assertEqual(r.confidence_for(mixed), "high")
        self.assertEqual(r.confidence_for(mixed[1:]), "low")
        close = r._filter_by_relevance([top, dict(top, chunk_id="other", rerank_score=5.9)])
        self.assertEqual(r.confidence_for(close[:1]), "medium")
        self.assertEqual(r.confidence_for([]), "low")

    @patch("core.generator.load_dotenv", side_effect=AssertionError("must not call provider"))
    def test_empty_and_weak_never_generate(self, _):
        self.assertIn("evidence", generate_answer("question", []))
        self.assertIn("weak", generate_answer("question", [passage("a", low_confidence=True)]))

    def test_only_contiguous_accessible_windows_are_attached(self):
        overlap = "x" * 100
        lead = passage("a", text="1. Scope " + overlap, low_confidence=False)
        other = passage("b", text=overlap + " rest")
        for changes in ({"source_doc": "other.pdf"}, {"section_hint": "Section 2"},
                        {"access_level": "admin"}, {"firm_id": "elsewhere"},
                        {"law_title": "Other Act"}, {"text": "unrelated"}):
            with self.subTest(changes=changes), patch.object(
                r, "_load_corpus_assets", return_value=(None, [lead, dict(other, **changes)], None)
            ):
                self.assertEqual(r._with_context([lead], "mock", 8), [lead])
        with patch.object(r, "_load_corpus_assets", return_value=(None, [lead, other], None)):
            result = r._with_context([lead, other], "mock", 8)
            self.assertEqual([row["chunk_id"] for row in result], ["a", "b"])
            self.assertEqual(result[1]["retrieval_method"], "continuation")
            self.assertEqual(r._with_context([lead], "mock", 1), [lead])

    def test_routing_and_access_before_inference(self):
        with self.assertRaises(ValueError):
            r.retrieve_chunks("query", corpora=["firm"], role="public", expand=False)
        public = passage("public")
        own = passage("own", corpus="firm", firm_id="one", access_level="firm", text="own")
        admin = dict(own, chunk_id="admin", access_level="admin", text="admin")
        foreign = dict(own, chunk_id="foreign", firm_id="two", text="foreign")
        missing = dict(own, chunk_id="missing", firm_id=None, text="missing")
        def search(variants, corpus, index_root, firm_id):
            return [public] if corpus == "public" else [own, admin, foreign, missing]
        for role, corpora, expected in [
            ("public", ["public"], ["public"]),
            ("user", ["firm"], ["own"]),
            ("user", ["public", "firm"], ["public", "own"]),
            ("admin", ["firm"], ["own", "admin"]),
        ]:
            model = Mock()
            model.predict.side_effect = lambda pairs, batch_size: [5] * len(pairs)
            with self.subTest(role=role, corpora=corpora), patch.object(
                r, "_search_corpus", side_effect=search
            ), patch.object(r, "get_reranker_backend", return_value=model), patch.object(
                r, "_load_corpus_assets", return_value=(None, [public], None)
            ):
                results = r.retrieve_chunks("query", role=role, firm_id="one", corpora=corpora, expand=False)
                self.assertEqual([row["chunk_id"] for row in results], expected)
                model.predict.assert_called_once_with(
                    [("query", t["text"]) for t in results], batch_size=r.RERANK_BATCH_SIZE)

    def test_budget_applies_before_prediction_and_no_fallback(self):
        rows = [passage(str(i)) for i in range(100)]
        model = Mock()
        model.predict.side_effect = lambda pairs, batch_size: [-11.0] * len(pairs)
        with patch.object(r, "_search_corpus", return_value=rows), patch.object(
            r, "get_reranker_backend", return_value=model
        ):
            self.assertEqual(r.retrieve_chunks("unrelated", expand=False), [])
            self.assertEqual(len(model.predict.call_args.args[0]), r.RERANK_BUDGET)

    def test_expansion_does_not_override_a_requested_public_citation(self):
        row = passage("one", text="1. Permits: ...")
        other = passage("two", law_title="Other Act", text="1. Eligibility: ...")
        chunks = [row, other]
        with patch.object(r, "_public_provisions", return_value=ProvisionLookup(chunks)), \
             patch.object(r, "_load_corpus_assets", return_value=(None, chunks, None)), \
             patch.object(r, "_faiss_hits", return_value=[dict(other, faiss_score=.8)]), \
             patch.object(r, "_bm25_hits", return_value=[]):
            result = r._search_corpus(["Section 1 of the Sample Act", "Other Act"], "public", "mock")
            self.assertEqual([x["chunk_id"] for x in result], ["one"])
            self.assertEqual(r._search_corpus(["Sec. 2 of the Sample Act"], "public", "mock"), [])

    def test_blank_or_punctuation_query_avoids_inference(self):
        with patch.object(r, "_search_corpus", side_effect=AssertionError("should not search")):
            self.assertEqual(r.retrieve_chunks("   "), [])
            self.assertEqual(r.retrieve_chunks("?!"), [])
