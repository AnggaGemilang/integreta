const pptxgen = require("pptxgenjs");

const NAVY = "1E2761";
const NAVY_DARK = "151C49";
const ICE = "CADCFC";
const WHITE = "FFFFFF";
const GREEN = "1FA463"; // whatsapp-ish accent, muted
const TEXT_DARK = "1B1F33";
const TEXT_MUTED = "5B6584";
const CARD_BG = "F3F6FC";

const pres = new pptxgen();
pres.defineLayout({ name: "WIDE", width: 13.33, height: 7.5 });
pres.layout = "WIDE";

function footer(slide, pageNum, onDark) {
  const c = onDark ? ICE : TEXT_MUTED;
  slide.addText("Ringkasan Desain Teknis, WhatsApp AI Assistant Peraturan Perusahaan", {
    x: 0.5, y: 7.18, w: 9.5, h: 0.25, fontFace: "Calibri", fontSize: 9, color: c, isTextBox: true, margin: 0,
  });
  slide.addText(String(pageNum).padStart(2, "0"), {
    x: 12.6, y: 7.18, w: 0.4, h: 0.25, fontFace: "Calibri", fontSize: 9, color: c, align: "right", isTextBox: true, margin: 0,
  });
}

function contentTitle(slide, kicker, title) {
  slide.addText(kicker.toUpperCase(), {
    x: 0.6, y: 0.4, w: 10, h: 0.3, fontFace: "Calibri", fontSize: 13, bold: true, color: GREEN, charSpacing: 2, isTextBox: true, margin: 0,
  });
  slide.addText(title, {
    x: 0.6, y: 0.68, w: 11.5, h: 0.6, fontFace: "Cambria", fontSize: 30, bold: true, color: NAVY, isTextBox: true, margin: 0,
  });
}

// ---------- Slide 1: Title ----------
{
  const s = pres.addSlide();
  s.background = { color: NAVY };
  s.addShape(pres.ShapeType.rect, { x: 0, y: 0, w: 13.33, h: 7.5, fill: { color: NAVY } });
  s.addText("RINGKASAN DESAIN TEKNIS", {
    x: 0.9, y: 2.1, w: 10, h: 0.4, fontFace: "Calibri", fontSize: 14, bold: true, color: ICE, charSpacing: 3, isTextBox: true, margin: 0,
  });
  s.addText("WhatsApp AI Assistant\nuntuk Tanya-Jawab Peraturan Perusahaan", {
    x: 0.9, y: 2.55, w: 11.2, h: 1.9, fontFace: "Cambria", fontSize: 40, bold: true, color: WHITE, isTextBox: true, margin: 0, lineSpacingMultiple: 1.08,
  });
  s.addText("Komponen sistem, estimasi biaya, arsitektur LLM+RAG, arsitektur backend, aspek keamanan, dan stack teknologi, disusun dari diskusi teknis. Referensi: Cost Structure & Desain Sistem WhatsApp AI Suite (1 Sep 2026), diperbarui dengan kebijakan kuota WhatsApp Business yang berlaku sejak 1 Oktober 2026.", {
    x: 0.9, y: 4.65, w: 9.3, h: 1.15, fontFace: "Calibri", fontSize: 14, color: ICE, isTextBox: true, margin: 0, lineSpacingMultiple: 1.2,
  });
  s.addText("11 Oktober 2026", {
    x: 0.9, y: 6.6, w: 5, h: 0.3, fontFace: "Calibri", fontSize: 12, color: ICE, isTextBox: true, margin: 0,
  });
  s.addShape(pres.ShapeType.ellipse, { x: 10.9, y: -1.2, w: 4.2, h: 4.2, fill: { color: NAVY_DARK } });
  s.addShape(pres.ShapeType.ellipse, { x: 11.7, y: 5.2, w: 3, h: 3, fill: { color: NAVY_DARK } });
}

