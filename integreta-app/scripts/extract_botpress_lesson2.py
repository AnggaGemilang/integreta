#!/usr/bin/env python3
"""Ekstrak konten Lesson 2 (latihan jawaban bebas) dari export Botpress.

Every piece of text, the grading rubric and the class list come STRAIGHT from
bot.json - not one word is retyped by hand, so nothing can change by
accident.

Yang TIDAK ikut dipindahkan, beserta alasannya:

- Instruksi `action/Execute` berisi pencatatan ke Apps Script. Pencatatan
  Recording is our code's job (hr_sessions, lesson_attempts), not content.
- Node `ContohDialogPetani` dan `ContohDialogDistributor` hanya berisi
  transisi otonom tanpa teks - isinya dulu dikarang agen Botpress saat itu
  The feedback rubric already covers their role: it shows "a clearer
  example" whenever the participant scores below 3.
- Node `Video1` kosong tanpa instruksi apa pun.

    python scripts/extract_botpress_lesson2.py <file.bpz> -o content/lessons/lesson_02.json
"""

import argparse
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.domain.lesson_content import parse_lesson  # noqa: E402

# The class keys used in branches. Botpress used long English sentences
# berbahasa Inggris sebagai label sekaligus value; di sini sentence itu tetap
# are kept as the DESCRIPTION for the grader, but branches use short
# short keys so the lesson definition stays readable.
RELEVAN = "relevan"
DI_LUAR = "di_luar_kasus"


def value(v):
    if not isinstance(v, dict):
        return v or ""
    return v.get("dynamicValue") or v.get("staticValue") or ""


def read_node(flow: dict, nama: str) -> dict:
    n = [x for x in flow["nodes"] if x["name"] == nama][0]
    result = {"teks": [], "question": "", "kelas": None, "context": "", "rubric": ""}
    for ins in n.get("instructions") or []:
        tipe = ins.get("type")
        if tipe == "content" and (ins.get("content") or {}).get("type") == "text":
            result["teks"].append(value(ins["content"]["text"]))
        elif tipe == "capture":
            result["question"] = value(ins.get("question"))
        elif tipe == "aiclassify":
            result["context"] = value(ins["task"]["input"])
            result["kelas"] = [c["value"] for c in ins["task"]["classes"]["staticValue"]]
        elif tipe == "ai-generate":
            result["rubric"] = value(ins["task"]["input"])
    return result


def class_map(labels: list[str]) -> dict[str, str]:
    """Pasangkan dua sentence kelas Botpress ke kunci cabang kita.

    The order is not fixed in Botpress - in one node "Di luar kasus" comes
    dulu, di node lain "Upaya relevan" - jadi dicocokkan dari isinya, bukan
    dari posisinya."""
    result = {}
    for sentence in labels:
        kunci = DI_LUAR if sentence.lower().startswith("di luar") else RELEVAN
        result[kunci] = sentence
    if set(result) != {RELEVAN, DI_LUAR}:
        raise SystemExit(f"Unrecognised classes: {labels}")
    return result


