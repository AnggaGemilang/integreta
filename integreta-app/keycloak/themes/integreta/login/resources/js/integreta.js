/*
 * Placeholder pada kolom nama pengguna dan kata sandi.
 *
 * login.ftl (template bawaan, kita warisi apa adanya - lihat theme.properties)
 * tidak menuliskan atribut placeholder sama sekali, dan itu bukan sesuatu yang
 * bisa diperbaiki lewat CSS. Jalan paling kecil tanpa menyalin ulang seluruh
 * template adalah menambahkannya di sini, setelah elemennya ada di DOM.
 *
 * Tidak memakai label sebagai pengganti placeholder karena label itu memang
 * sudah ada dan tetap dipertahankan terlihat ("Nama pengguna atau email",
 * "Kata sandi") - placeholder di sini isinya CONTOH, bukan ulangan label.
 */
document.addEventListener("DOMContentLoaded", function () {
  var username = document.getElementById("username");
  if (username && !username.placeholder) {
    username.placeholder = "nama.pengguna";
  }

  var password = document.getElementById("password");
  if (password && !password.placeholder) {
    password.placeholder = "Kata sandi Anda";
  }
});