// ---------- Slide 2: Ringkasan Eksekutif ----------
{
  const s = pres.addSlide();
  s.background = { color: WHITE };
  contentTitle(s, "Untuk Manajemen", "Ringkasan Eksekutif");

  s.addShape(pres.ShapeType.roundRect, { x: 0.6, y: 1.55, w: 7.1, h: 2.0, rectRadius: 0.08, fill: { color: CARD_BG }, line: { type: "none" } });
  s.addText("MASALAH", { x: 0.85, y: 1.72, w: 6.6, h: 0.3, fontFace: "Calibri", fontSize: 12, bold: true, color: GREEN, charSpacing: 1.5, isTextBox: true, margin: 0 });
  s.addText("Karyawan butuh jawaban cepat soal SOP/peraturan perusahaan, tapi cara lama (tanya HR langsung, cari-cari di dokumen panjang) lambat, tidak konsisten antar-penjawab, dan membebani tim HR dengan pertanyaan berulang.", {
    x: 0.85, y: 2.05, w: 6.6, h: 1.4, fontFace: "Calibri", fontSize: 13, color: TEXT_DARK, isTextBox: true, margin: 0, lineSpacingMultiple: 1.15,
  });

  s.addShape(pres.ShapeType.roundRect, { x: 0.6, y: 3.75, w: 7.1, h: 2.0, rectRadius: 0.08, fill: { color: CARD_BG }, line: { type: "none" } });
  s.addText("SOLUSI YANG DIUSULKAN", { x: 0.85, y: 3.92, w: 6.6, h: 0.3, fontFace: "Calibri", fontSize: 12, bold: true, color: GREEN, charSpacing: 1.5, isTextBox: true, margin: 0 });
  s.addText("Chatbot WhatsApp yang menjawab otomatis berdasarkan dokumen resmi perusahaan (LLM + RAG), lengkap dengan rujukan sumber, dan wajib eskalasi ke manusia kalau tidak yakin, bukan mengarang jawaban.", {
    x: 0.85, y: 4.25, w: 6.6, h: 1.4, fontFace: "Calibri", fontSize: 13, color: TEXT_DARK, isTextBox: true, margin: 0, lineSpacingMultiple: 1.15,
  });

  s.addText("KENAPA WHATSAPP?", { x: 0.6, y: 5.95, w: 7.1, h: 0.28, fontFace: "Calibri", fontSize: 11, bold: true, color: TEXT_MUTED, isTextBox: true, margin: 0 });
  s.addText("Karyawan sudah pakai setiap hari, tidak perlu install aplikasi baru, adopsi langsung tinggi tanpa training tambahan.", {
    x: 0.6, y: 6.25, w: 7.1, h: 0.5, fontFace: "Calibri", fontSize: 12, italic: true, color: TEXT_MUTED, isTextBox: true, margin: 0, lineSpacingMultiple: 1.15,
  });

  const stats = [
    ["24/7", "tersedia kapan pun, tanpa\nmenunggu jam kerja HR"],
    ["Rp 383", "estimasi biaya per\npertanyaan (skenario 500×50)"],
    ["Konsisten", "jawaban selalu merujuk\ndokumen resmi yang sama"],
  ];
  const sw = 1.75, sh = 1.5, sgap = 0.4, sx0 = 8.1, sy0 = 1.55;
  stats.forEach((st, i) => {
    const y = sy0 + i * (sh + sgap);
    s.addShape(pres.ShapeType.roundRect, { x: sx0, y, w: 4.65, h: sh, rectRadius: 0.08, fill: { color: NAVY }, line: { type: "none" } });
    s.addText(st[0], { x: sx0 + 0.3, y: y + 0.2, w: 4.0, h: 0.55, fontFace: "Cambria", fontSize: 24, bold: true, color: WHITE, isTextBox: true, margin: 0 });
    s.addText(st[1], { x: sx0 + 0.3, y: y + 0.78, w: 4.0, h: 0.65, fontFace: "Calibri", fontSize: 12, color: ICE, isTextBox: true, margin: 0, lineSpacingMultiple: 1.15 });
  });

  footer(s, 2);
}

