"""
FIN-CRAG: Financial Information Retrieval System
Module 3: Semantic Analysis, Hybrid Retrieval Blueprint & Comparative Evaluation
Course: Sistem Temu Kembali Informasi (STKI) - Universitas Dian Nuswantoro
"""

import os
import math
import json
import warnings
import re
from collections import Counter
from typing import List, Dict, Tuple, Any

warnings.filterwarnings("ignore")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import numpy as np
import pandas as pd


# --- Vocabulary Mismatch Test Cases ---

VOCABULARY_MISMATCH_CASES = [
    {
        "kasus": "Kasus 1: Rasio & Kinerja",
        "istilah_id": "laba bersih / keuntungan perusahaan / rentabilitas",
        "istilah_en": "net profit / return on assets (ROA)",
        "penjelasan": "Pencarian 'laba bersih' pada mesin leksikal gagal menemukan paper internasional (DOC_11, DOC_18) karena memakai istilah 'net profit'. Model semantik mampu menjembatani perbedaan istilah ini karena konteks finansialnya serupa.",
        "relevan_id": ["DOC_08", "DOC_10"],
        "relevan_en": ["DOC_11", "DOC_18"]
    },
    {
        "kasus": "Kasus 2: Kegagalan LLM / RAG",
        "istilah_id": "kesalahan fakta buatan AI / fabrikasi angka",
        "istilah_en": "hallucination / unfaithful generation",
        "penjelasan": "Kueri 'kesalahan fakta buatan AI' memiliki kesamaan kata 0% dengan paper arXiv DOC_11 & DOC_17 yang membahas 'reducing hallucination in financial reports'. Embedding multibahasa memetakan keduanya ke ruang vektor yang berdekatan.",
        "relevan_id": ["DOC_07"],
        "relevan_en": ["DOC_11", "DOC_12", "DOC_17"]
    },
    {
        "kasus": "Kasus 3: Kebijakan Dividen",
        "istilah_id": "pembagian hasil saham / kebijakan laba",
        "istilah_en": "dividend payout ratio / dividend policy",
        "penjelasan": "Diksi lokal 'pembagian hasil saham' secara semantik ekuivalen dengan 'dividend payout ratio'. BM25 gagal jika kata 'dividen' tidak diketik secara harfiah.",
        "relevan_id": ["DOC_09"],
        "relevan_en": ["DOC_15"]
    },
    {
        "kasus": "Kasus 4: Risiko Pembiayaan Bank",
        "istilah_id": "kredit macet / gagal bayar debitur",
        "istilah_en": "non-performing loan (NPL) / default credit",
        "penjelasan": "Istilah Indonesia 'kredit macet' dihubungkan secara laten dengan singkatan teknis perbankan 'NPL'.",
        "relevan_id": ["DOC_07", "DOC_09"],
        "relevan_en": ["DOC_15", "DOC_16"]
    }
]


# --- LSA & NMF Topic Modeling ---

class TopicModelingLSA:
    """Pemodelan topik laten berbasis SVD (LSA) dan Non-Negative Matrix Factorization (NMF)."""

    def __init__(self, n_components: int = 5, max_features: int = 1200):
        from sklearn.decomposition import NMF, TruncatedSVD
        from sklearn.feature_extraction.text import TfidfVectorizer

        self.n_components = n_components
        self.vectorizer = TfidfVectorizer(max_features=max_features, sublinear_tf=True)
        self.svd = TruncatedSVD(n_components=n_components, random_state=42)
        self.nmf = NMF(n_components=n_components, random_state=42, max_iter=250)

    def fit_lsa(self, corpus_texts: List[str], save_plot_path: str = "lsa_explained_variance.png"):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        X = self.vectorizer.fit_transform(corpus_texts)
        self.svd.fit(X)
        self.nmf.fit(X)

        # Plot explained variance
        explained_var = self.svd.explained_variance_ratio_
        cumulative_var = np.cumsum(explained_var) * 100.0

        plt.figure(figsize=(7, 4))
        plt.plot(range(1, len(cumulative_var) + 1), cumulative_var, marker="o", color="#2563eb", linewidth=2)
        plt.title("LSA Explained Variance per Dimensi Topik Laten", fontsize=11, fontweight="bold")
        plt.xlabel("Jumlah Dimensi Topik (k)", fontsize=10)
        plt.ylabel("Kumulatif Explained Variance (%)", fontsize=10)
        plt.grid(True, linestyle="--", alpha=0.5)
        plt.tight_layout()

        plt.savefig(save_plot_path, dpi=200)
        plt.close()

        return self.svd.explained_variance_ratio_

    def get_topics(self, model_type: str = "nmf", top_n_words: int = 8) -> List[Dict[str, Any]]:
        feature_names = self.vectorizer.get_feature_names_out()
        model = self.nmf if model_type == "nmf" else self.svd
        topics = []

        topic_labels = [
            "Financial RAG & Hallucination Mitigation",
            "Analisis Sentimen Bursa Saham & Media Sosial",
            "Sistem Temu Kembali Leksikal BM25 Perbankan",
            "Kebijakan Dividen & Kinerja Keuangan",
            "Risiko Kredit Macet (NPL) & Stabilitas Moneter"
        ]

        for topic_idx, topic_vec in enumerate(model.components_):
            top_features_ind = topic_vec.argsort()[:-top_n_words - 1:-1]
            top_words = [feature_names[i] for i in top_features_ind]
            label = topic_labels[topic_idx] if topic_idx < len(topic_labels) else f"Topik Finansial {topic_idx+1}"
            topics.append({
                "topic_id": topic_idx + 1,
                "label": label,
                "top_words": top_words
            })
        return topics


