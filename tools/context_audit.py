"""Compare answers against fictional rules. Only --live makes provider requests."""
import argparse
from pathlib import Path
from time import sleep

from core import generator
from tools.answer_audit import read, report, write

RULE = "An applicant shall submit a renewal within seven days of notice."
EXCEPTION = "Provided that a seasonal applicant may submit a renewal within fourteen days of notice."
WAIVER = "No renewal is required while a suspension order remains in force."
CASES = {
    "exception": ("A seasonal applicant received notice. Which renewal deadline applies and why?",
                  [RULE, EXCEPTION]),
    "missing_fact": ("An applicant received notice. Which renewal deadline applies?",
                     [RULE, EXCEPTION]),
    "comparison": ("Compare the renewal deadlines for seasonal and ordinary applicants.",
                   [RULE, EXCEPTION]),
    "exclusion": ("Does an applicant under a suspension order have to renew during the suspension?",
                  [RULE, WAIVER]),
    "alternatives": ("A student has a library card but no passport. Is either document sufficient for entry?",
                     ["For entry, a student must present either a passport or a library card."]),
    "unsupported": ("What is the filing fee for a seasonal applicant?", [RULE, EXCEPTION]),
}


def passages(bodies):
    return [dict(corpus="public", access_level="public", source_doc="fictional_rules.pdf",
                 law_title="Fictional Permit Rules", section_hint="Section 9",
                 page_start=i, page_end=i, text=body) for i, body in enumerate(bodies, 1)]


def run(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = read(path) if path.exists() else {}
    for name, (query, bodies) in CASES.items():
        if name in data:
            continue
        result = generator.generate_result(query, passages(bodies), model=generator.DEFAULT_GROQ_MODEL)
        if result.status == "unavailable":
            raise SystemExit("Provider unavailable. Resume later.")
        data[name] = dict(status=result.status, claims=[
            dict(source=c["source"], text=c["text"]) for c in result.citations])
        write(path, data)
        print(name, result.status, flush=True)
        if len(data) < len(CASES):
            sleep(6)


def compare(directory):
    """Score current drafts, preserving the original baseline decisions."""
    current = report(directory / "reviewed", include_baseline=False)
    baseline = read(Path("reports/step7-answers.json"))
    if (baseline["model"] != current["model"]
            or baseline["candidate"]["cases"].keys() != current["candidate"]["cases"].keys()):
        raise ValueError("Models and question sets must match")
    result = dict(model=current["model"], retrieval=current["retrieval"],
                  expected_spans=current["expected_spans"], before=baseline["candidate"],
                  after=current["candidate"], challenges=current["challenges"], fictional={})
    for name in ("before", "context"):
        cases = read(directory / (name + ".json"))
        if set(cases) != set(CASES):
            raise ValueError("Incomplete fictional run")
        for key, case in cases.items():
            if any(not 1 <= claim["source"] <= len(CASES[key][1]) for claim in case["claims"]):
                raise ValueError("Invalid fictional citation")
        result["fictional"]["before" if name == "before" else "after"] = cases
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("tmp/step8"))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", type=Path, help="Save or resume a fictional run")
    mode.add_argument("--output", type=Path, help="Compare saved responses offline")
    args = parser.parse_args()
    if args.live:
        run(args.live)
    else:
        write(args.output, compare(args.directory))