// ---------- Slide 3: Komponen Sistem ----------
{
  const s = pres.addSlide();
  s.background = { color: WHITE };
  contentTitle(s, "Arsitektur Tingkat Tinggi", "Komponen Sistem: Backend, LLM, RAG");

  const cards = [
    {
      title: "BACKEND",
      sub: "Orchestration layer",
      color: NAVY,
      items: [
        "Terima webhook pesan WA, ACK cepat",
        "Session/state manager per nomor karyawan",
        "Jalankan RAG pipeline via worker queue",
        "Guardrail: validasi relevansi sebelum jawab",
        "Kirim balasan + logging",
      ],
    },
    {
      title: "LLM",
      sub: "via OpenRouter",
      color: GREEN,
      items: [
        "Model tier-murah: DeepSeek-V4-Flash / Gemini 2.5 Flash-Lite",
        "Susun jawaban dari konteks hasil retrieval",
        "Pertimbangkan model lebih kuat (Sonnet) khusus topik compliance berisiko tinggi",
        "Biaya skala token (MTok), bukan per-user",
      ],
    },
    {
      title: "RAG",
      sub: "Retrieval pipeline",
      color: "4A5BA6",
      items: [
        "Embedding pertanyaan & dokumen: Voyage AI",
        "Vector DB: Pinecone (free tier) atau pgvector self-host",
        "Chunking dokumen SOP/peraturan (offline)",
        "Top-k retrieval sebagai konteks ke LLM",
      ],
    },
  ];

  const cardW = 3.75, gap = 0.3, startX = 0.6, y0 = 1.55, cardH = 5.3;
  cards.forEach((c, i) => {
    const x = startX + i * (cardW + gap);
    s.addShape(pres.ShapeType.roundRect, {
      x, y: y0, w: cardW, h: cardH, rectRadius: 0.08,
      fill: { color: CARD_BG }, line: { type: "none" },
      shadow: { type: "outer", color: "1E2761", opacity: 0.12, blur: 6, offset: 2, angle: 90 },
    });
    s.addShape(pres.ShapeType.roundRect, {
      x: x + 0.25, y: y0 + 0.3, w: 1.0, h: 0.1, rectRadius: 0.05, fill: { color: c.color }, line: { type: "none" },
    });
    s.addText(c.title, {
      x: x + 0.25, y: y0 + 0.45, w: cardW - 0.5, h: 0.45, fontFace: "Cambria", fontSize: 20, bold: true, color: NAVY, isTextBox: true, margin: 0,
    });
    s.addText(c.sub, {
      x: x + 0.25, y: y0 + 0.88, w: cardW - 0.5, h: 0.3, fontFace: "Calibri", fontSize: 12, italic: true, color: c.color, bold: true, isTextBox: true, margin: 0,
    });
    s.addText(
      c.items.map((t, idx) => ({ text: t, options: { bullet: { code: "25AA", indent: 14 }, breakLine: idx !== c.items.length - 1, color: TEXT_DARK, fontSize: 12.5 } })),
      { x: x + 0.25, y: y0 + 1.35, w: cardW - 0.5, h: cardH - 1.6, fontFace: "Calibri", valign: "top", isTextBox: true, margin: 0, paraSpaceAfter: 8, lineSpacingMultiple: 1.08 }
    );
  });
  footer(s, 3);
}

// ---------- Slide 3: COGS Bulanan ----------
{
  const s = pres.addSlide();
  s.background = { color: WHITE };
  contentTitle(s, "Estimasi Biaya", "COGS Bulanan (Recurring)");
  s.addText("Skenario asumsi: 500 karyawan aktif × 50 pertanyaan/bulan = 25.000 pesan balasan/bulan, biaya development (one-time) belum masuk dalam ringkasan ini.", {
    x: 0.6, y: 1.35, w: 11.8, h: 0.4, fontFace: "Calibri", fontSize: 12.5, italic: true, color: TEXT_MUTED, isTextBox: true, margin: 0,
  });

  const tx = 1.6, ty = 1.95, tw = 10.1;
  const rows = [
    ["Komponen", "Perhitungan", "Biaya/bulan"],
    ["Total pesan balasan", "500 × 50", "25.000 pesan"],
    ["Kuota gratis (shared/nomor)", ",", "1.000 pesan"],
    ["Pesan kena tarif Utility", "25.000 − 1.000", "24.000 pesan"],
    ["Biaya pesan WA", "24.000 × Rp356,65", "Rp 8.559.600"],
    ["BSP + nomor WA (flat)", "360dialog Regular", "Rp 1.009.400"],
    ["LLM + embedding + vector DB", "tier murah OpenRouter/Voyage", "≈ Rp 0 (<1%)"],
    ["TOTAL COGS WhatsApp", "", "≈ Rp 9.569.000"],
  ];
  const tableRows = rows.map((r, i) => r.map((cellText, ci) => ({
    text: cellText,
    options: {
      bold: i === 0 || i === rows.length - 1,
      color: i === 0 ? WHITE : (i === rows.length - 1 ? NAVY : TEXT_DARK),
      fill: i === 0 ? { color: NAVY } : (i === rows.length - 1 ? { color: ICE } : { color: i % 2 === 0 ? CARD_BG : WHITE }),
      fontSize: 14,
      align: ci === 0 ? "left" : "right",
      valign: "middle",
    },
  })));
  s.addTable(tableRows, {
    x: tx, y: ty, w: tw, colW: [4.5, 3.4, 2.2],
    border: { type: "solid", color: "D8DEEC", pt: 0.5 },
    autoPage: false, margin: [6, 10, 6, 10],
    fontFace: "Calibri",
    rowH: 0.47,
  });

  const statY = ty + rows.length * 0.47 + 0.45;
  const statW = 3.1, statGap = 1.0;
  const statX0 = (13.33 - (statW * 2 + statGap)) / 2;
  s.addShape(pres.ShapeType.roundRect, { x: statX0, y: statY, w: statW, h: 1.05, rectRadius: 0.08, fill: { color: CARD_BG }, line: { type: "none" } });
  s.addText([
    { text: "Rp 383", options: { bold: true, fontSize: 24, color: GREEN, breakLine: true } },
    { text: "biaya per pertanyaan", options: { fontSize: 12, color: TEXT_MUTED } },
  ], { x: statX0, y: statY, w: statW, h: 1.05, isTextBox: true, margin: 0, fontFace: "Calibri", align: "center", valign: "middle" });
  s.addShape(pres.ShapeType.roundRect, { x: statX0 + statW + statGap, y: statY, w: statW, h: 1.05, rectRadius: 0.08, fill: { color: CARD_BG }, line: { type: "none" } });
  s.addText([
    { text: "Rp 19.138", options: { bold: true, fontSize: 24, color: GREEN, breakLine: true } },
    { text: "biaya per karyawan/bulan", options: { fontSize: 12, color: TEXT_MUTED } },
  ], { x: statX0 + statW + statGap, y: statY, w: statW, h: 1.05, isTextBox: true, margin: 0, fontFace: "Calibri", align: "center", valign: "middle" });

  footer(s, 4);
}

