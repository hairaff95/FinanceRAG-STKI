"""
FIN-CRAG: Financial Information Retrieval System
Module 2: Lexical Retrieval Engine From Scratch (TF-IDF, Inverted Index, Okapi BM25)
Course: Sistem Temu Kembali Informasi (STKI) - Universitas Dian Nuswantoro
"""

import math
from typing import List, Dict, Tuple, Set, Any
import numpy as np
import pandas as pd


# --- Scratch TF-IDF Engine ---

class ScratchTFIDF:
    """
    Mesin pembobotan TF-IDF dan Cosine Similarity murni matematika & NumPy.
    Mode TF: raw_tf vs log_tf (1 + log10(tf))
    IDF: log10(N / df)
    Normalisasi: L2-norm (Euclidean length)
    """

    def __init__(self, mode: str = "log_tf", idf_base: str = "log10"):
        self.mode = mode
        self.idf_base = idf_base
        self.vocab: List[str] = []
        self.term_to_idx: Dict[str, int] = {}
        self.df: Dict[str, int] = {}
        self.idf: Dict[str, float] = {}
        self.doc_vectors: Dict[str, np.ndarray] = {}
        self.doc_ids: List[str] = []
        self.N: int = 0

    def fit_transform(self, tokenized_docs: Dict[str, List[str]]) -> Dict[str, np.ndarray]:
        self.doc_ids = sorted(list(tokenized_docs.keys()))
        self.N = len(self.doc_ids)

        # 1. Hitung DF untuk setiap term
        df_counts: Dict[str, int] = {}
        for d_id in self.doc_ids:
            for t in set(tokenized_docs[d_id]):
                df_counts[t] = df_counts.get(t, 0) + 1

        self.vocab = sorted(list(df_counts.keys()))
        self.term_to_idx = {term: idx for idx, term in enumerate(self.vocab)}
        self.df = df_counts

        # 2. Hitung IDF
        V = len(self.vocab)
        self.idf = {}
        for t, df_val in self.df.items():
            if self.idf_base == "log10":
                self.idf[t] = math.log10(self.N / df_val) if df_val > 0 else 0.0
            else:
                self.idf[t] = math.log((1 + self.N) / (1 + df_val)) + 1.0

        # 3. Bentuk vektor dokumen
        for d_id in self.doc_ids:
            tokens = tokenized_docs[d_id]
            tf_counts: Dict[str, int] = {}
            for t in tokens:
                tf_counts[t] = tf_counts.get(t, 0) + 1

            vec = np.zeros(V, dtype=np.float64)
            for t, count in tf_counts.items():
                if t in self.term_to_idx:
                    idx = self.term_to_idx[t]
                    tf_val = float(count) if self.mode == "raw_tf" else (1.0 + math.log10(count) if count > 0 else 0.0)
                    vec[idx] = tf_val * self.idf[t]

            # Normalisasi L2
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec = vec / norm
            self.doc_vectors[d_id] = vec

        return self.doc_vectors

    def transform_query(self, query_tokens: List[str]) -> np.ndarray:
        V = len(self.vocab)
        q_vec = np.zeros(V, dtype=np.float64)
        q_tf: Dict[str, int] = {}
        for t in query_tokens:
            q_tf[t] = q_tf.get(t, 0) + 1

        for t, count in q_tf.items():
            if t in self.term_to_idx:
                idx = self.term_to_idx[t]
                tf_val = float(count) if self.mode == "raw_tf" else (1.0 + math.log10(count) if count > 0 else 0.0)
                q_vec[idx] = tf_val * self.idf[t]

        norm = np.linalg.norm(q_vec)
        if norm > 0:
            q_vec = q_vec / norm
        return q_vec

    def search(self, query_tokens: List[str], top_k: int = 5) -> List[Tuple[str, float]]:
        q_vec = self.transform_query(query_tokens)
        if np.linalg.norm(q_vec) == 0:
            return []

        scores = []
        for d_id, d_vec in self.doc_vectors.items():
            cos_sim = float(np.dot(q_vec, d_vec))
            scores.append((d_id, cos_sim))

        scores.sort(key=lambda x: x[1], reverse=True)
        return [(d_id, sc) for d_id, sc in scores[:top_k] if sc > 0.0001]


# --- Positional Inverted Index ---

