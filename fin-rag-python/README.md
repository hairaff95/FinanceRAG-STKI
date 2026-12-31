# FIN RAG Python

Versi tanya jawab jurnal finansial dengan sitasi PDF.

## Deploy ke Vercel dan Supabase

1. Buat proyek Supabase dan jalankan migrasi
   `supabase/migrations/202612310001_chat_turns.sql` di SQL Editor.
2. Di Supabase Auth, aktifkan provider Email. Atur Site URL ke domain Vercel
   dan izinkan redirect ke `https://domain-proyek.vercel.app/chat` untuk
   konfirmasi pendaftaran.
3. Pilih branch ini, tetapkan **Root Directory** ke `fin-rag-python`, lalu pilih preset **Flask** di Vercel. Gunakan variabel
   environment berikut pada lingkungan yang akan digunakan.

   | Variabel | Nilai |
   |---|---|
   | `FIN_RAG_MODE` | `online` |
   | `GEMINI_API_KEY` | Key backend dari proyek Google AI Studio Free Tier |
   | `SUPABASE_URL` | URL proyek `https://<ref>.supabase.co` |
   | `SUPABASE_PUBLISHABLE_KEY` | Key Supabase dengan awalan `sb_publishable_` |

4. Buka `/chat`, pilih **Akun**, lalu daftar atau masuk. Kirim satu pertanyaan
   dan muat ulang halaman untuk memeriksa riwayat.

Riwayat cloud tersimpan per akun. Percakapan yang sebelumnya tersimpan di
browser lokal tidak dimigrasikan otomatis. Build Vercel memakai pencarian
semantik TF-IDF dengan TruncatedSVD agar dependensi model tetap ringan.

Mode offline dapat dijalankan dari direktori proyek dengan
`FIN_RAG_MODE=offline python3 redesain/app_web_redesain.py`.