// ---------- Slide 5: Build vs Buy ----------
{
  const s = pres.addSlide();
  s.background = { color: WHITE };
  contentTitle(s, "Keputusan Strategis", "Build vs Buy");

  const colW = 5.65, colGap = 0.4, y0 = 1.6, colH = 4.7, colX0 = 0.6;
  const cols = [
    {
      title: "BANGUN SENDIRI (CUSTOM)",
      color: GREEN,
      items: [
        "Kontrol penuh atas logic RAG & guardrail, penting untuk topik compliance berisiko tinggi",
        "Biaya predictable & transparan (lihat COGS), tidak ada komponen \"tersembunyi\"",
        "Data dokumen & percakapan bisa ditahan penuh di infra sendiri (pgvector self-host, dsb)",
        "Butuh effort development & maintenance tim teknis sendiri",
      ],
    },
    {
      title: "PAKAI PLATFORM JADI (MIS. QONTAK)",
      color: "4A5BA6",
      items: [
        "Lebih cepat deploy, tidak perlu tim dev sendiri",
        "⚠ \"Chatbot NLP/FAQ\" di banyak platform = rule-based FAQ matching manual, BUKAN otomatis LLM+RAG atas dokumen, perlu konfirmasi langsung ke vendor",
        "⚠ Harga \"mulai dari\" biasanya belum termasuk biaya pass-through pesan Meta, breakdown harga harus diminta eksplisit",
        "Kurang kontrol atas desain guardrail spesifik compliance",
      ],
    },
  ];

  cols.forEach((c, i) => {
    const x = colX0 + i * (colW + colGap);
    s.addShape(pres.ShapeType.roundRect, { x, y: y0, w: colW, h: colH, rectRadius: 0.08, fill: { color: CARD_BG }, line: { type: "none" } });
    s.addShape(pres.ShapeType.roundRect, { x: x + 0.25, y: y0 + 0.28, w: 1.0, h: 0.1, rectRadius: 0.05, fill: { color: c.color }, line: { type: "none" } });
    s.addText(c.title, { x: x + 0.25, y: y0 + 0.42, w: colW - 0.5, h: 0.55, fontFace: "Cambria", fontSize: 16, bold: true, color: NAVY, isTextBox: true, margin: 0, lineSpacingMultiple: 1.05 });
    s.addText(
      c.items.map((t, idx) => ({ text: t, options: { bullet: { code: "25AA", indent: 14 }, breakLine: idx !== c.items.length - 1, color: TEXT_DARK, fontSize: 12.5 } })),
      { x: x + 0.25, y: y0 + 1.1, w: colW - 0.5, h: colH - 1.3, fontFace: "Calibri", valign: "top", isTextBox: true, margin: 0, paraSpaceAfter: 10, lineSpacingMultiple: 1.15 }
    );
  });

  s.addShape(pres.ShapeType.roundRect, { x: 0.6, y: 6.5, w: colW * 2 + colGap, h: 0.6, rectRadius: 0.07, fill: { color: "EAF7EE" }, line: { type: "none" } });
  s.addText([
    { text: "Rekomendasi: ", options: { bold: true, color: "1C6B33", fontSize: 12 } },
    { text: "untuk use-case compliance/peraturan yang butuh akurasi & guardrail ketat, bangun sendiri lebih sesuai, biaya API AI sudah sangat murah (lihat slide COGS), jadi komponen termahal (BSP+nomor WA) tetap sama di kedua opsi.", options: { color: TEXT_DARK, fontSize: 12 } },
  ], { x: 0.8, y: 6.57, w: colW * 2 + colGap - 0.4, h: 0.48, isTextBox: true, margin: 0, fontFace: "Calibri", valign: "middle", lineSpacingMultiple: 1.1 });

  footer(s, 5);
}

