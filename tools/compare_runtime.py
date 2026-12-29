"""Summarize three independent runs per runtime without changing evaluation.py."""
import argparse
from collections import Counter
import json
from pathlib import Path

from evaluation import METHODS, summarize_runs


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def differences(reference, run):
    for key in ("role", "corpora", "expand", "generation", "top_k", "public_chunks",
                "index_sha256", "evaluator_sha256", "torch_threads", "versions"):
        if reference["config"][key] != run["config"][key]:
            raise ValueError(f"Incompatible configuration: {key}")
    changed = {}
    max_delta = {}
    counts = Counter()
    for old, new in zip(reference["records"], run["records"], strict=True):
        for key in ("query", "case_id", "retriever", "expected_chunk_ids"):
            if old[key] != new[key]:
                raise ValueError(f"Incompatible judgment: {key}")
        left, right = old["top_results"], new["top_results"]
        fields = [k for k in ("chunk_id", "grade", "low_confidence")
                  if [s[k] for s in left] != [s[k] for s in right]]
        if fields:
            changed[old["case_id"] + "/" + old["retriever"]] = fields
        by_id = {s["chunk_id"]: s for s in left}
        for row in right:
            previous = by_id.get(row["chunk_id"], {})
            for field in ("rerank_score", "relevance_score", "faiss_score", "bm25_score"):
                if previous.get(field) is None or row[field] is None:
                    continue
                delta = abs(previous[field] - row[field])
                counts[field] += int(delta != 0)
                max_delta[field] = max(delta, max_delta.get(field, 0))
    return dict(lists=len(run["records"]), changed=changed, score_changes=dict(counts),
                max_abs_delta=max_delta, controls_match=reference["controls"] == run["controls"])


def compare(folder, reference, baseline_audit, prefix):
    runs = [read(folder / f"{prefix}{i}.json") for i in range(1, 4)]
    rows = [row for run in runs for row in run["records"]]
    audits = read(folder / f"{prefix}-audit.json")
    diffs = [a["query"] for a, b in zip(baseline_audit, audits, strict=True) if a != b]
    pooled = {k: summarize_runs(rows, name) for k, name in METHODS.items()}
    reports = []
    for run in runs:
        reports.append(dict(finished_utc=run["config"]["finished_utc"],
                            warmup_ms=run["config"]["warmup_ms"],
                            timings_ms={k: [round(row["retrieval_time_ms"], 3) for row in run["records"]
                                            if row["retriever"] == name] for k, name in METHODS.items()},
                            summaries=run["summaries"], vs_step6=differences(reference, run)))
    return dict(config=runs[0]["config"], pooled=pooled, runs=reports, audit_changes=diffs,
                spans=sum(r.get("spans", 0) for r in audits),
                confidence=Counter(r["confidence"] for r in audits if "spans" in r),
                extras=[r for r in audits if "expected" in r],
                profiles={k: read(folder / f"{prefix}-{k}.json") for k in ("public", "private", "mixed")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--onnx", action="store_true")
    args = parser.parse_args()
    reference = read(args.folder / "base1.json")
    baseline = read(args.folder / "base-audit.json")
    report = {"baseline_audit": baseline}
    for prefix in (["base", "final", "ort"] if args.onnx else ["base", "final"]):
        report[prefix] = compare(args.folder, reference, baseline, prefix)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8")
