"""
FIN-CRAG: Financial Information Retrieval System
Module 1: Document Extraction, Preprocessing & Corpus Representation
Course: Sistem Temu Kembali Informasi (STKI) - Universitas Dian Nuswantoro
"""

import os
import re
import json
import warnings
from typing import List, Dict, Tuple, Set, Any
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=DeprecationWarning)

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None


# --- Stopwords & Domain Protected Terms ---

STOPWORDS_ID = {
    "yang", "di", "dan", "dari", "untuk", "pada", "adalah", "ini", "itu",
    "dengan", "dalam", "atau", "oleh", "sebagai", "ke", "karena", "tersebut",
    "dapat", "akan", "telah", "juga", "lebih", "tidak", "antara", "secara",
    "suatu", "bisa", "agar", "bagi", "ia", "kami", "mereka", "namun",
    "serta", "yaitu", "yakni", "tentang", "maka", "hingga"
}

STOPWORDS_EN = {
    "the", "a", "an", "and", "or", "in", "on", "at", "to", "for", "of",
    "with", "by", "from", "up", "about", "into", "over", "after", "is",
    "are", "was", "were", "be", "been", "being", "have", "has", "had",
    "do", "does", "did", "but", "if", "because", "as", "until", "while",
    "that", "this", "these", "those", "then", "so", "than"
}

STOPWORDS_BILINGUAL = STOPWORDS_ID.union(STOPWORDS_EN)

# Istilah teknis/akronim finansial yang dilindungi pada Konfigurasi B
PROTECTED_TERMS = {
    "bm25", "rag", "npl", "roe", "roa", "tf-idf", "crag", "finbert", "llm",
    "sbert", "svm", "knn", "faiss", "bbca", "bbri", "bmri", "bbni", "bei",
    "cbdc", "ebitda", "clir", "hyde", "mrr", "ndcg"
}


# --- PDF Corpus Extractor ---

