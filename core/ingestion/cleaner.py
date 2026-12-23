"""Normalize whitespace without erasing numbers, citations or legal names."""

import re


def clean_text(raw_text: str) -> str:
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b\ufeff]", "", raw_text)
    text = text.replace("\u00ad", "-")
    lines = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
    return "\n".join(line for line in lines if not re.fullmatch(
        r"Page \d+(?: of \d+)?|[-–] \d+ [-–]|_{5,}", line, re.I
    ))


def clean_page(text: str, source: str) -> str:
    text = clean_text(text)
    # These editions print a running title followed by the printed folio.
    if source == "constitution_of_pakistan.pdf":
        text = re.sub(r"^CONSTITUTION OF PAKISTAN\n\d+\n", "", text)
    elif source == "income_tax_ordinance_2001.pdf":
        text = re.sub(r"^(?:Chapter |[A-Z]+ Schedule)[^\n]*_{4,}\n\d+\n", "", text, flags=re.I)
    elif source == "pakistan_company_act_2017.pdf":
        text = re.sub(r"^\d+\n", "", text)
    return text
