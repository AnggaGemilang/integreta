/*
 * Dua pekerjaan terpisah, keduanya berjalan sekali, di satu berkas.
 *
 * 1. Tema gelap/terang - harus dikerjakan SEKARANG, sebelum DOMContentLoaded,
 *    karena ini <script> klasik di <head> (lihat theme.properties) yang
 *    dijalankan sinkron saat parsing - persis seperti THEME_BOOTSTRAP di
 *    dashboard Next. Menundanya ke DOMContentLoaded berarti halaman sempat
 *    tergambar terang sekilas sebelum berubah gelap: kedipan yang persis
 *    dicegah THEME_BOOTSTRAP di sisi Next.
 *
 * 2. Placeholder pada kolom - ini BARU bisa dikerjakan setelah elemennya ada
 *    di DOM, jadi menunggu DOMContentLoaded.
 */

(function () {
  // Sumber kebenarannya cookie 'integreta_theme', BUKAN localStorage.
  // localStorage di-scope per origin (skema+host+PORT), dan Keycloak di sini
  // berjalan di port lain (8080) dari dashboard (3001) - jadi localStorage
  // dashboard tidak pernah terlihat dari sini. Cookie TIDAK membawa info
  // port di spesifikasinya, jadi cookie yang ditulis dashboard di host yang
  // sama otomatis ikut terkirim ke sini. Itulah satu-satunya alasan memilih
  // cookie, bukan sekadar selera.
  try {
    var m = document.cookie.match(/(?:^|; )integreta_theme=([^;]*)/);
    var pilihan = m ? decodeURIComponent(m[1]) : null;
    var gelap =
      pilihan === "dark" ||
      ((!pilihan || pilihan === "system") &&
        window.matchMedia("(prefers-color-scheme: dark)").matches);
    document.documentElement.classList.toggle("dark", gelap);
  } catch (e) {
    /* localStorage/cookie diblokir - biarkan bawaan terang. */
  }
})();

document.addEventListener("DOMContentLoaded", function () {
  // document.documentElement.lang sudah "id" atau "en" - Keycloak menulisnya
  // sendiri berdasarkan ui_locales/kc_locale yang dipilih (lihat theme.properties
  // soal locales=id,en, dan LanguageToggle.tsx di dashboard soal dari mana
  // ui_locales itu datang). Dipakai di sini, bukan dideteksi ulang dari
  // navigator.language, supaya placeholder SELALU sinkron dengan bahasa
  // seluruh halaman - tidak ada kasus judul berbahasa Inggris tapi
  // placeholder berbahasa Indonesia.
  var en = document.documentElement.lang === "en";

  var username = document.getElementById("username");
  if (username && !username.placeholder) {
    username.placeholder = en ? "Enter username or email" : "Masukkan Nama Pengguna atau Email";
  }

  var password = document.getElementById("password");
  if (password && !password.placeholder) {
    password.placeholder = en ? "Enter password" : "Masukkan kata sandi";
  }

  // 3. Toggle bahasa EN/ID sederhana, menggantikan <select> dua opsi bawaan
  //    PatternFly. Dibangun dari opsinya sendiri (href + locale lewat
  //    parameter kc_locale di URL-nya), bukan menebak URL dari awal - kalau
  //    Keycloak mengubah bentuk URL-nya di versi lain, ini ikut berubah
  //    tanpa perlu disentuh. <select> ASLI dibiarkan di DOM (hanya
  //    disembunyikan lewat class di body - lihat integreta.css) supaya
  //    pemilih bahasa tetap jalan kalau baris ini gagal.
  var select = document.getElementById("login-select-toggle");
  if (select && select.options.length > 0) {
    var toggle = document.createElement("div");
    toggle.className = "integreta-lang-toggle";
    toggle.setAttribute("role", "group");
    toggle.setAttribute("aria-label", en ? "Language" : "Bahasa");

    Array.prototype.forEach.call(select.options, function (option) {
      var locale = null;
      try {
        locale = new URL(option.value, window.location.href).searchParams.get("kc_locale");
      } catch (e) {
        /* value bukan URL yang bisa diurai - lewati opsi ini. */
      }
      if (!locale) return;

      var button = document.createElement("button");
      button.type = "button";
      button.textContent = locale.toUpperCase();
      button.setAttribute("aria-pressed", option.selected ? "true" : "false");
      button.addEventListener("click", function () {
        if (!option.selected) window.location.href = option.value;
      });
      toggle.appendChild(button);
    });

    if (toggle.children.length > 1) {
      document.body.appendChild(toggle);
      document.body.classList.add("integreta-lang-toggle-ready");
    }
  }
});
