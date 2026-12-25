"""Fire 42 questions (9-50) concurrently straight at the RAG pipeline.

It skips the WhatsApp registration and session gate on purpose: the point is to
judge answer quality, not the queue and worker, which are validated elsewhere.
Each question uses its own session_id so histories never mix between
independent questions.

Run from the project root:
    python scripts/concurrent_test_9_50.py
"""

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.usecase.chat import ask  # noqa: E402

QUESTIONS = {
    9: "Bagaimana prosedur yang harus dilakukan karyawan ketika terlambat masuk kerja?",
    10: "Apa yang harus dilakukan apabila sistem absensi perusahaan mengalami gangguan?",
    11: "Apakah karyawan diperbolehkan melakukan titip absen kepada rekan kerja? Jelaskan.",
    12: "Bagaimana prosedur pengajuan cuti yang benar?",
    13: "Apa yang harus dilakukan karyawan ketika mengalami sakit dan tidak dapat bekerja?",
    14: "Apa persyaratan utama sebelum karyawan melaksanakan kerja lembur?",
    15: "Bagaimana perusahaan seharusnya mengatur kompensasi dan jadwal on-call?",
    16: "Apakah komunikasi pekerjaan di luar jam kerja selalu menjadi kewajiban karyawan? Jelaskan.",
    17: "Bagaimana cara menyampaikan perubahan kebutuhan klien agar dapat ditindaklanjuti secara resmi?",
    18: "Mengapa karyawan tidak diperbolehkan menjanjikan fitur atau jadwal proyek tanpa kewenangan?",
    19: "Apa yang harus dilakukan ketika pekerjaan mengalami hambatan yang berpotensi menyebabkan keterlambatan?",
    20: "Apa saja informasi yang sebaiknya dicantumkan dalam laporan progres proyek?",
    21: "Apa yang dimaksud dengan change request?",
    22: "Bagaimana cara menangani instruksi klien yang bertentangan dengan kebijakan perusahaan?",
    23: "Mengapa keputusan penting dalam proyek harus didokumentasikan?",
    24: "Apa yang harus dilakukan ketika karyawan tidak memahami ruang lingkup pekerjaan yang diberikan?",
    25: "Di mana source code proyek wajib disimpan?",
    26: "Apakah source code klien boleh diunggah ke repository publik? Jelaskan.",
    27: "Mengapa credential tidak boleh disimpan secara langsung dalam source code?",
    28: "Apa tujuan code review sebelum perubahan kode digabungkan?",
    29: "Mengapa pengujian perangkat lunak harus dilakukan sebelum deployment?",
    30: "Apa yang dimaksud dengan rollback plan dan kapan diperlukan?",
    31: "Apakah developer diperbolehkan melakukan perubahan langsung pada server produksi tanpa otorisasi?",
    32: "Apa prinsip least privilege dalam pengelolaan akses sistem?",
    33: "Bagaimana prosedur yang benar ketika karyawan membutuhkan akses ke database produksi?",
    34: "Apa yang harus dilakukan sebelum menjalankan query database yang berpotensi mengganggu layanan?",
    35: "Apa yang harus dilakukan ketika menemukan kerentanan keamanan pada sistem klien?",
    36: "Apa yang dimaksud dengan incident management dan mengapa proses tersebut penting?",
    37: "Apakah source code rahasia boleh dimasukkan ke layanan AI publik tanpa persetujuan? Jelaskan.",
    38: "Mengapa hasil kode yang dihasilkan AI tetap harus diperiksa dan diuji?",
    39: "Bagaimana cara menggunakan data produksi untuk kebutuhan pengujian secara aman?",
    40: "Apa yang harus dilakukan apabila karyawan secara tidak sengaja membagikan credential kepada pihak yang tidak berwenang?",
    41: "Apakah karyawan diperbolehkan menggunakan source code proyek perusahaan untuk pekerjaan sampingan?",
    42: "Apakah screenshot sistem klien boleh digunakan sebagai portofolio pribadi tanpa persetujuan?",
    43: "Bagaimana kewajiban karyawan terhadap informasi rahasia setelah hubungan kerja berakhir?",
    44: "Sebutkan tiga contoh pelanggaran ringan, sedang, dan berat dalam Peraturan Perusahaan.",
    45: "Apa saja faktor yang harus dipertimbangkan sebelum perusahaan memberikan tindakan disiplin?",
    46: "Bagaimana prosedur pemeriksaan terhadap dugaan pelanggaran yang dilakukan karyawan?",
    47: "Apa saja yang harus disiapkan dalam proses serah terima pekerjaan ketika karyawan mengundurkan diri?",
    48: "Seorang developer menemukan bug kritis di production pada pukul 23.00. Apa langkah yang seharusnya dilakukan?",
    49: "Seorang klien meminta developer menyalin database produksi ke laptop pribadi untuk analisis. Bagaimana developer harus merespons?",
    50: "Seorang karyawan menggunakan source code perusahaan untuk proyek freelance tanpa izin. Aturan apa yang dilanggar dan apa konsekuensi yang mungkin diterapkan?",
}