// ---------- Slide 6: Arsitektur LLM + RAG ----------
{
  const s = pres.addSlide();
  s.background = { color: WHITE };
  contentTitle(s, "Desain Sistem, Pola A", "Arsitektur LLM + RAG");

  function box(x, y, w, h, text, color, textColor) {
    s.addShape(pres.ShapeType.roundRect, { x, y, w, h, rectRadius: 0.06, fill: { color }, line: { type: "none" } });
    s.addText(text, { x: x + 0.08, y, w: w - 0.16, h, fontFace: "Calibri", fontSize: 11, bold: true, color: textColor || WHITE, align: "center", valign: "middle", isTextBox: true, margin: 0, lineSpacingMultiple: 1.0 });
  }
  function arrowRight(x, y, w) {
    s.addShape(pres.ShapeType.rightArrow, { x, y, w, h: 0.18, fill: { color: "AEB9D6" }, line: { type: "none" } });
  }
  function arrowDown(x, y, h) {
    s.addShape(pres.ShapeType.downArrow, { x, y, w: 0.18, h, fill: { color: "AEB9D6" }, line: { type: "none" } });
  }

  // Offline pipeline row
  s.addText("PIPELINE OFFLINE, menyiapkan knowledge base", { x: 0.6, y: 1.55, w: 8, h: 0.3, fontFace: "Calibri", fontSize: 12, bold: true, color: GREEN, isTextBox: true, margin: 0 });
  const by0 = 1.95, bh = 0.75, bw = 2.05, bgap = 0.35;
  const offlineLabels = ["Dokumen SOP /\nPeraturan", "Chunking\ndokumen", "Embedding\n(Voyage AI)", "Upsert ke\nVector DB"];
  offlineLabels.forEach((t, i) => {
    const x = 0.6 + i * (bw + bgap);
    box(x, by0, bw, bh, t, "4A5BA6");
    if (i < offlineLabels.length - 1) arrowRight(x + bw + 0.04, by0 + bh / 2 - 0.09, bgap - 0.08);
  });

  // Runtime pipeline row
  s.addText("ALUR RUNTIME, saat karyawan bertanya", { x: 0.6, y: 3.25, w: 8, h: 0.3, fontFace: "Calibri", fontSize: 12, bold: true, color: GREEN, isTextBox: true, margin: 0 });
  const ry0 = 3.65, rbh = 0.85, rbw = 1.72, rgap = 0.22;
  const runtimeLabels = [
    ["Pesan masuk\n(WA webhook)", NAVY],
    ["Embed\npertanyaan", "4A5BA6"],
    ["Retrieval top-k\n(Vector DB)", "4A5BA6"],
    ["Guardrail:\nrelevan?", "C9822B"],
    ["LLM susun\njawaban", GREEN],
    ["Kirim /\neskalasi", NAVY],
  ];
  runtimeLabels.forEach((item, i) => {
    const x = 0.6 + i * (rbw + rgap);
    box(x, ry0, rbw, rbh, item[0], item[1]);
    if (i < runtimeLabels.length - 1) arrowRight(x + rbw + 0.03, ry0 + rbh / 2 - 0.09, rgap - 0.06);
  });

  // Note box
  s.addShape(pres.ShapeType.roundRect, { x: 0.6, y: 4.95, w: 11.9, h: 1.75, rectRadius: 0.08, fill: { color: CARD_BG }, line: { type: "none" } });
  s.addText([
    { text: "Guardrail wajib: ", options: { bold: true, color: NAVY, fontSize: 13 } },
    { text: "kalau retrieval tidak menemukan konteks relevan, sistem HARUS menolak/eskalasi ke manusia, bukan membiarkan LLM mengarang jawaban. Krusial untuk topik compliance/peraturan karena risiko hukum & HR.", options: { color: TEXT_DARK, fontSize: 13, breakLine: true } },
    { text: "Pemilihan model: ", options: { bold: true, color: NAVY, fontSize: 13 } },
    { text: "model tier-murah (DeepSeek/Gemini Flash-Lite) menurunkan biaya LLM hingga ~98%, tapi kualitas reasoning-atas-pasal belum tervalidasi, pertimbangkan model lebih kuat untuk topik berisiko tinggi.", options: { color: TEXT_DARK, fontSize: 13 } },
  ], { x: 0.85, y: 5.1, w: 11.4, h: 1.5, isTextBox: true, margin: 0, fontFace: "Calibri", valign: "top", lineSpacingMultiple: 1.15, paraSpaceAfter: 6 });

  footer(s, 6);
}