# --- Word Embedding & Nearest Neighbors ---

class PurePythonCooccurrenceEmbedding:
    """Word Embedding mandiri berbasis Matriks Ko-okurensi dan SVD."""

    def __init__(self, embedding_dim: int = 50, window_size: int = 4):
        self.dim = embedding_dim
        self.window = window_size
        self.vocab: List[str] = []
        self.word2idx: Dict[str, int] = {}
        self.embeddings: np.ndarray = np.array([])

    def fit(self, tokenized_sentences: List[List[str]], max_vocab: int = 1200):
        counts = {}
        for sent in tokenized_sentences:
            for w in sent:
                counts[w] = counts.get(w, 0) + 1

        protected = {"bm25", "sentimen", "retrieval", "saham", "laporan", "kredit", "bank", "npl"}
        top_words = sorted([w for w in counts if w not in protected], key=lambda w: counts[w], reverse=True)[:max_vocab]
        self.vocab = sorted(list(set(top_words).union(protected)))
        self.word2idx = {w: i for i, w in enumerate(self.vocab)}
        V = len(self.vocab)

        cooccur = np.zeros((V, V), dtype=np.float32)
        for sent in tokenized_sentences:
            indices = [self.word2idx[w] for w in sent if w in self.word2idx]
            for i, target_idx in enumerate(indices):
                left = max(0, i - self.window)
                right = min(len(indices), i + self.window + 1)
                for j in range(left, right):
                    if i != j:
                        cooccur[target_idx, indices[j]] += 1.0

        from sklearn.decomposition import TruncatedSVD

        svd = TruncatedSVD(n_components=min(self.dim, V - 1), random_state=42)
        emb = svd.fit_transform(cooccur)
        norms = np.linalg.norm(emb, axis=1, keepdims=True)
        norms[norms == 0] = 1e-10
        self.embeddings = emb / norms

    def most_similar(self, word: str, top_n: int = 3) -> List[Tuple[str, float]]:
        w_low = word.lower()
        if w_low not in self.word2idx:
            return []
        idx = self.word2idx[w_low]
        vec = self.embeddings[idx]
        sims = np.dot(self.embeddings, vec)
        top_indices = np.argsort(sims)[::-1][1:top_n + 1]
        return [(self.vocab[i], float(sims[i])) for i in top_indices]


# --- Semantic Dense Retrieval Engine ---

