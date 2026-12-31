"""
FIN-CRAG: Financial Literature Retrieval Engine
Standalone Web Server — Ruang Riset Finansial
Course: Sistem Temu Kembali Informasi (STKI) - Universitas Dian Nuswantoro
"""

from html import escape
import os
import sys
import json
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
import re
import shutil
import time
from typing import List, Dict, Tuple, Any

# Tambahkan parent dir ke path supaya bisa import modul dari folder UTS-STKI
_PARENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PARENT not in sys.path:
    sys.path.insert(0, _PARENT)

# Pindahkan working directory ke parent agar file metadata_jurnal.json & corpus_pdf/ ditemukan
os.chdir(_PARENT)

# Redam warning matplotlib/deprecation
os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

from fin_rag import CORPUS_DIR, FinRag, MAX_QUESTION_LENGTH
from modul1_preprocessing import PDFCorpusExtractor, TextPreprocessor
from modul2_lexical_engine import ScratchTFIDF, PositionalInvertedIndex, ScratchBM25
from modul3_semantic_ui import SemanticFAISSEngine
from validator_bagian_b import (
    validasi_soal_1d,
    tampilkan_soal_1e_1f,
    validasi_soal_2d,
    validasi_soal_3f,
    tampilkan_soal_3e_3g
)

ENGINES: Dict[str, Any] = {}

def get_engines():
    if "corpus" not in ENGINES:
        print("[INIT] Memuat korpus dan menginisialisasi seluruh mesin pencari...")
        extractor = PDFCorpusExtractor("metadata_jurnal.json")
        raw_corpus = extractor.extract_raw_corpus()
        preprocessor = TextPreprocessor()

        corpus_processed = {}
        for d_id, item in raw_corpus.items():
            clean_text = extractor.clean_pdf_artifacts(item["raw_text"])
            lang = item["metadata"]["bahasa"]
            tokens_b = preprocessor.preprocess_config_b(clean_text, lang=lang)
            corpus_processed[d_id] = {
                "metadata": item["metadata"],
                "clean_text": clean_text,
                "tokens": tokens_b
            }

        tokenized = {d_id: item["tokens"] for d_id, item in corpus_processed.items()}

        tfidf = ScratchTFIDF(mode="log_tf")
        tfidf.fit_transform(tokenized)

        pos_index = PositionalInvertedIndex()
        pos_index.build_index(tokenized)

        bm25 = ScratchBM25(k1=1.2, b=0.75)
        bm25.fit(tokenized)

        doc_items = [
            {"doc_id": d_id, "judul": c["metadata"]["judul"], "clean_text": c["clean_text"]}
            for d_id, c in corpus_processed.items()
        ]
        semantic = SemanticFAISSEngine(use_transformer=os.environ.get("VERCEL") != "1")
        semantic.fit(doc_items)

        ENGINES.update(
            corpus=corpus_processed,
            tfidf=tfidf,
            pos_index=pos_index,
            bm25=bm25,
            semantic=semantic,
            rag=FinRag(raw_corpus, preprocessor),
        )
        print("[INIT] Seluruh mesin pencari siap digunakan!")
    return ENGINES


def highlight_html(text: str, query_words: List[str], max_words: int = 45) -> str:
    words = text.split()
    snippet = " ".join(words[:min(len(words), max_words)]) + "..."
    for qw in query_words:
        if len(qw) > 2:
            pattern = re.compile(re.escape(qw), re.IGNORECASE)
            snippet = pattern.sub(f"<span class='hl'>{qw.upper()}</span>", snippet)
    return snippet


QUESTION_STOPWORDS = {
    "apa", "apakah", "siapa", "siapakah", "bagaimana", "bagaimanakah",
    "kenapa", "mengapa", "kapan", "dimana", "kemana", "ke", "dari",
    "ini", "itu", "yang", "dan", "atau", "saya", "aku", "kamu", "dia",
    "mereka", "kita", "kami", "anda", "adalah", "ada", "bisa", "tidak",
    "what", "who", "how", "why", "when", "where", "is", "are", "my", "your", "i", "you", "the"
}


def check_abstain(q: str, eng: Dict[str, Any]) -> Tuple[bool, List[str], str]:
    raw_tokens = [w.lower() for w in re.findall(r"\b[a-zA-Z0-9_\-]+\b", q) if len(w) > 1]
    filtered = [w for w in raw_tokens if w not in QUESTION_STOPWORDS]

    if not filtered:
        return True, [], "Kueri hanya memuat kata tanya/kata umum tanpa kata kunci spesifik. Sistem CRAG menolak untuk mencegah halusinasi RAG."

    vocab = eng["pos_index"].index
    matched = [w for w in filtered if w in vocab]

    sem_res = eng["semantic"].search(q, top_k=1)
    top_sem_score = sem_res[0][1] if sem_res else 0.0

    if not matched and top_sem_score <= 0.05:
        return True, filtered, f"Kueri '{q}' berada di luar domain literatur perbankan & finansial (Out-of-Domain). Kata kunci tidak ditemukan di indeks korpus dan skor kemiripan semantik bernilai {top_sem_score:.4f}. Sistem mengaktifkan mekanisme ABSTAIN untuk mencegah halusinasi RAG."

    return False, (filtered if filtered else raw_tokens), ""


# ---------------------------------------------------------------------------
# HTML PAGE — Ruang Riset Finansial
# ---------------------------------------------------------------------------
# Monogram F dari dua lembar jurnal yang menanjak dan satu kilau.
FIN_RAG_LOGO = """<svg viewBox="0 0 64 64" fill="currentColor" aria-hidden="true" focusable="false">
  <path d="M5 26v-5C5 14 9 9 16 7.5L48 1c-1 9-6 15-15 17L12 22.5Q7 23.5 5 26Z"/>
  <path d="M5 62V37q0-8 9-10l27-5.5Q39 34 29 36.5l-10 2V48q0 10-14 14Z"/>
  <path d="M49 29C51 38 53 41 62 43C53 45 51 48 49 57C47 48 45 45 36 43C45 41 47 38 49 29Z"/>
</svg>"""

