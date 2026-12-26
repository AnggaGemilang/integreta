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
 *
 * Keduanya satu nada yang sama dengan sengaja: huruf kecil semua, tanpa
 * menyapa ("Anda"), tanpa tanda baca di akhir. Placeholder yang satu terasa
 * seperti contoh dan yang satunya terasa seperti kalimat ke pengguna membuat
 * formulirnya terlihat ditulis dua orang berbeda.
 */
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