// ---------- Slide 5: Arsitektur Backend ----------
{
  const s = pres.addSlide();
  s.background = { color: WHITE };
  contentTitle(s, "Implementasi Teknis", "Arsitektur Backend: Webhook, Queue, Worker");

  function box(x, y, w, h, title, sub, color) {
    s.addShape(pres.ShapeType.roundRect, { x, y, w, h, rectRadius: 0.07, fill: { color: CARD_BG }, line: { type: "solid", color, pt: 1.5 } });
    s.addText(title, { x: x + 0.1, y: y + 0.08, w: w - 0.2, h: 0.35, fontFace: "Calibri", fontSize: 12.5, bold: true, color: NAVY, align: "center", isTextBox: true, margin: 0 });
    if (sub) s.addText(sub, { x: x + 0.1, y: y + h - 0.4, w: w - 0.2, h: 0.35, fontFace: "Calibri", fontSize: 9.5, color: TEXT_MUTED, align: "center", isTextBox: true, margin: 0, lineSpacingMultiple: 1.0 });
  }
  function arrowRight(x, y, w) { s.addShape(pres.ShapeType.rightArrow, { x, y, w, h: 0.16, fill: { color: "AEB9D6" }, line: { type: "none" } }); }

  const y0 = 1.7, bh = 1.15;
  const steps = [
    ["Karyawan\n(WhatsApp)", "nomor WA pribadi", NAVY, 1.6],
    ["BSP\n(360dialog/Qontak)", "webhook & kirim pesan", "4A5BA6", 1.9],
    ["FastAPI\n(ACK cepat)", "verifikasi signature,\nenqueue ke Redis", GREEN, 2.0],
    ["Redis Queue", "buffer saat lonjakan\npesan", "C9822B", 1.7],
    ["RQ Worker(s)", "jalankan RAG pipeline\nsecara paralel", GREEN, 2.1],
  ];
  let x = 0.5;
  const gap = 0.25;
  steps.forEach((st, i) => {
    box(x, y0, st[3], bh, st[0], st[1], st[2]);
    if (i < steps.length - 1) { arrowRight(x + st[3] + 0.03, y0 + bh / 2 - 0.08, gap - 0.06); }
    x += st[3] + gap;
  });

  // second row: supporting stores
  s.addText("PENYIMPANAN PENDUKUNG", { x: 0.5, y: 3.25, w: 6, h: 0.3, fontFace: "Calibri", fontSize: 12, bold: true, color: GREEN, isTextBox: true, margin: 0 });
  const stores = [
    ["Redis, Session/State", "Histori percakapan per nomor WA, TTL auto-expire ~30-60 menit"],
    ["PostgreSQL, Log & Audit", "Rekaman percakapan, metadata dokumen, untuk audit & evaluasi"],
    ["Vector DB, Pinecone / pgvector", "Index embedding dokumen SOP/peraturan untuk retrieval"],
  ];
  const sw = 3.9, sgap = 0.25, sy = 3.65, sh = 1.5;
  stores.forEach((st, i) => {
    const sx = 0.5 + i * (sw + sgap);
    s.addShape(pres.ShapeType.roundRect, { x: sx, y: sy, w: sw, h: sh, rectRadius: 0.07, fill: { color: CARD_BG }, line: { type: "none" } });
    s.addText(st[0], { x: sx + 0.2, y: sy + 0.18, w: sw - 0.4, h: 0.4, fontFace: "Calibri", fontSize: 13, bold: true, color: NAVY, isTextBox: true, margin: 0 });
    s.addText(st[1], { x: sx + 0.2, y: sy + 0.6, w: sw - 0.4, h: 0.8, fontFace: "Calibri", fontSize: 11.5, color: TEXT_DARK, isTextBox: true, margin: 0, lineSpacingMultiple: 1.15 });
  });

  s.addShape(pres.ShapeType.roundRect, { x: 0.5, y: 5.45, w: 12.0, h: 1.25, rectRadius: 0.07, fill: { color: "FDF3E3" }, line: { type: "none" } });
  s.addText([
    { text: "Kenapa pakai queue: ", options: { bold: true, color: "946800", fontSize: 12.5 } },
    { text: "webhook harus di-ACK cepat (<1 detik) agar tidak timeout di sisi BSP. Proses RAG (embed→retrieve→LLM) yang makan beberapa detik dipindah ke background worker. Beberapa worker berjalan paralel, bukan diproses satu-satu berurutan, sehingga lonjakan pesan tetap tertangani tanpa hilang.", options: { color: TEXT_DARK, fontSize: 12.5 } },
  ], { x: 0.75, y: 5.58, w: 11.5, h: 1.0, isTextBox: true, margin: 0, fontFace: "Calibri", valign: "top", lineSpacingMultiple: 1.15 });

  footer(s, 7);
}

