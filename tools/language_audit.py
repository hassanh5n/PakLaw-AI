"""Frozen parallel questions scored against the original English evidence spans."""
import argparse
from pathlib import Path
from time import sleep
from unittest.mock import patch

import evaluation as ev
from tools.answer_audit import read, write, sample
from tools.retrieval_audit import span_count

LANGS = ("ur", "ur-Latn")
QUESTIONS = [
    ("کن شرائط پر معاہدہ قانونی طور پر درست ہوتا ہے؟", "Kin sharaait par muahida qanooni tor par durust hota hai?"),
    ("پاکستان میں کون معاہدہ کرنے کا اہل ہے؟", "Pakistan mein kaun contract karne ka ahl hai?"),
    ("کیا شادی پر پابندی لگانے والا معاہدہ جائز ہے؟", "Kya shadi par pabandi lagane wala agreement jaiz hai?"),
    ("آئین میں جان اور آزادی کا تحفظ کون کرتا ہے؟", "Aain mein jaan aur azadi ka tahaffuz kis tarah hai?"),
    ("آئین کے تحت گرفتاری کے بعد کیا حقوق ہیں؟", "Aeen ke tehat giraftari ke baad kya huqooq hain?"),
    ("آرٹیکل ۱۹ کے مطابق اظہار رائے اور صحافت کی آزادی کیا ہے؟", "Article 19 ke mutabiq izhar e raye aur sahafat ki azadi kya hai?"),
    ("قانون کے سامنے شہریوں کی برابری کے بارے میں آئین کیا کہتا ہے؟", "Qanoon ke samne shehrion ki barabari par aain kya kehta hai?"),
    ("بچوں کی تعلیم کا آئینی حق کیا ہے؟", "Bachon ki taleem ka aaini haq kya hai?"),
    ("آئین کے تحت جائیداد کب جبری طور پر حاصل کی جا سکتی ہے؟", "Aain ke tehat jaidad kab zabardasti hasil ki ja sakti hai?"),
    ("تعزیرات پاکستان میں چوری کی تعریف کیا ہے؟", "Tazeerat e Pakistan mein chori ki tareef kya hai?"),
    ("دفعہ ۳۷۹ کے تحت چوری کی سزا کیا ہے؟", "PPC dafa 379 ke tehat chori ki saza kia hai?"),
    ("قتل عمد کی سزا کیا ہے؟", "Qatl e amd ki saza kya hai?"),
    ("تعزیرات پاکستان کی دفعہ ۴۱۵ میں دھوکا دہی کیا ہے؟", "PPC dafa 415 mein dhoka dahi kya hai?"),
    ("دفعہ ۴۰۵ کے تحت خیانت مجرمانہ کیا ہے؟", "PPC dafa 405 ke mutabiq amanat mein khayanat kya hai?"),
    ("دفعہ ۴۹۹ میں ہتک عزت کی تعریف کیا ہے؟", "Dafa 499 mein hatak e izzat ki definition kya hai?"),
    ("ضابطہ فوجداری میں قابل دست اندازی پولیس جرم کیا ہے؟", "Zabta faujdari mein qabil e dast andazi police jurm kya hai?"),
    ("دفعہ ۵۴ کے تحت پولیس بغیر وارنٹ کب گرفتار کر سکتی ہے؟", "CrPC dafa 54 mein police baghair warrant kab giriftar kar sakti hai?"),
    ("قابل ضمانت اور ناقابل ضمانت جرم میں کیا فرق ہے؟", "Qabil e zamanat aur na qabil e zamanat jurm mein kya farq hai?"),
    ("ضابطہ فوجداری کی دفعہ ۴۹۶ کے مطابق ضمانت کب ملتی ہے؟", "CrPC section 496 ke mutabiq zamanat kab milti hai?"),
    ("کمپنیز ایکٹ کے مطابق نجی کمپنی کیا ہے؟", "Companies Act ke mutabiq private company kya hoti hai?"),
    ("پاکستان میں پبلک، پرائیویٹ یا ایک رکن کی کمپنی کیسے بنائی جاتی ہے؟", "Pakistan main public, private ya single member company kaise banti hai?"),
    ("کمپنی کے ڈائریکٹروں کے فرائض کیا ہیں؟", "Company ke directors ki zimmedariyan kya hain?"),
    ("کمپنی کا سالانہ عام اجلاس کب ہونا چاہیے؟", "Company ki annual general meeting kab honi chahiye?"),
    ("انکم ٹیکس آرڈیننس کی دفعہ ۹ میں قابل ٹیکس آمدنی کا حساب کیسے ہوتا ہے؟", "Income Tax Ordinance ki dafa 9 mein taxable aamdani ka hisab kaise hota hai?"),
    ("تنخواہ کی کون سی آمدنی پر ٹیکس لگتا ہے؟", "Tankhwa ki konsi aamdani par tax lagta hai?"),
    ("دفعہ ۱۱۴ کے تحت انکم ٹیکس ریٹرن کس کو جمع کرانا ہے؟", "Dafa 114 ke tehat income tax return kis ko jama karana hai?"),
    ("انکم ٹیکس کے لیے فرد کب رہائشی شمار ہوتا ہے؟", "Income tax ke liye fard kab resident mana jata hai?"),
    ("مزدوری کی ادائیگی کب ہونی چاہیے؟", "Mazdoori ki adaigi kab honi chahiye?"),
    ("کیا آجر کم از کم اجرت سے کم دے سکتا ہے؟", "Kya employer minimum ujrat se kam de sakta hai?"),
    ("بچوں سے مشقت کرانے پر کیا پابندی ہے؟", "Bachon se mazdoori karwane par kya pabandi hai?"),
]
CONTROLS = [
    ("چاکلیٹ کیک کیسے بناؤں؟", "Chocolate cake kaise banaun?"),
    ("پیرس میں کل موسم کیسا ہوگا؟", "Paris mein kal mausam kaisa hoga?"),
    ("تعزیرات پاکستان کی دفعہ ۹۹۹۹ کیا ہے؟", "PPC dafa 9999 kya hai?"),
]
EXTRA = [
    ("نکاح کا اندراج کیسے ہوتا ہے؟", "Nikah ka indraj kaise hota hai?", "muslim-family", "Section 5"),
    ("دوسری شادی کے لیے اجازت کب ضروری ہے؟", "Dusri shadi ke liye ijazat kab zaroori hai?", "muslim-family", "Section 6"),
    ("حق مہر کب واجب الادا ہے؟", "Haq meher kab wajib ul ada hai?", "muslim-family", "Section 10"),
    ("معاہدے کی خلاف ورزی کا معاوضہ کیا ہے؟", "Muahide ki khilaf warzi ka muawza kya hai?", "pakistan_contract", "Section 73"),
    ("آئین کا آرٹیکل ۱۴ بتائیں", "Aain ka article 14 batao", "constitution", "Article 14"),
    ("تعزیرات پاکستان کی دفعہ ۴۲۰ میں دھوکا دہی کیا ہے؟", "PPC dafa 420 mein dhoka kya hai?", "pakistan_penal", "Section 420"),
]