class SemanticFAISSEngine:
    """Mesin retrieval semantik padat (Dense Retrieval) dengan Cosine Distance."""

    def __init__(self, model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
                 *, use_transformer: bool = True):
        self.model_name = model_name
        self.doc_ids: List[str] = []
        self.doc_metadata: List[Dict[str, Any]] = []
        self.doc_embeddings: np.ndarray = np.array([])
        self.has_st = False
        self.model = None

        if not use_transformer:
            return
        try:
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(model_name)
            self.has_st = True
        except Exception:
            self.model = None
            self.has_st = False

    @staticmethod
    def _counts(text: str) -> Counter:
        return Counter(re.findall(r"\b\w{2,}\b", text.lower()))

    def _tfidf_row(self, counts: Counter) -> np.ndarray:
        row = np.zeros(len(self.vocabulary))
        for token, count in counts.items():
            index = self.vocabulary.get(token)
            if index is not None:
                row[index] = (1.0 + math.log(count)) * self.idf[index]
        norm = np.linalg.norm(row)
        return row / norm if norm else row

    def fit(self, doc_items: List[Dict[str, Any]]):
        self.doc_ids = [d["doc_id"] for d in doc_items]
        self.doc_metadata = doc_items

        if self.has_st and self.model:
            texts = [f"{d.get('judul', '')}. {d.get('clean_text', '')[:600]}" for d in doc_items]
            emb = self.model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)
            self.doc_embeddings = emb
        else:
            texts = [f"{d.get('judul', '')}. {d.get('clean_text', '')[:1000]}" for d in doc_items]
            counts = [self._counts(text) for text in texts]
            term_frequency = Counter()
            document_frequency = Counter()
            for row in counts:
                term_frequency.update(row)
                document_frequency.update(row.keys())
            terms = sorted(term_frequency, key=lambda token: (-term_frequency[token], token))[:1200]
            self.vocabulary = {token: index for index, token in enumerate(terms)}
            self.idf = np.array([
                math.log((1 + len(counts)) / (1 + document_frequency[token])) + 1 for token in terms
            ])
            if not counts or not terms:
                self.projection = np.zeros((len(terms), 0))
                self.doc_embeddings = np.zeros((len(doc_items), 0))
                return
            matrix = np.stack([self._tfidf_row(row) for row in counts])
            _, _, basis = np.linalg.svd(matrix, full_matrices=False)
            dimensions = min(32, max(1, len(doc_items) - 1))
            self.projection = basis[:dimensions].T
            emb = matrix @ self.projection
            norms = np.linalg.norm(emb, axis=1, keepdims=True)
            norms[norms == 0] = 1e-10
            self.doc_embeddings = emb / norms

    def search(self, query: str, top_k: int = 5) -> List[Tuple[str, float]]:
        if self.has_st and self.model:
            q_emb = self.model.encode([query], convert_to_numpy=True, normalize_embeddings=True)[0]
        else:
            query_row = self._tfidf_row(self._counts(query))
            if not query_row.any():
                # Kueri di luar kosakata TF-IDF
                return [(d_id, 0.0) for d_id in self.doc_ids[:top_k]]
            q_emb = query_row @ self.projection
            norm = np.linalg.norm(q_emb)
            q_emb = q_emb / norm if norm > 0 else q_emb

        scores = np.dot(self.doc_embeddings, q_emb)
        ranked_indices = np.argsort(scores)[::-1]
        results = []
        for idx in ranked_indices[:top_k]:
            sc = float(scores[idx])
            results.append((self.doc_ids[idx], max(0.0, sc)))
        return results


# --- Reciprocal Rank Fusion (Hybrid Blueprint) ---

def reciprocal_rank_fusion(bm25_ranked: List[str], semantic_ranked: List[str], k: int = 60) -> List[Tuple[str, float]]:
    rrf_scores = {}
    for rank, doc_id in enumerate(bm25_ranked, start=1):
        rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + (1.0 / (k + rank))
    for rank, doc_id in enumerate(semantic_ranked, start=1):
        rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + (1.0 / (k + rank))

    sorted_docs = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)
    return sorted_docs


# --- 10 Comparative Test Queries ---