// ---------- Slide 6: Aspek Keamanan ----------
{
  const s = pres.addSlide();
  s.background = { color: WHITE };
  contentTitle(s, "Checklist Implementasi", "Aspek Keamanan, 5 Kategori");

  const cats = [
    { t: "Data: Enkripsi & Privasi", color: NAVY, items: ["HTTPS/TLS untuk semua komunikasi", "Enkripsi at-rest di vector DB", "PII nomor WA, tunduk UU PDP", "Kerahasiaan dokumen SOP sensitif"] },
    { t: "Kredensial & Infrastruktur", color: "4A5BA6", items: ["API key di env var/secret manager", "Rotasi key berkala", "Verifikasi signature webhook", "Firewall & patch VPS rutin"] },
    { t: "Perilaku & Anti-Abuse", color: GREEN, items: ["Rate limiting per nomor WA", "Rate limiting di endpoint webhook", "Deteksi topik di luar scope", "Batasi panjang histori sesi"] },
    { t: "Risiko Khusus LLM/AI", color: "C9822B", items: ["Prompt injection", "Hallucination, wajib guardrail", "Isolasi data antar sesi", "Jailbreak di luar batasan topik"] },
    { t: "Governance & Akses Internal", color: "7A4FA6", items: ["Kontrol akses update dokumen sumber", "Audit trail perubahan dokumen", "Log percakapan akses terbatas"] },
  ];

  const cw = 2.28, ch = 4.3, gap = 0.18, y0 = 1.65;
  cats.forEach((c, i) => {
    const x = 0.55 + i * (cw + gap);
    s.addShape(pres.ShapeType.roundRect, { x, y: y0, w: cw, h: ch, rectRadius: 0.08, fill: { color: CARD_BG }, line: { type: "none" } });
    s.addShape(pres.ShapeType.ellipse, { x: x + 0.2, y: y0 + 0.25, w: 0.45, h: 0.45, fill: { color: c.color }, line: { type: "none" } });
    s.addText(String(i + 1), { x: x + 0.2, y: y0 + 0.25, w: 0.45, h: 0.45, fontFace: "Calibri", fontSize: 16, bold: true, color: WHITE, align: "center", valign: "middle", isTextBox: true, margin: 0 });
    s.addText(c.t, { x: x + 0.18, y: y0 + 0.85, w: cw - 0.36, h: 0.75, fontFace: "Cambria", fontSize: 14, bold: true, color: NAVY, isTextBox: true, margin: 0, lineSpacingMultiple: 1.05 });
    s.addText(
      c.items.map((t2, idx) => ({ text: t2, options: { bullet: { code: "25AA", indent: 12 }, breakLine: idx !== c.items.length - 1, color: TEXT_DARK, fontSize: 10.5 } })),
      { x: x + 0.18, y: y0 + 1.65, w: cw - 0.36, h: ch - 1.8, fontFace: "Calibri", valign: "top", isTextBox: true, margin: 0, paraSpaceAfter: 6, lineSpacingMultiple: 1.1 }
    );
  });

  s.addText([
    { text: "Prioritas tertinggi untuk bot compliance: ", options: { bold: true, color: NAVY } },
    { text: "Kategori 4 (anti-hallucination) & Kategori 5 (kontrol dokumen sumber), risiko terbesar bukan diserang hacker, tapi bot memberi jawaban salah yang dianggap kebijakan resmi.", options: { color: TEXT_MUTED } },
  ], { x: 0.55, y: 6.15, w: 12.2, h: 0.55, fontFace: "Calibri", fontSize: 11.5, isTextBox: true, margin: 0, lineSpacingMultiple: 1.15 });

  footer(s, 8);
}

