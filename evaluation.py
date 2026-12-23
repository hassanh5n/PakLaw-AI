"""Benchmark the same public questions on either the Streamlit or production index.

    python evaluation.py --no-generate --json-out reports/current.json
    python evaluation.py --project-root path/to/production --no-generate

Only exact, reviewed spans in the named PDF determine the positive passage IDs.
The original reference IDs and text hints are retained for review, never scored.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path
import re
import statistics
import sys
import time
from typing import Any


EVAL_CASES: list[dict[str, Any]] = [
    {
        "id": "contract_valid_agreement_01",
        "query": "What makes an agreement a valid contract under the Contract Act 1872?",
        "expected_source": "pakistan_contract_act_1872.pdf",
        "evidence_spans": [
            "all agreements are contracts if they are made by the free consent",
        ],
        "reference_chunk_ids": ["db902422"],
        "expected_text_terms": ["free consent", "competent to contract", "lawful consideration", "lawful object"],
        "answer_terms": ["free consent", "lawful consideration", "lawful object", "competent"],
    },
    {
        "id": "contract_competent_person_02",
        "query": "Who is competent to contract under Pakistani contract law?",
        "expected_source": "pakistan_contract_act_1872.pdf",
        "evidence_spans": [
            "every person is competent to contract who is of the age of majority",
        ],
        "reference_chunk_ids": ["fe456a2f"],
        "expected_text_terms": ["age of majority", "sound mind", "not disqualified", "competent to contract"],
        "answer_terms": ["majority", "sound mind", "competent"],
    },
    {
        "id": "contract_restraint_marriage_03",
        "query": "Is an agreement restraining marriage valid under the Contract Act?",
        "expected_source": "pakistan_contract_act_1872.pdf",
        "evidence_spans": [
            "every agreement in restraint of the marriage of any person",
        ],
        "reference_chunk_ids": ["53c3c835"],
        "expected_text_terms": ["restraint of marriage", "minor", "void"],
        "answer_terms": ["restraint", "marriage", "void"],
    },
    {
        "id": "constitution_life_liberty_04",
        "query": "Which constitutional right protects life and liberty in Pakistan?",
        "expected_source": "constitution_of_pakistan.pdf",
        "evidence_spans": [
            "no person shall be deprived of life or liberty",
        ],
        "reference_chunk_ids": ["268e9d6e"],
        "expected_text_terms": ["life", "liberty", "accordance with law", "security of person"],
        "answer_terms": ["article 9", "life", "liberty"],
    },
    {
        "id": "constitution_arrest_detention_05",
        "query": "What safeguards are available after arrest under the Constitution of Pakistan?",
        "expected_source": "constitution_of_pakistan.pdf",
        "evidence_spans": [
            "of the grounds for such arrest nor shall he be denied",
            "produced before a magistrate within a period of twenty four hours",
        ],
        "reference_chunk_ids": ["268e9d6e", "244705bd"],
        "expected_text_terms": ["grounds for such arrest", "legal practitioner", "twenty-four hours", "magistrate"],
        "answer_terms": ["arrest", "legal practitioner", "twenty-four hours", "magistrate"],
    },
    {
        "id": "constitution_free_speech_06",
        "query": "What does Article 19 say about freedom of speech and press in Pakistan?",
        "expected_source": "constitution_of_pakistan.pdf",
        "evidence_spans": [
            "there shall be freedom of the press subject to any reasonable restrictions",
            "friendly relations with foreign states public order decency or morality",
        ],
        "reference_chunk_ids": ["66ef8913"],
        "expected_text_terms": ["freedom of speech", "freedom of the press", "reasonable restrictions"],
        "answer_terms": ["article 19", "speech", "press", "reasonable restrictions"],
    },
    {
        "id": "constitution_equality_07",
        "query": "What does the Constitution say about equality of citizens before law?",
        "expected_source": "constitution_of_pakistan.pdf",
        "evidence_spans": [
            "all citizens are equal before law and are entitled to equal protection of law",
        ],
        "reference_chunk_ids": ["9d9c5978", "eee25041"],
        "expected_text_terms": ["equal before law", "equal protection of law", "no discrimination"],
        "answer_terms": ["article 25", "equal before law", "equal protection"],
    },
    {
        "id": "constitution_education_08",
        "query": "What is the constitutional right to education for children in Pakistan?",
        "expected_source": "constitution_of_pakistan.pdf",
        "evidence_spans": [
            "provide free and compulsory education to all children",
        ],
        "reference_chunk_ids": ["eee25041"],
        "expected_text_terms": ["free and compulsory education", "five to sixteen years"],
        "answer_terms": ["25A", "free", "compulsory education", "children"],
    },
    {
        "id": "constitution_property_09",
        "query": "When can property be compulsorily acquired under the Constitution of Pakistan?",
        "expected_source": "constitution_of_pakistan.pdf",
        "evidence_spans": [
            "no property shall be compulsorily acquired or taken possession of save for a public purpose",
        ],
        "reference_chunk_ids": ["b792d38f"],
        "expected_text_terms": ["property", "compulsorily acquired", "public purpose", "compensation"],
        "answer_terms": ["property", "public purpose", "compensation"],
    },
    {
        "id": "ppc_theft_definition_10",
        "query": "How is theft defined under the Pakistan Penal Code?",
        "expected_source": "pakistan_penal_code.pdf",
        "evidence_spans": [
            "intending to take dishonestly any movable property out of the possession",
        ],
        "reference_chunk_ids": ["07f9ceb4"],
        "expected_text_terms": ["dishonestly", "movable property", "without that person's consent", "commit theft"],
        "answer_terms": ["theft", "dishonestly", "movable property", "consent"],
    },
    {
        "id": "ppc_theft_punishment_11",
        "query": "What is the punishment for theft under PPC section 379?",
        "expected_source": "pakistan_penal_code.pdf",
        "evidence_spans": [
            "379 punishment for theft whoever commits theft shall be punished",
        ],
        "reference_chunk_ids": ["3940778c"],
        "expected_text_terms": ["punishment for theft", "three years", "fine", "both"],
        "answer_terms": ["379", "three years", "fine"],
    },
    {
        "id": "ppc_qatl_amd_punishment_12",
        "query": "What is the punishment for qatl-i-amd under the Pakistan Penal Code?",
        "expected_source": "pakistan_penal_code.pdf",
        "evidence_spans": [
            "punished with death as qisas b punished with death or imprisonment for life",
            "twenty five years where according to the injunctions of islam",
        ],
        "reference_chunk_ids": ["69949056"],
        "expected_text_terms": ["punishment of qatl-i-amd", "death", "qisas", "imprisonment for life"],
        "answer_terms": ["302", "qatl-i-amd", "death", "imprisonment"],
    },
    {
        "id": "ppc_cheating_13",
        "query": "What is cheating under section 415 of the Pakistan Penal Code?",
        "expected_source": "pakistan_penal_code.pdf",
        "evidence_spans": [
            "415 cheating whoever by deceiving any person fraudulently or dishonestly",
            "harm to that person 161 or any other person",
        ],
        "reference_chunk_ids": ["e7df1f3d"],
        "expected_text_terms": ["cheating", "deceiving", "fraudulently", "dishonestly"],
        "answer_terms": ["415", "cheating", "deceiving", "fraudulently"],
    },
    {
        "id": "ppc_criminal_breach_trust_14",
        "query": "What amounts to criminal breach of trust under PPC section 405?",
        "expected_source": "pakistan_penal_code.pdf",
        "evidence_spans": [
            "405 criminal breach of trust whoever being in any manner entrusted with property",
            "in violation of any direction of law prescribing the mode in which such trust",
        ],
        "reference_chunk_ids": ["781b1b31"],
        "expected_text_terms": ["criminal breach of trust", "entrusted with property", "dishonestly misappropriates"],
        "answer_terms": ["405", "entrusted", "dishonestly", "misappropriates"],
    },
    {
        "id": "ppc_defamation_15",
        "query": "How does PPC section 499 define defamation?",
        "expected_source": "pakistan_penal_code.pdf",
        "evidence_spans": [
            "499 defamation whoever by words either spoken or intended to be read",
        ],
        "reference_chunk_ids": ["fa8353bc"],
        "expected_text_terms": ["defamation", "spoken", "imputation", "reputation"],
        "answer_terms": ["499", "imputation", "reputation", "defamation"],
    },
    {
        "id": "crpc_cognizable_offence_16",
        "query": "What is a cognizable offence under the Code of Criminal Procedure?",
        "expected_source": "code_of_criminal_procedure_1898.pdf",
        "evidence_spans": [
            "cognizable offence means an offence for and cognizable case",
        ],
        "reference_chunk_ids": ["ba095486"],
        "expected_text_terms": ["cognizable offence", "police officer", "arrest without warrant"],
        "answer_terms": ["cognizable", "police officer", "without warrant"],
    },
    {
        "id": "crpc_arrest_without_warrant_17",
        "query": "When may police arrest a person without warrant under CrPC section 54?",
        "expected_source": "code_of_criminal_procedure_1898.pdf",
        "evidence_spans": [
            "54 when police may arrest without warrant 1 any police officer may without an order from a magistrate and without a warrant arrest first",
            "fourthly any person in whose possession anything is found",
            "sixthly any person reasonably suspected of being a deserter",
            "ninthly any person for whose arrest a requisition has been received",
            "secondly any person having in his possession without lawful excuse",
            "seventhly any person who has been concerned in or against whom a reasonable complaint",
            "eighthly any released convict committing a breach of any rule made under section 565",
        ],
        "reference_chunk_ids": ["60ffe804"],
        "expected_text_terms": ["without a warrant", "cognizable offence", "reasonable suspicion"],
        "answer_terms": ["section 54", "without warrant", "cognizable", "reasonable suspicion"],
    },
    {
        "id": "crpc_bailable_offence_18",
        "query": "What is the difference between bailable and non-bailable offence under CrPC?",
        "expected_source": "code_of_criminal_procedure_1898.pdf",
        "evidence_spans": [
            "bailable offence means an offence shown as bailable in the second schedule",
        ],
        "reference_chunk_ids": ["83c0e95b"],
        "expected_text_terms": ["bailable offence", "non-bailable offence", "Second Schedule"],
        "answer_terms": ["bailable", "non-bailable", "Second Schedule"],
    },
    {
        "id": "crpc_bail_section_496_19",
        "query": "When should bail be granted under section 496 of CrPC?",
        "expected_source": "code_of_criminal_procedure_1898.pdf",
        "evidence_spans": [
            "496 in what cases bail to be taken when any person",
            "to give bail such person shall be released on bail",
        ],
        "reference_chunk_ids": ["65ad57f4"],
        "expected_text_terms": ["bail", "non-bailable offence", "arrested or detained without warrant", "released on bail"],
        "answer_terms": ["496", "bail", "released", "non-bailable"],
    },
    {
        "id": "company_private_company_20",
        "query": "What is a private company under the Companies Act 2017?",
        "expected_source": "pakistan_company_act_2017.pdf",
        "evidence_spans": [
            "private company means a company which by its articles a restricts the right to transfer",
            "limits the number of its members to fifty",
            "prohibits any invitation to the public to subscribe for the shares",
        ],
        "reference_chunk_ids": ["e36763b7"],
        "expected_text_terms": ["private company", "restricts the right to transfer its shares", "limits the number of its members"],
        "answer_terms": ["private company", "transfer", "members", "shares"],
    },
    {
        "id": "company_formation_21",
        "query": "How can a public, private, or single member company be formed in Pakistan?",
        "expected_source": "pakistan_company_act_2017.pdf",
        "evidence_spans": [
            "registration form a public company",
            "one person may form a single member company",
        ],
        "reference_chunk_ids": ["331dec29"],
        "expected_text_terms": ["form a public company", "form a private company", "single member company", "memorandum of association"],
        "answer_terms": ["public company", "private company", "single member", "memorandum"],
    },
    {
        "id": "company_director_duties_22",
        "query": "What are the duties of directors under the Companies Act 2017?",
        "expected_source": "pakistan_company_act_2017.pdf",
        "evidence_spans": [
            "204 duties of directors 1 subject to the provisions of this act",
            "a director of a company shall act in good faith",
            "a director of a company shall not achieve or attempt",
            "a director of a company shall not assign his office",
            "a director of a company shall discharge his duties with due and reasonable care",
        ],
        "reference_chunk_ids": ["e0461690", "f72abd17"],
        "expected_text_terms": ["duties of directors", "articles of the company", "breach of duty", "negligence"],
        "answer_terms": ["director", "duties", "articles", "breach"],
    },
    {
        "id": "company_annual_general_meeting_23",
        "query": "When must a company hold its annual general meeting under the Companies Act?",
        "expected_source": "pakistan_company_act_2017.pdf",
        "evidence_spans": [
            "annual general meeting within sixteen months from the date of its incorporation",
        ],
        "reference_chunk_ids": ["1e783509"],
        "expected_text_terms": ["annual general meeting", "sixteen months", "once in every calendar year", "financial year"],
        "answer_terms": ["annual general meeting", "sixteen months", "calendar year"],
    },
    {
        "id": "income_tax_taxable_income_24",
        "query": "How is taxable income calculated under section 9 of the Income Tax Ordinance 2001?",
        "expected_source": "income_tax_ordinance_2001.pdf",
        "evidence_spans": [
            "9 taxable income the taxable income of a person",
            "by the total of any deductible allowances under part ix",
        ],
        "reference_chunk_ids": ["a9761905"],
        "expected_text_terms": ["taxable income", "total income", "deductible allowances", "tax year"],
        "answer_terms": ["section 9", "total income", "deductible allowances"],
    },
    {
        "id": "income_tax_salary_25",
        "query": "What salary income is chargeable to tax under the Income Tax Ordinance?",
        "expected_source": "income_tax_ordinance_2001.pdf",
        "evidence_spans": [
            "any salary received by an employee in a tax year",
            "salary means any amount received by an employee from any employment",
        ],
        "reference_chunk_ids": ["49e3828a"],
        "expected_text_terms": ["salary", "employee", "chargeable to tax", "head salary"],
        "answer_terms": ["salary", "employee", "chargeable"],
    },
    {
        "id": "income_tax_return_26",
        "query": "Who is required to furnish a return of income under section 114?",
        "expected_source": "income_tax_ordinance_2001.pdf",
        "evidence_spans": [
            "the following persons are required to furnish a return of income for a tax year",
            "every person whose income for the year is subject to final taxation",
            "has been charged to tax in respect of any of the two preceding tax years",
            "every person other than a company whose taxable income for the year exceeds",
        ],
        "reference_chunk_ids": ["8880e758"],
        "expected_text_terms": ["return of income", "every company", "taxable income", "maximum amount"],
        "answer_terms": ["section 114", "return of income", "company", "taxable income"],
    },
    {
        "id": "income_tax_resident_individual_27",
        "query": "When is an individual treated as resident in Pakistan for income tax purposes?",
        "expected_source": "income_tax_ordinance_2001.pdf",
        "evidence_spans": [
            "82 resident individual an individual shall be a resident individual",
            "one hundred and 1 eighty three days or more in the tax year",
        ],
        "reference_chunk_ids": ["97683b9a"],
        "expected_text_terms": ["resident individual", "present in Pakistan", "one hundred and eighty-three days"],
        "answer_terms": ["resident individual", "Pakistan", "183 days"],
    },
    {
        "id": "labour_payment_wages_28",
        "query": "When must wages be paid under the Payment of Wages Act?",
        "expected_source": "labour_laws.pdf",
        "evidence_spans": [
            "shall be paid before the expiry of the seventh day",
            "shall be paid before the expiry of the tenth day",
        ],
        "reference_chunk_ids": ["a746f869"],
        "expected_text_terms": ["time of payment of wages", "seventh day", "tenth day", "wage-period"],
        "answer_terms": ["wages", "seventh day", "tenth day", "wage-period"],
    },
    {
        "id": "labour_minimum_wage_29",
        "query": "Can an employer pay wages below the minimum rate of wages?",
        "expected_source": "labour_laws.pdf",
        "evidence_spans": [
            "no employer shall pay any worker wages at a rate lower",
        ],
        "reference_chunk_ids": ["122193aa"],
        "expected_text_terms": ["prohibition", "below the minimum rate of wages", "authorized"],
        "answer_terms": ["minimum rate", "wages", "prohibition"],
    },
    {
        "id": "labour_child_employment_30",
        "query": "What does the Employment of Children Act say about prohibited child labour?",
        "expected_source": "labour_laws.pdf",
        "evidence_spans": [
            "no child shall be employed or permitted to work in any of the occupations",
        ],
        "reference_chunk_ids": ["945e1438"],
        "expected_text_terms": ["no child shall be employed", "occupations", "workshop", "processes"],
        "answer_terms": ["child", "employed", "occupations", "processes"],
    },
]

# These unanswerable controls are scored separately from the 30 positive cases.
CONTROLS = [
    ("cake", "How do I bake a chocolate cake?"),
    ("weather", "What is tomorrow's weather forecast for Paris?"),
    ("sorting", "How do I sort a list of integers in Python?"),
]
METHODS = {
    "hybrid": "HYBRID_FAISS_BM25_RERANK",
    "faiss": "FAISS_ONLY_BASELINE",
    "bm25": "BM25_ONLY_BASELINE",
}


def norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def resolve_cases(cases, chunks):
    """Rebuild judgments before ranking. Position-based IDs change on re-chunking."""
    by_doc = defaultdict(list)
    seen = set()
    for chunk in chunks:
        key = chunk["chunk_id"]
        if not key or key in seen:
            raise ValueError(f"Missing or duplicate public chunk ID: {key!r}")
        seen.add(key)
        by_doc[chunk["source_doc"]].append((key, " " + norm(chunk["text"]) + " "))

    resolved = []
    for case in cases:
        ids = set()
        for span in case["evidence_spans"]:
            needle = " " + norm(span) + " "
            hits = {key for key, text in by_doc[case["expected_source"]] if needle in text}
            if not hits or not norm(span):
                raise ValueError(f"{case['id']}: review missing evidence span {span!r} before benchmarking")
            ids.update(hits)
        if not ids:
            raise ValueError(f"{case['id']}: no evidence labels")
        resolved.append({**case, "expected_chunk_ids": sorted(ids)})
    return resolved


def relevance_grade(result, case):
    return int(
        result.get("corpus", "public") == "public"
        and result.get("source_doc") == case["expected_source"]
        and result.get("chunk_id") in case["expected_chunk_ids"]
    )


def precision_at_k(grades, k):
    return sum(grades[:k]) / k


def recall_at_k(grades, k, total_relevant):
    return sum(grades[:k]) / total_relevant


def reciprocal_rank(grades, k):
    return next((1 / rank for rank, hit in enumerate(grades[:k], 1) if hit), 0.0)


def dcg_at_k(grades, k):
    return sum(hit / math.log2(rank + 1) for rank, hit in enumerate(grades[:k], 1))


def ndcg_at_k(grades, k, total_relevant):
    ideal = dcg_at_k([1] * min(total_relevant, k), k)
    return dcg_at_k(grades, k) / ideal if ideal else 0.0


def answer_term_coverage(answer, case):
    text = " " + norm(answer) + " "
    terms = case["answer_terms"]
    return sum(" " + norm(term) + " " in text for term in terms) / len(terms)


def source_coverage(answer, results):
    """Fraction of supplied documents explicitly referenced, not citation correctness."""
    # generator.build_user_prompt sends at most the first ten passages.
    context = results[:10]
    docs = {r["source_doc"] for r in context}
    if not docs:
        return 0.0
    cited = {context[int(ref) - 1]["source_doc"] for ref in re.findall(r"\[(\d+)\]", answer)
             if 1 <= int(ref) <= len(context)}
    normalized = " " + norm(answer) + " "
    for doc in docs:
        if " " + norm(Path(doc).stem) + " " in normalized:
            cited.add(doc)
    return len(cited) / len(docs)


def faiss_only(backend, query, *, role, firm_id, index_root, expand, top_k, corpora):
    variants = backend._build_query_variants(query, expand=expand)
    hits = []
    for corpus in backend._resolve_corpora(role, firm_id, corpora):
        firm = firm_id if corpus == "firm" else None
        index, chunks, _ = backend._load_corpus_assets(index_root, corpus, firm)
        for variant in variants:
            hits.extend(backend._faiss_hits(variant, index, chunks, corpus, firm, top_k=top_k))
    merged = backend._dedupe_by_chunk_id(hits)
    return backend._apply_access_filter(merged, role, firm_id)[:top_k]


def run_retriever(name, fn, case, args):
    # Fail the run on infrastructure errors instead of scoring failures as misses.
    started = time.perf_counter()
    results = fn(
        case["query"], role=args.role, firm_id=args.firm_id, index_root=args.index_root,
        expand=args.expand, top_k=args.top_k,
        corpora=["public", "firm"] if args.corpora == "combined" else [args.corpora],
    )[:args.top_k]
    elapsed_ms = (time.perf_counter() - started) * 1000
    grades = []
    seen = set()
    for result in results:
        key = result["chunk_id"]
        hit = relevance_grade(result, case) and key not in seen
        if hit:
            seen.add(key)
        grades.append(int(hit))

    total = len(set(case["expected_chunk_ids"]))
    k = args.top_k
    metrics = {
        "precision_at_k": precision_at_k(grades, k),
        "recall_at_k": recall_at_k(grades, k, total),
        "hit_at_k": int(any(grades)),
        "hit_at_1": int(bool(grades and grades[0])),
        "mrr_at_k": reciprocal_rank(grades, k),
        "ndcg_at_k": ndcg_at_k(grades, k, total),
        "retrieval_time_ms": elapsed_ms,
        "result_count": len(results),
        "low_confidence_count": sum(bool(r.get("low_confidence")) for r in results),
    }
    return {"name": name, "results": results, "grades": grades, "metrics": metrics}


def summarize_runs(records, name):
    selected = [r for r in records if r["retriever"] == name]
    if not selected:
        raise ValueError(f"No runs for {name}")
    fields = ("precision_at_k", "recall_at_k", "hit_at_k", "hit_at_1", "mrr_at_k",
              "ndcg_at_k", "retrieval_time_ms", "result_count", "low_confidence_count",
              "generation_time_ms", "answer_term_coverage", "source_coverage")
    summary = {"queries": len(selected), "hits": sum(r["hit_at_k"] for r in selected)}
    for field in fields:
        values = [r[field] for r in selected if r.get(field) is not None]
        summary[field] = statistics.mean(values) if values else None
    latencies = sorted(r["retrieval_time_ms"] for r in selected)
    summary["median_ms"] = statistics.median(latencies)
    summary["p95_ms"] = latencies[math.ceil(0.95 * len(latencies)) - 1]
    return summary


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_module(name, folder):
    # Load exactly the selected checkout even when a different retriever is on sys.path.
    import importlib.util
    path = folder / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"benchmark_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_record(run, case, generate):
    results = run["results"]
    record = {
        "case_id": case["id"], "query": case["query"], "retriever": run["name"],
        "expected_source": case["expected_source"], "expected_chunk_ids": case["expected_chunk_ids"],
        **run["metrics"], "answer": None, "generation_time_ms": None,
        "answer_term_coverage": None, "source_coverage": None,
        "top_results": [
            {"rank": i, "grade": grade, **{key: row.get(key) for key in
             ("chunk_id", "source_doc", "corpus", "relevance_score", "rerank_score",
              "bm25_score", "faiss_score", "section_hint", "low_confidence")}}
            for i, (row, grade) in enumerate(zip(results, run["grades"]), 1)
        ],
    }
    if generate and run["name"] == METHODS["hybrid"] and results:
        start = time.perf_counter()
        answer = generate(case["query"], results)
        record.update(answer=answer, generation_time_ms=(time.perf_counter() - start) * 1000,
                      answer_term_coverage=answer_term_coverage(answer, case),
                      source_coverage=source_coverage(answer, results))
    return record


def main(argv=None):
    from functools import partial
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top-k", type=int, default=8)
    parser.add_argument("--role", default="public", choices=["public", "user", "admin"])
    parser.add_argument("--firm-id")
    parser.add_argument("--corpora", default="public", choices=["public", "firm", "combined"])
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--index-root", help="Defaults to indexes/ in the selected project")
    parser.add_argument("--expand", action="store_true", help="Use Groq query expansion (non-deterministic)")
    parser.add_argument("--generate", action=argparse.BooleanOptionalAction, default=False,
                        help="Also generate hybrid answers using Groq")
    parser.add_argument("--show-text", action="store_true")
    parser.add_argument("--json-out", type=Path, default=Path("reports/evaluation.json"))
    args = parser.parse_args(argv)
    if args.top_k <= 0:
        parser.error("--top-k must be positive")
    if args.corpora == "firm":
        parser.error("These judgments target public PDFs. Firm-only scoring needs separate firm labels.")
    if args.corpora == "combined" and (args.role == "public" or not args.firm_id):
        parser.error("Combined retrieval needs --role admin or user and --firm-id")

    root = args.project_root.resolve()
    source = root / "core" if (root / "core/retriever.py").is_file() else root
    args.index_root = args.index_root or str(root / "indexes")
    sys.path.insert(0, str(source))
    backend = load_module("retriever", source)
    generate = load_module("generator", source).generate_answer if args.generate else None
    if args.expand or args.generate:
        import os
        from dotenv import load_dotenv
        load_dotenv(root / ".env")
        if not os.getenv("GROQ_API_KEY"):
            parser.error("Requested Groq features need GROQ_API_KEY")
    if args.expand:
        # Reuse the same expansion for every method. Keep API latency out of search times.
        from functools import cache
        backend.expand_query = cache(backend.expand_query)

    start = time.perf_counter()
    for corpus in (["public", "firm"] if args.corpora == "combined" else ["public"]):
        index, chunks, bm25 = backend._load_corpus_assets(
            args.index_root, corpus, args.firm_id if corpus == "firm" else None)
        if not index.ntotal == len(chunks) == bm25.corpus_size:
            raise ValueError(f"{corpus} index sizes disagree")
        if corpus == "public":
            cases = resolve_cases(EVAL_CASES, chunks)
            public_size = len(chunks)
    methods = {"hybrid": backend.retrieve_chunks, "faiss": partial(faiss_only, backend),
               "bm25": backend.retrieve_bm25_only}
    # Pay model construction and the first inference cost outside timed measurements.
    warmup = {**cases[0], "query": "Public law research"}
    for key, fn in methods.items():
        run_retriever(METHODS[key], fn, warmup, args)
    warmup_ms = (time.perf_counter() - start) * 1000
    print(f"Validated {len(cases)} questions against {public_size} passages. Warmup {warmup_ms:.0f} ms.")
    records = []
    for i, case in enumerate(cases):
        if args.expand:
            backend.expand_query(case["query"])
        # Rotate first position to avoid consistently favoring a single method.
        order = list(methods)
        offset = i % len(order)
        for key in order[offset:] + order[:offset]:
            run = run_retriever(METHODS[key], methods[key], case, args)
            record = make_record(run, case, generate)
            records.append(record)
            if args.show_text:
                for row in run["results"]:
                    print(row["source_doc"], row["text"][:500])
            if record["answer"]:
                print(record["answer"])
        print(f"{i+1}/{len(cases)} {case['id']}", flush=True)

    controls = []
    for cid, query in CONTROLS:
        rows = backend.retrieve_chunks(query, role="public", corpora=["public"],
                                       expand=args.expand, top_k=args.top_k, index_root=args.index_root)
        controls.append({"id": cid, "query": query, "result_count": len(rows),
                         "unflagged_count": sum(not r.get("low_confidence") for r in rows),
                         "top_source": rows[0]["source_doc"] if rows else None})
    summaries = {key: summarize_runs(records, name) for key, name in METHODS.items()}
    files = Path(args.index_root) / "public"
    import torch
    config = {
        "top_k": args.top_k, "role": args.role, "firm_id": args.firm_id, "corpora": args.corpora,
        "expand": args.expand, "generation": args.generate, "public_chunks": public_size,
        "retriever": str((source / "retriever.py").relative_to(root).as_posix()),
        "retriever_sha256": fingerprint(source / "retriever.py"),
        "evaluator_sha256": fingerprint(Path(__file__)),
        "index_sha256": {p.name: fingerprint(p) for p in sorted(files.glob("pakistan_law_public*"))},
        "python": sys.version.split()[0], "torch_threads": torch.get_num_threads(),
        "device": str(backend.get_embedding_backend().device),
        "versions": {p: version(p) for p in ("torch", "numpy", "faiss-cpu", "rank-bm25",
                                             "transformers", "sentence-transformers")},
        "warmup_ms": warmup_ms, "finished_utc": datetime.now(timezone.utc).isoformat(),
    }
    for key, summary in summaries.items():
        print(key, json.dumps(summary))
    print("Off-topic controls with results:", sum(bool(c["result_count"]) for c in controls), "/", len(controls))
    output = {"config": config, "summaries": summaries, "controls": controls, "records": records}
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                             encoding="utf-8")
    print("Saved", args.json_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
