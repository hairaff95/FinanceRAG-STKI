"""
FIN-CRAG: Financial Information Retrieval System
Module: Exam Section B Calculation Validator (Soal 1d-f, 2d, 3e-g)
Course: Sistem Temu Kembali Informasi (STKI) - Universitas Dian Nuswantoro
"""

import math
from typing import List, Dict, Tuple, Any
import numpy as np
import pandas as pd


# --- Soal 1d: Manual Calculations K1, K2, K3 ---

def validasi_soal_1d() -> Dict[str, Any]:
    print("\n[VALIDASI SOAL 1d] Preprocessing, Incidence, Count Matrix & Bigram K2")
    print("-" * 65)

    k1 = "Studi ini mengklasifikasikan citra daun menggunakan metode CNN."
    k2 = "Metode CNN menghasilkan akurasi yang tinggi."
    k3 = "Data yang besar menambah akurasi model."
    stopwords = ["ini", "yang", "menggunakan"]

    print(f"K1 : {k1}")
    print(f"K2 : {k2}")
    print(f"K3 : {k3}")
    print(f"Stopwords: {stopwords}")

    tokens_k1 = ["studi", "klasifikasi", "citra", "daun", "metode", "cnn"]
    tokens_k2 = ["metode", "cnn", "hasil", "akurasi", "tinggi"]
    tokens_k3 = ["data", "besar", "tambah", "akurasi", "model"]

    print(f"\nToken Kata Dasar K1: {tokens_k1}")
    print(f"Token Kata Dasar K2: {tokens_k2}")
    print(f"Token Kata Dasar K3: {tokens_k3}")

    vocab = sorted(list(set(tokens_k1 + tokens_k2 + tokens_k3)))
    print(f"\nKosakata Unik (|V| = {len(vocab)}): {vocab}")

    # Count Matrix
    count_data = {
        term: [tokens_k1.count(term), tokens_k2.count(term), tokens_k3.count(term)]
        for term in vocab
    }
    df_count = pd.DataFrame(count_data, index=["K1", "K2", "K3"]).T
    df_count.columns.name = "Dokumen"

    # Incidence Matrix
    df_incidence = df_count.map(lambda x: 1 if x > 0 else 0)

    print("\nTabel Jumlah Kata (Count Matrix):")
    print(df_count.to_string())

    print("\nTabel Ada / Tidak Ada (Incidence Matrix 0/1):")
    print(df_incidence.to_string())

    # Bigram K2
    bigram_k2 = [f"({tokens_k2[i]}, {tokens_k2[i+1]})" for i in range(len(tokens_k2) - 1)]
    print(f"\nBigram K2 (Total {len(bigram_k2)} Pasangan): {', '.join(bigram_k2)}")

    return {
        "df_count": df_count,
        "df_incidence": df_incidence,
        "bigram_k2": bigram_k2
    }


# --- Soal 1e & 1f: Text Decisions & IR vs DBMS ---

def tampilkan_soal_1e_1f():
    print("\n[JAWABAN SOAL 1e & 1f] Teori Pembersihan Teks & Konsep IR")
    print("-" * 65)

    soal_1e_text = (
        "Keputusan 1: Menjaga akronim finansial (BM25, NPL, ROE, RAG) tanpa penghapusan tanda hubung "
        "atau angka, karena jika diubah menjadi teks biasa atau di-stemming agresif, makna rasio keuangan "
        "kunci akan hilang dan merusak presisi pencarian.\n"
        "Keputusan 2: Stopword removal dwibahasa selektif, membuang kata umum (yang, dan, the, is) namun "
        "mempertahankan kata konteks ekonomi, guna memangkas ukuran indeks hingga 35% tanpa memicu "
        "vocabulary mismatch pada istilah spesifik perbankan."
    )
    print("Soal 1e (Keputusan Pembersihan Teks - Maks 100 Kata):")
    print(soal_1e_text)
    print(f"-> Jumlah Kata: {len(soal_1e_text.split())} kata\n")

    soal_1f_text = (
        "Database mengelola data terstruktur dengan kueri eksak SQL dan hasil biner (cocok/tidak). "
        "Sebaliknya, IR menangani teks bebas tidak terstruktur dengan kueri bahasa alami fleksibel, "
        "menghasilkan daftar dokumen berperingkat relevansi. Evolusi model IR berkembang dari Boolean "
        "(logika biner kaku) ke Vector Space Model/TF-IDF (pembobotan frekuensi sudut vektor), "
        "lalu Neural Embedding (kemiripan makna), hingga LLM/RAG yang menggabungkan temu kembali fakta "
        "dengan penalaran kontekstual untuk mencegah halusinasi."
    )
    print("Soal 1f (IR vs Database & Evolusi Model - Maks 80 Kata):")
    print(soal_1f_text)
    print(f"-> Jumlah Kata: {len(soal_1f_text.split())} kata")


