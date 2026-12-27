"""Simplified RAG over the HR/IT policy documents.

Honest simplification: instead of an embedding model + hosted vector DB,
each policy section is stored as a TF-IDF vector (a sparse numeric vector)
in a local JSON file, and retrieval is cosine similarity over those vectors.
The interface (index documents -> retrieve top chunks -> answer with sources)
is the same shape as a production RAG pipeline; swapping TF-IDF for real
embeddings + pgvector/Chroma is a drop-in change behind `VectorStore`.
Answers are extractive: we return the best-matching policy text itself,
so the agent cannot hallucinate policy numbers.
"""
import json
import math
import os
import re
from collections import Counter

BASE = os.path.dirname(os.path.abspath(__file__))
POLICY_DIR = os.path.join(BASE, "policies")
INDEX_PATH = os.path.join(BASE, "vector_index.json")

STOPWORDS = set(
    "a an the is are do does how what when where who can i me my we you "
    "to of for in on and or if it this that with per".split()
)


def tokenize(text: str):
    return [w for w in re.findall(r"[a-z]+", text.lower()) if w not in STOPWORDS]


def load_chunks():
    """Split every policy markdown file into one chunk per '##' section."""
    chunks = []
    for name in sorted(os.listdir(POLICY_DIR)):
        if not name.endswith(".md"):
            continue
        with open(os.path.join(POLICY_DIR, name), encoding="utf-8") as f:
            text = f.read()
        title = re.search(r"^# (.+)$", text, re.MULTILINE).group(1)
        heading, lines = None, []
        for line in text.splitlines() + ["## END"]:
            if line.startswith("## "):
                body = " ".join(" ".join(lines).split())
                if heading and body:
                    chunks.append({"source": name, "title": title,
                                   "heading": heading, "text": body})
                heading, lines = line[3:].strip(), []
            elif heading:
                lines.append(line)
    return chunks


class VectorStore:
    """TF-IDF vectors persisted to JSON; cosine-similarity search."""

    def __init__(self):
        self.chunks = load_chunks()
        self.idf = self._build_idf()
        self.vectors = [self._vectorize(c["heading"] + " " + c["text"])
                        for c in self.chunks]
        self._persist()

    def _build_idf(self):
        df = Counter()
        for chunk in self.chunks:
            df.update(set(tokenize(chunk["heading"] + " " + chunk["text"])))
        n = len(self.chunks)
        return {w: math.log((n + 1) / (c + 1)) + 1 for w, c in df.items()}

    def _vectorize(self, text):
        counts = Counter(tokenize(text))
        vec = {w: (1 + math.log(c)) * self.idf.get(w, 1.0)
               for w, c in counts.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {w: v / norm for w, v in vec.items()}

    def _persist(self):
        data = [{"source": c["source"], "heading": c["heading"],
                 "vector": v} for c, v in zip(self.chunks, self.vectors)]
        with open(INDEX_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def search(self, query: str, top_k: int = 2):
        q = self._vectorize(query)
        scored = []
        for chunk, vec in zip(self.chunks, self.vectors):
            score = sum(q[w] * vec.get(w, 0.0) for w in q)
            scored.append((score, chunk))
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[:top_k]


def answer_policy_question(store: VectorStore, question: str):
    """Return (answer_text, sources) or (None, []) if nothing matches well."""
    results = store.search(question)
    best_score, best = results[0]
    if best_score < 0.18:  # nothing in the policies actually covers this
        return None, []
    # Extractive answer: first two sentences of the best-matching section.
    sentences = re.split(r"(?<=[.!?]) ", best["text"])
    answer = " ".join(sentences[:2])
    sources = [f"{best['source']} > {best['heading']}"]
    # Add a second source only if it is nearly as relevant.
    if len(results) > 1 and results[1][0] > 0.75 * best_score:
        second = results[1][1]
        sources.append(f"{second['source']} > {second['heading']}")
    return answer, sources