# Separate paraphrases for a final check after vocabulary development.
PARAPHRASES = [
    (1, "ایک معاہدہ کب قابل نفاذ سمجھا جاتا ہے؟", "Contract kab legally binding hota hai?"),
    (5, "پولیس مجھے گرفتار کرے تو میرے کیا بنیادی حقوق ہیں؟", "Agar police pakar le to mere basic rights kya honge?"),
    (8, "کیا پاکستان میں مفت تعلیم ہر بچے کا حق ہے؟", "Kya bachon ko muft education ka right hai?"),
    (10, "کسی کی چیز چرانا کب چوری شمار ہوتا ہے؟", "Kisi ka samaan churana kab theft kehlata hai?"),
    (11, "چوری کرنے والے کو کتنی قید ہو سکتی ہے؟", "Chori krne pe kitni jail hoti hy?"),
    (15, "بدنامی سے متعلق دفعہ ۴۹۹ کیا کہتی ہے؟", "PPC 499 mein badnami se kya murad hai?"),
    (17, "کیا پولیس وارنٹ کے بغیر کسی کو پکڑ سکتی ہے؟", "Kya police warrant ke baghair arrest kar sakti hai?"),
    (19, "دفعہ ۴۹۶ میں رہا ہونے کا کیا طریقہ ہے؟", "Dafa 496 ke andar bail kese milegi?"),
    (22, "ڈائریکٹر کی کمپنی کے لیے ذمہ داری کیا ہے؟", "Directors ko company ke liye kya karna chahiye?"),
    (29, "کیا کم سے کم تنخواہ سے بھی کم رقم دینا جائز ہے؟", "Minimum wage se neeche payment krna legal hai kya?"),
]


def paraphrases():
    from core import retriever
    chunks = retriever._load_corpus_assets("indexes", "public")[1]
    cases = ev.resolve_cases(ev.EVAL_CASES, chunks)
    results = {lang: [] for lang in LANGS}
    for n, *queries in PARAPHRASES:
        case = cases[n - 1]
        for lang, query in zip(LANGS, queries):
            hits = retriever.retrieve_chunks(query, expand=False, top_k=8, corpora=["public"])
            rank = next((j for j, row in enumerate(hits, 1) if ev.relevance_grade(row, case)), None)
            results[lang].append(dict(id=case["id"], query=query, rank=rank,
                                      confidence=retriever.confidence_for(hits)))
    return results