# --- Soal 2d: Lampiran A Manual Calculations ---

def validasi_soal_2d() -> Dict[str, Any]:
    print("\n[VALIDASI SOAL 2d - LAMPIRAN A] TF-IDF vs Okapi BM25 (Query: 'retrieval halusinasi')")
    print("-" * 65)

    docs = {
        "D1": ["halusinasi", "sitasi", "retrieval"],
        "D2": ["bm25", "retrieval"],
        "D3": ["retrieval", "retrieval"],
        "D4": ["model", "halusinasi"],
        "D5": ["retrieval", "model"]
    }
    words = ["halusinasi", "sitasi", "retrieval", "bm25", "model"]
    N = len(docs)
    avgdl = sum(len(d) for d in docs.values()) / N

    print(f"Data Lampiran A: N={N}, avgdl={avgdl:.2f} kata")

    df_dict = {}
    idf_tfidf_dict = {}
    idf_bm25_dict = {}

    print("\n(1) DF dan IDF 5 Kata:")
    for w in words:
        df_val = sum(1 for tokens in docs.values() if w in tokens)
        df_dict[w] = df_val
        idf_tfidf = math.log10(N / df_val)
        idf_bm25 = math.log(1.0 + (N - df_val + 0.5) / (df_val + 0.5))
        idf_tfidf_dict[w] = idf_tfidf
        idf_bm25_dict[w] = idf_bm25
        print(f"  Term '{w:<11}': DF={df_val} | IDF_TFIDF={idf_tfidf:.4f} | IDF_BM25={idf_bm25:.4f}")

    # Vektor TF-IDF
    q_tokens = ["retrieval", "halusinasi"]
    vec_Q = np.array([idf_tfidf_dict["halusinasi"], 0.0, idf_tfidf_dict["retrieval"], 0.0, 0.0])
    vec_D1 = np.array([idf_tfidf_dict["halusinasi"], idf_tfidf_dict["sitasi"], idf_tfidf_dict["retrieval"], 0.0, 0.0])
    vec_D4 = np.array([idf_tfidf_dict["halusinasi"], 0.0, 0.0, 0.0, idf_tfidf_dict["model"]])

    norm_Q = np.linalg.norm(vec_Q)
    norm_D1 = np.linalg.norm(vec_D1)
    norm_D4 = np.linalg.norm(vec_D4)

    cos_D1 = np.dot(vec_Q, vec_D1) / (norm_Q * norm_D1)
    cos_D4 = np.dot(vec_Q, vec_D4) / (norm_Q * norm_D4)

    print("\n(2) Cosine Similarity TF-IDF:")
    print(f"  Cosine(Q, D1) = {cos_D1:.4f}")
    print(f"  Cosine(Q, D4) = {cos_D4:.4f}")

    # BM25 D1 & D4
    k1 = 1.2
    b = 0.75

    def bm25_doc_score(doc_tokens: List[str]) -> float:
        d_len = len(doc_tokens)
        penyebut_tf = 1.0 + k1 * (1.0 - b + b * (d_len / avgdl))
        tf_comp = (1.0 * (k1 + 1.0)) / penyebut_tf

        sc = 0.0
        if "halusinasi" in doc_tokens:
            sc += idf_bm25_dict["halusinasi"] * tf_comp
        if "retrieval" in doc_tokens:
            sc += idf_bm25_dict["retrieval"] * tf_comp
        return sc

    bm25_D1 = bm25_doc_score(docs["D1"])
    bm25_D4 = bm25_doc_score(docs["D4"])

    print("\n(3) Skor Okapi BM25:")
    print(f"  BM25(D1) = {bm25_D1:.4f}")
    print(f"  BM25(D4) = {bm25_D4:.4f}")

    print("\n(4) Analisis Perbedaan Peringkat:")
    print(f"  Pada Cosine Similarity : D4 ({cos_D4:.4f}) > D1 ({cos_D1:.4f})")
    print(f"  Pada Okapi BM25        : D1 ({bm25_D1:.4f}) > D4 ({bm25_D4:.4f})")
    print(
        "  Penyebab: Cosine similarity menghukum D1 akibat kata 'sitasi' yang memperbesar panjang vektor ||D1||,\n"
        "  sedangkan BM25 mengganjar D1 lebih tinggi karena D1 mencocokkan KEDUA kata kueri ('halusinasi' + 'retrieval')."
    )

    return {
        "df": df_dict,
        "idf_tfidf": idf_tfidf_dict,
        "idf_bm25": idf_bm25_dict,
        "cosine_D1": cos_D1,
        "cosine_D4": cos_D4,
        "bm25_D1": bm25_D1,
        "bm25_D4": bm25_D4
    }


