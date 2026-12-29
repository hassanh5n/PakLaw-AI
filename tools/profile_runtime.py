"""Measure one fresh API process. Run each scenario separately from the repository root."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
from tempfile import TemporaryDirectory
from time import perf_counter, sleep


def memory():
    """Current RSS and OS high-water mark, in MiB."""
    if sys.platform == "win32":
        class Counters(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("faults", ctypes.c_ulong),
                        ("peak", ctypes.c_size_t), ("rss", ctypes.c_size_t),
                        ("other", ctypes.c_size_t * 6)]
        info = Counters()
        info.size = ctypes.sizeof(info)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(
                ctypes.c_void_p(-1), ctypes.byref(info), info.size):
            raise ctypes.WinError()
        return info.rss / 2**20, info.peak / 2**20
    status = Path("/proc/self/status").read_text().splitlines()
    fields = {line.split(":")[0]: int(line.split()[1]) / 1024
              for line in status if line.startswith(("VmRSS:", "VmHWM:"))}
    return fields["VmRSS"], fields["VmHWM"]


def timed(fn, *args, **kwargs):
    start = perf_counter()
    result = fn(*args, **kwargs)
    return result, round(1000 * (perf_counter() - start), 2)


def public(client, mark, concurrent):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from evaluation import EVAL_CASES

    def request(i, gate=None):
        if gate:
            gate.wait(timeout=30)
        response, ms = timed(client.post, "/search/public", json={
            "query": EVAL_CASES[i]["query"], "expand": False, "include_answer": False})
        response.raise_for_status()
        result = response.json()
        ids = [s["chunk_id"] for s in result["sources"]]
        if not ids:
            raise AssertionError("Empty public result")
        return (ids, result["confidence"]), ms

    expected = {}
    for n in range(11):
        i = n % 5
        result, ms = request(i)
        if expected.setdefault(i, result) != result:
            raise AssertionError("Unstable public result")
        mark("cold" if not n else f"warm-{n}", ms=ms)
    sleep(1)
    mark("idle")
    if concurrent:
        with ThreadPoolExecutor(2) as pool:
            for n in range(3):
                gate = Barrier(2)
                results, elapsed = timed(lambda: list(pool.map(lambda i: request(i, gate), [0, 1])))
                if any(r[0] != expected[i] for i, r in enumerate(results)):
                    raise AssertionError("Concurrent results differ")
                mark(f"pair-{n}", ms=elapsed, requests_ms=[r[1] for r in results])


def synthetic_pdf(label, pages):
    import fitz
    with fitz.open() as doc:
        for i in range(pages):
            text = (f"Section {i+1}. {label} warehouse lease deposit.\n" +
                    (f"The {label} warehouse tenant must return the lease deposit "
                     f"after inspection of unit {i+1}. ") * 7)
            if doc.new_page().insert_textbox((45, 45, 550, 760), text) < 0:
                raise ValueError("Synthetic text overflow")
        return doc.tobytes()


def private(client, root, mark):
    from core.access_control import create_user
    from core import retriever
    from core.ingestion import index_builder
    password = secrets.token_urlsafe(20)

    def login(name, role, firm):
        create_user(name, password, role, firm, str(root / "users.sqlite3"))
        response = client.post("/auth/login", json={"username": name, "password": password})
        response.raise_for_status()
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    owner = login("owner", "admin", "north")
    member = login("member", "user", "north")
    other = login("other", "admin", "south")
    mark("accounts")

    def upload(headers, label, pages=1, scope="firm"):
        data = synthetic_pdf(label, pages)
        response, ms = timed(client.post, "/ingest/firm", headers=headers,
                             data={"access_level": scope},
                             files={"file": (scope + ".pdf", data, "application/pdf")})
        response.raise_for_status()
        return ms

    def check(headers, firm, label, mode="firm", scope="firm"):
        response = client.post("/search/" + mode, headers=headers,
                               json={"query": f"{label} warehouse lease deposit"})
        response.raise_for_status()
        rows = [s for s in response.json()["sources"] if s["corpus"] == "firm"]
        if not rows or any(s["firm_id"] != firm for s in rows):
            raise AssertionError("Missing results or mixed tenants")
        if headers == member and any(s["access_level"] != "firm" for s in rows):
            raise AssertionError("Restricted row")
        if not any(label in s["text"] and s["access_level"] == scope for s in rows):
            raise AssertionError("Expected synthetic row missing")

    ms = upload(owner, "Amber", 72)
    mark("ingest", ms=ms, shared_model=index_builder.get_embedding_backend()
         is retriever.get_embedding_backend())
    check(member, "north", "Amber")
    mark("private-search")
    previous = "Amber"
    for i, label in enumerate(("Cobalt", "Copper", "Jasper", "Silver", "Violet")):
        ms = upload(owner, label, 8)
        check(member, "north", label)
        rows = retriever._load_corpus_assets(str(root / "indexes"), "firm", "north")[1]
        if not rows or any(previous in row["text"] for row in rows):
            raise AssertionError("Stale revision")
        previous = label
        mark(f"replacement-{i+1}", ms=ms, chunks=len(rows))
        del rows
    upload(other, "Quartz")
    upload(owner, "Scarlet", scope="admin")
    check(owner, "north", "Scarlet", scope="admin")
    check(other, "south", "Quartz")
    check(member, "north", "Violet")
    check(member, "north", "Violet", "combined")
    mark("combined")
    sleep(1)
    mark("final-idle")


def profile(scenario, root, onnx=False):
    samples = []

    def mark(stage, **info):
        current, peak = memory()
        row = dict(stage=stage, rss=round(current, 2), peak=round(peak, 2), **info)
        print(row, flush=True)
        samples.append(row)

    mark("python")
    shutil.copytree("indexes/public", root / "indexes/public")
    os.environ.update(PAKLAW_USERS_DB=str(root / "users.sqlite3"),
                      PAKLAW_INDEX_ROOT=str(root / "indexes"), PAKLAW_DATA_ROOT=str(root / "data"),
                      PAKLAW_EAGER_MODEL_LOAD="true", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      GROQ_API_KEY="")
    start = perf_counter()
    from backend.main import app
    from fastapi.testclient import TestClient
    mark("api-import")
    if onnx:
        from core import retriever
        from tools.onnx_experiment import install
        install(retriever)
    with TestClient(app) as client:
        mark("startup", ms=round((perf_counter() - start) * 1000, 2))
        if scenario in ("public", "mixed"):
            public(client, mark, scenario == "public")
        if scenario in ("private", "mixed"):
            private(client, root, mark)
    return dict(scenario=scenario, runtime="onnxruntime" if onnx else "torch",
                platform=sys.platform, python=sys.version.split()[0],
                units="MiB", samples=samples)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=["public", "private", "mixed"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--onnx", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        data = profile(args.scenario, Path(tmp).resolve(), args.onnx)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")