def retrieve(retriever):
    chunks = retriever._load_corpus_assets("indexes", "public")[1]
    cases = ev.resolve_cases(ev.EVAL_CASES, chunks)
    results = {}
    for lang, queries in zip(LANGS, zip(*QUESTIONS)):
        rows = []
        for query, case in zip(queries, cases, strict=True):
            hits = retriever.retrieve_chunks(query, expand=False, top_k=8, corpora=["public"])
            rank = next((n for n, r in enumerate(hits, 1) if ev.relevance_grade(r, case)), None)
            rows.append(dict(id=case["id"], rank=rank, spans=span_count(hits, case),
                             confidence=retriever.confidence_for(hits), count=len(hits)))
        controls = [len(retriever.retrieve_chunks(pair[LANGS.index(lang)], expand=False,
                                                 top_k=8, corpora=["public"])) for pair in CONTROLS]
        results[lang] = dict(hit1=sum(r["rank"] == 1 for r in rows), hit8=sum(bool(r["rank"]) for r in rows),
                             spans=sum(r["spans"] for r in rows), controls=controls,
                             weak_or_empty=sum(r["confidence"] == "low" for r in rows))
        print(lang, results[lang], flush=True)
        results[lang]["cases"] = rows
        extra = []
        for urdu, roman, doc, section in EXTRA:
            query = urdu if lang == "ur" else roman
            hits = retriever.retrieve_chunks(query, expand=False, top_k=8, corpora=["public"])
            rank = next((n for n, r in enumerate(hits, 1)
                         if r["source_doc"].startswith(doc) and r.get("section_hint") == section), None)
            extra.append(dict(query=query, rank=rank, confidence=retriever.confidence_for(hits)))
        results[lang]["extra"] = extra
    return results


def live(path, g):
    """Isolate generation by holding the public passages constant."""
    cases = {c["id"]: rows for c, rows in sample()}
    out = read(path) if path.exists() else {}
    for n in (11, 3, 20):
        rows = cases[ev.EVAL_CASES[n - 1]["id"]]
        for lang, query in zip(LANGS, QUESTIONS[n - 1]):
            key = f"{lang}-{n}"
            if key in out:
                continue
            trace = []
            original = g._request

            def record(*args):
                try:
                    trace.append(original(*args))
                except Exception as error:
                    print(type(error).__name__, getattr(error, "status_code", None), flush=True)
                    if getattr(error, "status_code", None) == 429:
                        print("Retry after", error.response.headers.get("retry-after", "unspecified"), flush=True)
                    raise
                return trace[-1]

            with patch.object(g, "_request", record):
                result = g.generate_result(query, rows, model=g.DEFAULT_GROQ_MODEL)
            print(key, result.status, flush=True)
            if result.status == "unavailable":
                raise SystemExit("Provider unavailable. Resume later.")
            for citation in result.citations:
                assert citation["quote"] == g.passage_text(rows[citation["source"] - 1])
            out[key] = dict(status=result.status, trace=trace, claims=[c["text"] for c in result.citations],
                            sources=[c["source"] for c in result.citations])
            write(path, out)
            if len(out) < 6:
                sleep(24)


def compare(directory):
    """Summarize measured results without exporting generated legal text."""
    from core.languages import matches_language

    def load(name):
        return read(directory / (name + ".json"))

    before, after = load("before-retrieval"), load("complete-retrieval")
    unchanged = sum(all(x[key] == y[key] for key in ("case_id", "query", "retriever", "top_results"))
                    for x, y in zip(before["records"], after["records"], strict=True))
    data = {
        "english": dict(identical_rankings=unchanged, comparisons=len(before["records"]),
                        same_controls=before["controls"] == after["controls"],
                        same_runtime_audit=load("before-audit") == load("complete-audit"),
                        same_indexes=before["config"]["index_sha256"] == after["config"]["index_sha256"]),
        "retrieval": {"before": load("before"), "after": load("complete")},
        "paraphrases": {"first_run": load("paraphrases"), "after_vocabulary_changes": load("expanded")},
        "generation": {},
    }
    for label, filename in (("baseline", "before-live"), ("paired_draft", "checked"),
                            ("separate_translation_trial", "verified"), ("final", "validated")):
        if not (directory / (filename + ".json")).exists():
            continue
        run = load(filename)
        metrics = {}
        for key, row in run.items():
            lang = key.rsplit("-", 1)[0]
            texts = row["claims"]
            metrics[key] = dict(status=row["status"], sources=row["sources"],
                                matches_language=bool(texts) and all(matches_language(t, lang) for t in texts))
        data["generation"][label] = dict(completed=len(metrics), intended=6, cases=metrics)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="Send six public examples to Groq")
    mode.add_argument("--paraphrases", action="store_true")
    mode.add_argument("--compare", type=Path, help="Directory containing saved offline and live runs")
    parser.add_argument("--legacy", type=Path, help="Trusted baseline module directory")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.compare:
        write(args.output, compare(args.compare))
    elif args.live:
        from core import generator
        live(args.output, ev.load_module("generator", args.legacy) if args.legacy else generator)
    elif args.paraphrases:
        write(args.output, paraphrases())
    else:
        from core import retriever
        write(args.output, retrieve(ev.load_module("retriever", args.legacy) if args.legacy else retriever))
