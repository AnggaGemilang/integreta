#!/usr/bin/env bash
#
# Memasang bagian Keycloak yang TIDAK boleh ter-commit: client secret dan
# pengguna beserta sandinya. Strukturnya (realm, role, client, mapper) datang
# dari keycloak/realm-integreta.json yang diimpor saat container pertama kali
# jalan; berkas itu sengaja kosong dari secret karena repo ini publik.
#
# Aman dijalankan berulang kali - yang sudah ada diperbarui, bukan digandakan.
#
#     ./scripts/keycloak_bootstrap.sh
#
# Semua nilainya dibaca dari .env. Lihat .env.example untuk daftarnya.

set -euo pipefail

cd "$(dirname "$0")/.."

if [[ ! -f .env ]]; then
  echo "FATAL: .env tidak ada. Salin dari .env.example dulu." >&2
  exit 1
fi

# .env dibaca baris per baris, BUKAN lewat `source`. Berkas ini punya nilai tak
# berkutip yang mengandung spasi (COMPANY_NAME, misalnya), dan `source` akan
# mencoba menjalankan kata keduanya sebagai perintah. Docker Compose memaafkan
# bentuk itu, bash tidak - jadi di sini nilainya diambil apa adanya, tanpa
# dievaluasi shell sama sekali.
env_get() {
  local line
  line=$(grep -m1 "^$1=" .env || true)
  [[ -z "$line" ]] && return 1
  printf '%s' "${line#*=}"
}

env_need() {
  local value
  value=$(env_get "$1") || { echo "FATAL: $1 belum ada di .env" >&2; exit 1; }
  [[ -z "$value" ]] && { echo "FATAL: $1 kosong di .env" >&2; exit 1; }
  printf '%s' "$value"
}

KEYCLOAK_ADMIN_PASSWORD=$(env_need KEYCLOAK_ADMIN_PASSWORD)
KEYCLOAK_CLIENT_SECRET=$(env_need KEYCLOAK_CLIENT_SECRET)
KEYCLOAK_SEED_SUPERUSER_PASSWORD=$(env_need KEYCLOAK_SEED_SUPERUSER_PASSWORD)
KEYCLOAK_SEED_COMPANY_PASSWORD=$(env_need KEYCLOAK_SEED_COMPANY_PASSWORD)
KEYCLOAK_PUBLIC_URL=$(env_get KEYCLOAK_PUBLIC_URL || echo "http://localhost:8080")

ADMIN_USER=$(env_get KEYCLOAK_ADMIN_USER || echo admin)
SUPER_USER=$(env_get KEYCLOAK_SEED_SUPERUSER || echo super)
COMPANY_USER=$(env_get KEYCLOAK_SEED_COMPANY_USER || echo demo)
COMPANY_TENANT=$(env_get KEYCLOAK_SEED_COMPANY_TENANT || echo default)
REALM=integreta
CLIENT_ID=integreta-dashboard

kc() { docker compose exec -T keycloak /opt/keycloak/bin/kcadm.sh "$@"; }

echo "==> Menunggu Keycloak siap"
for i in $(seq 1 90); do
  if kc get serverinfo -r master --fields systemInfo >/dev/null 2>&1; then break; fi
  if [[ $i -eq 1 ]]; then
    # Login sekali; kcadm menyimpan tokennya di dalam container.
    kc config credentials --server http://localhost:8080 --realm master \
       --user "$ADMIN_USER" --password "$KEYCLOAK_ADMIN_PASSWORD" >/dev/null 2>&1 || true
  fi
  sleep 2
  kc config credentials --server http://localhost:8080 --realm master \
     --user "$ADMIN_USER" --password "$KEYCLOAK_ADMIN_PASSWORD" >/dev/null 2>&1 || true
done

kc config credentials --server http://localhost:8080 --realm master \
   --user "$ADMIN_USER" --password "$KEYCLOAK_ADMIN_PASSWORD" >/dev/null

echo "==> Menyelaraskan setelan realm"
# realm-integreta.json HANYA dibaca saat container pertama kali jalan dengan
# database kosong - setelah itu --import-realm tidak melakukan apa-apa. Jadi
# setelan yang ditambahkan ke berkas itu belakangan tidak akan pernah sampai ke
# realm yang sudah ada kecuali disetel di sini juga. Yang di bawah ini harus
# tetap sama dengan isi berkasnya.
kc update "realms/$REALM" \
  -s loginTheme=integreta \
  -s internationalizationEnabled=true \
  -s 'supportedLocales=["id","en"]' \
  -s defaultLocale=id >/dev/null

echo "==> Memasang client secret"
CLIENT_UUID=$(kc get clients -r "$REALM" -q clientId="$CLIENT_ID" --fields id --format csv --noquotes | tr -d '\r')
if [[ -z "$CLIENT_UUID" ]]; then
  echo "FATAL: client '$CLIENT_ID' tidak ada. Realm belum terimpor?" >&2
  echo "       Cek: docker compose logs keycloak | grep -i import" >&2
  exit 1
fi
kc update "clients/$CLIENT_UUID" -r "$REALM" -s "secret=$KEYCLOAK_CLIENT_SECRET" >/dev/null

# $1 username, $2 password, $3 realm role, $4 nilai atribut tenant (boleh kosong)
upsert_user() {
  local username="$1" password="$2" role="$3" tenant="${4:-}"
  local uid attrs=""

  [[ -n "$tenant" ]] && attrs="-s attributes.tenant=$tenant"

  uid=$(kc get users -r "$REALM" -q "exact=true" -q "username=$username" --fields id --format csv --noquotes | tr -d '\r')

  if [[ -z "$uid" ]]; then
    echo "==> Membuat pengguna '$username'"
    # shellcheck disable=SC2086
    kc create users -r "$REALM" -s "username=$username" -s enabled=true -s emailVerified=true $attrs >/dev/null
    uid=$(kc get users -r "$REALM" -q "exact=true" -q "username=$username" --fields id --format csv --noquotes | tr -d '\r')
  else
    echo "==> Memperbarui pengguna '$username'"
    # shellcheck disable=SC2086
    kc update "users/$uid" -r "$REALM" -s enabled=true $attrs >/dev/null
  fi

  kc set-password -r "$REALM" --userid "$uid" --new-password "$password" >/dev/null
  # add-roles tidak menggandakan kalau role-nya sudah menempel.
  kc add-roles -r "$REALM" --uusername "$username" --rolename "$role" >/dev/null
}

upsert_user "$SUPER_USER"   "$KEYCLOAK_SEED_SUPERUSER_PASSWORD" superuser ""
# Atribut tenant WAJIB untuk role company. Tanpa itu backend menjawab 403 -
# sengaja, karena alternatifnya (jatuh ke tenant mana pun) adalah pengambilalihan
# tenant. Lihat require_tenant() di app/adapter/rest/deps.py.
upsert_user "$COMPANY_USER" "$KEYCLOAK_SEED_COMPANY_PASSWORD"   company   "$COMPANY_TENANT"

echo
echo "Selesai."
echo "  Konsol admin : ${KEYCLOAK_PUBLIC_URL}/admin"
echo "  Realm        : $REALM"
echo "  superuser    : $SUPER_USER"
echo "  company      : $COMPANY_USER (tenant=$COMPANY_TENANT)"