class PDFCorpusExtractor:
    """Ekstraksi teks dari PDF korpus serta pembersihan artefak visual."""

    def __init__(self, metadata_path: str = "metadata_jurnal.json"):
        self.metadata_path = metadata_path
        with open(metadata_path, "r", encoding="utf-8") as f:
            self.metadata: List[Dict[str, Any]] = json.load(f)

    def extract_raw_corpus(self) -> Dict[str, Dict[str, Any]]:
        corpus = {}
        for meta in self.metadata:
            doc_id = meta["doc_id"]
            filepath = meta["filepath"]
            if not os.path.exists(filepath):
                print(f"[WARN] File {filepath} tidak ditemukan.")
                continue

            doc = pymupdf.open(filepath)
            full_text = [page.get_text() for page in doc]
            doc.close()

            corpus[doc_id] = {
                "metadata": meta,
                "raw_text": "\n".join(full_text),
                "pages": full_text,
            }
        return corpus

    @staticmethod
    def clean_pdf_artifacts(text: str) -> str:
        """Membersihkan URL, DOI, header repositori, ISSN, dan nomor halaman."""
        text = re.sub(r"https?://\S+|www\.\S+|doi:\S+", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", " ", text)

        # Header jurnal berulang
        text = re.sub(r"Jurnal\s+Pengembangan\s+Teknologi\s+Informasi\s+dan\s+Ilmu\s+Komputer[^\n]*", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"AICOMS\s*\|?\s*Applied\s+Information\s+Technology[^\n]*", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"JURNAL\s+SAINS\s+DAN\s+SENI[^\n]*", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"Jurnal\s+Penelitian\s+Ipteks[^\n]*", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"TEKNIKA,\s*Volume[^\n]*", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"PeerJ\s+Computer\s+Science[^\n]*", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"FIN-CRAG\s+Academic\s+Corpus[^\n]*", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"arXiv:\s*[\d\.]+(?:v\d+)?(?:\s*\[[^\]]+\])?[^\n]*", " ", text, flags=re.IGNORECASE)

        # ISSN, Volume, dan penomoran halaman
        text = re.sub(r"[pe]-?ISSN:?\s*[\dxX\-]+", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"Vol\.\s*\d+,\s*No\.\s*\d+[^,\n]*(?:,\s*(?:hlm\.|pp\.)\s*[\d-]+)?", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(?:hlm\.|pp\.)\s*[\d-]+\b", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"Halaman\s+\d+\s+dari\s+\d+", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"^\s*\d+\s*$", " ", text, flags=re.MULTILINE)

        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n\s*\n+", "\n", text)
        return text.strip()


# --- Text Preprocessor (Config A vs Config B) ---

class TextPreprocessor:
    """
    Prapemrosesan teks korpus:
    Config A: Standar (tokenisasi alfabetik, stopword removal, stemming)
    Config B: Finansial (proteksi akronim perbankan, pembersihan selektif, tanpa stemming agresif)
    """

    def __init__(self):
        self.sastrawi_stemmer = None
        try:
            import importlib
            sastrawi_module = importlib.import_module("Sastrawi.Stemmer.StemmerFactory")
            factory = sastrawi_module.StemmerFactory()
            self.sastrawi_stemmer = factory.create_stemmer()
        except Exception:
            self.sastrawi_stemmer = None

    def stem_indonesia_fallback(self, word: str) -> str:
        if word in PROTECTED_TERMS:
            return word
        for prefix in ["meng", "mem", "men", "me", "peng", "pem", "pen", "per", "di", "ter", "ber"]:
            if word.startswith(prefix) and len(word) > len(prefix) + 3:
                word = word[len(prefix):]
                break
        for suffix in ["kan", "an", "i", "nya"]:
            if word.endswith(suffix) and len(word) > len(suffix) + 3:
                word = word[:-len(suffix)]
                break
        return word

    def preprocess_config_a(self, text: str, lang: str = "id") -> List[str]:
        tokens = re.findall(r"\b[a-z]{3,}\b", text.lower())
        filtered = [t for t in tokens if t not in STOPWORDS_BILINGUAL]

        stemmed = []
        for t in filtered:
            if lang == "id":
                s = self.sastrawi_stemmer.stem(t) if self.sastrawi_stemmer else self.stem_indonesia_fallback(t)
                stemmed.append(s)
            else:
                if t.endswith("ing") and len(t) > 6:
                    t = t[:-3]
                elif t.endswith("ed") and len(t) > 5:
                    t = t[:-2]
                elif t.endswith("tion") and len(t) > 6:
                    t = t[:-4]
                stemmed.append(t)
        return [t for t in stemmed if len(t) > 1]

    def preprocess_config_b(self, text: str, lang: str = "id") -> List[str]:
        tokens = re.findall(r"\b[a-z0-9]+(?:-[a-z0-9]+)*\b", text.lower())
        result = []
        for t in tokens:
            if t in PROTECTED_TERMS:
                result.append(t)
                continue
            if t.isdigit() or t in STOPWORDS_BILINGUAL:
                continue
            if len(t) >= 2:
                result.append(t)
        return result


# --- Matrix Representation (DTM & Sparsity) ---

class MatrixRepresentation:
    """Document-Term Matrix (DTM), perhitungan sparsity, dan incidence matrix."""

    def __init__(self, tokenized_docs: Dict[str, List[str]]):
        self.docs = tokenized_docs
        self.doc_ids = sorted(list(tokenized_docs.keys()))
        self.vocab: List[str] = []
        self.dtm: pd.DataFrame = pd.DataFrame()
        self.sparsity: float = 0.0

    def build_dtm(self, include_bigrams: bool = True) -> pd.DataFrame:
        doc_features = {}
        all_features = set()

        for d_id in self.doc_ids:
            tokens = self.docs[d_id]
            features = list(tokens)

            if include_bigrams and len(tokens) >= 2:
                bigrams = [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]
                features.extend(bigrams)

            counts = {}
            for f in features:
                counts[f] = counts.get(f, 0) + 1
                all_features.add(f)
            doc_features[d_id] = counts

        self.vocab = sorted(list(all_features))
        rows = []
        for d_id in self.doc_ids:
            row = [doc_features[d_id].get(f, 0) for f in self.vocab]
            rows.append(row)

        self.dtm = pd.DataFrame(rows, index=self.doc_ids, columns=self.vocab)
        total_elements = self.dtm.size
        zero_elements = (self.dtm == 0).sum().sum()
        self.sparsity = (zero_elements / total_elements) * 100.0 if total_elements > 0 else 0.0
        return self.dtm

    def get_incidence_matrix(self, sample_docs: List[str], key_terms: List[str]) -> pd.DataFrame:
        data = []
        for term in key_terms:
            row = []
            for d_id in sample_docs:
                tokens = self.docs.get(d_id, [])
                row.append(1 if term in tokens else 0)
            data.append(row)
        return pd.DataFrame(data, index=key_terms, columns=sample_docs)


# --- Text Chunker ---

class TextChunker:
    """Pemotongan teks menjadi unit chunk terkelola (ukuran 250 kata, overlap 50 kata)."""

    def __init__(self, chunk_size: int = 250, overlap: int = 50):
        self.chunk_size = chunk_size
        self.overlap = overlap

    def chunk_corpus(self, processed_corpus: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
        chunks = []
        for doc_id, item in processed_corpus.items():
            meta = item["metadata"]
            clean_text = item["clean_text"]
            words = clean_text.split()
            if not words:
                continue

            step = self.chunk_size - self.overlap
            chunk_idx = 0
            for start in range(0, len(words), step):
                end = min(start + self.chunk_size, len(words))
                chunk_words = words[start:end]
                chunk_text = " ".join(chunk_words)
                chunk_id = f"{doc_id}_C{chunk_idx:03d}"

                chunks.append({
                    "chunk_id": chunk_id,
                    "doc_id": doc_id,
                    "chunk_index": chunk_idx,
                    "judul": meta.get("judul", ""),
                    "bahasa": meta.get("bahasa", ""),
                    "tahun": meta.get("tahun", ""),
                    "text": chunk_text,
                    "token_count": len(chunk_words)
                })
                chunk_idx += 1
                if end == len(words):
                    break
        return chunks


# --- Local Runner ---

def demonstrasi_modul_1() -> Dict[str, Any]:
    print("\n[MODUL 1] Ekstraksi PDF, Preprocessing & Matriks DTM")
    print("-" * 65)

    extractor = PDFCorpusExtractor("metadata_jurnal.json")
    raw_corpus = extractor.extract_raw_corpus()
    print(f"Total Dokumen Berhasil Diekstrak : {len(raw_corpus)}")

    preprocessor = TextPreprocessor()
    corpus_processed = {}

    for doc_id, item in raw_corpus.items():
        clean_text = extractor.clean_pdf_artifacts(item["raw_text"])
        lang = item["metadata"]["bahasa"]

        tokens_a = preprocessor.preprocess_config_a(clean_text, lang=lang)
        tokens_b = preprocessor.preprocess_config_b(clean_text, lang=lang)

        corpus_processed[doc_id] = {
            "metadata": item["metadata"],
            "raw_text": item["raw_text"],
            "clean_text": clean_text,
            "tokens_config_a": tokens_a,
            "tokens_config_b": tokens_b
        }

    # Before vs After pada 3 sampel dokumen
    samples = ["DOC_01", "DOC_07", "DOC_11"]
    print("\nVisualisasi Before vs After Preprocessing (3 Sampel):")
    for s_id in samples:
        if s_id not in corpus_processed:
            continue
        c = corpus_processed[s_id]
        raw_words = c["raw_text"].split()
        tokens_a = c["tokens_config_a"]
        tokens_b = c["tokens_config_b"]

        print(f"\n[{s_id}] {c['metadata']['judul'][:60]}...")
        print(f"  Before (Mentah)    : {len(raw_words)} kata, {len(set(raw_words))} kosakata unik")
        print(f"  Config A (Agresif) : {len(tokens_a)} token, {len(set(tokens_a))} kosakata unik")
        print(f"  Config B (Finansial): {len(tokens_b)} token, {len(set(tokens_b))} kosakata unik")
        print(f"  Cuplikan Config B  : {tokens_b[:8]}")

    # Pembangunan DTM & Sparsity
    tokenized_b = {d_id: c["tokens_config_b"] for d_id, c in corpus_processed.items()}
    matrix_engine = MatrixRepresentation(tokenized_b)
    dtm = matrix_engine.build_dtm(include_bigrams=True)

    print("\nStatistik Document-Term Matrix (DTM):")
    print(f"  Dimensi Matriks (D x V) : {dtm.shape[0]} x {dtm.shape[1]}")
    print(f"  Jumlah Kosakata Unik    : {len(matrix_engine.vocab)}")
    print(f"  Persentase Sparsity     : {matrix_engine.sparsity:.2f}%")

    # Incidence Matrix
    sample_5_docs = ["DOC_01", "DOC_07", "DOC_08", "DOC_11", "DOC_12"]
    key_terms = ["bm25", "retrieval", "sentimen", "laba", "dividen", "npl", "hallucination"]
    inc_matrix = matrix_engine.get_incidence_matrix(sample_5_docs, key_terms)
    print("\nIncidence Matrix (0/1) 5 Dokumen:")
    print(inc_matrix.to_string())

    # Text Chunking
    chunker = TextChunker(chunk_size=250, overlap=50)
    all_chunks = chunker.chunk_corpus(corpus_processed)
    print(f"\nChunking Korpus: {len(all_chunks)} chunks dihasilkan dari 20 dokumen.")

    return {
        "corpus_processed": corpus_processed,
        "dtm": dtm,
        "sparsity": matrix_engine.sparsity,
        "incidence_matrix": inc_matrix,
        "chunks": all_chunks
    }


if __name__ == "__main__":
    demonstrasi_modul_1()
