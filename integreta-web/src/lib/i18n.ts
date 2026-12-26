/**
 * Bahasa kerangka dashboard (sidebar, top bar, judul tab) dan halaman login.
 *
 * SENGAJA tidak mencakup isi tiap halaman (tabel karyawan, form dokumen,
 * transkrip percakapan, dst) - itu cakupan jauh lebih besar yang belum
 * disentuh di sini. Yang diterjemahkan hanya yang tampil di SETIAP halaman:
 * sidebar, top bar, dan layar login.
 *
 * Satu objek per bahasa, bentuknya harus identik - itu yang dijamin `satisfies
 * typeof en` di bawah, supaya menambah kunci ke satu bahasa dan lupa yang lain
 * ketahuan saat build, bukan saat seseorang membuka dashboard dalam bahasa
 * yang kurang.
 */

export type Locale = "en" | "id";

/** Nama cookie, HARUS sama persis dengan yang dibaca
 * keycloak/themes/integreta/login/resources/js/integreta.js dan dikirim
 * sebagai parameter `ui_locales` oleh src/app/api/auth/login/route.ts - tiga
 * tempat berbeda yang sepakat soal satu nama ini tanpa impor yang
 * menghubungkannya, persis seperti integreta_theme untuk tema gelap/terang. */
export const LOCALE_COOKIE = "integreta_locale";

/** Default Inggris, sesuai permintaan - beda dari tema gelap/terang yang
 * defaultnya "ikuti sistem". Bahasa tidak punya sinyal sistem yang bisa
 * dipercaya di sini (navigator.language bisa saja "id" di laptop siapa pun
 * yang kebetulan memasang Windows berbahasa Indonesia), jadi dipilih satu
 * default yang pasti, bukan ditebak. */
export const DEFAULT_LOCALE: Locale = "en";

/** Satu tahun, sama seperti cookie tema - preferensi bahasa bukan sesuatu
 * yang perlu diminta ulang. */
export const LOCALE_COOKIE_MAX_AGE = 60 * 60 * 24 * 365;

export function parseLocale(value: string | undefined | null): Locale {
  return value === "id" ? "id" : DEFAULT_LOCALE;
}

const en = {
  brand: "Integreta",
  brandSubtitle: "Admin Dashboard",
  nav: {
    groups: {
      conversations: "Conversations",
      contentPeople: "Content & People",
      monitoring: "Monitoring",
      administration: "Administration",
    },
    agent: "Agent",
    broadcast: "Broadcast",
    chatTest: "Chat Test",
    documents: "Documents",
    employees: "Employees",
    conversationLog: "Conversation Log",
    activeSessions: "Active Sessions",
    settings: "Settings",
    tenants: "Tenants",
  },
  theme: {
    groupLabel: "Display theme",
    light: "Light",
    system: "Follow system",
    dark: "Dark",
  },
  language: {
    groupLabel: "Language",
    en: "English",
    id: "Indonesian",
  },
  tenantSwitcher: {
    label: "Tenant",
    loading: "tenant...",
    unselected: "(not selected)",
    inactiveSuffix: " - inactive",
  },
  userMenu: {
    superuser: "Superuser",
    logout: "Log out",
    loggingOut: "Logging out...",
  },
  tenantGuard: {
    title: "Select a tenant first.",
    body: "As a superuser, pick a tenant from the dropdown in the top right to see this page's data - each tenant has its own agents, documents, and employees, so nothing can be shown before one is selected.",
  },
  metadata: {
    title: "Integreta Dashboard",
    description: "Admin dashboard for Integreta Company Regulations",
  },
  login: {
    noTenant: {
      title: "This account isn't linked to any tenant yet.",
      body: "The account exists and the password is correct, but the 'tenant' attribute in Keycloak is still empty, so there's no company data to open. Ask an administrator to fill it in, on this user's Attributes tab in the Keycloak console.",
    },
    generic: {
      title: "Login didn't go through.",
      body: "Try again. If it keeps happening, check the server log for the reason.",
    },
    retry: "Try logging in again",
  },
};

const id: typeof en = {
  brand: "Integreta",
  brandSubtitle: "Dashboard Admin",
  nav: {
    groups: {
      conversations: "Percakapan",
      contentPeople: "Isi & Orang",
      monitoring: "Pemantauan",
      administration: "Administrasi",
    },
    agent: "Agent",
    broadcast: "Broadcast",
    chatTest: "Uji Chat",
    documents: "Dokumen",
    employees: "Karyawan",
    conversationLog: "Log Percakapan",
    activeSessions: "Sesi Aktif",
    settings: "Pengaturan",
    tenants: "Tenant",
  },
  theme: {
    groupLabel: "Tema tampilan",
    light: "Terang",
    system: "Ikuti sistem",
    dark: "Gelap",
  },
  language: {
    groupLabel: "Bahasa",
    en: "Inggris",
    id: "Indonesia",
  },
  tenantSwitcher: {
    label: "Tenant",
    loading: "tenant...",
    unselected: "(belum dipilih)",
    inactiveSuffix: " - nonaktif",
  },
  userMenu: {
    superuser: "Superuser",
    logout: "Keluar",
    loggingOut: "Keluar...",
  },
  tenantGuard: {
    title: "Pilih tenant dahulu.",
    body: "Sebagai superuser, pilih tenant lewat dropdown di kanan atas untuk melihat data halaman ini - setiap tenant punya agent, dokumen, dan karyawannya sendiri, jadi tidak ada yang bisa ditampilkan sebelum satu dipilih.",
  },
  metadata: {
    title: "Integreta Dashboard",
    description: "Dashboard admin untuk Integreta Company Regulations",
  },
  login: {
    noTenant: {
      title: "Akun ini belum ditautkan ke tenant mana pun.",
      body: "Akunnya ada dan sandinya benar, tapi atribut 'tenant' di Keycloak masih kosong - jadi tidak ada data perusahaan yang bisa dibuka. Minta administrator mengisinya di konsol Keycloak, pada tab Attributes pengguna ini.",
    },
    generic: {
      title: "Login tidak selesai.",
      body: "Coba sekali lagi. Kalau terus berulang, lihat log server untuk alasannya.",
    },
    retry: "Coba masuk lagi",
  },
};

export const shell: Record<Locale, typeof en> = { en, id };

export function t(locale: Locale) {
  return shell[locale];
}
