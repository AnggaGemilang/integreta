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
  var username = document.getElementById("username");
  if (username && !username.placeholder) {
    username.placeholder = "nama.pengguna";
  }

  var password = document.getElementById("password");
  if (password && !password.placeholder) {
    password.placeholder = "kata sandi";
  }
});