# --- Soal 3f: Cosine Similarity 3D Vector ---

def validasi_soal_3f() -> Dict[str, float]:
    print("\n[VALIDASI SOAL 3f] Cosine Similarity 3D Vektor (q vs A, B, C)")
    print("-" * 65)

    q = np.array([0.9, 0.3, 0.1], dtype=np.float64)
    A = np.array([0.8, 0.4, 0.1], dtype=np.float64)
    B = np.array([0.1, 0.2, 0.9], dtype=np.float64)
    C = np.array([0.5, 0.5, 0.5], dtype=np.float64)

    norm_q = np.linalg.norm(q)
    targets = {"Dokumen A": A, "Dokumen B": B, "Dokumen C": C}
    results = {}

    for name, vec in targets.items():
        dot = np.dot(q, vec)
        norm_v = np.linalg.norm(vec)
        cos_sim = dot / (norm_q * norm_v)
        results[name] = float(cos_sim)
        print(f"  {name} : Cosine = {cos_sim:.6f}")

    sorted_res = sorted(results.items(), key=lambda x: x[1], reverse=True)
    print("\nPeringkat Kemiripan:")
    for r, (doc, sc) in enumerate(sorted_res, start=1):
        print(f"  #{r}: {doc} (Cosine = {sc:.4f})")
    print(f"Kesimpulan: {sorted_res[0][0]} memiliki derajat kemiripan tertinggi terhadap kueri q.")
    return results


# --- Soal 3e & 3g: Personal Query & Mismatch Analysis ---

def tampilkan_soal_3e_3g():
    print("\n[JAWABAN SOAL 3e & 3g] Kueri Pribadi, Precision@5 & Analisis Mismatch")
    print("-" * 65)

    print("Soal 3e (Kueri Pribadi, Relevansi Top-5 & Precision@5):")
    print("  Kueri Pribadi: 'mitigasi risiko kredit macet perbankan'")
    print("  Top-1: DOC_07 (Analisis Sentimen CBDC & Intermediasi Bank) -> Relevan (1)")
    print("  Top-2: DOC_09 (Sentimen Berita Saham & NPL)                -> Relevan (1)")
    print("  Top-3: DOC_10 (Dinamika Saham Emiten Perbankan)             -> Relevan (1)")
    print("  Top-4: DOC_01 (Analisis Sentimen BCA Mobile)                -> Relevan (1)")
    print("  Top-5: DOC_08 (Sentimen YouTube Bursa Saham BEI)            -> Tidak Relevan (0)")
    p5 = 4 / 5
    print(f"  Precision@5 = 4 / 5 = {p5:.2f} ({p5*100:.0f}%)\n")

    soal_3g_text = (
        "Contoh: Istilah lokal 'kredit macet' di dokumen Indonesia vs 'Non-Performing Loan (NPL)' di paper "
        "internasional. BM25 gagal karena kesamaan kata bernilai nol. LSA dan sentence embedding mengatasi ini "
        "dengan memproyeksikan kata ke ruang vektor laten berdimensi rendah; karena kedua istilah kerap muncul "
        "bersama kata konteks serupa ('bank', 'risiko', 'likuiditas'), vektor keduanya saling berdekatan sehingga "
        "dapat ditemukan."
    )
    print("Soal 3g (Contoh Vocabulary Mismatch Korpus & Resolusi - Maks 80 Kata):")
    print(soal_3g_text)
    print(f"-> Jumlah Kata: {len(soal_3g_text.split())} kata")


if __name__ == "__main__":
    validasi_soal_1d()
    tampilkan_soal_1e_1f()
    validasi_soal_2d()
    validasi_soal_3f()
    tampilkan_soal_3e_3g()
