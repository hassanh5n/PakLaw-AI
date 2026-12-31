"""Offline language routing, attribution and translation checks."""
import json
import unittest
from unittest.mock import patch

from core import generator as g, retriever
from core.languages import detect, search_text
from tests.test_generation import draft, passage, response


class LanguageTests(unittest.TestCase):
    def test_english_and_loanwords_stay_unchanged(self):
        from evaluation import EVAL_CASES
        for query in [case["query"] for case in EVAL_CASES] + [
                "How does talaq work?", "Kia Motors employment rights", "What is haq mehr?"]:
            with self.subTest(query=query):
                self.assertEqual(detect(query), "en")
                self.assertEqual(search_text(query), query)

    def test_spellings_diacritics_mixed_queries_and_provision_numbers(self):
        for query in ("چوری کِی سَزا کیا ہے؟", "چورى كى سزا كيا ہے؟", "Chori ki saza kia hai?",
                      "choree ki sazaa kya hy", "PPC میں چوری کی سزا"):
            self.assertIn("theft", search_text(query))
            self.assertIn("punishment", search_text(query))
        self.assertIn("section 379", search_text("دفعہ ٣٧٩ کے تحت چوری"))
        self.assertIn("article 25-a", search_text("آرٹیکل ۲۵-اے کیا ہے؟"))
        self.assertIn("section 12-b", search_text("dafa 12-B ka matlab kya hai?"))
        self.assertIn("non-bailable", search_text("na qabil e zamanat jurm kya hai"))
        self.assertIn("without", search_text("وارنٹ کے بغیر گرفتاری"))
        self.assertIn("not", search_text("kya zamanat nahi milti"))
        self.assertIn("xyz", search_text("XYZ company ke huqooq kya hain"))

    def test_search_is_local_and_original_private_terms_remain_available(self):
        query = "چوری کی سزا کیا ہے؟"
        with patch.object(retriever, "expand_query", side_effect=AssertionError("external expansion")), \
                patch.object(retriever, "_search_corpus", return_value=[]) as search, \
                patch.object(retriever, "_rerank_candidates", return_value=[]) as rank:
            retriever.retrieve_chunks(query, role="user", firm_id="north",
                                      corpora=["public", "firm"], expand=True)
            self.assertEqual(search.call_count, 2)
            for call in search.call_args_list:
                self.assertIn(query, call.args[0])
                self.assertIn("theft", call.args[0][0])
            self.assertIn("punishment", rank.call_args.args[0])
            with self.assertRaises(ValueError):
                retriever.retrieve_chunks(query, corpora=["firm"])

    def test_translated_claim_keeps_exact_source_and_both_versions_are_reviewed(self):
        with patch.object(g, "_client") as provider, patch.object(g, "load_dotenv"):
            create = provider.return_value.chat.completions.create
            for language, text in [("ur", "سات دن کے اندر تحریری نوٹس دینا ضروری ہے۔"),
                                   ("ur-Latn", "7 din ke andar tehreeri notice dena zaroori hai.")]:
                d = draft(status="partial")
                create.side_effect = [response(d), response({"translations": [text]}),
                                      response({"verdict": "supported"})]
                result = g.generate_result("What notice is required?", [passage()], "test", language=language)
                self.assertEqual(result.status, "partial")
                self.assertEqual(result.citations[0]["text"], text)
                self.assertEqual(result.citations[0]["english_text"], d["claims"][0]["text"])
                self.assertEqual(result.citations[0]["quote"], g.passage_text(passage()))
                self.assertIn("PDF pages 4", result.answer)
                self.assertIn(text, result.answer)
                review = json.loads(create.call_args.kwargs["messages"][1]["content"])
                self.assertEqual(review["claims"], [dict(d["claims"][0], translation=text)])
                translate = create.call_args_list[-2].kwargs
                self.assertEqual(translate["response_format"]["json_schema"]["name"], "translate")
                self.assertEqual(json.loads(translate["messages"][1]["content"]), [d["claims"][0]["text"]])

    def test_unsafe_translations_are_withheld(self):
        for text in ("Written notice is required within seven days.", "7 mahine ke andar notice dena hai.",
                     "8 din ke andar notice dena hai.", "سات دن میں نوٹس دیں۔",
                     "7 din mein notice [1] dena hai.", "7 din mein notice dena hai. Dafa 88",
                     "7 din mein notice dena hai. https://example.org"):
            self.assertIsNone(g._translated_claim(draft()["claims"][0]["text"], text, "ur-Latn"), text)
        self.assertIsNone(g._translated_claim("Every person other than a minor is eligible.",
                          "Jab tak balig na ho, har shakhs ahl hai.", "ur-Latn"))
        self.assertIsNone(g._translated_claim("Employees are excluded.", "سب شامل ہیں۔", "ur"))
        self.assertIsNone(g._translated_claim("A fine or both may apply.",
                          "Jurmana ya dono mein se koi aik lag sakta hai.", "ur-Latn"))
        self.assertIsNone(g._translated_claim("A contract must not be renewed.",
                          "Muahida dobara karna zaroori hai.", "ur-Latn"))
        self.assertIsNone(g._translated_claim("The term may extend to three years.",
                          "Saza 3 saal ki hai.", "ur-Latn"))

    def test_no_provider_for_privacy_and_missing_evidence_in_either_script(self):
        for q, lang in (("ضمانت کب ملتی ہے؟", "ur"), ("Zamanat kab milti hai?", "ur-Latn")):
            with patch.object(g, "_client") as provider, patch.object(g, "load_dotenv") as env:
                for rows, status in (([], "no_evidence"), ([passage(low_confidence=True)], "weak_evidence"),
                                     ([passage(), passage(access_level="admin")], "local_only"),
                                     ([passage(firm_id="north")], "local_only")):
                    result = g.generate_result(q, rows)
                    self.assertEqual(result.status, status)
                    self.assertFalse(result.citations)
                    self.assertEqual(result.answer, g.message(status, lang))
                env.assert_not_called()
                provider.assert_not_called()

    def test_review_failure_never_returns_the_translation(self):
        d = draft()
        with patch.object(g, "load_dotenv"), patch.object(g, "_client") as provider:
            provider.return_value.chat.completions.create.side_effect = [
                response(d), response({"translations": ["سات دن کے اندر تحریری نوٹس دینا ضروری ہے۔"]}),
                response({"verdict": "unsupported"})]
            result = g.generate_result("نوٹس کب دینا ہے؟", [passage()], "test")
            self.assertEqual(result.status, "unverified")
            self.assertFalse(result.citations)
            self.assertNotIn("سات", result.answer)

    def test_bad_translation_count_schema_or_timeout_fails_closed(self):
        with patch.object(g, "load_dotenv"), patch.object(g, "_client") as provider:
            for value in ({"translations": []}, {"translations": [None]}, {"translations": ["a", "b"]},
                          {"translations": ["x"], "source": 1}, {"source": 2}):
                provider.return_value.chat.completions.create.side_effect = [response(draft()), response(value)]
                result = g.generate_result("Notice kab dena hai?", [passage()], "test")
                self.assertEqual(result.status, "unverified")
                self.assertFalse(result.citations)
            provider.return_value.chat.completions.create.side_effect = [response(draft()), TimeoutError("hidden")]
            result = g.generate_result("Notice kab dena hai?", [passage()], "test")
            self.assertEqual(result.status, "unavailable")
            self.assertNotIn("hidden", result.answer)