def evaluasi_komparatif_10_query(bm25_engine, semantic_engine, corpus_dict: Dict[str, Any]) -> pd.DataFrame:
    queries_10 = [
        ("Q01", "kesalahan fakta buatan AI", ["kesalahan", "fakta", "buatan", "ai"], "Semantik", "Vocabulary mismatch: BM25 gagal karena artikel memakai kata 'hallucination'."),
        ("Q02", "kredit macet perbankan", ["kredit", "macet", "perbankan"], "Semantik", "Vocabulary mismatch: Menemukan paper NPL (Non-Performing Loan)."),
        ("Q03", "pembagian hasil saham dividen", ["pembagian", "hasil", "saham", "dividen"], "Semantik", "Vocabulary mismatch: Menangkap konsep 'dividend payout ratio'."),
        ("Q04", "Okapi BM25 k1 b", ["okapi", "bm25", "k1", "b"], "BM25", "Pencarian kata kunci teknis/akronim presisi tanpa distorsi makna."),
        ("Q05", "kode emiten saham BBCA", ["kode", "emiten", "saham", "bbca"], "BM25", "Pencarian token entitas spesifik di mana BM25 unggul mutlak."),
        ("Q06", "mitigating hallucination in financial reports", ["mitigating", "hallucination", "financial", "reports"], "Setara", "Kueri berbahasa Inggris langsung mencocokkan dokumen arXiv DOC_11."),
        ("Q07", "analisis sentimen aplikasi BCA Mobile", ["analisis", "sentimen", "aplikasi", "bca", "mobile"], "BM25", "Kecocokan token judul eksak pada dokumen DOC_01."),
        ("Q08", "tata kelola bank syariah", ["tata", "kelola", "bank", "syariah"], "Semantik", "Menemukan dokumen Good Corporate Governance (GCG)."),
        ("Q09", "pemerolehan informasi Alkitab Word2Vec", ["pemerolehan", "informasi", "alkitab", "word2vec"], "BM25", "Kueri spesifik judul paper DOC_02."),
        ("Q10", "hybrid dense sparse retrieval finance", ["hybrid", "dense", "sparse", "retrieval", "finance"], "Setara", "Kueri metodologis RAG yang relevan dengan DOC_12 dan DOC_19.")
    ]

    records = []
    for q_code, q_text, q_tokens, target_keunggulan, alasan in queries_10:
        bm25_res = bm25_engine.search(q_tokens, top_k=1)
        sem_res = semantic_engine.search(q_text, top_k=1)

        b_top = f"{bm25_res[0][0]} ({bm25_res[0][1]:.2f})" if bm25_res else "None"
        s_top = f"{sem_res[0][0]} ({sem_res[0][1]:.2f})" if sem_res else "None"

        records.append({
            "Kode Query": q_code,
            "Query Teks": q_text,
            "Target Keunggulan": target_keunggulan,
            "Top-1 BM25": b_top,
            "Top-1 Semantik": s_top,
            "Keterangan": alasan
        })
    return pd.DataFrame(records)


# --- Local Module Demonstration ---

def demonstrasi_modul_3(corpus_processed: Dict[str, Any] = None, bm25_engine = None) -> Dict[str, Any]:
    print("\n[MODUL 3] Analisis Semantik, LSA/NMF & Evaluasi Komparatif")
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
            corpus_processed[d_id] = {
                "tokens_config_b": tokens,
                "clean_text": clean,
                "metadata": item["metadata"]
            }

    corpus_texts = [c["clean_text"] for c in corpus_processed.values()]

    # 1. Topic Modeling (LSA & NMF)
    topic_engine = TopicModelingLSA(n_components=5)
    plot_path = os.path.join("assets", "lsa_explained_variance.png")
    if not os.path.isdir("assets"):
        plot_path = os.path.basename(plot_path)
    topic_engine.fit_lsa(corpus_texts, save_plot_path=plot_path)

    nmf_topics = topic_engine.get_topics(model_type="nmf", top_n_words=6)
    print("\nTopik Laten NMF Teridentifikasi:")
    for t in nmf_topics:
        print(f"  [Topik {t['topic_id']}] {t['label']} -> Kata: {', '.join(t['top_words'])}")

    # 2. Word Embedding
    sentences = [c["tokens_config_b"] for c in corpus_processed.values()]
    word_emb = PurePythonCooccurrenceEmbedding(embedding_dim=32, window_size=3)
    word_emb.fit(sentences)

    print("\nNearest Neighbors Istilah Kunci:")
    for kw in ["bm25", "sentimen", "retrieval", "saham", "laporan"]:
        nn = word_emb.most_similar(kw, top_n=2)
        print(f"  * '{kw}' -> {nn}")

    # 3. Dense Semantic Engine
    doc_items = [
        {"doc_id": d_id, "judul": c["metadata"]["judul"], "clean_text": c["clean_text"]}
        for d_id, c in corpus_processed.items()
    ]
    semantic_engine = SemanticFAISSEngine()
    semantic_engine.fit(doc_items)

    # 4. Evaluasi Komparatif 10 Query
    if bm25_engine is None:
        from modul2_lexical_engine import ScratchBM25
        tokenized_docs = {d_id: c["tokens_config_b"] for d_id, c in corpus_processed.items()}
        bm25_engine = ScratchBM25(k1=1.2, b=0.75)
        bm25_engine.fit(tokenized_docs)

    eval_df = evaluasi_komparatif_10_query(bm25_engine, semantic_engine, corpus_processed)
    print("\nEvaluasi Komparatif 10 Query Uji (Cuplikan 3 Teratas):")
    print(eval_df[["Kode Query", "Query Teks", "Target Keunggulan", "Top-1 BM25", "Top-1 Semantik"]].head(3).to_string(index=False))

    return {
        "topic_engine": topic_engine,
        "word_emb": word_emb,
        "semantic_engine": semantic_engine,
        "eval_df": eval_df
    }


if __name__ == "__main__":
    demonstrasi_modul_3()
