"""Fixed session-lifecycle text: the greeting, the sign-off, failure notices.

These live in the domain rather than in an adapter because the sentences are
part of the agreed behaviour, not a technical detail. The wording stays in
Indonesian on purpose: it is what employees read on WhatsApp.

Lesson-specific text stays with the lesson use case, because it changes along
with the lesson flow rather than with the session lifecycle.
"""

WELCOME_MESSAGE = (
    "Selamat datang di Integreta Company Regulations. Saya asisten AI yang siap membantu menjawab pertanyaan "
    "Anda terkait peraturan dan SOP perusahaan. Silakan ketik pertanyaan Anda."
)

NOT_REGISTERED_MESSAGE = (
    "Nomor Anda belum terdaftar untuk menggunakan layanan ini. Silakan hubungi tim HR/IT "
    "untuk mendaftarkan nomor Anda."
)

# Sent when the user types SUDAH. This module holds every fixed message of the
# session lifecycle, not only the greeting.
SESSION_END_MESSAGE = "Terima kasih sudah menghubungi Integreta Company Regulations."

NOTHING_TO_SUBMIT_MESSAGE = (
    "Tidak ada pesan suara yang menunggu dikirim. Silakan ketik pertanyaannya "
    "langsung, atau kirim pesan suara dulu."
)

VOICE_FAILED_MESSAGE = (
    "Maaf, pesan suaranya belum bisa saya proses. Silakan ketik pertanyaannya ya."
)


def voice_confirmation_message(transcript: str) -> str:
    """Show the transcript and ask for confirmation before acting on it.

    Transcription mishears, and HR questions turn on numbers. Better to let the
    user correct it than to answer a question we heard wrong."""
    return (
        f"Saya dengar: \"{transcript}\"\n"
        "\n"
        "Ketik *KIRIM* kalau sudah benar, atau ketik ulang pertanyaannya."
    )


# Sent when no answer could be composed at all - the model returned empty
# content repeatedly, or the time budget ran out. It lives in the domain rather
# than in the LLM adapter because answer_outcome has to recognise it without
# knowing which model provider is in use.
FALLBACK_ANSWER = (
    "Maaf, terjadi kendala saat menyusun jawaban. Silakan coba tanyakan ulang, "
    "atau hubungi tim HR/compliance kalau masalah ini berulang."
)