class PositionalInvertedIndex:
    """
    Inverted Index dengan pencatatan posisi kata.
    Mendukung operator Boolean (AND, OR, NOT) dan Phrase Search 2 kata (pos2 - pos1 == 1).
    """

    def __init__(self):
        # Struktur: {term: {doc_id: [pos0, pos1, ...]}}
        self.index: Dict[str, Dict[str, List[int]]] = {}
        self.doc_lengths: Dict[str, int] = {}
        self.doc_ids: Set[str] = set()

    def build_index(self, tokenized_docs: Dict[str, List[str]]):
        self.doc_ids = set(tokenized_docs.keys())
        for d_id, tokens in tokenized_docs.items():
            self.doc_lengths[d_id] = len(tokens)
            for pos, term in enumerate(tokens):
                if term not in self.index:
                    self.index[term] = {}
                if d_id not in self.index[term]:
                    self.index[term][d_id] = []
                self.index[term][d_id].append(pos)

    def boolean_and(self, terms: List[str]) -> Set[str]:
        if not terms:
            return set()
        clean_terms = [t.lower() for t in terms if t.lower() in self.index]
        if len(clean_terms) < len(terms):
            return set()
        result = set(self.index[clean_terms[0]].keys())
        for t in clean_terms[1:]:
            result = result.intersection(set(self.index[t].keys()))
        return result

    def boolean_or(self, terms: List[str]) -> Set[str]:
        result = set()
        for t in terms:
            t_low = t.lower()
            if t_low in self.index:
                result = result.union(set(self.index[t_low].keys()))
        return result

    def boolean_not(self, include_term: str, exclude_term: str) -> Set[str]:
        inc_set = set(self.index.get(include_term.lower(), {}).keys())
        exc_set = set(self.index.get(exclude_term.lower(), {}).keys())
        return inc_set.difference(exc_set)

    def phrase_search_2_words(self, term1: str, term2: str) -> List[Tuple[str, int]]:
        t1, t2 = term1.lower(), term2.lower()
        if t1 not in self.index or t2 not in self.index:
            return []

        postings1 = self.index[t1]
        postings2 = self.index[t2]
        common_docs = set(postings1.keys()).intersection(set(postings2.keys()))

        matches = []
        for d_id in sorted(list(common_docs)):
            pos_list1 = postings1[d_id]
            pos_list2 = set(postings2[d_id])
            for p1 in pos_list1:
                if (p1 + 1) in pos_list2:
                    matches.append((d_id, p1))
        return matches


# --- Okapi BM25 Engine ---

