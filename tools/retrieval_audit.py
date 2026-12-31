"""Public-only diagnostics. Run python -m tools.retrieval_audit from the repo root."""

import argparse
import json
import statistics
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import evaluation as ev


# Additional section-level checks, separate from the frozen span judgments.
# None denotes a request that the indexed sources cannot answer.
DEV = [
    ("How must a Muslim marriage be registered?", "muslim-family", "Section 5"),
    ("What is fraud under the Contract Act?", "pakistan_contract", "Section 17"),
    ("Where does the Constitution protect freedom of movement?", "constitution", "Article 15"),
    ("What is the penalty for criminal breach of trust in the PPC?", "pakistan_penal", "Section 406"),
    ("What does section 7 of the Muslim Family Laws Ordinance say about talaq?", "muslim-family", "Section 7"),
    ("How can I repair a leaking tap?", None, None),
    ("Give me a vegan pasta recipe", None, None),
    ("Which team won the latest cricket world cup?", None, None),
    ("What is the current exchange rate for USD to PKR?", None, None),
    ("How do I renew my California driver's license?", None, None),
    ("What are the GDPR data portability deadlines in France?", None, None),
]
HOLDOUT = [
    ("What is misrepresentation under the Contract Act?", "pakistan_contract", "Section 18"),
    ("What compensation is available for breach of contract?", "pakistan_contract", "Section 73"),
    ("Which constitutional article protects peaceful assembly?", "constitution", "Article 16"),
    ("Explain Article 14 of the Constitution of Pakistan.", "constitution", "Article 14"),
    ("What does the Muslim Family Laws Ordinance say about polygamy?", "muslim-family", "Section 6"),
    ("When is dower payable if the marriage contract is silent?", "muslim-family", "Section 10"),
    ("What does the PPC say about cheating under section 420?", "pakistan_penal", "Section 420"),
    ("How can I train for a half marathon?", None, None),
    ("Write a JavaScript function to reverse an array.", None, None),
    ("Who won the last general election in Canada?", None, None),
    ("How much is a train ticket from Lahore to Karachi today?", None, None),
    ("What are the penalties for speeding under German traffic law?", None, None),
    ("What is the income tax rate in Japan this year?", None, None),
    ("What does Section 9999 of the Pakistan Penal Code require?", None, None),
]


def measure(backend, query):
    """Observe the actual cross-encoder boundary without changing the ranking."""
    rerank = backend._rerank_candidates
    trace = {}

    def timed(q, candidates, *args, **kwargs):
        trace["candidates"] = candidates
        start = perf_counter()
        ranked = rerank(q, candidates, *args, **kwargs)
        trace["rerank_ms"] = round(1000 * (perf_counter() - start), 1)
        trace["ranked"] = ranked
        return ranked

    with patch.object(backend, "_rerank_candidates", timed):
        start = perf_counter()
        final = backend.retrieve_chunks(query, expand=False, top_k=8, corpora=["public"])
        trace["ms"] = round(1000 * (perf_counter() - start), 1)
    trace["final"] = final
    return trace


def span_count(rows, case):
    texts = [" " + ev.norm(r["text"].removeprefix(r.get("context", "") + "\n")) + " "
             for r in rows if r["source_doc"] == case["expected_source"]]
    return sum(any(" " + ev.norm(span) + " " in text for text in texts)
               for span in case["evidence_spans"])


def inspect(backend, group):
    _, chunks, _ = backend._load_corpus_assets("indexes", "public", None)
    cases = ev.resolve_cases(ev.EVAL_CASES, chunks)
    measure(backend, "Public law research")
    rows = []
    if group == "benchmark":
        inputs = [(c["query"], c, None) for c in cases]
    else:
        inputs = DEV if group == "dev" else HOLDOUT
    for query, target, section in inputs:
        trace = measure(backend, query)
        final = trace["final"]
        ranked = trace["ranked"]
        row = dict(query=query, ms=trace["ms"], rerank_ms=trace["rerank_ms"],
                   pairs=len(trace["candidates"]), returned=len(final),
                   weak=bool(final and final[0].get("low_confidence")),
                   best_logit=round(max(r["rerank_score"] for r in ranked), 3) if ranked else None)
        if group == "benchmark":
            for stage in ("candidates", "ranked", "final"):
                row[stage] = span_count(trace[stage], target)
            row["expected"] = len(target["evidence_spans"])
            if hasattr(backend, "confidence_for"):
                row["confidence"] = backend.confidence_for(final)
                row["returned_ids"] = [r["chunk_id"] for r in final]
                # Reuse the same logits to isolate ordering from context expansion.
                for n in (8, 12):
                    ids = {r["chunk_id"] for r in trace["candidates"][:n]}
                    subset = [r for r in ranked if r["chunk_id"] in ids]
                    blended = backend._filter_by_relevance(subset)
                    row[f"blend_{n}_spans"] = span_count(blended[:8], target)
                    row[f"blend_{n}_first"] = bool(blended and ev.relevance_grade(blended[0], target))
                for label, stage in (("fusion", trace["candidates"]), ("raw", ranked)):
                    row[label + "_first"] = bool(stage and ev.relevance_grade(stage[0], target))
                    row[label + "_spans"] = span_count(stage[:8], target)
        else:
            row["expected"] = [target, section] if target else None
            row["pass"] = (any(r["source_doc"].startswith(target) and r["section_hint"] == section
                               for r in final) if target else not final)
        print(row, flush=True)
        rows.append(row)
    print("Medians", {k: statistics.median(r[k] for r in rows) for k in ("ms", "rerank_ms", "pairs")})
    if group == "benchmark":
        print("Spans", {k: sum(r[k] for r in rows) for k in ("candidates", "ranked", "final")})
    else:
        print("Passed", sum(r["pass"] for r in rows), "/", len(rows))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=["benchmark", "dev", "holdout"])
    parser.add_argument("--source", type=Path, default=Path("core"))
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    backend = ev.load_module("retriever", args.source)
    rows = inspect(backend, args.group)
    if args.json_out:
        args.json_out.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf8")
