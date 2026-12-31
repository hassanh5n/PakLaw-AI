"""In-memory inverted view of the existing rank_bm25 Okapi pickle."""
from array import array

import numpy as np


class CompactBM25:
    def __init__(self, original):
        self.corpus_size = original.corpus_size
        # A shallow copy keeps strings scattered through the unpickler's
        # arenas alive. Allocate the retained vocabulary together instead.
        self.idf = {"".join((word, "")): value for word, value in original.idf.items()}
        self.k1 = original.k1
        b = original.b
        self.norm = self.k1 * (1 - b + b * np.asarray(original.doc_len) / original.avgdl)
        # Each document occurs once per term. Store alternating document IDs
        # and counts so a query can read them directly without Python objects.
        self.postings = {word: array("I") for word in self.idf}
        for doc, terms in enumerate(original.doc_freqs):
            for word, count in terms.items():
                posting = self.postings[word]
                posting.append(doc)
                posting.append(count)

    def get_scores(self, query):
        # Keep rank_bm25's float64 operation order, including repeated terms.
        scores = np.zeros(self.corpus_size)
        for word in query:
            posting = self.postings.get(word)
            if posting is None:
                continue
            entries = np.frombuffer(posting, dtype=np.uint32)
            docs, freq = entries[::2], entries[1::2]
            scores[docs] += self.idf[word] * (freq * (self.k1 + 1) / (freq + self.norm[docs]))
        return scores
