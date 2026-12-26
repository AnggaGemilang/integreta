import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Dashboard ini dibuka dari mesin lain lewat Tailscale, bukan dari localhost
  // di server yang menjalankannya. Secara bawaan Next dev menolak permintaan
  // lintas-origin ke /_next/*, jadi halamannya ter-render tapi bundel JS-nya
  // diblokir: tidak pernah hidrasi, dan setiap halaman berhenti di "Memuat..."
  // sementara backend-nya sebenarnya sehat. Gejalanya tidak terlihat seperti
  // masalah jaringan, dan satu-satunya petunjuk ada di log dev server.
  //
  // Hostname saja - tanpa skema, tanpa port (lihat
  // node_modules/next/dist/docs/app/api-reference/config/next-config-js/allowedDevOrigins.md).
  // Hanya berlaku di `next dev`; build produksi tidak memakainya.
  allowedDevOrigins: [
    "100.97.41.41",              // IP Tailscale mesin ini
    "angga-server",              // nama host di LAN
    "angga-server.tail5daab6.ts.net", // MagicDNS
    "192.168.1.77",              // IP LAN
  ],
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
