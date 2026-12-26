"""CLI untuk ingest dokumen SOP/peraturan tanpa lewat HTTP endpoint.

Pakai:
    python scripts/ingest_documents.py path/ke/dokumen.pdf
    python scripts/ingest_documents.py path/ke/folder/ --title "SOP Cuti"
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.wiring import container  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", help="Path ke file atau folder dokumen")
    parser.add_argument("--title", default=None)
    parser.add_argument("--version", default=None)
    args = parser.parse_args()

    target = Path(args.path)
    files = [target] if target.is_file() else sorted(target.glob("*"))

    ingestion = container().ingestion

    for file_path in files:
        if file_path.suffix.lower() not in {".pdf", ".docx", ".txt", ".md"}:
            continue
        print(f"Ingesting {file_path} ...")
        document_id = ingestion.ingest_file(file_path, title=args.title, version=args.version)
        print(f"  -> document_id={document_id}")


if __name__ == "__main__":
    main()