// ---------- Slide 7: Teknologi Backend ----------
{
  const s = pres.addSlide();
  s.background = { color: WHITE };
  contentTitle(s, "Stack Terpilih", "Teknologi Backend");

  const rowsLeft = [
    ["Bahasa & Framework", "Python 3.12 + FastAPI", "Async native, ekosistem AI/LLM paling lengkap"],
    ["Queue & Session", "Redis + RQ", "Decouple webhook dari proses RAG, simpan histori sesi (TTL)"],
    ["Database", "PostgreSQL", "Log percakapan, metadata dokumen, audit trail"],
  ];
  const rowsRight = [
    ["SDK Integrasi", "openai SDK (OpenRouter), voyageai, pinecone-client", "Kompatibel format OpenAI; SDK resmi tiap provider"],
    ["Deployment", "Docker Compose + Nginx (TLS) + Gunicorn/Uvicorn", "Konsisten antar environment, HTTPS wajib untuk webhook"],
    ["Process Management", "systemd / supervisord", "Auto-restart proses kalau crash"],
  ];

  function stackList(items, x, y, w) {
    let cy = y;
    items.forEach((it) => {
      s.addShape(pres.ShapeType.roundRect, { x, y: cy, w, h: 1.5, rectRadius: 0.07, fill: { color: CARD_BG }, line: { type: "none" } });
      s.addShape(pres.ShapeType.roundRect, { x: x + 0.22, y: cy + 0.22, w: 0.75, h: 0.08, rectRadius: 0.04, fill: { color: GREEN }, line: { type: "none" } });
      s.addText(it[0], { x: x + 0.22, y: cy + 0.32, w: w - 0.44, h: 0.3, fontFace: "Calibri", fontSize: 11.5, bold: true, color: GREEN, isTextBox: true, margin: 0 });
      s.addText(it[1], { x: x + 0.22, y: cy + 0.6, w: w - 0.44, h: 0.4, fontFace: "Cambria", fontSize: 15, bold: true, color: NAVY, isTextBox: true, margin: 0 });
      s.addText(it[2], { x: x + 0.22, y: cy + 1.0, w: w - 0.44, h: 0.42, fontFace: "Calibri", fontSize: 10.5, color: TEXT_MUTED, isTextBox: true, margin: 0, lineSpacingMultiple: 1.05 });
      cy += 1.68;
    });
  }

  stackList(rowsLeft, 0.6, 1.6, 5.9);
  stackList(rowsRight, 6.75, 1.6, 5.9);

  s.addShape(pres.ShapeType.roundRect, { x: 0.6, y: 6.55, w: 12.05, h: 0.55, rectRadius: 0.07, fill: { color: "EAF7EE" }, line: { type: "none" } });
  s.addText("Alasan pilihan: performa cukup (bottleneck ada di API eksternal, bukan bahasa pemrograman) + dukungan library AI paling matang, tidak ada trade-off berarti untuk skala 500–1.000 karyawan.", {
    x: 0.8, y: 6.6, w: 11.7, h: 0.45, fontFace: "Calibri", fontSize: 10.5, color: "1C6B33", isTextBox: true, margin: 0, valign: "middle",
  });

  footer(s, 9);
}

pres.writeFile({ fileName: "Ringkasan_Desain_Teknis_WA_AI_Assistant.pptx" }).then(() => {
  console.log("done");
});
