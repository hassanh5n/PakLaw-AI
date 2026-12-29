"""Compare true confidence decisions, evidence and held-out searches offline."""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from evaluation import CONTROLS, EVAL_CASES, METHODS, load_module, resolve_cases, run_retriever
from tools.retrieval_audit import measure, span_count


EXTRA = [
    ("What does Article 17 of the Constitution say about freedom of association?", "constitution", "Article 17"),
    ("What is coercion under the Contract Act?", "pakistan_contract", "Section 15"),
    ("What does the Pakistan Penal Code say about extortion under Section 383?", "pakistan_penal", "Section 383"),
    ("How does the Contract Act define undue influence?", "pakistan_contract", "Section 16"),
    ("Which lens should I buy for wildlife photography?", None, None),
    ("How do I bake sourdough bread at home?", None, None),
    ("What are the visa requirements for visiting Antarctica?", None, None),
    ("How do I renew a fishing permit in Norway?", None, None),
]


def audit(backend, output):
    _, chunks, _ = backend._load_corpus_assets("indexes", "public")
    cases = resolve_cases(EVAL_CASES, chunks)
    rows = []
    for query, case, expected in ([(c["query"], c, None) for c in cases] +
                                  [(q, None, None) for _, q in CONTROLS] +
                                  [(q, None, (doc, hint)) for q, doc, hint in EXTRA]):
        trace = measure(backend, query)
        results = trace["final"]
        row = dict(query=query, pairs=len(trace["candidates"]),
                   ids=[r["chunk_id"] for r in results], confidence=backend.confidence_for(results),
                   weak=[r.get("low_confidence") for r in results])
        if case:
            row["spans"] = span_count(results, case)
        elif expected:
            doc, hint = expected
            row["expected"] = expected
            row["passed"] = (any(r["source_doc"].startswith(doc) and r["section_hint"] == hint
                                 for r in results) if doc else not results)
        else:
            row["control"] = True
        rows.append(row)
    output.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf8")
    print(sum(r.get("spans", 0) for r in rows), "spans,",
          sum(r.get("passed", False) for r in rows), "extra cases passed")


def paired(current, folder, output):
    """Alternate Step 6 and current code using the very same warmed models."""
    previous = load_module("retriever", folder)
    previous.get_embedding_backend = current.get_embedding_backend
    previous.get_reranker_backend = current.get_reranker_backend
    cases = resolve_cases(EVAL_CASES, current._load_corpus_assets("indexes", "public")[1])
    args = SimpleNamespace(role="public", firm_id=None, expand=False, corpora="public",
                           top_k=8, index_root="indexes")
    backends = [("base", previous), ("final", current)]
    for _, backend in backends:
        run_retriever(METHODS["hybrid"], backend.retrieve_chunks,
                      dict(cases[0], query="Public law research"), args)
    records = []
    for i, case in enumerate(cases):
        pair = {"id": case["id"]}
        signature = None
        for label, backend in (backends if i % 2 == 0 else reversed(backends)):
            run = run_retriever(METHODS["hybrid"], backend.retrieve_chunks, case, args)
            result = ([r["chunk_id"] for r in run["results"]], run["grades"],
                      backend.confidence_for(run["results"]))
            if signature is not None and result != signature:
                raise AssertionError(case["id"])
            signature = result
            pair[label] = round(run["metrics"]["retrieval_time_ms"], 3)
        records.append(pair)
        print(pair, flush=True)
    output.write_text(json.dumps(records, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    from core import retriever
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--paired-with", type=Path, help="Trusted folder containing Step 6 retriever.py")
    args = parser.parse_args()
    if args.paired_with:
        paired(retriever, args.paired_with, args.output)
    else:
        audit(retriever, args.output)
