"""Search numbered headings and quoted terms from the existing passage metadata."""

from collections import defaultdict
from functools import lru_cache
import re


_NUMBER = re.compile(r"^(?:\d+\[\s*|\[)?\d+[A-Z-]*\.\s*")
_QUOTED = re.compile(r'["“]([^"“”]{1,70})["”]\s+(?:means|includes|denotes)\b', re.I)
_CITATION = re.compile(r"\b(art(?:icle)?|sec(?:tion)?)\.?\s+(\d+(?:-?[a-z]+)?)\b", re.I)
_FILLERS = set("""
    a an and any are as at be by can could do does for from how in is it may must of on
    or say shall should that the their this to under what when where which who with
    pakistan pakistani law laws section article act ordinance code define defined definition
    about explain
""".split())


def words(text):
    return re.findall(r"[^\W_]+", text.lower())


def terms(text):
    # Small inflection set for matching questions to short legal headings.
    result = set()
    for word in words(text):
        if word in _FILLERS or word.isdigit():
            continue
        if len(word) > 5 and word.endswith("ies"):
            word = word[:-3] + "y"
        elif len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        if len(word) > 6 and word.endswith("ing"):
            word = word[:-3]
        elif len(word) > 5 and word.endswith("ed"):
            word = word[:-2]
        result.add(word)
    return result


def citations(query):
    return {("article" if kind.lower().startswith("art") else "section", number.lower().replace("-", ""))
            for kind, number in _CITATION.findall(query)}


def body(chunk):
    return chunk["text"].removeprefix((chunk.get("context") or "") + "\n")


@lru_cache(maxsize=256)
def title_aliases(title):
    name = re.sub(r"\b\d{4}\b|\([^)]*\)", "", title)
    return tuple(" ".join(words(t)) for t in [name, *re.findall(r"\((\w+)\)", title)] if t.strip())


class ProvisionLookup:
    """Only search authoritative headings in the curated public corpus."""

    def __init__(self, chunks):
        self.by_word = defaultdict(list)
        self.by_number = defaultdict(list)
        self.titles = set()
        for i, row in enumerate(chunks):
            title = row.get("law_title")
            hint = row.get("section_hint") or ""
            if not title or not hint.startswith(("Section ", "Article ")):
                continue
            self.titles.add(title)
            text = body(row)
            heading = _NUMBER.match(text)
            if heading:
                for number in citations(hint):
                    self.by_number[number].append(i)
                caption = re.split(r"[.:;—–\n]", text[heading.end():], maxsplit=1)[0]
                if len(caption) <= 140:
                    self._add(i, caption, False)
            for match in _QUOTED.finditer(text):
                self._add(i, match[1], True)

    def _add(self, i, phrase, definition):
        keys = terms(phrase)
        for key in keys:
            self.by_word[key].append((i, keys, definition))

    def matching_titles(self, query):
        normalized = " " + " ".join(words(query)) + " "
        return {t for t in self.titles if any(f" {a} " in normalized for a in title_aliases(t))}

    def search(self, query, chunks):
        normalized = " " + " ".join(words(query)) + " "
        titles = self.matching_titles(query)
        for title in sorted(titles, key=len, reverse=True):
            for alias in title_aliases(title):
                normalized = normalized.replace(f" {alias} ", " ")
        wanted = terms(normalized)
        numbers = citations(query)
        strengths = {}
        for number in numbers:
            for i in self.by_number.get(number, ()):
                strengths[i] = 1.0
        for key in wanted:
            for i, keys, definition in self.by_word.get(key, ()):
                # Require full phrase coverage for an inline definition.
                overlap = len(wanted & keys)
                if definition and overlap < len(keys):
                    continue
                similarity = 2 * overlap / (len(wanted) + len(keys))
                if similarity >= 0.4:
                    strengths[i] = max(strengths.get(i, 0), similarity)
        return {i: value for i, value in strengths.items()
                if (not titles or chunks[i]["law_title"] in titles)
                and (not numbers or citations(chunks[i]["section_hint"]) & numbers)}