def exercise_step(sim: dict, step_id: str, store_as: str, feedback_target: str,
                    retry_target: str) -> dict:
    send = [{"type": "text", "text": t} for t in sim["teks"]]
    if sim["question"]:
        send.append({"type": "text", "text": sim["question"]})
    return {
        "id": step_id,
        "send": send,
        "expect": {
            "kind": "free_text",
            "store_as": store_as,
            "retry_message": (
                "Coba tulis jawabanmu dalam satu atau dua sentence ya, "
                "seolah kamu benar-benar mengirim pesan itu."
            ),
            "classify": {
                "context": sim["context"].replace("{{event.preview}}", "").strip(),
                "classes": class_map(sim["kelas"]),
                # Kalau penilaian gagal, peserta DIANGGAP sudah mencoba dan
                # tetap mendapat umpan balik. Memutarnya ke pengulangan hanya
                # because the model misbehaved would punish someone who did
                # nothing wrong.
                "default": RELEVAN,
            },
        },
        "branch": {RELEVAN: feedback_target, DI_LUAR: retry_target, "*": feedback_target},
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bpz")
    parser.add_argument("-o", "--output", required=True)
    args = parser.parse_args(argv)

    z = zipfile.ZipFile(args.bpz)
    bot = json.loads(z.read("bot.json"))
    main_flow = [f for f in bot["flows"] if f.get("name") == "Main"][0]

    pembuka = read_node(main_flow, "PembukaLatihan")
    sim1 = read_node(main_flow, "SimulasiPetani")
    fb1 = read_node(main_flow, "FeedbackPetani")
    ulang1 = read_node(main_flow, "UlangJawabanPetani")
    sim2 = read_node(main_flow, "SimulasiDistributor")
    fb2 = read_node(main_flow, "FeedbackDistributor")
    ulang2 = read_node(main_flow, "UlangJawabanDistributor")
    outro = read_node(main_flow, "OutroLatihan")

    def retry_step(node, sim, step_id, store_as, target):
        # Node pengulangan di Botpress mengirim "{{event.preview}}" saja sebagai
        # as its grading context - it relied on the conversation history its
        # agent still held. Our grader has no such history, so the scenario
        # context is taken from the simulation node. It is the same scenario.
        node = {**node, "context": sim["context"], "kelas": node["kelas"]}
        l = exercise_step(node, step_id, store_as, target, target)
        # The retry does not loop again: after one request to try again, the
        # participant moves on to feedback whatever the grading says. The
        # feedback rubric already shows a clearer example.
        l["branch"] = {RELEVAN: target, DI_LUAR: target, "*": target}
        return l

    def feedback_step(node, step_id, target):
        return {
            "id": step_id,
            "send": [
                {
                    "type": "generated",
                    "prompt": node["rubric"].replace("{{event.preview}}", "{{jawaban}}"),
                    "fallback": (
                        "Terima kasih, jawabanmu sudah tercatat. Maaf, penilaian "
                        "otomatisnya sedang tidak bisa dipakai, jadi ulasannya belum "
                        "bisa saya tampilkan."
                    ),
                },
                {"type": "text", "text": node["question"]},
            ],
            "expect": {"kind": "keyword", "keyword": "1"},
            "next": target,
        }

    lesson = {
        "lesson_id": "LESSON_02",
        "title": "Clear Communication Lesson 2",
        "trigger": "ADAPTIF",
        "day": 2,
        "start": "INTRO",
        "steps": [
            {
                "id": "INTRO",
                "send": [{"type": "text", "text": t} for t in pembuka["teks"]],
                "expect": {"kind": "keyword", "keyword": "1"},
                "next": "LATIHAN_01",
            },
            exercise_step(sim1, "LATIHAN_01", "jawabanLatihan01", "FEEDBACK_01", "ULANG_01"),
            retry_step(ulang1, sim1, "ULANG_01", "jawabanLatihan01", "FEEDBACK_01"),
            feedback_step(fb1, "FEEDBACK_01", "LATIHAN_02"),
            exercise_step(sim2, "LATIHAN_02", "jawabanLatihan02", "FEEDBACK_02", "ULANG_02"),
            retry_step(ulang2, sim2, "ULANG_02", "jawabanLatihan02", "FEEDBACK_02"),
            feedback_step(fb2, "FEEDBACK_02", "OUTRO"),
            {"id": "OUTRO", "send": [{"type": "text", "text": t} for t in outro["teks"]]},
        ],
    }

    # Validated here too, not only at load time, so a mistake surfaces now
    # rather than later in the middle of a participant's conversation.
    parse_lesson(lesson)

    Path(args.output).write_text(
        json.dumps(lesson, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"{args.output}: {len(lesson['steps'])} steps")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
