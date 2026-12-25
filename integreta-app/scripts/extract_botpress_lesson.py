#!/usr/bin/env python3
"""Ekstrak konten Lesson 1 dari export Botpress jadi definisi lesson.

The text is taken straight from bot.json; nothing is retyped by hand, so no
word can change by accident.

What gets mapped:
- Node dengan dua capture berselang-seling dipecah jadi dua steps.
- Node tracking (TRACK_*, CHECK_TRACK_*, HTTP_TRACK_*) DIBUANG dari konten.
  Recording is the code's job, not content's.
- Node kosong penerus (Video_Roleplay) dilewati.
- ULANGI_INPUT does not become a step; expect.retry_message takes its role.

    python scripts/extract_botpress_lesson.py <file.bpz> -o content/lessons/lesson_01.json
"""

import argparse
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

NODE_TRACKING = {
    "TRACK_START", "HTTP_TRACK_START", "CHECK_TRACK_START",
    "TRACK_COMPLETE", "CHECK_TRACK_COMPLETE",
}


def nilai(v):
    if not isinstance(v, dict):
        return v or ""
    return v.get("dynamicValue") or v.get("staticValue") or ""


def pesan_dari(ins: dict) -> dict | None:
    c = ins.get("content") or {}
    tipe = c.get("type")
    if tipe == "text":
        return {"type": "text", "text": nilai(c.get("text"))}
    if tipe in ("image", "video"):
        return {
            "type": tipe,
            "url": nilai(c.get("imageUrl") or c.get("videoUrl")),
            "caption": nilai(c.get("title")) or None,
        }
    return None


def expect_dari(ins: dict, var_nama: dict[str, str]) -> dict:
    validators = (ins.get("validation") or {}).get("validators") or []
    code = (validators[0].get("code") or "").strip() if validators else ""
    retry = nilai((validators[0] or {}).get("validationFailedMessage")) if validators else ""

    # Botpress validators are snippets of JavaScript. The two shapes used
    # Lesson 1 dikenali di sini; sisanya harus diperiksa manusia.
    # Choice answers must be stored - they are what the quiz report shows.
    simpan = var_nama.get(ins.get("variableId") or "")

    if "includes(" in code:
        opsi = [o.strip(" '\"").upper() for o in code.split("[", 1)[1].split("]", 1)[0].split(",")]
        return {"kind": "choice", "options": opsi, "store_as": simpan,
                "retry_message": retry or None}
    if "===" in code:
        kata = code.split("===", 1)[1].strip().strip("';\" ")
        return {"kind": "keyword", "keyword": kata, "retry_message": retry or None}
    raise SystemExit(f"Unrecognised validator, check it by hand:\n{code}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bpz")
    parser.add_argument("-o", "--output", required=True)
    args = parser.parse_args()

    with zipfile.ZipFile(args.bpz) as z:
        bot = json.loads(z.read("bot.json"))

    main_flow = next(f for f in bot["flows"] if f.get("name") == "Main")
    var_nama = {v["id"]: v["name"] for v in main_flow.get("variables", [])}
    nama = {n["id"]: n["name"] for n in main_flow["nodes"]}
    node = {n["name"]: n for n in main_flow["nodes"]}

    def lewati(target: str | None) -> str | None:
        """Lompati node tracking dan node kosong penerus."""
        dilihat = set()
        while target and target not in dilihat:
            dilihat.add(target)
            n = node.get(target)
            if n is None:
                return None
            kosong = not n.get("instructions")
            if target in NODE_TRACKING or (kosong and target not in ("End",)):
                if target in NODE_TRACKING:
                    # Ambil cabang "berhasil" - jalur gagal ditangani mesin lesson.
                    trans = [i for i in n["instructions"] if i.get("type") == "transition"]
                    target = nama.get((trans[0].get("destination") or {}).get("node")) if trans else \
                             nama.get((n.get("defaultTransition") or {}).get("targetNodeId"))
                else:
                    target = nama.get((n.get("defaultTransition") or {}).get("targetNodeId"))
                continue
            return target
        return target

    # A node split into several steps gets new ids. References from other
    # lain menunjuk NAMA NODE, jadi perlu dipetakan ke id steps pertamanya.
    id_pertama: dict[str, str] = {}
    for n in main_flow["nodes"]:
        if n["name"] in ("Start", "End", "AutonomousNode", "ULANGI_INPUT", "OUTRO_SKIP_NOTE"):
            continue
        if n["name"] in NODE_TRACKING or not n.get("instructions"):
            continue
        jml = sum(1 for i in n["instructions"] if i.get("type") == "capture") or 1
        id_pertama[n["name"]] = n["name"] if jml == 1 else f"{n['name']}__1"

    def ke_steps(nama_node: str | None) -> str | None:
        return id_pertama.get(nama_node) if nama_node else None

    steps: list[dict] = []
    for n in main_flow["nodes"]:
        if n["name"] in ("Start", "End", "AutonomousNode", "ULANGI_INPUT", "OUTRO_SKIP_NOTE"):
            continue
        if n["name"] in NODE_TRACKING or not n.get("instructions"):
            continue

        # Pecah per capture: setiap capture menutup satu steps.
        bagian: list[dict] = []
        kini = {"send": [], "expect": None}
        for ins in n["instructions"]:
            if ins.get("type") == "content":
                p = pesan_dari(ins)
                if p:
                    kini["send"].append(p)
            elif ins.get("type") == "capture":
                kini["expect"] = expect_dari(ins, var_nama)
                bagian.append(kini)
                kini = {"send": [], "expect": None}
        if kini["send"]:
            bagian.append(kini)

        transisi = [i for i in n["instructions"] if i.get("type") == "transition"]
        lanjut = ke_steps(lewati(nama.get((n.get("defaultTransition") or {}).get("targetNodeId"))))

        # A step waiting on a keyword (not a choice) uses its first
        # transition as the successor - its branching does not depend on the
        # answer.
        if lanjut is None and transisi:
            lanjut = ke_steps(lewati(nama.get((transisi[0].get("destination") or {}).get("node"))))

        for i, b in enumerate(bagian):
            terakhir = i == len(bagian) - 1
            sid = n["name"] if len(bagian) == 1 else f"{n['name']}__{i + 1}"
            s = {"id": sid, "send": b["send"]}
            if b["expect"]:
                s["expect"] = b["expect"]
            if not terakhir:
                s["next"] = f"{n['name']}__{i + 2}"
            elif transisi and b["expect"] and b["expect"]["kind"] == "choice":
                cabang = {}
                for t in transisi:
                    cond = (t.get("condition") or {}).get("payload") or ""
                    tujuan = ke_steps(lewati(nama.get((t.get("destination") or {}).get("node"))))
                    if cond.strip() == "true":
                        cabang["*"] = tujuan
                    elif "=== '" in cond:
                        cabang[cond.split("=== '")[1].split("'")[0]] = tujuan
                s["branch"] = cabang
            elif lanjut and lanjut != "End":
                s["next"] = lanjut
            steps.append(s)

    lesson = {
        "lesson_id": "LESSON_01",
        "title": bot["settings"].get("description") or "Clear Communication Lesson 1",
        "trigger": "MULAI",
        "day": 1,
        "start": steps[0]["id"],
        "steps": steps,
    }

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(steps)} steps ditulis ke {out}")

    from app.core.domain.lesson_content import LessonContentError, parse_lesson

    try:
        parse_lesson(lesson)
        print("Validasi: LOLOS")
    except LessonContentError as exc:
        print(f"Validasi GAGAL:\n{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
