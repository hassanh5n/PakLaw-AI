"""Attach provenance, access scope and a reproducible ID to each passage."""

import hashlib
import json
import re

PUBLIC_TITLES = {
    "code_of_criminal_procedure_1898.pdf": "Code of Criminal Procedure 1898 (CrPC)",
    "constitution_of_pakistan.pdf": "Constitution of Pakistan",
    "income_tax_ordinance_2001.pdf": "Income Tax Ordinance 2001",
    "labour_laws.pdf": "Labour Laws",
    "muslim-family-laws-ordinance-1961.pdf": "Muslim Family Laws Ordinance 1961",
    "pakistan_company_act_2017.pdf": "Companies Act 2017",
    "pakistan_contract_act_1872.pdf": "Contract Act 1872",
    "pakistan_penal_code.pdf": "Pakistan Penal Code (PPC)",
}
_DOMAIN_MAP = {
    "constitution": "constitutional", "penal": "criminal", "ppc": "criminal",
    "criminal_proc": "criminal", "crpc": "criminal", "family": "family",
    "contract": "civil", "labour": "labour", "tax": "taxation",
    "companies": "corporate", "company": "corporate", "corporate": "corporate",
}


def tag_chunks(chunk_texts, source_doc, firm_id=None, access_level="public", law_title=None):
    """Accept page-aware passages as well as legacy plain strings."""
    filename = source_doc.lower()
    domain = next((d for key, d in _DOMAIN_MAP.items() if key in filename), "general")
    title = law_title
    if firm_id is None and access_level == "public":
        title = title or PUBLIC_TITLES.get(filename)
    tagged = []
    for i, item in enumerate(chunk_texts):
        if isinstance(item, str):
            match = re.match(r"(article|section|art\.|sec\.)\s*\d+[-A-Z]*\b", item.strip(), re.I)
            item = {"text": item, "section_hint": match[0] if match else None}
        identity = json.dumps([source_doc, firm_id, access_level, title, i, item], sort_keys=True)
        # The same text used by FAISS, BM25 and the reranker carries its
        # source context. Keep the prefix separate for quoting the PDF.
        context = " | ".join(filter(None, [title, item["section_hint"]]))
        tagged.append({
            **item,
            "text": f"{context}\n{item['text']}" if context else item["text"],
            "context": context,
            "source_doc": source_doc,
            "law_title": title,
            "law_domain": domain,
            "firm_id": firm_id,
            "access_level": access_level,
            "chunk_id": hashlib.sha256(identity.encode()).hexdigest()[:24],
        })
    return tagged