OVERVIEW_PAGE = """<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FIN RAG · Riset jurnal finansial</title>
<style>
  *{box-sizing:border-box}
  html{scroll-behavior:smooth;scroll-padding-top:88px}
  body{margin:0;color:#151515;background:white;font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;letter-spacing:-.02em}
  a,button{font:inherit;letter-spacing:inherit;color:inherit;text-decoration:none;cursor:pointer}
  button{background:none;border:none}
  a:hover,button:hover{color:#315fee}
  :focus-visible{outline:3px solid #316beb;outline-offset:4px}
  h1,h2,h3,p{margin:0}
  .bar,.actions,.brand,nav,.controls,footer,.sample-title{display:flex;align-items:center;gap:1rem}
  header{position:sticky;top:0;z-index:5;background:#fffffff5;backdrop-filter:blur(16px)}
  .bar,footer{max-width:1500px;margin:auto;justify-content:space-between;padding:18px 4vw;font-size:15px;font-weight:500}
  .brand{font-size:22px;font-weight:650;letter-spacing:-.05em;gap:9px}
  .brand svg{width:36px;color:#f5742b}
  nav{gap:2rem}
  .pill{display:inline-flex;align-items:center;justify-content:center;gap:.75em;padding:.85em 1.5em;border-radius:40px;background:#151515;color:white;font-weight:500;transition:background .2s}
  .pill:hover{background:#373737;color:white}
  .pill.light{background:#f2f2f2;color:#191919}
  .pill.light:hover{background:#e8e8e8}
  .bar .pill{padding:.6em 1.25em}
  .hero{text-align:center;position:relative;max-width:1440px;margin:auto;padding:clamp(76px,8vw,135px) 1rem clamp(70px,7vw,115px);isolation:isolate}
  h1{font-weight:500;font-size:clamp(42px,6.3vw,92px);line-height:1.08;letter-spacing:-.043em;word-spacing:.035em}
  h1 span{position:relative;white-space:nowrap}
  h1 svg{position:absolute;left:0;width:100%;bottom:-.12em;z-index:-1}
  .hero p{max-width:33em;margin:2.3rem auto 1.55rem;font-size:clamp(17px,1.43vw,21px);line-height:1.45;color:#525252}
  .actions{justify-content:center;gap:.75rem}
  .art{position:absolute;z-index:-1;width:12%;overflow:visible}
  .swirl{left:5%;top:12%;transform:rotate(-16deg)}
  .coins{right:5%;top:11%;transform:rotate(14deg);width:11%}
  .flower{right:10%;bottom:13%;width:10%}
  .trend{left:11%;bottom:12%;width:12%;transform:rotate(-9deg)}
  .star{width:3.5%;left:22%;bottom:40%}
  .star.two{left:auto;right:20%;bottom:41%;width:2.4%;transform:rotate(18deg)}
  main>section:not(.hero){width:min(91%,1210px);margin:auto}
  .stage{border-radius:34px;padding:clamp(32px,5vw,76px) 6% 0;overflow:hidden;position:relative;
    background:radial-gradient(ellipse at 84% 88%,#ffd6ac,transparent 49%),radial-gradient(ellipse at 12% 98%,#d2c3ff,transparent 59%),linear-gradient(125deg,#98caff,#c5e6ff 46%,#ffc3da)}
  .stage[data-slide="1"]{background:linear-gradient(140deg,#a4e5cd,#d3efc7,#ffd5a0)}
  .stage[data-slide="2"]{background:linear-gradient(120deg,#ffccad,#ffe1eb,#c0b4ff)}
  .preview{background:white;margin:auto;max-width:890px;border-radius:22px 22px 0 0;box-shadow:0 10px 55px #24245322;overflow:hidden}
  .sample-title{justify-content:space-between;border-bottom:1px solid #eee;padding:1.05rem 5%;font-size:.88rem;color:#666}
  .sample-title b{color:#151515;font-size:1rem}
  .sample{padding:clamp(24px,3.5vw,52px) 8%;min-height:320px}
  .question{padding:13px 20px;background:#f3f4f5;border-radius:23px;width:fit-content;margin:0 0 2rem auto}
  .reply{display:flex;align-items:center;gap:.65rem;margin-bottom:.65rem;font-weight:600}
  .reply:before{content:"";width:29px;height:29px;border-radius:50%;background:radial-gradient(ellipse at 30% 15%,#cbfaff,transparent 57%),linear-gradient(150deg,#627eff,#fba7ff,#829eff);box-shadow:inset 0 0 5px white}
  .sample a{color:#ad4a0f;display:inline-block;margin-top:1rem;background:#fff2e8;border-radius:10px;padding:6px 12px;font-size:.9rem}
  .sample a:hover{text-decoration:underline}
  .line{padding:1rem 0;border-bottom:1px solid #eee;display:flex;gap:1.5rem}
  .line b{min-width:5em}
  .controls{justify-content:space-between;margin:20px 0;gap:.5rem}
  .controls button{border:1px solid #ddd;border-radius:50%;width:42px;height:42px;font-size:22px}
  #back{margin-left:auto}
  .features,.steps{display:grid;grid-template-columns:repeat(3,1fr);gap:2rem}
  .features button{text-align:left;padding:1.25rem 0 0;border-top:3px solid #eee;color:#666}
  .features button[aria-pressed=true]{border-color:#191919;color:#151515}
  .features strong,h3{display:block;font-weight:550;font-size:1.4rem;letter-spacing:-.04em;margin-bottom:.4rem}
  .features button:hover{border-color:#92aeff}
  .destination{font-weight:500;text-decoration:underline;text-underline-offset:5px}
  h2{font-weight:550;font-size:clamp(34px,4.2vw,66px);line-height:1.09;letter-spacing:-.06em;margin-bottom:2.6rem}
  #alur,#faq,.end{padding-top:clamp(85px,10vw,155px)}
  .steps article{padding-right:1rem}
  .steps p,details p{color:#555}
  .steps span{display:grid;place-items:center;background:#d7e8ff;border-radius:50%;width:48px;height:48px;margin-bottom:1.2rem;font-size:1.2rem}
  .steps article:nth-child(2) span{background:#ffdfb8}
  .steps article:last-child span{background:#f6d3f6}
  main #faq{max-width:820px}
  details{border-top:1px solid #ddd;padding:1.45rem 0}
  details:last-child{border-bottom:1px solid #ddd}
  summary{cursor:pointer;list-style:none;font-weight:500;font-size:1.16rem;display:flex;justify-content:space-between;gap:1rem}
  summary::-webkit-details-marker{display:none}
  summary:after{content:"+"}
  details[open] summary:after{content:"−"}
  details p{margin-top:.8rem}
  .end{text-align:center;padding-bottom:110px}
  footer{border-top:1px solid #eee;color:#606060;font-size:14px;padding-bottom:88px}
  .back-to-features{position:fixed;z-index:4;display:flex;align-items:center;gap:9px;
    right:max(18px,env(safe-area-inset-right));bottom:max(18px,env(safe-area-inset-bottom));
    padding:10px 16px;border:1px solid #ddd;border-radius:999px;
    background:white;color:#242424;box-shadow:0 5px 18px #17171719;font-size:14px;font-weight:500;
    visibility:hidden;opacity:0;transform:translateY(8px);pointer-events:none}
  .back-to-features.visible,.back-to-features:focus-visible{visibility:visible;opacity:1;transform:none;pointer-events:auto}
  .back-to-features:hover{background:#f4f5f8;color:#151515}
  .back-to-features span{font-size:18px;line-height:1}
  #menu{display:none}
  @media(min-width:801px) and (max-width:1050px){
    .hero p{max-width:52vw}
    .star{left:18%}
    .star.two{right:17%}
    nav{gap:1.2rem}
  }
  @media(max-width:800px){
    .bar{gap:12px;padding:12px 4vw}
    .bar .pill{margin-left:auto;font-size:14px}
    .brand{font-size:19px}
    .brand svg{width:29px}
    #menu{display:block;font-size:22px}
    nav{display:none;position:absolute;top:100%;left:0;right:0;padding:22px;background:white;box-shadow:0 16px 24px #0001}
    nav.open{display:grid;gap:18px}
    .features,.steps{grid-template-columns:1fr;gap:1.5rem}
    .features button{padding-top:.65rem}
    .features button[aria-pressed=false] span{display:none}
    .features strong{font-size:1.15rem}
    .hero{padding:88px 4vw 94px}
    h1{font-size:8.5vw}
    .hero p{margin:1.6rem auto 1.35rem;max-width:26em;font-size:16px}
    .swirl,.coins{top:3%;width:min(15%,74px)}
    .coins{right:9%}
    .flower,.trend{width:min(14%,65px);bottom:4%}
    .star{bottom:auto;top:10%;left:33%}
    .star.two{bottom:11%;right:34%}
    .actions{font-size:14px;gap:8px}
    .actions .pill{padding:.82em 1.1em}
    .stage{padding:22px 4% 0;border-radius:21px}
    .sample{padding:20px 6%;font-size:14px;min-height:315px}
    .sample-title{font-size:12px}
    .question{padding:10px 14px;margin-bottom:1.3rem}
    .line{gap:8px}
    .controls{font-size:14px}
    .steps span{margin-bottom:.5rem}
    footer{flex-direction:column;align-items:flex-start;justify-content:flex-start;gap:.3rem}
  }
  .samples{display:grid;touch-action:pan-y pinch-zoom}
  .samples .sample{grid-area:1/1}
  .samples .sample[hidden]{display:block;visibility:hidden}
  @media(prefers-reduced-motion:no-preference){
    .back-to-features{transition:opacity .2s ease,transform .24s ease,visibility .24s,background-color .2s ease}
    @view-transition{navigation:auto}
    @keyframes rise{from{opacity:0;transform:translateY(18px)}}
    @keyframes draw{from{stroke-dashoffset:1}}
    @keyframes drift{from{translate:0 -5px;rotate:-4deg}to{translate:0 6px;rotate:5deg}}
    @keyframes sparkle{from{scale:.8;rotate:-12deg}to{scale:1.08;rotate:12deg}}
    @keyframes enterSlide{from{opacity:0;transform:translateX(var(--shift))}}
    h1 b{display:inline-block;font-weight:inherit;animation:rise .62s cubic-bezier(.2,.75,.25,1) backwards}
    h1 path{stroke-dasharray:1;animation:draw .6s .46s ease-out backwards}
    .hero p,.actions{animation:rise .55s .36s backwards}
    .actions{animation-delay:.48s}
    .art{animation:drift 3.4s ease-in-out infinite alternate;transform:translateY(var(--offset,0px)) rotate(var(--tilt,0deg))}
    .swirl{--tilt:-16deg}
    .coins{--tilt:14deg}
    .trend{--tilt:-9deg}
    .two{--tilt:18deg}
    .trend,.coins{animation-delay:-2.7s}
    .flower{animation-duration:4.2s}
    .star{animation-name:sparkle;animation-duration:2.2s}
    .two{animation-delay:-1.5s}
    .reveal,nav.open,details[open] p{animation:rise .55s ease-out backwards}
    .stage.moving .sample:not([hidden]){animation:enterSlide .38s cubic-bezier(.2,.8,.25,1)}
    .pill,.controls button,.features button{transition:transform .22s,background .22s,border-color .25s}
    .pill:hover,.controls button:hover{transform:translateY(-2px)}
    .pill:active,.controls button:active{transform:scale(.96)}
    .controls button:hover{background:#f3f5ff}
  }
  @media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
</style>
</head>
<body>
<header><div class="bar">
  <a class="brand" href="/">@@LOGO@@FIN RAG</a>
  <nav id="nav"><a href="#fitur">Fitur</a><a href="#alur">Cara kerja</a><a href="/chat#view-brankas">Koleksi jurnal</a><a href="#faq">Tanya jawab</a></nav>
  <a class="pill" href="/chat">Buka FIN RAG</a>
  <button id="menu" aria-label="Menu navigasi" aria-expanded="false" aria-controls="nav">☰</button>
</div></header>
<main>
<section class="hero">
  <svg class="art swirl" viewBox="0 0 160 130" aria-hidden="true"><path d="M146 28C105 -2 16 14 15 48C14 82 139 95 139 48C139 13 13 45 14 83C15 116 131 119 138 79C144 40 20 90 32 108Q55 132 124 108" fill="none" stroke="#386eff" stroke-width="12" stroke-linecap="round"/></svg>
  <svg class="art coins" viewBox="0 0 130 134" aria-hidden="true">
    <g stroke="#211c16" stroke-width="3.4" stroke-linejoin="round">
      <path fill="#f59421" d="M17 75v27c4 28 105 29 106 1V75Z"/>
      <ellipse cx="70" cy="77" rx="53" ry="21" fill="#ffda53"/>
      <path d="M30 91v21m11-16v21m13-19v21m14-20v20m14-20v20m14-23v21m12-25v21" fill="none"/>
      <g transform="rotate(-33 58 48)"><ellipse cx="55" cy="49" rx="50" ry="42" fill="#f59d26"/>
      <ellipse cx="62" cy="46" rx="49" ry="42" fill="#ffdc59"/><ellipse cx="62" cy="46" rx="39" ry="32" stroke="#f4a026" fill="none"/></g>
    </g><text x="38" y="56" font-size="37" font-weight="700" transform="rotate(-26 60 46)">Rp</text></svg>
  <svg class="art flower" viewBox="0 0 140 140" aria-hidden="true"><path fill="#ff95c7" d="M70 40C49-18 110-7 94 44C138 8 159 66 106 68C167 91 109 127 91 93C99 156 38 140 58 97C10 143-11 91 35 79C-25 75 9 19 46 57C7 17 60-8 70 40"/><circle cx="71" cy="70" r="17" fill="#171717"/></svg>
  <svg class="art trend" viewBox="0 0 160 112" aria-hidden="true"><path d="M17 91L64 44L90 71L142 16" fill="none" stroke="#60d6a2" stroke-width="26" stroke-linejoin="round"/><path d="M10 93L63 41L91 69L146 10M109 10L146 8L143 44" fill="none" stroke="#161616" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></svg>
  <svg class="art star" viewBox="0 0 48 48" aria-hidden="true"><path id="spark" d="M24 0Q25 23 48 23Q27 25 23 48Q22 26 0 23Q22 21 24 0"/></svg>
  <svg class="art star two" viewBox="0 0 48 48" aria-hidden="true"><use href="#spark"/></svg>
  <h1><b>Tanya</b> <b style="animation-delay:.07s">jurnal</b> <b style="animation-delay:.14s">finansial.</b><br><b style="animation-delay:.21s">Temukan</b> <b style="animation-delay:.28s"><span>buktinya.<svg viewBox="0 0 360 34" aria-hidden="true"><path pathLength="1" d="M6 25Q142 -6 352 15Q218 8 48 30" stroke="#416eff" stroke-width="7" fill="none" stroke-linecap="round"/></svg></span></b></h1>
  <p>Telusuri @@COUNT@@ jurnal, ajukan pertanyaan, lalu periksa jawaban AI langsung di halaman PDF yang dirujuk.</p>
  <div class="actions"><a class="pill" href="/chat">Mulai riset <span aria-hidden="true">↗</span></a><a class="pill light" href="#fitur">Lihat contoh ↓</a></div>
</section>
<section id="fitur" aria-label="Pratinjau fitur" tabindex="-1">
  <div class="stage" data-slide="0" aria-live="polite">
    <div class="preview">
      <div class="sample-title"><b>FIN RAG</b><span id="caption">Contoh jawaban</span></div>
      <div class="samples">
      <div class="sample">
        <p class="question">Bagaimana sentimen publik terhadap Rupiah Digital?</p>
        <div class="reply">FIN RAG</div>
        <p>Dalam penelitian yang menggunakan IndoBERT, <b>sentimen netral paling banyak ditemukan</b> (61,01%). Sentimen negatif mencapai 29,11% dan sentimen positif 9,87%.</p>
        <a href="/fin-rag/pdf/DOC_07#page=1" target="_blank" rel="noopener">DOC_07 · Halaman 1 ↗</a>
      </div>
      <div class="sample" hidden>
        <p class="question">Bagaimana peneliti mengelompokkan ulasan BCA Mobile?</p>
        <div class="reply">FIN RAG</div>
        <p>Setelah mengolah teks ulasan, peneliti menggunakan <b>BM25</b> untuk memberi bobot pada kata. Kemudian <b>Improved K-Nearest Neighbor</b> mengelompokkan ulasan menjadi positif atau negatif.</p>
        <a href="/fin-rag/pdf/DOC_01#page=1" target="_blank" rel="noopener">Buka abstrak penelitian · Halaman 1 ↗</a>
      </div>
      <div class="sample" hidden>
        <div class="reply">Lab IR</div>
        <p>Bandingkan cara tiga metode mencari jurnal tentang “sentimen Rupiah Digital”.</p>
        <div class="line"><b>BM25</b><span>Menilai kecocokan kata dengan memperhitungkan panjang dokumen.</span></div>
        <div class="line"><b>FAISS</b><span>Mencari dokumen yang dekat secara makna melalui vektor teks.</span></div>
        <div class="line"><b>TF-IDF</b><span>Membandingkan kemiripan berdasarkan bobot kata.</span></div>
      </div>
      </div>
    </div>
  </div>
  <div class="controls">
    <a class="destination" id="destination" href="/chat#contoh-cbdc">Coba pertanyaan ini ↗</a>
    <button id="back" aria-label="Contoh sebelumnya">←</button>
    <button id="next" aria-label="Contoh berikutnya">→</button>
  </div>
  <div class="features">
    <button aria-pressed="true"><strong>Tanya AI</strong><span>Pilih jurnal yang ingin kamu bahas dan ajukan pertanyaan dengan bahasamu sendiri.</span></button>
    <button aria-pressed="false"><strong>Periksa sumber</strong><span>Baca cuplikan pendukung dan buka halaman PDF untuk memeriksa konteks jawaban.</span></button>
    <button aria-pressed="false"><strong>Bandingkan pencarian</strong><span>Lihat peringkat jurnal dari tiga metode pencarian untuk pertanyaan yang sama.</span></button>
  </div>
</section>
<section id="alur">
  <h2>Dari pertanyaan ke sumber.</h2>
  <div class="steps">
    <article><span>1</span><h3>Pilih bahan bacaan</h3><p>Buka daftar jurnal dan centang sumber yang kamu perlukan. Kamu bisa fokus pada satu studi atau menelusuri seluruh koleksi.</p></article>
    <article><span>2</span><h3>Temukan cuplikan</h3><p>FIN RAG membagi teks PDF per halaman. BM25 mengurutkan cuplikan yang cocok dengan kata-kata dalam pertanyaanmu.</p></article>
    <article><span>3</span><h3>Periksa jawabannya</h3><p>AI menyusun jawaban dari cuplikan terpilih. Klik rujukan di setiap paragraf untuk membaca langsung halaman jurnalnya.</p></article>
  </div>
</section>
<section id="faq">
  <h2>Pertanyaan umum</h2>
  <details><summary>Apa saja yang bisa saya tanyakan?</summary><p>Kamu bisa menanyakan metode penelitian, hasil pengujian, atau temuan dalam koleksi jurnal. Topiknya mencakup perbankan, Rupiah Digital, pasar modal, perpajakan, dan pencarian informasi.</p></details>
  <details><summary>Apakah jawaban AI selalu benar?</summary><p>AI bisa keliru menafsirkan teks. FIN RAG memeriksa ID rujukan dan angka dalam jawaban, tetapi kamu tetap perlu mencocokkan kesimpulan dengan PDF. Jika bukti terbatas, coba perjelas pertanyaan atau ganti pilihan jurnal.</p></details>
  <details><summary>Apakah saya bisa memakai model lokal?</summary><p>Ya. Jalankan Ollama dan pilih penyedia lokal saat memulai server FIN RAG. Model bawaan untuk mode ini adalah Qwen2.5 3B. Jika kamu memilih Gemini, pertanyaan dan cuplikan akan dikirim ke layanan Gemini.</p></details>
  <details><summary>Di mana riwayat chat tersimpan?</summary><p>Riwayat disimpan di browser pada perangkat ini. Buka Riwayat chat di sidebar untuk melanjutkan percakapan atau menghapusnya. Menghapus data situs juga menghapus riwayat.</p></details>
</section>
<section class="end"><h2>Mulai dari satu pertanyaan.</h2><a class="pill" href="/chat">Buka FIN RAG ↗</a></section>
</main>
<footer><b>FIN RAG</b><span>Proyek UAS STKI · Universitas Dian Nuswantoro</span></footer>
<a class="back-to-features" href="#fitur"><span aria-hidden="true">↑</span>Kembali ke fitur</a>
<script>
  const menu=document.querySelector('#menu'), nav=document.querySelector('#nav');
  function toggleMenu(open){
    nav.classList.toggle('open',open);
    menu.setAttribute('aria-expanded',String(open));
  }
  menu.onclick=()=>toggleMenu(!nav.classList.contains('open'));
  nav.onclick=()=>toggleMenu(false);
  document.addEventListener('keydown',e=>{if(e.key==='Escape')toggleMenu(false)});
  const slides=document.querySelectorAll('.sample'), buttons=document.querySelectorAll('.features button');
  const links=['/chat#contoh-cbdc','/chat#contoh-bca','/chat#view-komparasi'];
  const stage=document.querySelector('.stage');
  const motion=matchMedia('(prefers-reduced-motion: no-preference)');
  const art=document.querySelectorAll('.art');
  const hero=document.querySelector('.hero');
  let scrollFrame=0;
  function parallax(){
    if(!motion.matches || scrollFrame)return;
    scrollFrame=requestAnimationFrame(()=>{
      scrollFrame=0;
      const distance=Math.min(scrollY,hero.offsetHeight);
      art.forEach((el,i)=>el.style.setProperty('--offset',distance*(i%2?-.06:-.11)+'px'));
    });
  }
  addEventListener('scroll',parallax,{passive:true});
  motion.addEventListener('change',parallax);
  parallax();
  const reveal=new IntersectionObserver(entries=>{
    for(const entry of entries){
      if(!entry.isIntersecting)continue;
      entry.target.classList.add('reveal');
      reveal.unobserve(entry.target);
    }
  },{rootMargin:'0px 0px -5% 0px'});
  document.querySelectorAll('.stage,.features,#alur h2,.steps article,#faq,.end').forEach(el=>reveal.observe(el));
  const featuresSection=document.querySelector('#fitur');
  const backToFeatures=document.querySelector('.back-to-features');
  const backObserver=new IntersectionObserver(([entry])=>{
    backToFeatures.classList.toggle('visible',entry.boundingClientRect.bottom<=entry.rootBounds.top);
  });
  backObserver.observe(featuresSection);
  backToFeatures.addEventListener('click',()=>featuresSection.focus({preventScroll:true}));
  let start;
  stage.addEventListener('touchstart',e=>{start=e.touches.length===1?e.touches[0]:null},{passive:true});
  stage.addEventListener('touchend',e=>{
    if(!start)return;
    const dx=e.changedTouches[0].clientX-start.clientX;
    const dy=e.changedTouches[0].clientY-start.clientY;
    if(Math.abs(dx)>Math.max(45,Math.abs(dy)*1.5))show(current+(dx<0?1:-1));
    start=null;
  });
  let current=0;
  function show(index){
    stage.style.setProperty('--shift',index>current?'12%':'-12%');
    stage.classList.add('moving');
    current=(index+slides.length)%slides.length;
    slides.forEach((slide,i)=>{
      slide.hidden=i!==current;
      buttons[i].setAttribute('aria-pressed',String(i===current));
    });
    document.querySelector('.stage').dataset.slide=current;
    document.querySelector('#caption').textContent=['Contoh jawaban','Contoh sitasi','Metode pencarian'][current];
    const link=document.querySelector('#destination');
    link.href=links[current];
    link.textContent=current===2?'Buka Lab IR ↗':'Coba pertanyaan ini ↗';
  }
  buttons.forEach((button,i)=>button.onclick=()=>show(i));
  document.querySelector('#back').onclick=()=>show(current-1);
  document.querySelector('#next').onclick=()=>show(current+1);
</script>
</body>
</html>""".replace("@@LOGO@@", FIN_RAG_LOGO)


