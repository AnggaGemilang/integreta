from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    # Used in the HR system prompt.
    company_name: str = "perusahaan"
    app_port: int = 8000
    log_level: str = "INFO"

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "integreta"
    postgres_user: str = "integreta"
    postgres_password: str = "integreta"

    redis_url: str = "redis://localhost:6379/0"

    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "openrouter/free"
    # Output token budget per attempt. Free reasoning models spend most of it
    # thinking before they write, so a stricter prompt needs a larger number.
    # :free models cost nothing, so raising it only adds waiting time.
    llm_max_tokens: int = 6000
    # Reasoning token cap. 0 leaves it to the model. Set so there is always
    # budget left for the answer itself - the root of the "empty content" bug.
    llm_reasoning_max_tokens: int = 1500
    # Timeout for a single call to the provider.
    llm_timeout_seconds: float = 30.0
    # Budget for the WHOLE answer-writing process, retries included. Without
    # it, the per-call timeout times the attempt count times the SDK's own
    # retries left a user waiting over three minutes - measured 25 Dec 2026.
    # Better to apologise quickly than to leave someone waiting in the dark.
    llm_total_budget_seconds: float = 90.0

    voyage_api_key: str = ""
    voyage_model: str = "voyage-4-lite"
    embedding_dim: int = 1024

    # "green_api" for development, "meta_cloud" for production.
    whatsapp_provider: str = "green_api"

    green_api_url: str = "https://api.green-api.com"
    green_api_id_instance: str = ""
    green_api_token: str = ""
    # What Green API sends in the Authorization header when webhooks are used.
    # Empty skips verification - local development only.
    green_api_webhook_token: str = ""

    whatsapp_api_version: str = "v21.0"
    whatsapp_phone_number_id: str = ""
    whatsapp_access_token: str = ""
    whatsapp_verify_token: str = "change-me"
    whatsapp_app_secret: str = ""

    # --- Speech to text --------------------------------------------------
    # "cloudflare" (free, 10k Neurons/day) or "openrouter" (paid per second of
    # audio). Changing this value is all it takes to switch providers.
    stt_provider: str = "cloudflare"
    stt_language: str = "id"

    cloudflare_account_id: str = ""
    cloudflare_api_token: str = ""
    cloudflare_stt_model: str = "@cf/openai/whisper-large-v3-turbo"

    openrouter_stt_model: str = "openai/whisper-large-v3"

    voice_max_bytes: int = 10_485_760
    # The hosts where the WhatsApp gateway stores media. Download URLs come
    # from a third party, so only hosts listed here are fetched - everything
    # else is refused, as an SSRF guard.
    voice_allowed_media_hosts: str = (
        "https://sw-media.storage.greenapi.net,"
        "https://sw-media.storage.yandexcloud.net,"
        "https://do-media-7107.fra1.digitaloceanspaces.com"
    )

    retrieval_top_k: int = 5
    # This threshold does NOT decide answered versus escalated - see
    # app/core/domain/guardrail.should_escalate(). Its only job is to filter
    # the genuinely empty cases so they do not waste an LLM call. Relevance is
    # judged by the accuracy protocol in the system prompt.
    relevance_threshold: float = 0.15
    session_ttl_seconds: int = 1800
    max_history_turns: int = 4
    chunk_size_chars: int = 1200
    chunk_overlap_chars: int = 150

    # Internal numbers used for trying things out, comma separated. Sessions
    # and attempts from these are marked as test data so they do not pollute
    # the reports - without it, our own trials count as participants.
    test_whatsapp_numbers: str = ""

    # --- Keycloak --------------------------------------------------------
    # Satu nilai untuk semua tenant: tenant dibedakan oleh klaim DI DALAM token,
    # bukan oleh realm yang berbeda. Jadi ini memang milik deployment, bukan
    # milik klien, dan tempatnya di sini - bukan di tabel tenants.
    #
    # Kosongnya keycloak_issuer berarti TIDAK ADA permintaan yang bisa
    # diautentikasi - seluruh API menjawab 401. Tidak ada jalur cadangan, dan
    # itu disengaja.
    keycloak_issuer: str = ""
    # Klaim `aud` yang wajib ada. JANGAN dikosongkan: Keycloak selalu
    # menyertakan "account" di aud, jadi "asal ada aud" tidak memisahkan
    # apa pun - token milik client lain di realm yang sama akan lolos.
    keycloak_audience: str = "integreta-api"
    # Tempat mengambil kunci publik. SENGAJA terpisah dari issuer: issuer
    # adalah alamat yang dilihat browser (dan yang tertulis di token),
    # sedangkan ini alamat yang bisa dicapai container api dari dalam jaringan
    # docker. Menyamakan keduanya adalah cara paling umum setup ini gagal.
    keycloak_jwks_url: str = ""
    # Toleransi selisih jam saat memeriksa exp/iat, dalam detik.
    keycloak_leeway_seconds: int = 30

    # /docs, /redoc, dan /openapi.json. MATI secara bawaan, dan ini satu-satunya
    # jalan menyalakannya - karena rute itu didaftarkan FastAPI di luar rantai
    # dependency aplikasi, jadi gerbang require_authenticated TIDAK berlaku
    # padanya. Menyalakannya berarti bentuk seluruh API bisa dibaca siapa pun
    # yang bisa menjangkau port ini, dan lewat tunnel cloudflare itu berarti
    # internet. Swagger UI juga tidak akan berguna begitu auth menyala: browser
    # tidak punya tempat menaruh Bearer token untuk permintaan biasa.
    api_docs_enabled: bool = False

    # Origins allowed to call the API from a browser, comma separated. Empty
    # disables CORS. Empty by default because the dashboard is designed to call
    # through a server-side proxy: memanggil langsung dari browser berarti
    # token Keycloak harus dipegang JavaScript halaman, tempat ia bisa dibaca
    # siapa saja yang bisa menyuntikkan skrip.
    cors_allow_origins: str = ""

    # --- Report export ---------------------------------------------------
    # A report is an EXPORT, not storage: Postgres stays the source of truth
    # and re-running an export is always safe.
    #   "excel" an .xlsx file on this machine (default)
    #   "none"  writes nowhere, only counts
    report_provider: str = "excel"
    report_excel_path: str = "reports/laporan-integreta.xlsx"
    # A guard so one export cannot balloon unnoticed. If it is exceeded the
    # export stops with a clear message rather than being silently cut short.
    report_max_rows: int = 5000
    # The timezone written into reports. Timestamps are stored in UTC; the
    # people reading the reports work in local time.
    report_timezone: str = "Asia/Jakarta"

    response_structure_enabled: bool = True
    response_wa_normalization_enabled: bool = True
    response_closing_enabled: bool = True
    response_bold_char: str = "*"
    response_italic_char: str = "_"
    response_max_chars: int = 0

    @property
    def test_numbers(self) -> frozenset[str]:
        return frozenset(
            n.strip() for n in self.test_whatsapp_numbers.split(",") if n.strip()
        )

    @property
    def postgres_dsn(self) -> str:
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
