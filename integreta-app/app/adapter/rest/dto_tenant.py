"""Bentuk tenant di API, dan aturan yang menjaga rahasianya.

Tiga aturan di berkas ini, dan ketiganya ada karena tanpa salah satunya satu
PATCH biasa dari dashboard bisa mematikan integrasi WhatsApp klien yang sedang
hidup:

1. Rahasia TIDAK pernah keluar. Yang dikirim balik cuma `secrets_set` - sudah
   terisi atau belum, bukan isinya.
2. Tidak disebut berarti tidak diubah (`exclude_unset`), bukan dikosongkan.
3. String kosong untuk kolom rahasia DITOLAK 422, bukan diterima diam-diam.

Aturan 2 dan 3 saling menutup satu skenario yang hampir pasti terjadi: UI
memuat formulir, kolom rahasia pulang kosong (benar - lihat aturan 1), pengguna
menyunting nama perusahaan, lalu menyimpan. Tanpa aturan 2, `green_api_token:
""` ikut terkirim dan mendarat di kolomnya; tanpa aturan 3, nilai kosong itu
diterima tanpa suara. Gejalanya bot yang berhenti mengirim pesan, dan 200 OK di
layar orang yang baru saja mengganti nama perusahaan.
"""

from pydantic import BaseModel, Field, SecretStr, field_validator

#: Kolom yang hanya bisa ditulis, tidak pernah dibaca kembali lewat API.
#: admin_api_key_hash sengaja TIDAK ada di sini: ia tidak lewat API sama sekali,
#: dan mekanismenya memang sedang dipensiunkan. Setelannya lewat
#: scripts/tenant_admin.py, dari mesin yang punya akses database.
SECRET_FIELDS = (
    "green_api_token",
    "green_api_webhook_token",
    "whatsapp_access_token",
    "whatsapp_verify_token",
    "whatsapp_app_secret",
)

_SLUG = r"^[a-z0-9][a-z0-9-]{1,62}$"


class _TenantFields(BaseModel):
    """Kolom yang boleh disetel lewat API, semuanya opsional.

    Tipe SecretStr untuk yang rahasia bukan kosmetik: Pydantic menyamarkannya
    otomatis di pesan error validasi, di repr, dan karenanya di log uvicorn dan
    traceback - tempat-tempat yang tidak ada yang sengaja mengirim rahasia ke
    sana, tapi tetap saja sampai."""

    company_name: str | None = Field(default=None, min_length=1)
    is_active: bool | None = None

    whatsapp_provider: str | None = Field(default=None, pattern="^(green_api|meta_cloud)$")
    green_api_url: str | None = None
    green_api_id_instance: str | None = None
    whatsapp_phone_number_id: str | None = None

    green_api_token: SecretStr | None = None
    green_api_webhook_token: SecretStr | None = None
    whatsapp_access_token: SecretStr | None = None
    whatsapp_verify_token: SecretStr | None = None
    whatsapp_app_secret: SecretStr | None = None

    retrieval_top_k: int | None = Field(default=None, ge=1, le=50)
    relevance_threshold: float | None = Field(default=None, ge=0, le=1)
    session_ttl_seconds: int | None = Field(default=None, ge=60, le=86400)
    max_history_turns: int | None = Field(default=None, ge=0, le=50)
    test_whatsapp_numbers: str | None = None

    response_structure_enabled: bool | None = None
    response_wa_normalization_enabled: bool | None = None
    response_closing_enabled: bool | None = None
    response_bold_char: str | None = Field(default=None, min_length=1, max_length=1)
    response_italic_char: str | None = Field(default=None, min_length=1, max_length=1)
    response_max_chars: int | None = Field(default=None, ge=0)
    report_timezone: str | None = Field(default=None, min_length=1)

    @field_validator(*SECRET_FIELDS)
    @classmethod
    def _rahasia_tidak_boleh_kosong(cls, v: SecretStr | None) -> SecretStr | None:
        """String kosong ditolak, bukan diabaikan.

        Mengabaikannya akan menjadikan bug di UI sebagai no-op yang tidak
        kelihatan; menolaknya menjadikannya error yang bisa ditelusuri. Kalau
        yang dimaksud memang mengosongkan kredensial, itu tindakan tersendiri -
        bukan efek samping dari menyimpan formulir."""
        if v is not None and not v.get_secret_value().strip():
            raise ValueError(
                "kosong tidak diterima. Jangan kirim kolom ini kalau tidak ingin "
                "mengubahnya - yang tidak disebut akan dibiarkan apa adanya."
            )
        return v

    def to_columns(self) -> dict:
        """Kolom database dari kolom yang BENAR-BENAR dikirim.

        exclude_unset, bukan exclude_none: keduanya terlihat mirip tapi artinya
        berbeda jauh. exclude_none akan membuang `is_active: null` yang memang
        dikirim, sementara exclude_unset membedakan 'tidak disebut' dari
        'disebut dengan nilai kosong' - dan perbedaan itulah yang melindungi
        kolom yang tidak sedang disunting."""
        data = self.model_dump(exclude_unset=True)
        return {
            k: (v.get_secret_value() if isinstance(v, SecretStr) else v)
            for k, v in data.items()
            if v is not None
        }


class TenantIn(_TenantFields):
    """Tenant baru.

    slug dan display_name wajib; sisanya memakai DEFAULT dari skema. slug tidak
    muncul di TenantUpdate karena ia ada di URL webhook yang sudah didaftarkan
    ke gerbang WhatsApp - menggantinya menghentikan semua pesan masuk tanpa
    error di mana pun."""

    slug: str = Field(pattern=_SLUG)
    display_name: str = Field(min_length=1)


class TenantUpdate(_TenantFields):
    """Perubahan sebagian. Semua kolom opsional - lihat to_columns()."""

    display_name: str | None = Field(default=None, min_length=1)


class TenantOut(BaseModel):
    """Tenant sebagaimana boleh dilihat dari luar.

    Tidak ada satu pun nilai rahasia di sini. `secrets_set` menjawab pertanyaan
    yang sebenarnya ingin dijawab UI - 'sudah diisi belum?' - tanpa menjawab
    pertanyaan yang tidak seharusnya ditanyakan."""

    id: int
    slug: str
    display_name: str
    company_name: str
    is_active: bool

    whatsapp_provider: str
    green_api_url: str
    green_api_id_instance: str | None
    whatsapp_phone_number_id: str | None

    retrieval_top_k: int
    relevance_threshold: float
    session_ttl_seconds: int
    max_history_turns: int
    test_whatsapp_numbers: str

    response_structure_enabled: bool
    response_wa_normalization_enabled: bool
    response_closing_enabled: bool
    response_bold_char: str
    response_italic_char: str
    response_max_chars: int
    report_timezone: str

    #: Kolom rahasia mana yang sudah terisi. Statusnya, tidak pernah nilainya.
    secrets_set: dict[str, bool]
    #: Apakah tenant ini punya X-Admin-Key. Mekanismenya sedang dipensiunkan,
    #: tapi selama masih ada, "sudah disetel atau belum" tetap perlu terlihat.
    admin_key_set: bool
    #: Alamat yang harus didaftarkan di konsol gerbang WhatsApp.
    webhook_path: str

    @classmethod
    def dari(cls, tenant) -> "TenantOut":
        aman = tenant.public()
        return cls(
            **{k: v for k, v in aman.items() if k in cls.model_fields},
            secrets_set={f: bool(getattr(tenant, f)) for f in SECRET_FIELDS},
            admin_key_set=bool(tenant.admin_api_key_hash),
            webhook_path=f"/webhook/{tenant.slug}",
        )
