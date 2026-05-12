from __future__ import annotations

import csv
import re
from io import BytesIO, StringIO

from openpyxl import load_workbook


EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _normalize_row(row: list[str], line_number: int) -> tuple[dict, str | None]:
    if len(row) < 2:
        return {}, f"Line {line_number}: expected at least name,email"
    name = str(row[0] or "").strip()
    email = str(row[1] or "").strip().lower()
    department = str(row[2] or "").strip() if len(row) > 2 else ""
    if not name:
        name = email
    if not EMAIL_RE.match(email):
        return {}, f"Line {line_number}: invalid email {email}"
    return {
        "display_name": name[:180],
        "email": email,
        "department": department[:160]
    }, None


def parse_target_import(filename: str, content: bytes) -> tuple[list[dict], list[str]]:
    lower = filename.lower()
    rows: list[list[str]] = []
    errors: list[str] = []

    if lower.endswith(".csv"):
        text = content.decode("utf-8-sig")
        reader = csv.reader(StringIO(text))
        rows = [row for row in reader if any(str(cell).strip() for cell in row)]
    elif lower.endswith(".xlsx"):
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
        sheet = workbook.active
        rows = [
            [str(cell or "").strip() for cell in row]
            for row in sheet.iter_rows(values_only=True)
            if row and any(str(cell or "").strip() for cell in row)
        ]
    else:
        return [], ["Unsupported file type. Use CSV or XLSX."]

    if rows and rows[0] and str(rows[0][0]).strip().lower() in {"name", "display_name", "full name"}:
        rows = rows[1:]

    targets: list[dict] = []
    seen: set[str] = set()
    for index, row in enumerate(rows, start=1):
        target, error = _normalize_row(row, index)
        if error:
            errors.append(error)
            continue
        if target["email"] in seen:
            continue
        seen.add(target["email"])
        targets.append(target)

    return targets, errors