HTML_PAGE = """<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>FIN-CRAG | Financial Literature Retrieval Engine</title>
  <style>
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
    :root {
      font-size:clamp(13px,.82645vw,17px); --bg:#f5f6f7; --surface:white; --surface-2:#f8f8f8; --surface-3:#eee;
      --border:#00000010; --text-1:#090c13; --text-2:#5e5f62; --text-3:#727275; --accent:#bd500e;
      --accent-bg:#fff2e8; --red:#d74939; --orange:#ed7023; --green:#39b984; --green-bg:#38ba811a; --orange-bg:#ed70231a;
      --shadow-sm:0 2px 9px #00000009; --shadow-md:0 4px 18px #0000000d;
    }
    :root.dark { color-scheme:dark; --bg:#151619; --surface:#1d1e22; --surface-2:#28292d; --surface-3:#35363b;
      --border:#ffffff1c; --text-1:#fff; --text-2:#d2d3d6; --text-3:#bdbec1; --accent:#ffa468; --accent-bg:#472818 }
    body {background:var(--bg);color:var(--text-1);font:1rem/1.4 "Avenir Next","Century Gothic",system-ui,sans-serif;letter-spacing:-.025em}
    button,input,textarea,select {font:inherit;letter-spacing:inherit;color:inherit;border:0;background:none;min-width:0}
    button,select,summary {cursor:pointer}
    button:disabled {opacity:.55;cursor:default}
    button:hover:not(:disabled),summary:hover {color:var(--accent)}
    button,.row,.nav-title,header,form {display:flex;align-items:center;gap:.65rem}
    .ico {width:1.18em;height:1.18em;flex:none;stroke:currentColor;stroke-width:1.8;fill:none;stroke-linecap:round;stroke-linejoin:round}
    .round,.pill-btn,.circle {border:1px solid var(--border);border-radius:3rem;justify-content:center;background:var(--surface);box-shadow:var(--shadow-sm)}
    .round,.circle {width:3.1rem;height:3.1rem;flex:none;display:grid;place-items:center;font-size:1.12rem;background:var(--surface-2)}
    .pill-btn {padding:.65rem 1.25rem;font-weight:500}
    #app-shell {height:100dvh;display:flex;padding:1.55rem 1.55rem .8rem .6rem;overflow:hidden}
    nav {--nav-size:clamp(220px,16.25vw,345px);width:var(--nav-size);flex:none;overflow:auto;display:flex;flex-direction:column;scrollbar-width:thin;color:var(--text-2)}
    .brand,header {height:5.25rem;flex:none;border-bottom:1px solid var(--border);color:var(--text-1)}
    .brand {padding:0 1.8rem;font-size:1.32rem;font-weight:600}
    .brand a {color:inherit;text-decoration:none}
    .brand > svg {width:2.9rem;height:2.9rem;flex:none;color:var(--orange)}
    .push {margin-left:auto}
    nav section {padding:.85rem 1.85rem 1.4rem;border-bottom:1px solid var(--border)}
    nav section:first-of-type {padding-top:1.7rem}
    nav section button,nav summary,.nav-title {width:100%;height:2.8rem;padding:0 1rem;text-align:left}
    nav summary,.nav-title {padding:0 .2rem;line-height:2.8rem}
    nav summary::marker {font-size:.8em}
    .research {padding:.65rem 1.1rem}
    .research summary {display:flex;align-items:center;gap:.65rem;padding:0 .7rem;list-style:none;
      font-size:.85rem;font-weight:600;color:var(--text-3)}
    .research summary::-webkit-details-marker {display:none}
    .research summary::before {content:"";width:.4rem;height:.4rem;border:solid currentColor;
      border-width:0 1px 1px 0;transform:rotate(-45deg)}
    .research details[open] summary::before {transform:rotate(45deg) translateY(-2px)}
    .research > button,.side-list > div {border-radius:.7rem}
    .research > button:hover,.side-list > div:hover,.side-list > div:has([aria-current]) {
      background:var(--surface-3);color:var(--text-1)}
    .side-list {font-size:.95rem;padding-inline:.1rem;scrollbar-width:thin}
    #chatList {max-height:15rem;overflow:auto}
    #chatList:not(:has(div)) {padding:.2rem .7rem .6rem;font-size:.88rem;color:var(--text-3)}
    .side-list > div {display:flex;align-items:center}
    .side-list button {height:2.5rem;padding:0}
    .side-list button:first-child {display:block;flex:1;white-space:nowrap;text-overflow:ellipsis;overflow:hidden;padding-left:.7rem}
    .side-list button:last-child {width:2.25rem;justify-content:center}
    @media(hover:hover) {
      #chatList > div:not(:hover):not(:focus-within) button:last-child {opacity:0}
    }
    nav .active {background:var(--surface);border-radius:2rem;box-shadow:var(--shadow-sm);color:var(--text-1);font-weight:600}
    nav [data-view="view-fin-rag"] {height:3.25rem;justify-content:center;margin-bottom:.6rem;border:1px solid var(--border)}
    nav .ico {opacity:.85;stroke-width:2.2}
    .resources {margin:auto 1rem 0;padding:.5rem .35rem;background:var(--surface);border-radius:1.3rem;border:1px solid var(--border);box-shadow:var(--shadow-md);color:var(--text-1)}
    .foot {justify-content:space-around;padding:.8rem}
    .main-content {flex:1;min-width:0;display:flex;flex-direction:column;background:var(--surface);border-radius:1.6rem;overflow:hidden}
    header {padding:0 1.3rem;gap:1.2rem}
    .crumb {color:var(--text-3)}
    form {margin-left:auto;width:19.4rem;border:1px solid var(--border);padding:.7rem 1rem;border-radius:3rem;gap:.3rem;box-shadow:inset 0 0 2px var(--border);color:var(--text-2)}
    form input {flex:1;outline:none}
    form:focus-within {border-color:var(--orange)}
    kbd {background:var(--surface-2);font:.9rem system-ui;padding:0 .25rem;border-radius:.3rem}
    .themes {
      --theme-button-size:2.35rem;
      --theme-gap:.1rem;
      --theme-padding:.15rem;
      position:relative;isolation:isolate;flex:none;
      padding:var(--theme-padding);gap:var(--theme-gap);
      background:var(--surface-2);border-radius:2rem;
    }
    .themes::before {
      content:"";position:absolute;z-index:-1;pointer-events:none;
      top:var(--theme-padding);left:var(--theme-padding);
      width:var(--theme-button-size);height:var(--theme-button-size);
      border-radius:50%;background:var(--surface);box-shadow:0 1px 5px #0002;
      transform:translateX(calc(var(--theme-button-size) + var(--theme-gap)));
    }
    :root.dark .themes::before {transform:translateX(0)}
    header .round {width:2.35rem;height:2.35rem;justify-content:center}
    .themes button {
      width:var(--theme-button-size);height:var(--theme-button-size);
      justify-content:center;border-radius:50%;color:var(--text-2);
    }
    .themes button[aria-pressed=true],.themes button:hover {color:var(--text-1)}
    .themes button .ico {transform:scale(.92);transform-origin:center}
    .themes button[aria-pressed=true] .ico {transform:rotate(13deg) scale(1.06)}
    #night[aria-pressed=true] .ico {transform:rotate(-12deg) scale(1.06)}
    .themes button:focus-visible {outline:2px solid var(--accent);outline-offset:1px}
    .avatar {background:linear-gradient(140deg,#f7d8b9,#bb8d77);color:#311f16;font-size:.87rem;font-weight:600}
    main,.view {display:flex;flex:1;min-height:0;flex-direction:column}
    .view:not(.active),[hidden],.mobile,#shade {display:none!important}
    #view-fin-rag {overflow:auto;display:block}
    .intro {padding:1.5rem 1.15rem 0 1.55rem;justify-content:space-between}
    h1,h2 {font-weight:500;letter-spacing:-.045em}
    h1 {font-size:2.18rem}
    h1 span,.intro p {color:var(--text-3)}
    .intro p {margin-top:.38rem}
    #newChat {background:linear-gradient(#352a24,#190f0c);color:white;font-size:1.12rem;padding:.6rem 1.3rem}
    .workspace {width:86.2%;margin:0 auto;padding-bottom:1.5rem}
    #ragHomeHero {text-align:center;padding:3.15rem 0}
    .orb {
      width:min(17.45rem,22vh);aspect-ratio:1;margin:auto;border-radius:50%;position:relative;
      background:radial-gradient(circle at 42% 35%,#cac7ff,#797bee 47%,#7260d6 70%,#f5cdff);
      box-shadow:0 0 9px #bdaaff88,0 0 22px #778eff36;
      overflow:hidden;isolation:isolate;
    }
    .orb canvas,.orb:after {position:absolute;inset:0;width:100%;height:100%;border-radius:50%}
    .orb:after {content:"";background:radial-gradient(ellipse at 35% 12%,#ffffffa8,transparent 33%),
      radial-gradient(circle,transparent 47%,#ffdfff52 65%,white 73%);
      box-shadow:inset 0 0 3px 1px #fff,inset 0 -5px 9px #c1eaff99}
    .orb.listening {box-shadow:0 0 13px #88dfffbb,0 0 28px #aa78ff88}
    h2 {margin-top:1.5rem;font-size:clamp(2.6rem,3.55vw,4.4rem);line-height:1.16}
    h2 span {color:#969799}
    .composer {background:var(--surface-2);border:1px solid var(--border);padding:.5rem .5rem 0;border-radius:3.4rem}
    .entry {border:1px solid transparent;background:linear-gradient(var(--surface),var(--surface)) padding-box,linear-gradient(95deg,#df660f,#ef772638) border-box;
      padding:1.85rem;border-radius:2.85rem;box-shadow:0 0 1rem #59310c16;display:flex;gap:1.2rem;align-items:flex-start;font-size:1.27rem}
    .entry .ico {color:#303198;margin-top:.14rem}
    .entry:focus-within {border-color:var(--orange)}
    textarea {flex:1;resize:none;outline:none;height:min(11.15rem,14vh)}
    .tools {min-height:5.6rem;padding:.8rem 2.2rem;flex-wrap:wrap;font-size:.93rem}
    .tools .tool,.tools select,.tools label {padding:.28rem .65rem;background:var(--surface);border:1px solid var(--border);border-radius:2rem}
    .tools .round {margin-left:.6rem}
    #ragSubmit,#mic.listening {background:var(--orange);color:white}
    #ragStatus {font-size:.92rem;color:var(--text-2);text-align:center;padding:.55rem}
    #ragStatus:empty {display:none}
    .online-note {margin:.55rem 0 0;text-align:center;color:var(--text-2);font-size:.86rem}
    .online-note:empty {display:none}
    .cloud-account {padding:.5rem .9rem;border:1px solid var(--border);border-radius:2rem;flex:none}
    #cloudCredentials label {display:grid;gap:.25rem;margin-bottom:.85rem}
    #cloudCredentials input {padding:.6rem;border:1px solid var(--border);border-radius:.55rem}
    .gallery-head {justify-content:space-between;margin:4rem 0 1.2rem}
    .tabs {border-radius:3rem;border:1px solid var(--border);padding:.28rem;background:var(--surface-2);color:var(--text-2)}
    .tabs button {padding:.5rem .95rem;border-radius:2rem}
    .tabs .active {color:var(--text-1);box-shadow:var(--shadow-sm);background:var(--surface)}
    #cards {display:grid;grid-template-columns:repeat(4,1fr);gap:1.1rem}
    .card {display:flex;flex-direction:column;align-items:start;border-radius:1.7rem;padding:1.1rem;background:var(--surface-2);border:1px solid var(--border);min-height:14.6rem}
    .example {flex:1;flex-direction:column;align-items:start;text-align:left;width:100%;font-weight:500}
    .example b {font-weight:500}
    .example span:last-child {font-size:.91rem;color:var(--text-2);font-weight:400;line-height:1.55}
    .circle {margin-bottom:.7rem;border:none;background:var(--surface)}
    .card .row {margin-top:1rem;color:var(--text-2);font-size:.9rem}
    .saved {color:var(--orange)}
    .saved svg {fill:currentColor}
    dialog {margin:auto;border:1px solid var(--border);border-radius:1.6rem;background:var(--surface);color:inherit;width:min(92vw,38rem);max-height:82dvh;padding:1.5rem}
    dialog::backdrop {background:#12131d4d;backdrop-filter:blur(3px)}
    dialog h3 {margin-bottom:1rem}
    dialog p {margin:.85rem 0}
    dialog button {padding:.5rem}
    dialog input[type=search],#cardSearch {width:100%;padding:.7rem;border:1px solid var(--border);border-radius:.8rem;margin-bottom:.8rem}
    input {accent-color:var(--orange)}
    #view-fin-rag.chat {display:flex}
    .chat .workspace {display:flex;flex-direction:column;flex:1;min-height:0;padding-top:1rem}
    .chat #gallery,.chat .intro p {display:none}
    .chat textarea {height:3.5rem}
    .chat .entry {padding:1rem 1.5rem;border-radius:2rem}
    .chat .tools {min-height:4rem}
    .chat .composer {border-radius:2.4rem}
    .rag-bubble {overflow-wrap:anywhere}
    #ragChatWrap { display: flex; flex: 1; min-height: 0; border-radius: 22px; margin-top: 5px; overflow: hidden; }
    #ragChatWrap[hidden], #ragHomeHero[hidden] { display: none; }
    .rag-main { display:flex; flex-direction:column; gap:10px; overflow-y:auto; min-height:0; width: 100%; padding: 16px; }
    .rag-history { display:flex; flex-direction:column; gap:10px; }
    .rag-bubble { border-radius:12px; padding:12px 14px; font-size:13px; line-height:1.6; }
    .rag-bubble.user-q { background:var(--surface-2); border:1px solid var(--border); color:var(--text-2); font-style:italic; }
    .rag-bubble.answer { background:var(--surface); border:1px solid var(--border); color:var(--text-1); box-shadow:var(--shadow-sm); }
    .bubble-label { font-size:10px; font-weight:700; text-transform:uppercase; letter-spacing:0.08em; color:var(--text-3); margin-bottom:6px; display:flex; align-items:center; gap:5px; }
    .dot-accent { width:5px; height:5px; border-radius:50%; background:var(--text-3); display:inline-block; }
    .dot-green  { width:5px; height:5px; border-radius:50%; background:var(--green); display:inline-block; }
    .rag-history .answer {padding:1.3rem 1.55rem;line-height:1.75}
    .answer h3 {font-size:1.1rem;line-height:1.4;margin:1.25rem 0 .4rem;font-weight:600}
    .answer h3:first-of-type {margin-top:.7rem}
    .rag-answer-text {white-space:pre-wrap;margin:.4rem 0 .9rem;max-width:86ch}
    .answer .rag-cite-link {display:inline-block;margin-left:.4rem;padding:.05rem .45rem;
      border:none;border-radius:.45rem;background:var(--accent-bg);font-size:.83rem}
    .answer .rag-cite-link:hover {text-decoration:underline}
    .answer .rag-passages summary {list-style:disclosure-closed;font-size:.95rem}
    .answer details[open] > summary {list-style:disclosure-open}
    .answer .rag-passage-item > p {font-size:.95rem;max-height:16rem}
    @media(max-width:650px){.rag-history .answer {padding:1rem}}
    .rag-cite-link { font-size:11px; color:var(--accent); text-decoration:none; border-bottom:1px dashed rgba(0,102,255,0.4); margin-left:2px; }
    .rag-passages { margin-top:8px; border-radius:10px; border:1px solid var(--border); overflow:hidden; }
    .rag-passages > summary { padding:6px 12px; cursor:pointer; font-size:12px; font-weight:600; color:var(--text-2); background:var(--surface-2); list-style:none; }
    .rag-passages > summary::-webkit-details-marker { display:none; }
    .rag-passage-item { border-top:1px solid var(--border); padding:7px 12px; background:var(--surface); }
    .rag-passage-item > summary { font-size:11px; font-weight:600; color:var(--text-2); cursor:pointer; list-style:none; }
    .rag-passage-item > summary::-webkit-details-marker { display:none; }
    .rag-passage-item > p { margin:5px 0; font-size:12px; color:var(--text-3); white-space:pre-wrap; max-height:120px; overflow-y:auto; }
    .rag-sources-row { display:flex; gap:5px; flex-wrap:wrap; margin-top:8px; }
    .rag-src-chip { font-size:10px; font-weight:600; background:var(--surface-2); border:1px solid var(--border); color:var(--text-2); padding:2px 7px; border-radius:4px; }

    /* ============ MEJA ANALIS ============ */
    .view-pad { padding:24px; overflow-y:auto; flex:1; }
    .page-h1 { font-size:20px; font-weight:700; color:var(--text-1); letter-spacing:-0.02em; margin-bottom:4px; }
    .page-sub { font-size:13px; color:var(--text-3); margin-bottom:20px; }
    .stats-row { display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-bottom:20px; }
    .stat-card { background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:14px 16px; box-shadow:var(--shadow-sm); position:relative; overflow:hidden; }
    .stat-card::before { content:''; position:absolute; top:0; left:0; right:0; height:2px; }
    .stat-card.c-blue::before   { background:linear-gradient(90deg,var(--accent),transparent); }
    .stat-card.c-green::before  { background:linear-gradient(90deg,var(--green),transparent); }
    .stat-card.c-orange::before { background:linear-gradient(90deg,var(--orange),transparent); }
    .stat-card.c-purple::before { background:linear-gradient(90deg,#7c3aed,transparent); }
    .stat-label { font-size:10px; font-weight:700; text-transform:uppercase; letter-spacing:0.08em; color:var(--text-3); margin-bottom:5px; }
    .stat-value { font-size:22px; font-weight:700; color:var(--text-1); line-height:1; margin-bottom:2px; }
    .stat-sub { font-size:11px; color:var(--text-3); }
    .search-bar-wrap { display:flex; gap:8px; margin-bottom:14px; }
    .search-input { flex:1; background:var(--surface); border:1px solid var(--border); border-radius:10px; padding:10px 14px; font-size:14px; color:var(--text-1); box-shadow:var(--shadow-sm); transition:border-color 0.15s; }
    .search-input::placeholder { color:var(--text-3); }
    .search-input:focus { border-color:rgba(0,102,255,0.3); }
    .btn-primary { background:var(--accent); color:#fff; border-radius:9px; padding:10px 20px; font-size:13px; font-weight:600; transition:opacity 0.15s; box-shadow:var(--shadow-sm); }
    .btn-primary:hover { opacity:0.85; }
    .btn-secondary { background:var(--surface); color:var(--text-2); border:1px solid var(--border); border-radius:9px; padding:10px 14px; font-size:13px; font-weight:500; transition:background 0.1s; }
    .btn-secondary:hover { background:var(--surface-2); }
    .mode-pills { display:flex; gap:6px; margin-bottom:14px; flex-wrap:wrap; }
    .mode-pill { padding:5px 14px; border-radius:20px; font-size:12px; font-weight:500; cursor:pointer; border:1px solid var(--border); background:var(--surface); color:var(--text-2); transition:all 0.12s; }
    .mode-pill:hover { border-color:rgba(0,102,255,0.3); color:var(--accent); }
    .mode-pill.active { background:var(--accent-bg); border-color:rgba(0,102,255,0.3); color:var(--accent); font-weight:600; }
    .result-item { background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:13px 15px; margin-bottom:9px; box-shadow:var(--shadow-sm); transition:box-shadow 0.15s; }
    .result-item:hover { box-shadow:var(--shadow-md); }
    .result-header { display:flex; align-items:flex-start; justify-content:space-between; gap:8px; margin-bottom:5px; }
    .result-title { font-size:13px; font-weight:600; color:var(--text-1); line-height:1.4; }
    .result-meta { font-size:11px; color:var(--text-3); margin-bottom:5px; }
    .result-snippet { font-size:12px; color:var(--text-2); line-height:1.6; }
    .result-snippet mark { background:rgba(0,102,255,0.1); color:var(--accent); border-radius:3px; padding:0 2px; }
    .pill { display:inline-flex; align-items:center; padding:2px 7px; border-radius:20px; font-size:10px; font-weight:600; }
    .pill.score { background:var(--accent-bg); color:var(--accent); border:1px solid rgba(0,102,255,0.2); }
    .pill.rank { background:var(--surface-2); color:var(--text-3); border:1px solid var(--border); }
    .doc-id-badge { font-size:10px; font-weight:700; background:var(--accent-bg); color:var(--accent); padding:2px 7px; border-radius:4px; }
    .btn-link { font-size:11px; font-weight:600; color:var(--accent); background:var(--accent-bg); border:1px solid rgba(0,102,255,0.2); padding:3px 10px; border-radius:6px; cursor:pointer; transition:background 0.1s; }
    .btn-link:hover { background:rgba(0,102,255,0.14); }

    /* ============ COMPARE ============ */
    .compare-wrap { display:flex; flex-direction:column; flex:1; min-height:0; padding:24px; overflow:hidden; }
    .compare-search { display:flex; gap:8px; margin-bottom:16px; flex-shrink:0; }
    .compare-grid { display:grid; grid-template-columns:repeat(3,1fr); gap:14px; flex:1; min-height:0; overflow:hidden; }
    .compare-col { background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:14px; overflow-y:auto; box-shadow:var(--shadow-sm); }
    .compare-col-hdr { display:flex; align-items:center; gap:8px; margin-bottom:12px; padding-bottom:8px; border-bottom:1px solid var(--border); }
    .compare-col-icon { width:26px; height:26px; border-radius:7px; display:flex; align-items:center; justify-content:center; }
    .compare-col-hdr h3 { font-size:12px; font-weight:700; color:var(--text-1); }
    .compare-col-hdr span { font-size:10px; color:var(--text-3); }

    /* ============ BRANKAS ============ */
    .brankas-wrap { flex:1; padding:24px; overflow:hidden; display:flex; flex-direction:column; }
    .corpus-wrap { background:var(--surface); border:1px solid var(--border); border-radius:14px; overflow:hidden; box-shadow:var(--shadow-sm); flex:1; overflow-y:auto; }
    .corpus-table { width:100%; border-collapse:collapse; font-size:12px; }
    .corpus-table thead { background:var(--surface-2); position:sticky; top:0; }
    .corpus-table th { padding:9px 12px; text-align:left; font-size:10px; font-weight:700; text-transform:uppercase; letter-spacing:0.06em; color:var(--text-3); border-bottom:1px solid var(--border); white-space:nowrap; }
    .corpus-table td { padding:9px 12px; border-bottom:1px solid rgba(0,0,0,0.04); color:var(--text-2); vertical-align:middle; }
    .corpus-table tr:last-child td { border-bottom:none; }
    .corpus-table tr:hover td { background:var(--surface-2); }

    /* ============ VALIDATOR ============ */
    .validator-wrap { flex:1; padding:24px; overflow-y:auto; }
    .validator-grid { display:grid; grid-template-columns:repeat(3,1fr); gap:14px; }
    .validator-panel { background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:14px; box-shadow:var(--shadow-sm); }
    .vp-label { font-size:10px; font-weight:700; text-transform:uppercase; letter-spacing:0.06em; color:var(--text-3); margin-bottom:8px; }
    .validator-panel pre { font-size:11px; color:var(--text-2); white-space:pre-wrap; line-height:1.6; }

    /* ============ SPINNER ============ */
    .spinner { display:inline-block; width:12px; height:12px; border:2px solid var(--border); border-top-color:var(--accent); border-radius:50%; animation:spin 0.7s linear infinite; }
    @keyframes spin { to { transform:rotate(360deg); } }

    .rag-history .rag-bubble {font-size:1rem}
    .rag-history .user-q {align-self:end;max-width:90%}
    @media(min-width:901px) {
      body.collapsed nav {margin-left:calc(-1 * var(--nav-size));visibility:hidden;opacity:0}
      body.collapsed #menu {display:flex!important}
    }
    @media(max-width:1100px) {
      .workspace {width:93%}
      header {gap:.65rem}
      form {width:15rem}
      .tools {padding:1rem}
    }
    @media(max-width:900px) {
      #app-shell {padding:0}
      .main-content {border-radius:0}
      nav {position:fixed;inset:0 auto 0 0;background:var(--bg);width:min(84vw,295px);z-index:3;visibility:hidden;transform:translateX(-100%)}
      body.open nav {visibility:visible;transform:translateX(0)}
      body.open #shade {display:block!important;position:fixed;inset:0;background:#14162155;z-index:2;width:100%}
      #menu {display:flex!important}
      .stats-row {grid-template-columns:repeat(2,1fr)}
      .validator-grid,.compare-grid {grid-template-columns:1fr;overflow:auto;height:100%}
      .compare-col {overflow:visible}
    }
    /* Beranda laptop: kartu dan kolom pertanyaan mendapat ruang lebih dulu. */
    @media(min-width:800px) {
      #view-fin-rag:not(.chat) {display:flex}
      .intro {flex:none;padding-top:clamp(.6rem,1.4dvh,1.5rem)}
      #view-fin-rag:not(.chat) .workspace {
        flex:1;display:flex;flex-direction:column;padding-bottom:clamp(.7rem,1.6dvh,1.5rem);
      }
      #ragHomeHero {
        display:flex;flex-direction:column;align-items:center;justify-content:center;
        flex:1 1 0;min-height:7rem;padding:.55rem 0;gap:clamp(.45rem,1.25dvh,1.5rem);
      }
      .orb {margin:0;width:auto;height:min(17.45rem,16dvh);min-height:2.5rem}
      h2 {flex:none;margin:0;font-size:min(3.55vw,4.9dvh,4.4rem)}
      #view-fin-rag:not(.chat) .composer {border-radius:2.6rem}
      .entry {padding:clamp(.8rem,1.65dvh,1.85rem) 1.55rem;border-radius:2.15rem;font-size:1.15rem}
      textarea {height:clamp(3.2rem,8dvh,11.15rem)}
      .tools {min-height:clamp(3.9rem,6.4dvh,5.6rem);padding:.4rem 1.45rem}
      .gallery-head {margin:clamp(.65rem,2dvh,2.5rem) 0 .8rem}
      #cards {grid-template-columns:repeat(4,minmax(0,1fr));gap:.9rem}
      .card {min-height:clamp(11rem,20dvh,14.6rem);padding:clamp(.7rem,1.4dvh,1.1rem);overflow-wrap:anywhere}
      .example {gap:.45rem}
      .example span:last-child {line-height:1.38}
      .circle {width:2.45rem;height:2.45rem;margin-bottom:.1rem}
      .card .row {margin-top:.6rem}
    }
    @media(min-width:800px) and (max-height:760px) {
      #app-shell {padding-block:.5rem}
      .brand,header {height:4.25rem}
      h1 {font-size:1.75rem}
      .intro p {margin-top:.1rem}
      .gallery-head {margin:.65rem 0}
      .example {display:grid;grid-template-columns:auto 1fr;align-content:start;align-items:center}
      .example span:last-child {grid-column:1/-1}
      .circle {width:2rem;height:2rem}
      .card {min-height:9rem}
    }
    @media(max-width:799px) {
      #cards {grid-template-columns:repeat(2,minmax(0,1fr))}
    }
    @media(max-width:650px) {
      header {padding:0 .9rem;gap:.5rem;height:4.8rem}
      header .crumb,#topbarTitle,header kbd,header .pill-btn,header .notice,.intro p,.tools .wide {display:none}
      header form {width:auto;flex:1;min-width:0;padding:.6rem}
      .intro {padding:1.25rem .95rem 0}
      h1 {font-size:1.65rem}
      #newChat {font-size:1rem;padding:.6rem .9rem}
      #ragHomeHero {padding:2.6rem 0}
      h2 {font-size:clamp(1.7rem,6.6vw,2.6rem)}
      .orb {width:10.5rem}
      .composer,.entry {border-radius:2rem}
      .entry {padding:1.1rem;gap:.6rem;font-size:1.1rem}
      .tools {gap:.3rem;padding:.6rem .15rem;min-height:4rem}
      .tools .round,.gallery-head .round {width:2.45rem;height:2.45rem;margin:0}
      .tools .tool,.tools select {padding:.4rem}
      .tools label {order:5;width:100%}
      .gallery-head {gap:.3rem;flex-wrap:wrap}
      .gallery-head .row {gap:.15rem}
      .tabs button {padding:.48rem .5rem;font-size:.9rem}
      #cards {gap:.6rem}
      .card {padding:.9rem}
      .chat .workspace {min-height:27rem}
    }
    /* Halaman informasi menggunakan ruang tersendiri agar sesi kerja tetap utuh. */
    #info {height:100dvh;display:grid;grid-template-columns:clamp(240px,17.2vw,310px) minmax(0,1fr);
      background:var(--surface);font:14px/1.5 system-ui,sans-serif;letter-spacing:-.012em}
    .info-menu {border-right:1px solid var(--border);padding:10px 8px;background:var(--surface-2);overflow:auto}
    .info-menu button {width:100%;padding:9px 12px;border-radius:9px;gap:10px;text-align:left}
    .info-menu button:hover,.info-menu button[aria-current] {background:var(--surface-3);color:var(--text-1)}
    .info-menu .ico {font-size:17px}
    .info-menu .info-back {margin-bottom:16px}
    .info-search {display:flex;align-items:center;gap:9px;border:1px solid color-mix(in srgb,var(--text-2) 30%,transparent);
      padding:7px 13px;border-radius:25px;color:var(--text-2)}
    .info-search:focus-within {border-color:var(--orange)}
    .info-search input {width:100%;outline:0;color:var(--text-1)}
    .info-caption {margin:22px 12px 7px;color:var(--text-3);font-size:13px;font-weight:500}
    #infoBody {overflow:auto;padding:clamp(24px,3.4vw,56px) 6% 70px;scrollbar-gutter:stable both-edges}
    #infoBody article {max-width:768px;margin:auto}
    #infoBody h1 {font-size:25px;font-weight:550;letter-spacing:-.035em;outline:none}
    #infoBody p {color:var(--text-2);margin-top:5px}
    #infoBody article>p {font-size:16px}
    #infoBody h2 {margin:42px 0 15px;font-size:17px;letter-spacing:-.02em;font-weight:550}
    .info-row {display:flex;justify-content:space-between;gap:24px;align-items:center;border-top:1px solid var(--border);padding:17px 0}
    .info-row h3 {font-size:14px;font-weight:550}
    .info-row>div {min-width:0;overflow-wrap:anywhere}
    .info-row>button,.info-row>a,.info-row>span {flex:none;max-width:40%;text-align:right;overflow-wrap:anywhere}
    .info-row>a {color:var(--accent);text-decoration:none}
    .info-row>a:hover {text-decoration:underline}
    .info-row>button {white-space:nowrap;min-height:32px}
    .info-row>button::after {content:'›';font-size:20px;line-height:1}
    .source-toolbar {display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:16px 0}
    .source-toolbar .info-search {flex:1 1 250px}
    .source-toolbar button {padding:7px 12px;border:1px solid var(--border);border-radius:9px;background:var(--surface-2)}
    #sourceCount {margin-bottom:12px}
    .source-item {display:grid;grid-template-columns:minmax(0,1fr) 20px;gap:16px;align-items:center;
      padding:16px 4px;border-top:1px solid var(--border);cursor:pointer}
    .source-item:hover {background:var(--surface-2)}
    .source-item span {overflow-wrap:anywhere}
    .source-item strong {display:block;color:var(--accent);font-size:12px;margin-bottom:3px}
    .source-item input {appearance:none;display:grid;place-items:center;width:20px;height:20px;
      border:1px solid var(--text-3);border-radius:5px;background:var(--surface);cursor:pointer}
    .source-item input:checked {background:#c75309;border-color:#c75309}
    .source-item input:checked::before {content:'';width:9px;height:5px;border:solid white;
      border-width:0 0 2px 2px;transform:translateY(-1px) rotate(-45deg)}
    .source-item input:focus-visible {outline:2px solid var(--accent);outline-offset:3px}
    @media(forced-colors:active){
      .source-item input,.source-item input:checked {appearance:auto}
      .source-item input:checked::before {content:none}
    }
    .info-row kbd {border:1px solid var(--border);font-size:13px;padding:4px 7px}
    .activity {display:flex;align-items:center;gap:7px;white-space:nowrap}
    .activity::before {content:'';width:7px;height:7px;background:var(--text-3);border-radius:50%}
    .activity.working::before {background:var(--orange)}
    #infoSearchResults button {font-size:13px}
    #infoSearchResults p {padding:10px;color:var(--text-2)}
    @media(prefers-reduced-motion:no-preference){
      #infoBody article {animation:appear .22s ease-out}
      .info-row:focus {animation:highlight 1.6s ease-out}
      @keyframes highlight {from{background:var(--accent-bg)}}
    }
    @media(max-width:740px){
      #info {grid-template-columns:100%;grid-template-rows:auto minmax(0,1fr)}
      .info-menu {border:0;border-bottom:1px solid var(--border);max-height:45dvh}
      .info-menu .info-back {margin-bottom:4px}
      .info-caption {display:none}
      .info-links {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));margin-top:6px}
      .info-links button {font-size:13px;padding:9px 4px;justify-content:center;gap:4px}
      .info-links .ico {display:none}
      #infoBody {padding:20px 5% 42px;scrollbar-gutter:auto}
      #infoBody h2 {margin-top:28px}
      .info-row {gap:10px;flex-wrap:wrap}
      .info-row>div {flex:1 1 190px}
      .info-row>button,.info-row>a,.info-row>span {max-width:100%;text-align:left}
    }
    .thinking {display:inline-flex;gap:4px;align-items:center;margin-right:.45rem}
    .thinking i {width:6px;height:6px;border-radius:50%;background:#7567e7}
    .thinking i:nth-child(2) {background:#429fe2;animation-delay:.14s}
    .thinking i:nth-child(3) {background:#d46cbd;animation-delay:.28s}
    @media(prefers-reduced-motion:no-preference){
      @view-transition{navigation:auto}
      @keyframes appear {from{opacity:0;translate:0 9px}}
      @keyframes pulseDot {0%,70%,100%{transform:translateY(0);opacity:.45}35%{transform:translateY(-5px);opacity:1}}
      @keyframes ink {from{opacity:0}to{opacity:1}}
      nav {transition:margin-left .28s ease,transform .28s ease,opacity .2s,visibility .28s}
      #app-shell,.view.active,dialog[open],.user-q.fresh,#ragHomeHero {animation:appear .32s ease-out backwards}
      body.open #shade,dialog[open]::backdrop {animation:ink .22s ease-out}
      .thinking i {animation:pulseDot 1.05s infinite}
      .ink {animation:ink .16s var(--wait) ease-out backwards}
      .card,button,.composer,.entry {transition:box-shadow .22s,background-color .2s,color .2s,transform .2s}
      .card:hover {transform:translateY(-3px);box-shadow:var(--shadow-md)}
      .composer:focus-within {box-shadow:0 4px 19px #ed70231a}
      button:active:not(:disabled) {transform:scale(.96)}
      #ragSubmit:hover:not(:disabled) {transform:translateY(-2px);box-shadow:0 4px 12px #ed70234d}
      body,.main-content,.info-menu,#info,.composer,.card,.themes {
        transition:background-color .32s ease,color .26s ease,border-color .32s ease;
      }
      .themes::before {
        transition:transform .38s cubic-bezier(.23,1,.32,1),background-color .32s ease,box-shadow .32s ease;
      }
      .themes button .ico {transition:transform .38s cubic-bezier(.23,1,.32,1)}
    }
    @media(prefers-reduced-motion:reduce){.spinner{animation:none}}
  </style>
</head>
<body>
<div id="app-shell">
  <button id="shade" onclick="toggleMenu()" aria-label="Tutup menu"></button>
  <nav aria-label="Menu utama">
    <div class="brand row">@@LOGO@@<a href="/">FIN RAG</a><button class="push" onclick="toggleMenu()" title="Tutup sidebar"><i data-icon="panel"></i></button></div>
    <section>
      <button class="nav-item active" data-view="view-fin-rag"><i data-icon="bot"></i>Tanya AI</button>
      <div class="nav-title">Ringkasan</div>
      <button class="nav-item" data-view="view-meja-analis"><i data-icon="grid"></i>Meja Analis</button>
      <button class="nav-item" data-view="view-komparasi"><i data-icon="chart"></i>Lab IR</button>
      <button class="nav-item" data-view="view-brankas"><i data-icon="book"></i>Brankas Korpus</button>
      <button class="nav-item" data-view="view-validator"><i data-icon="check"></i>Validator UTS</button>
      <button onclick="showInfo('sources')"><i data-icon="file"></i>Sumber jurnal</button>
    </section>
    <section class="research" aria-label="Riset finansial">
      <button onclick="newQuery()"><i data-icon="plus"></i>Chat baru</button>
      <details><summary>Semua contoh</summary><div id="exampleList" class="side-list"></div></details>
      <details open><summary>Riwayat chat</summary><div id="chatList" class="side-list"></div></details>
    </section>
    <section>
      <details><summary>Mesin pencarian</summary>
        <button onclick="chooseMode(0)"><i data-icon="book"></i>BM25</button>
        <button onclick="chooseMode(1)"><i data-icon="chart"></i>TF-IDF</button>
        <button onclick="chooseMode(2)"><i data-icon="layers"></i>FAISS</button>
      </details>
    </section>
    <section class="resources">
      <button onclick="showInfo('help')"><i data-icon="book"></i>Panduan</button>
      <button onclick="showInfo('model')"><i data-icon="bot"></i>Model AI</button>
      <button onclick="showInfo('sources')"><i data-icon="file"></i>Daftar jurnal</button>
      <button onclick="showInfo('status')"><i data-icon="chart"></i>Status mesin</button>
    </section>
    <div class="foot row"><button title="Panduan" onclick="showInfo('help')"><i data-icon="help"></i></button>
      <button class="pill-btn" onclick="showInfo('sources')"><i data-icon="book"></i>Sumber</button>
      <button title="Ganti tema" onclick="theme(!document.documentElement.classList.contains('dark'))"><i data-icon="sun"></i></button>
    </div>
  </nav>
  <div class="main-content">
    <header>
      <button id="menu" class="mobile" title="Buka menu" onclick="toggleMenu()"><i data-icon="panel"></i></button>
      <button class="crumb" onclick="location.href='/'"><i data-icon="home"></i>Beranda　/</button>
      <span id="topbarTitle">Tanya AI</span>
      <form onsubmit="event.preventDefault();applyQuery($('global').value.trim())">
        <i data-icon="search"></i><input id="global" type="search" required placeholder="Cari jurnal..." aria-label="Cari jurnal"><kbd>⌘/</kbd>
      </form>
      <button class="round notice" title="Status mesin" onclick="showInfo('status')"><i data-icon="bell"></i></button>
      <div class="row themes" role="group" aria-label="Tema tampilan">
        <button id="night" title="Tema gelap" aria-label="Tema gelap" aria-pressed="false" onclick="theme(true)"><i data-icon="moon"></i></button>
        <button id="day" title="Tema terang" aria-label="Tema terang" aria-pressed="true" onclick="theme(false)"><i data-icon="sun"></i></button>
      </div>
      <button class="round avatar" onclick="showInfo('model')" title="Model FIN RAG">FR</button>
    </header>
    <main>
      <div id="view-fin-rag" class="view active">
        <div class="intro row">
          <div><h1>Tanya <span>AI Finansial</span></h1><p>Halo! Saya siap membantumu menelusuri jurnal finansial.</p></div>
          <button class="pill-btn" id="newChat" onclick="newQuery()"><i data-icon="plus"></i>Chat baru</button>
        </div>
        <div class="workspace">
          <div id="ragHomeHero"><div class="orb" aria-hidden="true"><canvas id="orbCanvas" width="360" height="360"></canvas></div><h2>Halo, <span>ada yang bisa saya bantu?</span></h2></div>
          <div id="ragChatWrap" hidden><div class="rag-main" id="ragMainArea"><div class="rag-history" id="ragHistory" aria-live="polite"></div></div></div>
          <div class="composer">
            <div class="entry"><i data-icon="spark"></i><textarea id="ragQuestion" aria-label="Pertanyaan" placeholder="Tanyakan sesuatu tentang jurnal finansial..."></textarea></div>
            <div class="tools row">
              <button class="tool" onclick="showInfo('sources')" title="Pilih jurnal PDF"><i data-icon="link"></i>Jurnal <span id="ragSourceCount"></span></button>
              <button class="tool wide" onclick="selectAllSources()" title="Pilih semua jurnal">Semua jurnal<i data-icon="globe"></i></button>
              <select id="content" aria-label="Jenis pertanyaan"><option value="">Jenis konten</option><option>Metode</option><option>Hasil</option><option>Ringkasan</option></select>
              <label hidden id="follow"><input type="checkbox" id="ragFollowup" disabled> Lanjutkan topik</label>
              <span class="push"></span>
              <button class="round" id="mic" title="Dikte pertanyaan"><i data-icon="mic"></i></button>
              <button class="round" id="ragSubmit" disabled title="Kirim pertanyaan"><i data-icon="arrow"></i></button>
            </div>
          </div>
          <p class="online-note">@@ONLINE_NOTE@@</p>
          <div role="status" id="ragStatus"></div>
          <div id="gallery">
            <div class="row gallery-head">
              <div class="tabs row"><button onclick="renderCards(0)">Semua</button><button onclick="renderCards(1)">Tersimpan</button></div>
              <div class="row">
                <button class="round" title="Cari contoh" onclick="$('cardSearch').hidden=false;$('cardSearch').focus()"><i data-icon="search"></i></button>
                <button class="round" title="Filter topik" onclick="showPanel('filter')"><i data-icon="filter"></i></button>
              </div>
            </div>
            <input type="search" hidden id="cardSearch" placeholder="Cari contoh pertanyaan..." oninput="renderCards()">
            <div id="cards"></div>
          </div>
        </div>
      </div>
      <!-- ===== MEJA ANALIS ===== -->
      <div class="view" id="view-meja-analis">
        <div class="view-pad">
          <div class="page-h1">Meja Analis</div>
          <div class="page-sub">Terminal temu kembali informasi multimetode</div>
          <div class="stats-row">
            <div class="stat-card c-blue"><div class="stat-label">Dokumen</div><div class="stat-value">20</div><div class="stat-sub">Jurnal PDF</div></div>
            <div class="stat-card c-green"><div class="stat-label">BM25</div><div class="stat-value">k1=1.2</div><div class="stat-sub">b=0.75</div></div>
            <div class="stat-card c-orange"><div class="stat-label">TF-IDF</div><div class="stat-value">log</div><div class="stat-sub">Cosine Similarity</div></div>
            <div class="stat-card c-purple"><div class="stat-label">FAISS</div><div class="stat-value">dim</div><div class="stat-sub">Multilingual</div></div>
          </div>
          <div class="search-bar-wrap">
            <input type="text" class="search-input" id="queryInput" placeholder="Masukkan kueri pencarian...">
            <button class="btn-primary" onclick="executeSearch()">Cari</button>
          </div>
          <div class="mode-pills">
            <button class="mode-pill active" onclick="setMode('bm25',this)">BM25</button>
            <button class="mode-pill" onclick="setMode('tfidf',this)">TF-IDF Cosine</button>
            <button class="mode-pill" onclick="setMode('semantic',this)">Semantik FAISS</button>
            <button class="mode-pill" onclick="setMode('boolean',this)">Boolean</button>
          </div>
          <div id="searchResults"><div style="font-size:13px;color:var(--text-3);padding:20px 0;text-align:center;">Masukkan kueri untuk memulai pencarian.</div></div>
        </div>
      </div>

      <!-- ===== LAB IR ===== -->
      <div class="view" id="view-komparasi">
        <div class="compare-wrap">
          <div class="page-h1">Lab IR</div>
          <div class="page-sub" style="margin-bottom:16px;">Komparasi BM25 · Semantik FAISS · TF-IDF Cosine secara paralel</div>
          <div class="compare-search">
            <input type="text" class="search-input" id="compareInput" placeholder="Masukkan kueri untuk dibandingkan...">
            <button class="btn-primary" onclick="loadCompareView(document.getElementById('compareInput').value)">Bandingkan</button>
          </div>
          <div id="compareResultsArea" style="flex:1;min-height:0;overflow:hidden;">
            <div style="font-size:13px;color:var(--text-3);padding:20px 0;text-align:center;">Masukkan kueri untuk melihat perbandingan metode.</div>
          </div>
        </div>
      </div>

      <!-- ===== BRANKAS ===== -->
      <div class="view" id="view-brankas">
        <div class="brankas-wrap">
          <div class="page-h1">Brankas Korpus</div>
          <div class="page-sub" style="margin-bottom:16px;">20 jurnal ilmiah open-access bidang keuangan dan perbankan</div>
          <div class="corpus-wrap">
            <table class="corpus-table">
              <thead><tr><th>ID</th><th>Judul</th><th>Penulis</th><th>Tahun</th><th>Bahasa</th><th>Hal.</th><th>Portal</th><th>Akses</th></tr></thead>
              <tbody id="corpusTableBody"><tr><td colspan="8" style="text-align:center;color:var(--text-3);padding:20px;">Memuat data korpus...</td></tr></tbody>
            </table>
          </div>
        </div>
      </div>

      <!-- ===== VALIDATOR ===== -->
      <div class="view" id="view-validator">
        <div class="validator-wrap">
          <div class="page-h1">Validator UTS STKI</div>
          <div class="page-sub" style="margin-bottom:16px;">Verifikasi jawaban otomatis UTS STKI 2026</div>
          <div class="validator-grid">
            <div class="validator-panel"><div class="vp-label">Soal 1D — Positional Index</div><pre id="val-1d">Memuat...</pre></div>
            <div class="validator-panel"><div class="vp-label">Soal 2D — BM25 Retrieval</div><pre id="val-2d">Memuat...</pre></div>
            <div class="validator-panel"><div class="vp-label">Soal 3F / 3G — Semantik & LSA</div><pre id="val-3f">Memuat...</pre></div>
          </div>
        </div>
      </div>

    </main>
  </div>
</div>

<div id="info" hidden>
  <aside class="info-menu" aria-label="Navigasi informasi">
    <button class="info-back" onclick="closeInfo()"><i data-icon="back"></i>Kembali ke aplikasi</button>
    <label class="info-search"><i data-icon="search"></i><input id="infoQuery" type="search" placeholder="Cari informasi" aria-label="Cari informasi FIN RAG"></label>
    <div id="infoSearchResults" aria-live="polite"></div>
    <div class="info-caption">FIN RAG</div>
    <div class="info-links">
      <button data-info="help"><i data-icon="book"></i>Panduan</button>
      <button data-info="model"><i data-icon="bot"></i>Model AI</button>
      <button data-info="sources"><i data-icon="file"></i>Sumber jurnal</button>
      <button data-info="status"><i data-icon="chart"></i>Status mesin</button>
    </div>
  </aside>
  <div id="infoBody" role="main">
    <article id="help" hidden>
      <h1 tabindex="-1">Panduan FIN RAG</h1>
      <p>Mulai dari memilih jurnal hingga memeriksa bukti di balik jawaban AI.</p>
      <h2>Mulai riset</h2>
      <div class="info-row"><div><h3>Pilih jurnal</h3><p>Semua jurnal terpilih saat pertama kali dibuka. Untuk fokus pada satu studi, klik Kosongkan, lalu centang jurnal yang kamu perlukan. Pilihan langsung berlaku untuk chat.</p></div><button onclick="showInfo('sources')">Pilih sumber</button></div>
      <div class="info-row"><div><h3>Ajukan pertanyaan</h3><p>Sebutkan topik dan informasi yang kamu cari. Misalnya, “Bagaimana BM25 digunakan dalam analisis ulasan BCA Mobile?”</p></div><button onclick="leaveInfo('view-fin-rag')">Tanya AI</button></div>
      <div class="info-row"><div><h3>Periksa sitasi</h3><p>Klik ID jurnal dan nomor halaman di samping jawaban untuk membuka PDF. Buka cuplikan jurnal untuk membaca teks yang dipakai AI.</p></div><a href="/fin-rag/pdf/DOC_01#page=1" target="_blank" rel="noopener">Contoh PDF ↗</a></div>
      <h2>Percakapan dan riwayat</h2>
      <div class="info-row"><div><h3>Lanjutkan topik</h3><p>Centang Lanjutkan topik untuk memakai pertanyaan utama sebelumnya sebagai konteks. Pilih Chat baru untuk memulai percakapan terpisah.</p></div></div>
      <div class="info-row"><div><h3>Temukan kembali percakapan</h3><p>Riwayat chat dan contoh bertanda hati tersimpan di browser ini. Buka judul chat untuk melanjutkan atau gunakan ikon tempat sampah untuk menghapusnya.</p></div></div>
      <h2>Pintasan keyboard</h2>
      <div class="info-row"><h3>Kirim pertanyaan</h3><span><kbd>Enter</kbd></span></div>
      <div class="info-row"><h3>Buat baris baru</h3><span><kbd>Shift</kbd> + <kbd>Enter</kbd></span></div>
      <div class="info-row"><h3>Cari jurnal di aplikasi</h3><span><kbd>⌘</kbd> atau <kbd>Ctrl</kbd> + <kbd>/</kbd></span></div>
    </article>
    <article id="model" hidden>
      <h1 tabindex="-1">Model AI</h1>
      <p>Konfigurasi yang dipakai FIN RAG untuk menyusun jawaban dari jurnal pilihanmu.</p>
      <h2>Konfigurasi server</h2>
      <div class="info-row"><div><h3>Penyedia AI</h3><p>@@PROCESSING@@</p></div><span>@@RAG_PROVIDER@@</span></div>
      <div class="info-row"><div><h3>Model bahasa</h3><p>Model ditentukan saat server dimulai. Buka Status mesin untuk melihat hasil permintaan terakhir.</p></div><span>@@MODEL@@</span></div>
      <div class="info-row"><div><h3>Batas pertanyaan</h3><p>Berlaku untuk setiap pesan yang dikirim ke FIN RAG.</p></div><span>@@LIMIT@@ karakter</span></div>
      <h2>Cara jawaban disusun</h2>
      <div class="info-row"><div><h3>Pencarian cuplikan</h3><p>BM25 mengurutkan potongan teks berdasarkan kecocokan kata. FIN RAG memilih hingga lima cuplikan dari jurnal yang dicentang.</p></div><span id="infoSources"></span></div>
      <div class="info-row"><div><h3>Penyusunan jawaban</h3><p>Model menerima pertanyaan, cuplikan terpilih, dan pertanyaan sebelumnya jika kamu melanjutkan topik. Model diminta memberi rujukan untuk setiap paragraf.</p></div></div>
      <div class="info-row"><div><h3>Pemeriksaan bukti</h3><p>Sistem memeriksa ID cuplikan dan mencocokkan angka dengan sumber. AI tetap bisa salah menafsirkan isi jurnal. Periksa kesimpulannya di PDF.</p></div><button onclick="leaveInfo('view-brankas')">Buka koleksi</button></div>
    </article>
    <article id="sources" hidden>
      <h1 tabindex="-1">Sumber jurnal</h1>
      <p>Pilih jurnal yang boleh digunakan AI saat menjawab pertanyaanmu.</p>
      <h2>Jurnal yang digunakan</h2>
      <div class="source-toolbar">
        <label class="info-search"><i data-icon="search"></i><input type="search" placeholder="Cari judul atau ID jurnal" aria-label="Cari judul atau ID jurnal" oninput="filterSources(this.value)"></label>
        <button onclick="selectAllSources()">Pilih semua</button>
        <button onclick="clearAllSources()">Kosongkan</button>
      </div>
      <p id="sourceCount" role="status">Memuat jurnal…</p>
      <p id="sourceEmpty" hidden>Tidak ada jurnal yang cocok.</p>
      <div id="ragSourceList"></div>
    </article>
    <article id="status" hidden>
      <h1 tabindex="-1">Status mesin</h1>
      <p>Pantau permintaan dari tab ini dan lihat indeks yang dimuat saat server dimulai.</p>
      <h2>Aktivitas saat ini</h2>
      <div class="info-row"><div><h3>FIN RAG</h3><p>Mencari cuplikan dan menyusun jawaban dengan @@MODEL@@.</p></div><span class="activity" id="finragState">Menunggu</span></div>
      <div class="info-row"><div><h3>BM25</h3><p>Menilai kecocokan kata dan panjang dokumen di Meja Analis dan Lab IR.</p></div><span class="activity" id="bm25State">Menunggu</span></div>
      <div class="info-row"><div><h3>TF-IDF</h3><p>Membandingkan bobot kata dengan kemiripan kosinus.</p></div><span class="activity" id="tfidfState">Menunggu</span></div>
      <div class="info-row"><div><h3>Pencarian semantik</h3><p>Representasi teks yang digunakan saat ini adalah @@SEMANTIC@@.</p></div><span class="activity" id="faissState">Menunggu</span></div>
      <h2>Permintaan AI terakhir</h2>
      <div class="info-row"><div><h3>@@RAG_PROVIDER@@</h3><p id="lastRequest" role="status">Belum ada permintaan sejak halaman dimuat. Status menunggu hanya menunjukkan tidak ada proses berjalan.</p></div><button onclick="leaveInfo('view-fin-rag')">Tanya AI</button></div>
      <h2>Indeks pencarian</h2>
      <div class="info-row"><div><h3>Korpus FIN RAG</h3><p>@@CHUNKS@@ cuplikan teks telah diindeks untuk pencarian per halaman.</p></div><span>@@DOCS@@ jurnal</span></div>
      <div class="info-row"><div><h3>Bandingkan hasil</h3><p>Gunakan kueri yang sama untuk melihat peringkat dari tiga metode pencarian.</p></div><button onclick="leaveInfo('view-komparasi')">Buka Lab IR</button></div>
    </article>
  </div>
</div>
<dialog id="panel">
  <button class="round" style="float:right" onclick="$('panel').close()" title="Tutup">✕</button>
  <section id="filter"><h3>Filter topik</h3><button onclick="setTopic('')">Semua topik</button><button onclick="setTopic('Bank')">Perbankan</button><button onclick="setTopic('Pasar')">Pasar modal</button><button onclick="setTopic('Pajak')">Perpajakan</button></section>
</dialog>
<script>
  const $ = id => document.getElementById(id);
  const paths = {
    back:'M20 12H4m7-7-7 7 7 7',
    panel:'M3 5h18v14H3zM9 5v14',grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
    bot:'M5 6h14q2 0 2 3v8q0 3-3 3H6q-3 0-3-3V9q0-3 2-3zM12 6V2M8 11v1m8-1v1m-6 4h4M1 12h2m18 0h2',
    chart:'M3 3v18h18M8 16v-6m5 6V4m5 12V8',book:'M5 21h15V3H6a3 3 0 0 0-3 3v13q0-2 3-2h14M8 8h7m-7 4h4',
    file:'M5 3h10l5 5v13H5zM14 3v6h6M9 13h7m-7 4h5',plus:'M12 4v16M4 12h16',check:'M4 4h16v16H4zM8 12l3 3 5-6',
    heart:'M12 21 3 12C-2 4 7 1 12 7c5-6 14-3 9 5z',clock:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 6v6l4 2',
    filter:'M3 4h18v3l-7 7v5l-4 2v-7L3 7z',link:'M10 7l2-2a5 5 0 0 1 7 7l-2 2m-3 3-2 2a5 5 0 0 1-7-7l2-2m2 5 6-6',
    layers:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 4 3l-1 2m0 3v.2',
    sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 1v2m0 18v2M1 12h2m18 0h2M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2',
    moon:'M21 15A10 10 0 0 1 9 3a10 10 0 1 0 12 12Z',home:'M2 11 12 2l10 9M5 9v12h5v-7h4v7h5V9',
    search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0M16 16l6 6',person:'M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0M2 20a7 6 0 0 1 14 0zM19 8v6m-3-3h6',
    bell:'M4 17q2-2 2-8a6 6 0 0 1 12 0q0 6 2 8zM10 20q2 3 4 0',spark:'M9 5l2 6 6 2-6 2-2 6-2-6-6-2 6-2zM18 2l1 3 3 1-3 1-1 3-1-3-3-1 3-1z',
    globe:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2q-9 10 0 20 9-10 0-20',
    mic:'M8 6a4 4 0 1 1 8 0v5a4 4 0 0 1-8 0zM5 11a7 7 0 0 0 14 0M12 18v4m-3 0h6',arrow:'M12 20V4m-7 7 7-7 7 7',
    trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',bolt:'M14 2 4 14h7l-1 8 10-12h-7z'
  };
  function icon(name) {
    return '<svg class="ico" aria-hidden="true" viewBox="0 0 24 24"><path d="'+paths[name]+'"/></svg>';
  }
  document.querySelectorAll('[data-icon]').forEach(el=>el.outerHTML=icon(el.dataset.icon));
  function theme(dark) {
    document.documentElement.classList.toggle('dark',dark);
    $('night').setAttribute('aria-pressed',dark);
    $('day').setAttribute('aria-pressed',!dark);
  }
  theme(false);
  function toggleMenu() {
    document.body.classList.toggle(matchMedia('(max-width:900px)').matches?'open':'collapsed');
  }
  function home(){switchView('view-fin-rag',document.querySelector('[data-view="view-fin-rag"]'))}
  function chooseMode(index){
    document.querySelector('[data-view="view-meja-analis"]').click();
    document.querySelectorAll('.mode-pill')[index].click();
    $('queryInput').focus();
  }
  document.querySelectorAll('[data-view]').forEach(btn=>btn.onclick=()=>switchView(btn.dataset.view,btn));
  document.addEventListener('keydown',e=>{
    if(!$('info').hidden){
      if(e.key==='Escape' && !$('infoQuery').value)closeInfo();
      if((e.metaKey||e.ctrlKey)&&e.key==='/'){e.preventDefault();$('infoQuery').focus()}
      return;
    }
    if ((e.metaKey||e.ctrlKey)&&e.key==='/'){e.preventDefault();$('global').focus()}
    if(e.key==='Escape') document.body.classList.remove('open');
  });
  const infoTabs=[...document.querySelectorAll('[data-info]')];
  let infoTrigger=null;
  function displayInfo(id, row){
    const visible=infoTabs.some(tab=>tab.dataset.info===id);
    $('info').hidden=!visible;
    $('app-shell').hidden=visible;
    $('infoQuery').value='';
    $('infoSearchResults').replaceChildren();
    if(!visible){
      infoTrigger?.focus({preventScroll:true});
      return;
    }
    document.body.classList.remove('open');
    for(const tab of infoTabs){
      const selected=tab.dataset.info===id;
      $(tab.dataset.info).hidden=!selected;
      if(selected)tab.setAttribute('aria-current','page');
      else tab.removeAttribute('aria-current');
    }
    $('infoBody').scrollTop=0;
    if(row){
      row.tabIndex=-1;
      row.focus({preventScroll:true});
      row.scrollIntoView({block:'center'});
    } else $(id).querySelector('h1').focus({preventScroll:true});
  }
  function showInfo(id,row){
    const url='#info/'+id;
    if($('info').hidden){
      infoTrigger=document.activeElement;
      history.pushState({fromApp:true},'',url);
    } else history.replaceState(history.state,'',url);
    displayInfo(id,row);
  }
  function closeInfo(){
    if(history.state?.fromApp)history.back();
    else {
      history.replaceState(null,'',location.pathname+location.search);
      displayInfo(null);
    }
  }
  function leaveInfo(destination){
    closeInfo();
    switchView(destination,document.querySelector('[data-view="'+destination+'"]'));
  }
  function syncInfo(){
    displayInfo(location.hash.startsWith('#info/')?location.hash.slice(6):null);
  }
  window.addEventListener('popstate',syncInfo);
  infoTabs.forEach(tab=>tab.onclick=()=>showInfo(tab.dataset.info));
  $('infoQuery').oninput=()=>{
    const query=$('infoQuery').value.trim().toLowerCase();
    const results=$('infoSearchResults');
    results.replaceChildren();
    if(!query)return;
    for(const tab of infoTabs){
      const id=tab.dataset.info;
      const page=$(id);
      for(const row of page.querySelectorAll('.info-row')){
        const label=row.querySelector('h3').textContent;
        const text=[tab.textContent,label,row.textContent].join(' ').toLowerCase();
        if(!text.includes(query))continue;
        const result=document.createElement('button');
        result.textContent=tab.textContent+' · '+label;
        result.onclick=()=>showInfo(id,row);
        results.append(result);
      }
    }
    if(!results.childElementCount)results.innerHTML='<p>Tidak ada informasi yang cocok.</p>';
  };
  function showPanel(id) {
    document.body.classList.remove('open');
    document.querySelectorAll('dialog section').forEach(el=>el.hidden=el.id!==id);
    $('panel').showModal();
  }
  function filterSources(text){
    const rows=[...$('ragSourceList').children];
    const query=text.trim().toLowerCase();
    for(const row of rows) row.hidden=!row.textContent.toLowerCase().includes(query);
    $('sourceEmpty').hidden=!rows.length || rows.some(row=>!row.hidden);
  }
  const examples=[
    ['Sentimen Rupiah Digital','Bagaimana distribusi sentimen positif, netral, dan negatif tentang CBDC atau Rupiah Digital?','spark','Bank'],
    ['Analisis BCA Mobile','Metode apa yang dipakai untuk analisis sentimen ulasan aplikasi BCA Mobile?','chart','Bank'],
    ['Sentimen pasar modal','Pada studi sentimen IndoBERT terhadap pengunduran diri direksi Bursa Efek Indonesia, kategori sentimen apa yang dominan?','help','Pasar'],
    ['Riset perpajakan','Dalam Fine-Hybrid untuk dokumen perpajakan KUP, model apa yang digabungkan melalui Reciprocal Rank Fusion?','file','Pajak']
  ];
  function readList(key){
    try {const a=JSON.parse(localStorage.getItem('finrag.'+key));if(Array.isArray(a))return a.filter(x=>typeof x==='string')}
    catch {}
    return [];
  }
  function writeList(key,items){
    try {localStorage.setItem('finrag.'+key,JSON.stringify(items))}
    catch {$('ragStatus').textContent='Penyimpanan browser tidak tersedia. Perubahan hanya berlaku untuk sesi ini.'}
  }
  const favorites=new Set(readList('favorites'));
  let tab=0,topic='';
  function setTopic(value){
    $('panel').close();topic=value;$('cardSearch').value='';renderCards(0);
  }
  // Satu entri per percakapan agar menyimpan chat tidak menimpa chat lain.
  const chatPrefix='finrag.chat.';
  let activeChat=null;
  const chats=new Map();
  try {
    if(!document.body.hasAttribute('data-cloud-history')){
      for(const key of Object.keys(localStorage)){
        if(!key.startsWith(chatPrefix)) continue;
        try {
          const chat=JSON.parse(localStorage.getItem(key));
          if(chat?.turns?.length && Array.isArray(chat.turns) &&
            chat.turns.every(t=>typeof t?.question==='string' && t.data && Array.isArray(t.sourceIds))){
            chats.set(key,chat);
          }
        } catch { /* Abaikan entri rusak secara terpisah. */ }
      }
    }
  } catch { /* Penyimpanan mungkin dibatasi oleh browser. */ }

  function renderHistory(){
    const list=$('chatList');
    list.replaceChildren();
    if(!chats.size) list.textContent='Belum ada percakapan';
    for(const [key,chat] of [...chats].sort((a,b)=>b[1].updated-a[1].updated)){
      const row=document.createElement('div');
      const open=document.createElement('button');
      const remove=document.createElement('button');
      const question=chat.turns[0].question;
      open.textContent=examples.find(item=>item[1]===question)?.[0] || question;
      open.title=question;
      open.onclick=()=>openChat(key);
      if(key===activeChat) open.setAttribute('aria-current','true');
      remove.title='Hapus percakapan';
      remove.setAttribute('aria-label','Hapus '+open.textContent);
      remove.innerHTML=icon('trash');
      remove.onclick=async()=>{
        if($('newChat').disabled || !confirm('Hapus percakapan ini?'))return;
        remove.disabled=true;
        try {
          if(window.finragCloud) await window.finragCloud.remove(key);
          else localStorage.removeItem(key);
        }
        catch {remove.disabled=false;alert('Riwayat tidak dapat dihapus. Coba lagi.');return}
        chats.delete(key);
        if(key===activeChat)newQuery();
        else renderHistory();
      };
      row.append(open,remove);
      list.append(row);
    }
  }

  async function saveTurn(question,sourceIds,data){
    if(!activeChat) activeChat=chatPrefix+crypto.randomUUID();
    const chat=chats.get(activeChat)||{turns:[]};
    const cited=new Set((data.paragraphs||[]).flatMap(p=>p.citations));
    const sources=(data.sources||[]).filter(s=>cited.has(s.id));
    const turn={question,sourceIds,data:{...data,sources}};
    chat.turns.push(turn);
    chat.context=previousAnsweredQuestion;
    chat.updated=Date.now();
    chats.set(activeChat,chat);
    try {
      if(window.finragCloud) await window.finragCloud.save(activeChat,turn,chat.context);
      else localStorage.setItem(activeChat,JSON.stringify(chat));
    }
    catch {$('ragStatus').textContent='Jawaban tersedia di tab ini. Penyimpanan riwayat gagal.'}
    renderHistory();
    $('chatList').scrollTop=0;
  }

  function restoreSources(ids){
    document.querySelectorAll('.rag-source-cb').forEach(box=>{box.checked=ids.includes(box.value)});
    updateSourceCount();
  }

  function openChat(key){
    if($('newChat').disabled)return;
    const chat=chats.get(key);
    home();
    activeChat=key;
    $('ragHistory').replaceChildren();
    showConversation();
    for(const turn of chat.turns){
      appendQuestion(turn.question);
      appendAnswer(turn.data);
    }
    const last=chat.turns.at(-1);
    restoreSources(last.sourceIds);
    previousAnsweredQuestion=chat.context||null;
    $('ragFollowup').checked=!!previousAnsweredQuestion;
    $('ragFollowup').disabled=!previousAnsweredQuestion;
    $('follow').hidden=!previousAnsweredQuestion;
    $('ragQuestion').value='';
    $('ragStatus').textContent=last.data.paragraphs?.length?last.data.message||'':'';
    $('ragMainArea').scrollTop=$('ragMainArea').scrollHeight;
    renderHistory();
  }

  function renderExamples(){
    const list=$('exampleList');
    list.replaceChildren();
    for(const [title,q] of examples){
      const row=document.createElement('div');
      const use=document.createElement('button');
      use.textContent=title;
      use.title=q;
      use.onclick=()=>{
        if($('newChat').disabled)return;
        home();
        $('ragFollowup').checked=false;
        setRagQuestion(q);
      };
      const save=document.createElement('button');
      save.innerHTML=icon('heart');
      save.title=favorites.has(q)?'Lepas dari tersimpan':'Simpan contoh';
      save.classList.toggle('saved',favorites.has(q));
      save.setAttribute('aria-pressed',favorites.has(q));
      save.onclick=()=>toggleFavorite(q);
      row.append(use,save);
      list.append(row);
    }
  }
  function toggleFavorite(q){
    if(favorites.has(q))favorites.delete(q);else favorites.add(q);
    writeList('favorites',[...favorites]);
    renderExamples();
    renderCards();
  }
  function items(index){
    return index===0?examples:examples.filter(item=>favorites.has(item[1]));
  }
  renderExamples();
  renderHistory();
  function renderCards(index=tab){
    if(tab!==index){topic='';$('cardSearch').value=''}
    tab=index;
    document.querySelectorAll('.tabs button').forEach((b,i)=>b.classList.toggle('active',i===tab));
    const box=$('cards');box.replaceChildren();
    for(const [title,q,symbol,tag] of items(tab)){
      if((topic&&topic!==tag)||!(title+' '+q).toLowerCase().includes($('cardSearch').value.toLowerCase()))continue;
      const card=document.createElement('article');card.className='card';
      card.innerHTML='<button class="example"><span class="circle">'+icon(symbol)+'</span><b></b><span></span></button><div class="row"><button title="Simpan atau lepaskan">'+icon('heart')+'</button><button title="Kirim langsung">'+icon('bolt')+'Tanya</button></div>';
      const [use,save,ask]=card.querySelectorAll('button');
      use.querySelector('b').textContent=title;
      use.lastElementChild.textContent=q;
      use.onclick=()=>setRagQuestion(q);
      ask.onclick=()=>{use.click();$('ragSubmit').click()};
      save.classList.toggle('saved',favorites.has(q));
      save.setAttribute('aria-pressed',favorites.has(q));
      save.onclick=()=>toggleFavorite(q);
      box.append(card);
    }
    if(!box.children.length)box.textContent=topic||$('cardSearch').value?'Tidak ada hasil. Coba hapus filter.':'Klik hati pada kartu untuk menyimpan.';
  }
  renderCards();
  $('content').onchange=()=>{
    const type=$('content').value;
    const prompts={Metode:'Metode apa yang digunakan untuk ',Hasil:'Apa hasil penelitian tentang ',Ringkasan:'Ringkas temuan utama tentang '};
    if(type)setRagQuestion(prompts[type]+$('ragQuestion').value);
    $('content').value='';
  };
  // Pita cahaya bergerak independen di dalam bola. Animasi tidak membaca audio.
  const orb=$('orbCanvas').parentElement;
  function animateOrb(){
    const canvas=$('orbCanvas'), ctx=canvas.getContext('2d');
    if(!ctx) return;
    const reduced=matchMedia('(prefers-reduced-motion: reduce)');
    const ribbons=['#43efff','#ff82de','#9384ff','#7fffe9'].map(color=>{
      const glow=ctx.createLinearGradient(0,-100,0,130);
      glow.addColorStop(0,'#ffffffdb');
      glow.addColorStop(.44,color);
      glow.addColorStop(1,color+'00');
      return glow;
    });
    let phase=0,energy=0,last=0,frame=0,visible=false;
    function paint(){
      ctx.clearRect(0,0,360,360);
      ribbons.forEach((glow,i)=>{
        ctx.save();
        ctx.translate(180,180);
        ctx.rotate(i*Math.PI/2 + .42*Math.sin(phase*.7+i) + .22*phase);
        ctx.translate(0,-60+30*Math.sin(phase+i*2));
        ctx.beginPath();
        const wave=phase*(1+i*.12)+i*2;
        for(let x=-190;x<=190;x+=4){
          const y=(47+energy*28)*Math.sin(x*.016+wave)+22*Math.sin(x*.026-wave*.8);
          ctx.lineTo(x,y);
        }
        ctx.lineTo(190,290);ctx.lineTo(-190,290);ctx.closePath();
        ctx.fillStyle=glow;
        ctx.globalAlpha=.83;
        ctx.fill();
        ctx.globalCompositeOperation='screen';
        ctx.strokeStyle='#ffffff94';ctx.lineWidth=2;
        ctx.shadowColor='#fff';ctx.shadowBlur=9;
        ctx.stroke();
        ctx.restore();
      });
    }
    function tick(now){
      if(now-last>=32){
        const dt=Math.min((now-last)/1000,.06);
        last=now;
        energy+=((orb.classList.contains('listening')?1:0)-energy)*dt*5;
        phase+=dt*(.85+energy*1.65);
        orb.style.transform='scale('+(1+(.018+energy*.05)*Math.sin(phase*2.6))+')';
        paint();
      }
      frame=requestAnimationFrame(tick);
    }
    function sync(){
      cancelAnimationFrame(frame);
      if(reduced.matches) orb.style.transform='';
      if(visible && !document.hidden && !reduced.matches) frame=requestAnimationFrame(tick);
    }
    paint();
    new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;sync()}).observe(orb);
    reduced.addEventListener('change',sync);
    document.addEventListener('visibilitychange',sync);
  }
  animateOrb();
  let speech;
  $('mic').onclick=()=>{
    const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
    if(!Speech){$('ragStatus').textContent='Dikte tidak tersedia di browser ini. Gunakan dikte macOS atau ketik pertanyaan.';return}
    if(speech){speech.stop();return}
    if(!confirm('Dikte menggunakan layanan suara browser yang dapat mengirim audio ke penyedia layanan. Lanjutkan?'))return;
    speech=new Speech();speech.lang='id-ID';
    speech.onresult=e=>setRagQuestion(($('ragQuestion').value+' '+e.results[0][0].transcript).trim());
    speech.onerror=()=>{$('ragStatus').textContent='Dikte gagal. Periksa izin mikrofon dan layanan suara browser.'};
    speech.onstart=()=>{orb.classList.add('listening');$('mic').classList.add('listening')};
    speech.onend=()=>{speech=null;orb.classList.remove('listening');$('mic').classList.remove('listening')};
    speech.start();
  };
  /* ---- STATE ---- */
  let currentMode = 'bm25';
  let previousAnsweredQuestion = null;
  let corpusDataCache = null;
  /* ---- NAV ---- */
  const topbarTitles = {
    'view-fin-rag':     ['FIN RAG',''],
    'view-meja-analis': ['Meja Analis','Terminal temu kembali informasi multimetode'],
    'view-komparasi':   ['Lab IR','Komparasi BM25 · Semantik FAISS · TF-IDF Cosine'],
    'view-brankas':     ['Brankas Korpus','20 jurnal open-access bidang keuangan & perbankan'],
    'view-validator':   ['Validator UTS','Verifikasi otomatis jawaban soal UTS STKI 2026'],
  };

  function switchView(viewId, navEl) {
    document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
    document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
    const view = document.getElementById(viewId);
    if (view) view.classList.add('active');
    if (navEl) navEl.classList.add('active');
    document.body.classList.remove('open');
    $('topbarTitle').textContent=viewId==='view-fin-rag'?'Tanya AI':topbarTitles[viewId][0];
    if (viewId === 'view-brankas' && !corpusDataCache) loadCorpusTable();
    if (viewId === 'view-validator') loadValidatorData();
  }

  function newQuery() {
    if($('newChat').disabled)return;
    home();
    activeChat=null;
    renderHistory();
    previousAnsweredQuestion=null;
    $('ragHistory').replaceChildren();
    showConversation(false);
    $('ragFollowup').checked=false;
    $('ragFollowup').disabled=true;
    $('follow').hidden=true;
    $('ragStatus').textContent='';
    $('ragQuestion').value='';
    $('view-fin-rag').scrollTop=0;
    $('ragQuestion').focus({preventScroll:true});
  }
  function setMode(mode, el) {
    currentMode = mode;
    document.querySelectorAll('.mode-pill').forEach(p => p.classList.remove('active'));
    if (el) el.classList.add('active');
  }
  function applyQuery(q) {
    document.getElementById('queryInput').value = q;
    switchView('view-meja-analis', document.querySelector('[data-view="view-meja-analis"]'));
    executeSearch();
  }
  function setRagQuestion(q) {
    const el = document.getElementById('ragQuestion');
    if (el && !el.disabled) { el.value = q; el.focus(); el.scrollIntoView({block:'nearest'}); }
  }

  /* ---- AGENT STATE HELPERS ---- */
  const agentStateIds = {BM25:'bm25State',TFIDF:'tfidfState',FAISS:'faissState',FinRAG:'finragState'};
  function setAgentWorking(name) {
    const state = document.getElementById(agentStateIds[name]);
    state.textContent = 'Memproses';
    state.classList.add('working');
  }
  function setAgentIdle(name) {
    const state = document.getElementById(agentStateIds[name]);
    state.textContent = 'Menunggu';
    state.classList.remove('working');
  }

  /* ---- RAG SOURCES ---- */
  function updateSourceCount() {
    const count = document.querySelectorAll('.rag-source-cb').length;
    const selected=getCheckedSources().length;
    $('infoSources').textContent=count?selected+' dari '+count+' jurnal':'Tidak ada jurnal';
    $('sourceCount').textContent=count?selected+' dari '+count+' jurnal dipilih':'Tidak ada jurnal tersedia.';
    document.getElementById('ragSourceCount').textContent = count ? selected + ' / ' + count : '';
  }

  $('infoSources').textContent='Memuat jurnal…';
  async function loadRagSources() {
    const list = document.getElementById('ragSourceList');
    try {
      const result = await fetch('/api/corpus');
      if (!result.ok) throw new Error('Korpus tidak tersedia');
      const sources = await result.json();
      list.replaceChildren();
      for (const source of sources) {
        const row = document.createElement('label');
        row.className = 'source-item';
        const input = document.createElement('input');
        input.type = 'checkbox';
        input.className = 'rag-source-cb';
        input.value = source.doc_id;
        input.checked = true;
        const text = document.createElement('span');
        const id = document.createElement('strong');
        id.textContent = source.doc_id;
        text.append(id, source.judul);
        row.append(text, input);
        list.append(row);
      }
      list.addEventListener('change', updateSourceCount);
      if(activeChat)restoreSources(chats.get(activeChat).turns.at(-1).sourceIds);
      updateSourceCount();
      filterSources($('sources').querySelector('input[type=search]').value);
      document.getElementById('ragSubmit').disabled = !sources.length;
    } catch {
      $('infoSources').textContent='Gagal memuat jurnal';
      $('sourceCount').textContent='Gagal memuat jurnal. Muat ulang halaman.';
    }
  }

  function getCheckedSources() {
    return Array.from(document.querySelectorAll('.rag-source-cb:checked'), box => box.value);
  }
  function setAllSources(checked) {
    document.querySelectorAll('.rag-source-cb').forEach(box => { box.checked = checked; });
    updateSourceCount();
  }
  function selectAllSources() { setAllSources(true); }
  function clearAllSources() { setAllSources(false); }

  function showConversation(visible=true){
    $('view-fin-rag').classList.toggle('chat',visible);
    $('view-fin-rag').scrollTop=0;
    $('ragHomeHero').hidden=visible;
    $('ragChatWrap').hidden=!visible;
  }
  function appendQuestion(question){
    const history=$('ragHistory');
    const userBubble = document.createElement('div');
    userBubble.className = 'rag-bubble user-q';
    const questionLabel = document.createElement('div');
    questionLabel.className = 'bubble-label';
    questionLabel.textContent = 'Pertanyaan';
    const questionText = document.createElement('div');
    questionText.textContent = question;
    userBubble.append(questionLabel, questionText);
    history.appendChild(userBubble);
    return userBubble;
  }
  function appendAnswer(data){
    const history=$('ragHistory');
    const ansBubble = document.createElement('div');
    ansBubble.className = 'rag-bubble answer';
    const lbl = document.createElement('div');
    lbl.className = 'bubble-label';
    lbl.innerHTML = '<span class="dot-green"></span>Jawaban FIN RAG';
    ansBubble.appendChild(lbl);

    if (data.paragraphs && data.paragraphs.length > 0) {
      const sources = new Map((data.sources||[]).map(s=>[s.id,s]));
      const citedIds = new Set();
      for (const paragraph of data.paragraphs) {
        if (paragraph.heading) {
          const heading=document.createElement('h3');
          heading.textContent=paragraph.heading;
          ansBubble.appendChild(heading);
        }
        const p = document.createElement('p');
        p.className='rag-answer-text'; p.textContent=paragraph.text;
        const linkedPages = new Set();
        for (const id of (paragraph.citations||[])) {
          const src=sources.get(id); if (!src) continue;
          citedIds.add(id);
          const pk=src.doc_id+':'+src.page;
          if (linkedPages.has(pk)) continue; linkedPages.add(pk);
          const link=document.createElement('a');
          link.href='/fin-rag/pdf/'+encodeURIComponent(src.doc_id)+'#page='+src.page;
          link.target='_blank'; link.rel='noopener'; link.className='rag-cite-link';
          link.textContent=src.doc_id+' · hal. '+src.page;
          link.title=src.title||src.doc_id;
          p.appendChild(link);
        }
        ansBubble.appendChild(p);
      }
      const citedSources=[...citedIds].map(id=>sources.get(id)).filter(Boolean);
      if (citedSources.length>0) {
        const details=document.createElement('details'); details.className='rag-passages';
        const summ=document.createElement('summary'); summ.textContent=`[Jurnal] ${citedSources.length} cuplikan jurnal`;
        details.appendChild(summ);
        for (const src of citedSources) {
          const item=document.createElement('details'); item.className='rag-passage-item';
          const s2=document.createElement('summary'); s2.textContent='['+src.doc_id+'] '+(src.title||'')+' \u2014 hal. '+src.page;
          item.appendChild(s2);
          const pt=document.createElement('p'); pt.textContent=src.text||''; item.appendChild(pt);
          details.appendChild(item);
        }
        ansBubble.appendChild(details);
        const row=document.createElement('div'); row.className='rag-sources-row';
        [...new Set(citedSources.map(s=>s.doc_id))].forEach(docId=>{
          const chip=document.createElement('span'); chip.className='rag-src-chip'; chip.textContent=docId; row.appendChild(chip);
        });
        ansBubble.appendChild(row);
      }
    } else {
      const p=document.createElement('p'); p.className='rag-answer-text'; p.textContent=data.message||'Tidak ada jawaban.'; ansBubble.appendChild(p);
    }
    history.appendChild(ansBubble);
    return ansBubble;
  }

  // Teks dan tautan sudah lengkap saat disimpan. Hanya balasan baru yang dianimasikan.
  function revealAnswer(bubble){
    if(!matchMedia('(prefers-reduced-motion: no-preference)').matches || !bubble.getClientRects().length)return;
    const parts=[];
    for(const child of bubble.children){
      if(child.matches('.bubble-label'))continue;
      if(!child.matches('.rag-answer-text')){
        parts.push(child);
        continue;
      }
      const text=child.firstChild;
      if(!text || text.nodeType!==Node.TEXT_NODE)continue;
      const fragment=document.createDocumentFragment();
      for(const word of text.data.match(/\\S+\\s*|\\s+/gu)||[]){
        const span=document.createElement('span');
        span.textContent=word;
        fragment.append(span);
        parts.push(span);
      }
      text.replaceWith(fragment);
      parts.push(...child.querySelectorAll('a'));
    }
    const delay=Math.min(32,2100/Math.max(parts.length,1));
    parts.forEach((part,i)=>{
      part.style.setProperty('--wait',i*delay+'ms');
      part.classList.add('ink');
    });
    function finish(){
      for(const part of parts){
        part.classList.remove('ink');
        part.style.removeProperty('--wait');
      }
      bubble.removeEventListener('pointerdown',finish);
      bubble.removeEventListener('focusin',finish);
      clearTimeout(timer);
    }
    const timer=setTimeout(finish,delay*parts.length+200);
    bubble.addEventListener('pointerdown',finish);
    bubble.addEventListener('focusin',finish);
  }

  /* ---- RAG SUBMIT ---- */
  document.getElementById('ragSubmit').addEventListener('click', async () => {
    if(speech) speech.abort();
    const question  = document.getElementById('ragQuestion').value.trim();
    const isFollowup = document.getElementById('ragFollowup').checked;
    const statusEl  = document.getElementById('ragStatus');
    const submitBtn = document.getElementById('ragSubmit');
    const accountId=window.finragCloud?.session?.user.id;
    const questionEl= document.getElementById('ragQuestion');
    const followupEl= document.getElementById('ragFollowup');
    if (!question) {questionEl.focus();return}
    if(document.body.hasAttribute('data-cloud-history') && !window.finragCloud?.session){
      if(window.finragCloud) window.finragCloud.showAccount();
      else statusEl.textContent='Layanan akun belum siap. Coba muat ulang halaman.';
      return;
    }
    const preSourceIds = getCheckedSources();
    if (!preSourceIds.length) { statusEl.textContent='Pilih minimal satu jurnal sumber.'; return; }

    showConversation();
    $('newChat').disabled=true;
    $('content').disabled=true;
    $('mic').disabled=true;
    submitBtn.disabled=true; questionEl.disabled=true; followupEl.disabled=true;
    statusEl.innerHTML='<span class="thinking" aria-hidden="true"><i></i><i></i><i></i></span> Menelusuri jurnal dan menyusun jawaban…';
    setAgentWorking('FinRAG');
    $('lastRequest').textContent='Permintaan sedang diproses…';

    const userBubble=appendQuestion(question);
    userBubble.classList.add('fresh');
    $('ragMainArea').scrollTop=$('ragMainArea').scrollHeight;
    questionEl.value='';

    try {
      const body = { question, source_ids: preSourceIds };
      if (isFollowup && previousAnsweredQuestion) body.previous_question = previousAnsweredQuestion;
      const headers={'Content-Type':'application/json'};
      if(window.finragCloud) headers.Authorization='Bearer '+window.finragCloud.session.access_token;
      const res = await fetch('/api/fin-rag', { method:'POST', headers, body:JSON.stringify(body) });
      const data = await res.json();
      if(accountId!==window.finragCloud?.session?.user.id)return;
      if(!res.ok) throw new Error(data.message||'Permintaan gagal.');
      statusEl.textContent = data.paragraphs?.length ? data.message || '' : '';

      const resultLabel=data.status==='answered'?'Jawaban diterima':data.message||'Tidak ada jawaban';
      $('lastRequest').textContent=new Date().toLocaleTimeString('id-ID')+' · '+resultLabel;
      const ansBubble=appendAnswer(data);
      if (data.status === 'answered') {
        if (!isFollowup) previousAnsweredQuestion = question;
        followupEl.checked = false;
      }
      await saveTurn(question,preSourceIds,data);
      if(data.status==='answered')revealAnswer(ansBubble);
      const mainArea=document.getElementById('ragMainArea');
      if (mainArea) {
        // Mulai membaca dari awal jawaban meski isinya melebihi tinggi layar.
        mainArea.scrollTop+=ansBubble.getBoundingClientRect().top-mainArea.getBoundingClientRect().top-12;
      }
    } catch(err) {
      $('lastRequest').textContent='Gagal menerima jawaban dari server.';
      userBubble.remove();
      if(!activeChat)showConversation(false);
      questionEl.value=question; statusEl.textContent='Gagal mengirim: '+err.message;
    } finally {
      submitBtn.disabled=false; questionEl.disabled=false;
      followupEl.disabled=!previousAnsweredQuestion;
      $('follow').hidden=!previousAnsweredQuestion;
      $('newChat').disabled=false;
      $('content').disabled=false;
      $('mic').disabled=false;
      setAgentIdle('FinRAG');
      if(accountId!==window.finragCloud?.session?.user.id)newQuery();
      else questionEl.focus({preventScroll:true});
    }
  });

  document.getElementById('ragQuestion').addEventListener('keydown', e=>{
    if (e.key==='Enter'&&!e.shiftKey) { e.preventDefault(); document.getElementById('ragSubmit').click(); }
  });
  loadRagSources();
  // Tautan dari halaman pengenalan hanya mengisi pertanyaan, tanpa mengirimnya.
  syncInfo();
  const target=location.hash.slice(1);
  if(target==='contoh-cbdc'||target==='contoh-bca'){
    setRagQuestion(examples[target==='contoh-cbdc'?0:1][1]);
  } else if(target==='view-komparasi'||target==='view-brankas'){
    switchView(target,document.querySelector('[data-view="'+target+'"]'));
    if(target==='view-komparasi') $('compareInput').value='sentimen Rupiah Digital';
  }

  /* ---- SEARCH ---- */
  async function executeSearch() {
    const q = document.getElementById('queryInput').value.trim(); if (!q) return;
    if (currentMode==='compare') { switchView('view-komparasi',document.querySelector('[data-view="view-komparasi"]')); loadCompareView(q); return; }
    const resultsList=document.getElementById('searchResults');
    const modeLabel={'bm25':'BM25','tfidf':'TF-IDF','semantic':'Semantik FAISS','boolean':'Boolean'};
    resultsList.innerHTML=`<div style="font-size:13px;color:var(--text-3);padding:16px 0;display:flex;align-items:center;gap:8px;"><span class="spinner"></span>Menjalankan ${modeLabel[currentMode]||currentMode}...</div>`;
    const agentMap={'bm25':'BM25','tfidf':'TFIDF','semantic':'FAISS','boolean':'BM25'};
    const ag=agentMap[currentMode]||'BM25'; setAgentWorking(ag);
    try {
      const res=await fetch('/api/search?q='+encodeURIComponent(q)+'&mode='+encodeURIComponent(currentMode)+'&top_k=10');
      const data=await res.json(); const results=data.results||[];
      if (!results.length) { resultsList.innerHTML='<div style="font-size:13px;color:var(--text-3);padding:20px 0;text-align:center;">Tidak ditemukan hasil.</div>'; return; }
      resultsList.innerHTML='';
      results.forEach((r,i)=>{
        const item=document.createElement('div'); item.className='result-item';
        item.innerHTML=`<div class="result-header"><div class="result-title">${r.title}</div><span class="pill score">${data.score_label||'Score'}: ${r.score.toFixed(4)}</span></div>
          <div class="result-meta">${r.authors||''} &bull; ${r.year||''} &bull; ${r.language||''}</div>
          <div class="result-snippet">${r.snippet||''}</div>
          <div style="margin-top:7px;display:flex;gap:5px;align-items:center;">
            <span class="pill rank">#${i+1}</span><span class="doc-id-badge">${r.doc_id}</span>
            ${r.url?`<a href="${r.url}" target="_blank" class="btn-link" style="margin-left:auto;">Sumber \u2197</a>`:''}
            <a href="/fin-rag/pdf/${encodeURIComponent(r.doc_id)}" target="_blank" class="btn-link">PDF</a>
          </div>`;
        resultsList.appendChild(item);
      });
    } catch(e) { resultsList.innerHTML='<div style="color:var(--red);font-size:13px;">Error: '+e.message+'</div>'; }
    finally { setAgentIdle(ag); }
  }

  /* ---- COMPARE ---- */
  async function loadCompareView(query) {
    if (!query) return;
    const area=document.getElementById('compareResultsArea');
    area.innerHTML=`<div style="font-size:13px;color:var(--text-3);padding:16px 0;display:flex;align-items:center;gap:8px;"><span class="spinner"></span>Memproses komparasi 3 metode...</div>`;
    setAgentWorking('BM25'); setAgentWorking('TFIDF'); setAgentWorking('FAISS');
    try {
      const res=await fetch('/api/search?q='+encodeURIComponent(query)+'&mode=compare&top_k=5');
      const data=await res.json();
      const bm25=data.bm25||[]; const sem=data.semantic||[]; const tfidf=data.tfidf||[];
      area.innerHTML=`<div class="compare-grid">
        <div class="compare-col">
          <div class="compare-col-hdr"><div class="compare-col-icon" style="background:var(--accent-bg);"><svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="var(--accent)" stroke-width="1.5"><rect x="1" y="6" width="2" height="5"/><rect x="5" y="3" width="2" height="8"/><rect x="9" y="1" width="2" height="10"/></svg></div><div><h3>BM25</h3><span>k1=1.2 b=0.75</span></div></div>
          ${bm25.slice(0,5).map(r=>`<div style="padding:7px 0;border-bottom:1px solid rgba(0,0,0,0.04);"><strong style="font-size:12px;">[${r.doc_id}]</strong> <span style="color:var(--accent);font-size:10px;">${r.score.toFixed(4)}</span><br><span style="font-size:11px;color:var(--text-3);">${r.title.substring(0,60)}...</span></div>`).join('')}
        </div>
        <div class="compare-col">
          <div class="compare-col-hdr"><div class="compare-col-icon" style="background:var(--green-bg);"><svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="var(--green)" stroke-width="1.5"><circle cx="6" cy="6" r="4"/><circle cx="6" cy="6" r="1.5"/></svg></div><div><h3>Semantik FAISS</h3><span>Multilingual</span></div></div>
          ${sem.slice(0,5).map(r=>`<div style="padding:7px 0;border-bottom:1px solid rgba(0,0,0,0.04);"><strong style="font-size:12px;">[${r.doc_id}]</strong> <span style="color:var(--green);font-size:10px;">${r.score.toFixed(4)}</span><br><span style="font-size:11px;color:var(--text-3);">${r.title.substring(0,60)}...</span></div>`).join('')}
        </div>
        <div class="compare-col">
          <div class="compare-col-hdr"><div class="compare-col-icon" style="background:var(--orange-bg);"><svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="var(--orange)" stroke-width="1.5"><path d="M2 9L5 5l2.5 2.5L11 2"/></svg></div><div><h3>TF-IDF Cosine</h3><span>Log-TF</span></div></div>
          ${tfidf.slice(0,5).map(r=>`<div style="padding:7px 0;border-bottom:1px solid rgba(0,0,0,0.04);"><strong style="font-size:12px;">[${r.doc_id}]</strong> <span style="color:var(--orange);font-size:10px;">${r.score.toFixed(4)}</span><br><span style="font-size:11px;color:var(--text-3);">${r.title.substring(0,60)}...</span></div>`).join('')}
        </div>
      </div>`;
    } catch(e) { area.innerHTML='<div style="color:var(--red);font-size:13px;">Error: '+e.message+'</div>'; }
    finally { setAgentIdle('BM25'); setAgentIdle('TFIDF'); setAgentIdle('FAISS'); }
  }

  /* ---- CORPUS TABLE ---- */
  async function loadCorpusTable() {
    const tbody=document.getElementById('corpusTableBody');
    try {
      const res=await fetch('/api/corpus'); const data=await res.json(); corpusDataCache=data;
      tbody.innerHTML=data.map(item=>`<tr>
        <td><span class="doc-id-badge">${item.doc_id}</span></td>
        <td style="max-width:260px;font-size:12px;font-weight:500;color:var(--text-1);">${item.judul}</td>
        <td style="font-size:11px;">${item.penulis||'-'}</td>
        <td style="font-size:11px;">${item.tahun||'-'}</td>
        <td style="font-size:11px;">${item.bahasa||'-'}</td>
        <td style="font-size:11px;">${item.halaman||'-'}</td>
        <td style="font-size:11px;max-width:100px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${item.sumber_portal||'-'}</td>
        <td>${item.url_akses?`<a href="${item.url_akses}" target="_blank" class="btn-link">Web</a>`:''} <a href="/fin-rag/pdf/${encodeURIComponent(item.doc_id)}" target="_blank" class="btn-link">PDF</a></td>
      </tr>`).join('');
    } catch(err) { tbody.innerHTML=`<tr><td colspan="8" style="text-align:center;color:var(--red);padding:20px;">Error: ${err.message}</td></tr>`; }
  }

  /* ---- VALIDATOR ---- */
  async function loadValidatorData() {
    try {
      const res=await fetch('/api/validator'); const data=await res.json();
      document.getElementById('val-1d').textContent=data.soal_1d;
      document.getElementById('val-2d').textContent=data.soal_2d;
      document.getElementById('val-3f').textContent=data.soal_3f;
    } catch(err) { console.error(err); }
  }

  document.getElementById('queryInput').addEventListener('keydown', e=>{
    if (e.key==='Enter'&&!e.shiftKey) { e.preventDefault(); executeSearch(); }
  });
</script>
</body>
</html>""".replace("@@LOGO@@", FIN_RAG_LOGO)





class FINCRAGRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_POST(self):
        if urllib.parse.urlparse(self.path).path != "/api/fin-rag":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if self.headers.get_content_type() != "application/json" or not 0 < length <= 12_000:
                raise ValueError("Permintaan harus berupa JSON dengan ukuran yang didukung.")
            request = json.loads(self.rfile.read(length))
            if not isinstance(request, dict):
                raise ValueError("Kirim objek JSON berisi pertanyaan.")
            data = get_engines()["rag"].answer(
                request.get("question"), request.get("source_ids"),
                previous_question=request.get("previous_question"),
            )
            status = 200
        except (ValueError, UnicodeError) as error:
            status = 400
            data = {"message": str(error)}

        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html", "/overview", "/overview/"):
            page = OVERVIEW_PAGE.replace("@@COUNT@@", str(len(get_engines()["corpus"])))
            body = page.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if path in ("/chat", "/chat/"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            engines = get_engines()
            rag = engines["rag"]
            label = "Ollama lokal" if rag.provider == "ollama" else "Gemini"
            online_note = ""
            if rag.online_mode:
                label = "Gemini online"
                online_note = (
                    "Mode online memakai Gemini. Ollama hanya tersedia di versi lokal."
                    if rag.api_key else
                    "AI online belum dikonfigurasi. Ollama hanya tersedia di versi lokal."
                )
            semantic = engines["semantic"]
            fields = {
                "RAG_PROVIDER": label,
                "MODEL": rag.model,
                "ONLINE_NOTE": online_note,
                "PROCESSING": (
                    "Ollama memproses pertanyaan dan cuplikan di komputer ini."
                    if rag.provider == "ollama" else
                    "Server mengirim pertanyaan dan cuplikan terpilih ke layanan Gemini."
                ),
                "SEMANTIC": semantic.model_name if semantic.has_st else "TF-IDF dengan TruncatedSVD",
                "LIMIT": MAX_QUESTION_LENGTH,
                "DOCS": len(engines["corpus"]),
                "CHUNKS": len(rag.chunks),
            }
            page = re.sub(r"@@([A-Z_]+)@@", lambda m: escape(str(fields[m[1]])), HTML_PAGE)
            self.wfile.write(page.encode("utf-8"))
            return

        elif path.startswith("/fin-rag/pdf/"):
            doc_id = path.rsplit("/", 1)[-1]
            pdf = CORPUS_DIR / f"{doc_id}.pdf"
            if not re.fullmatch(r"DOC_[0-9]{2}", doc_id) or not pdf.is_file():
                self.send_error(404)
                return
            with pdf.open("rb") as file:
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Length", str(os.fstat(file.fileno()).st_size))
                self.end_headers()
                try:
                    shutil.copyfileobj(file, self.wfile)
                except (BrokenPipeError, ConnectionResetError):
                    return
            return

        elif path == "/api/corpus":
            try:
                with open("metadata_jurnal.json", "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))
            except Exception as e:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(str(e).encode("utf-8"))
            return

        elif path == "/api/validator":
            try:
                import io

                # Tangkap output print validator_bagian_b
                def capture(fn):
                    old_stdout = sys.stdout
                    sys.stdout = buffer = io.StringIO()
                    try:
                        fn()
                    finally:
                        sys.stdout = old_stdout
                    return buffer.getvalue()

                data = {
                    "soal_1d": capture(validasi_soal_1d),
                    "soal_2d": capture(validasi_soal_2d),
                    "soal_3f": capture(validasi_soal_3f) + "\n" + capture(tampilkan_soal_3e_3g)
                }
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))
            except Exception as e:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(str(e).encode("utf-8"))
            return

        elif path == "/api/search":
            qs = urllib.parse.parse_qs(parsed.query)
            q = qs.get("q", [""])[0].strip()
            mode = qs.get("mode", ["bm25"])[0]
            top_k = int(qs.get("top_k", [5])[0])

            eng = get_engines()
            corpus = eng["corpus"]

            # Mekanisme Corrective RAG (CRAG) Abstain Check
            is_abstain, q_tokens, abstain_reason = check_abstain(q, eng)
            response_data: Dict[str, Any] = {"query": q, "mode": mode, "is_abstain": is_abstain}

            if is_abstain:
                response_data["abstain_reason"] = abstain_reason
                response_data["mode_label"] = "Corrective Abstain (Out-of-Domain)"
                response_data["score_label"] = "Status"
                response_data["results"] = []
                response_data["bm25"] = []
                response_data["semantic"] = []
                response_data["tfidf"] = []
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps(response_data, ensure_ascii=False).encode("utf-8"))
                return

            if mode == "compare":
                res_bm25 = eng["bm25"].search(q_tokens, top_k=3)
                res_sem = eng["semantic"].search(q, top_k=3)
                res_tfidf = eng["tfidf"].search(q_tokens, top_k=3)

                def fmt(res_list):
                    return [{"doc_id": d_id, "score": sc, "title": corpus[d_id]["metadata"]["judul"]} for d_id, sc in res_list if sc > 0.0001]

                response_data["bm25"] = fmt(res_bm25)
                response_data["semantic"] = fmt(res_sem)
                response_data["tfidf"] = fmt(res_tfidf)

            elif mode == "boolean":
                response_data["mode_label"] = "Boolean & Phrase Search (Positional Index)"
                response_data["score_label"] = "Eksak"
                is_phrase = q.startswith('"') and q.endswith('"')
                clean_q = q.strip('"').split()
                matched = []

                if is_phrase and len(clean_q) == 2:
                    m = eng["pos_index"].phrase_search_2_words(clean_q[0].lower(), clean_q[1].lower())
                    matched = [item[0] for item in m]
                elif "AND" in q:
                    matched = sorted(list(eng["pos_index"].boolean_and([p.strip().lower() for p in q.split("AND")])))
                elif "OR" in q:
                    matched = sorted(list(eng["pos_index"].boolean_or([p.strip().lower() for p in q.split("OR")])))
                elif "NOT" in q:
                    parts = [p.strip().lower() for p in q.split("NOT")]
                    matched = sorted(list(eng["pos_index"].boolean_not(parts[0], parts[1]))) if len(parts) >= 2 else []
                else:
                    matched = sorted(list(eng["pos_index"].boolean_and(q_tokens)))

                results = []
                for d_id in matched[:top_k]:
                    meta = corpus[d_id]["metadata"]
                    snip = highlight_html(corpus[d_id]["clean_text"], q_tokens)
                    results.append({
                        "doc_id": d_id,
                        "title": meta["judul"],
                        "authors": meta["penulis"],
                        "year": meta["tahun"],
                        "language": meta["bahasa"],
                        "portal": meta["sumber_portal"],
                        "url": meta["url_akses"],
                        "score": 1.0,
                        "snippet": snip
                    })
                response_data["results"] = results

            elif mode == "tfidf":
                response_data["mode_label"] = "TF-IDF (Cosine Similarity From Scratch)"
                response_data["score_label"] = "Cosine"
                raw_res = eng["tfidf"].search(q_tokens, top_k=top_k)
                results = []
                for d_id, score in raw_res:
                    if score <= 0.0001:
                        continue
                    meta = corpus[d_id]["metadata"]
                    snip = highlight_html(corpus[d_id]["clean_text"], q_tokens)
                    results.append({
                        "doc_id": d_id,
                        "title": meta["judul"],
                        "authors": meta["penulis"],
                        "year": meta["tahun"],
                        "language": meta["bahasa"],
                        "portal": meta["sumber_portal"],
                        "url": meta["url_akses"],
                        "score": score,
                        "snippet": snip
                    })
                response_data["results"] = results

            elif mode == "semantic":
                response_data["mode_label"] = "Dense Semantic Retrieval (Multilingual FAISS)"
                response_data["score_label"] = "Semantik"
                raw_res = eng["semantic"].search(q, top_k=top_k)
                results = []
                for d_id, score in raw_res:
                    if score <= 0.0001:
                        continue
                    meta = corpus[d_id]["metadata"]
                    snip = highlight_html(corpus[d_id]["clean_text"], q_tokens)
                    results.append({
                        "doc_id": d_id,
                        "title": meta["judul"],
                        "authors": meta["penulis"],
                        "year": meta["tahun"],
                        "language": meta["bahasa"],
                        "portal": meta["sumber_portal"],
                        "url": meta["url_akses"],
                        "score": score,
                        "snippet": snip
                    })
                response_data["results"] = results

            else:  # bm25
                response_data["mode_label"] = "Okapi BM25 (From Scratch — k1=1.2, b=0.75)"
                response_data["score_label"] = "BM25"
                raw_res = eng["bm25"].search(q_tokens, top_k=top_k)
                results = []
                for d_id, score in raw_res:
                    if score <= 0.0001:
                        continue
                    meta = corpus[d_id]["metadata"]
                    snip = highlight_html(corpus[d_id]["clean_text"], q_tokens)
                    results.append({
                        "doc_id": d_id,
                        "title": meta["judul"],
                        "authors": meta["penulis"],
                        "year": meta["tahun"],
                        "language": meta["bahasa"],
                        "portal": meta["sumber_portal"],
                        "url": meta["url_akses"],
                        "score": score,
                        "snippet": snip
                    })
                response_data["results"] = results

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(response_data, ensure_ascii=False).encode("utf-8"))
            return

        else:
            self.send_response(404)
            self.end_headers()


def run_server(port: int = 7860):
    get_engines()
    server_address = ("127.0.0.1", port)
    httpd = HTTPServer(server_address, FINCRAGRequestHandler)
    print("\n" + "-" * 60)
    print(f"[READY] FIN-CRAG Web Server (Redesain) running at http://127.0.0.1:{port}")
    print("Tekan Ctrl+C untuk menghentikan server.")
    print("-" * 60 + "\n")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[INFO] Server dihentikan.")
        httpd.server_close()


if __name__ == "__main__":
    run_server()