class ScratchBM25:
    """
    Okapi BM25 Retrieval Engine murni from-scratch.
    Rumus Robertson-Spärck Jones IDF:
        IDF(t) = ln(1 + (N - df + 0.5) / (df + 0.5))
    Komponen TF jenuh:
        TF_comp = tf * (k1 + 1) / (tf + k1 * (1 - b + b * (|D| / avgdl)))
    """

    def __init__(self, k1: float = 1.2, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.N: int = 0
        self.avgdl: float = 0.0
        self.doc_len: Dict[str, int] = {}
        self.df: Dict[str, int] = {}
        self.idf: Dict[str, float] = {}
        self.term_freqs: Dict[str, Dict[str, int]] = {}

    def fit(self, tokenized_docs: Dict[str, List[str]]):
        self.N = len(tokenized_docs)
        total_len = 0
        self.df = {}
        self.term_freqs = {}

        for d_id, tokens in tokenized_docs.items():
            d_len = len(tokens)
            self.doc_len[d_id] = d_len
            total_len += d_len

            tf: Dict[str, int] = {}
            for t in tokens:
                tf[t] = tf.get(t, 0) + 1
            self.term_freqs[d_id] = tf

            for t in tf.keys():
                self.df[t] = self.df.get(t, 0) + 1

        self.avgdl = total_len / float(self.N) if self.N > 0 else 0.0

        self.idf = {}
        for t, df_val in self.df.items():
            # Formulasi Robertson-Spärck Jones (standar Okapi BM25)
            self.idf[t] = math.log(1.0 + (self.N - df_val + 0.5) / (df_val + 0.5))

    def search(self, query_tokens: List[str], top_k: int = 5) -> List[Tuple[str, float]]:
        scores: Dict[str, float] = {}
        q_terms = [t.lower() for t in query_tokens if t.lower() in self.df]

        for d_id, tf_map in self.term_freqs.items():
            doc_len = self.doc_len[d_id]
            len_penalty = 1.0 - self.b + self.b * (doc_len / self.avgdl)
            score = 0.0

            for q in q_terms:
                if q in tf_map:
                    tf_val = tf_map[q]
                    tf_comp = (tf_val * (self.k1 + 1.0)) / (tf_val + self.k1 * len_penalty)
                    score += self.idf[q] * tf_comp

            if score > 0:
                scores[d_id] = score

        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return [(d_id, sc) for d_id, sc in ranked[:top_k] if sc > 0.0001]


# --- Grid Experiment Runner ---

def grid_experiment_bm25(tokenized_docs: Dict[str, List[str]], test_queries: List[Tuple[str, List[str]]]) -> pd.DataFrame:
    k1_values = [1.0, 1.2, 1.5]
    b_values = [0.5, 0.75, 0.9]
    records = []

    for k1 in k1_values:
        for b in b_values:
            engine = ScratchBM25(k1=k1, b=b)
            engine.fit(tokenized_docs)
            for q_name, q_tokens in test_queries:
                top_res = engine.search(q_tokens, top_k=3)
                top_1_doc = top_res[0][0] if top_res else "None"
                top_1_score = top_res[0][1] if top_res else 0.0
                records.append({
                    "k1": k1,
                    "b": b,
                    "Query": q_name,
                    "Top-1 Doc": top_1_doc,
                    "Score Top-1": round(top_1_score, 4)
                })
    return pd.DataFrame(records)


# --- Local Module Demonstration ---

def demonstrasi_modul_2(corpus_processed: Dict[str, Any] = None) -> Dict[str, Any]:
    print("\n[MODUL 2] Mesin Pencari Leksikal From Scratch (TF-IDF, Inverted Index, BM25)")
    print("-" * 65)

    if corpus_processed is None:
        from modul1_preprocessing import PDFCorpusExtractor, TextPreprocessor
        extractor = PDFCorpusExtractor("metadata_jurnal.json")
        raw = extractor.extract_raw_corpus()
        prep = TextPreprocessor()
        corpus_processed = {}
        for d_id, item in raw.items():
            clean = extractor.clean_pdf_artifacts(item["raw_text"])
            tokens = prep.preprocess_config_b(clean, lang=item["metadata"]["bahasa"])
            corpus_processed[d_id] = {"tokens_config_b": tokens, "metadata": item["metadata"]}

    tokenized_docs = {d_id: c["tokens_config_b"] for d_id, c in corpus_processed.items()}

    test_queries = [
        ("Query 1 (BM25)", ["bm25", "perbankan", "informasi"]),
        ("Query 2 (Kredit)", ["kredit", "macet", "bank"]),
        ("Query 3 (Sentimen)", ["sentimen", "bca", "mobile"]),
        ("Query 4 (Dividen)", ["kebijakan", "dividen", "saham"]),
        ("Query 5 (RAG)", ["retrieval", "rag", "hallucination"])
    ]

    # 1. TF-IDF
    tfidf_engine = ScratchTFIDF(mode="log_tf")
    tfidf_engine.fit_transform(tokenized_docs)
    print(f"TF-IDF Initialized: N={tfidf_engine.N}, Vocab Size={len(tfidf_engine.vocab)}")

    # 2. Inverted Index
    pos_index = PositionalInvertedIndex()
    pos_index.build_index(tokenized_docs)
    print(f"Positional Inverted Index: {len(pos_index.index)} term terindeks.")

    # Phrase search check
    phrase_matches = pos_index.phrase_search_2_words("analisis", "sentimen")
    print(f"Pencarian Frasa 'analisis sentimen': ditemukan di {len(phrase_matches)} kemunculan teks.")

    # 3. Okapi BM25
    bm25_engine = ScratchBM25(k1=1.2, b=0.75)
    bm25_engine.fit(tokenized_docs)
    print(f"Okapi BM25: avgdl={bm25_engine.avgdl:.2f} kata.")

    # Uji coba kueri pertama
    q1_label, q1_tokens = test_queries[0]
    res_bm25 = bm25_engine.search(q1_tokens, top_k=3)
    res_tfidf = tfidf_engine.search(q1_tokens, top_k=3)

    print(f"\nKomparasi Hasil Kueri: '{q1_label}'")
    print("  * Peringkat Okapi BM25 :", [f"{d}({sc:.2f})" for d, sc in res_bm25])
    print("  * Peringkat TF-IDF Log :", [f"{d}({sc:.2f})" for d, sc in res_tfidf])

    df_grid = grid_experiment_bm25(tokenized_docs, test_queries)

    return {
        "tfidf_engine": tfidf_engine,
        "bm25_engine": bm25_engine,
        "pos_index": pos_index,
        "grid_df": df_grid
    }


if __name__ == "__main__":
    demonstrasi_modul_2()
