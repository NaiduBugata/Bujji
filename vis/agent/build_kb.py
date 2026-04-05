import os
import re
from docx import Document

KB_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "knowledge",
    "processed",
    "knowledge_base.txt"
)

DOCX_PATHS = [
    r"C:\Users\aaksh\Downloads\PSR_Department of Information Technology.docx",
    r"C:\Users\aaksh\Downloads\it department_profile.docx",
    r"C:\Users\aaksh\Downloads\CSE Data.docx"
]


def _clean(text):
    value = (text or "").replace("\xa0", " ").replace("\u200b", " ")
    value = re.sub(r"^[\s\-\u2022\u25AA\u25CF\u25E6\*]+", "", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def extract_text(docx_path):
    doc = Document(docx_path)
    lines = []

    for p in doc.paragraphs:
        text = _clean(p.text)
        if text:
            lines.append(text)

    # Include tables so important structured content is not lost.
    for table in doc.tables:
        for row in table.rows:
            row_text = " ".join(_clean(cell.text) for cell in row.cells)
            row_text = _clean(row_text)
            if row_text:
                lines.append(row_text)

    return "\n".join(lines)


def merge_to_kb():
    all_text = []
    seen = set()

    for path in DOCX_PATHS:
        print(f"[LOADING] {path}")

        if not os.path.exists(path):
            print(f"[WARNING] File not found: {path}")
            continue

        text = extract_text(path)

        for line in text.split("\n"):
            clean = line.strip()
            dedup_key = clean.lower()
            if clean and dedup_key not in seen:
                seen.add(dedup_key)
                all_text.append(clean)

    final_text = "\n\n".join(all_text)

    os.makedirs(os.path.dirname(KB_PATH), exist_ok=True)

    with open(KB_PATH, "w", encoding="utf-8") as f:
        f.write(final_text)

    print("[SUCCESS] knowledge_base.txt created")
    print("[SIZE]", len(final_text))


if __name__ == "__main__":
    merge_to_kb()
