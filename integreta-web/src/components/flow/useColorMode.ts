"use client";

import { useEffect, useState } from "react";

/**
 * Tema yang sedang dipakai dashboard, dibaca dari class di <html>.
 *
 * React Flow punya deteksi temanya sendiri yang mengikuti setelan SISTEM, jadi
 * tanpa ini kanvasnya bisa gelap di atas halaman yang terang - persis yang
 * terjadi pada mesin yang OS-nya gelap tapi dashboard-nya disetel terang.
 */
export function useColorMode(): "light" | "dark" {
  const [mode, setMode] = useState<"light" | "dark">("light");

  useEffect(() => {
    const read = () =>
      setMode(document.documentElement.classList.contains("dark") ? "dark" : "light");
    read();
    // Tombol tema mengubah class itu langsung, jadi yang diamati class-nya,
    // bukan localStorage atau media query.
    const observer = new MutationObserver(read);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class"],
    });
    return () => observer.disconnect();
  }, []);

  return mode;
}