def run_one(number: int, question: str) -> dict:
    session_id = f"concurrent-test-{number}"
    start = time.monotonic()
    try:
        result = ask(session_id=session_id, question=question)
        elapsed = time.monotonic() - start
        return {
            "number": number,
            "question": question,
            "answer": result.answer,
            "escalated": result.escalated,
            "top_similarity": result.top_similarity,
            "model": result.usage.model if result.usage else None,
            "elapsed": elapsed,
            "error": None,
        }
    except Exception as e:
        elapsed = time.monotonic() - start
        return {
            "number": number,
            "question": question,
            "answer": None,
            "escalated": None,
            "top_similarity": None,
            "model": None,
            "elapsed": elapsed,
            "error": f"{type(e).__name__}: {e}",
        }


def _write_result_block(f, r: dict) -> None:
    f.write(f"## Soal {r['number']}\n\n")
    f.write(f"**Pertanyaan:** {r['question']}\n\n")
    if r["error"]:
        f.write(f"**ERROR:** {r['error']}\n\n")
    else:
        f.write(f"**Jawaban:**\n\n{r['answer']}\n\n")
        f.write(
            f"_escalated={r['escalated']} | top_similarity={r['top_similarity']:.4f} | "
            f"model={r['model']} | durasi_proses={r['elapsed']:.1f}s_\n\n"
        )
    f.write("---\n\n")
    f.flush()


def main():
    concurrency = 5
    results: list[dict] = []
    overall_start = time.monotonic()

    # StepResult disimpan di dalam project (bukan temp), dan DIAPPEND PER SOAL SELESAI
    # written as each one finishes rather than at the end, so stopping the
    # run midway still leaves the completed questions on disk.
    out_path = os.path.join(os.path.dirname(__file__), "..", "test_results", "concurrent_test_9-50.md")
    out_path = os.path.normpath(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    with open(out_path, "w", encoding="utf-8") as f, \
         ThreadPoolExecutor(max_workers=concurrency) as executor:
        f.write("# StepResult test concurrent soal 9-50\n\n")
        f.write(f"concurrency={concurrency} | mulai={time.strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        f.write("---\n\n")
        f.flush()

        futures = {executor.submit(run_one, n, q): n for n, q in QUESTIONS.items()}
        for future in as_completed(futures):
            r = future.result()
            results.append(r)
            status = "ERROR" if r["error"] else ("ESCALATED" if r["escalated"] else "OK")
            print(
                f"[{time.monotonic() - overall_start:6.1f}s] soal {r['number']:>2} selesai | "
                f"{status} | durasi_proses={r['elapsed']:.1f}s"
            )
            _write_result_block(f, r)

        n_error = sum(1 for r in results if r["error"])
        n_escalated = sum(1 for r in results if r["escalated"])
        n_ok = len(results) - n_error - n_escalated
        f.write(
            f"## Ringkasan\n\nTotal: {len(results)} | OK: {n_ok} | Escalated: {n_escalated} | "
            f"Error: {n_error}\nTotal waktu: {time.monotonic() - overall_start:.1f}s "
            f"dengan concurrency={concurrency}\n"
        )

    print()
    print(f"Selesai dalam {time.monotonic() - overall_start:.1f}s")
    print(f"OK={n_ok} ESCALATED={n_escalated} ERROR={n_error}")
    print(f"StepResult lengkap: {out_path}")


if __name__ == "__main__":
    main()
