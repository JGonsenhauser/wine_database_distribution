"""Parse an uploaded importer/distributor portfolio into producer names."""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

from wineroutes.validate.producer import clean_producer_name, validate_producer_name

HEADER_HINTS = {
    "producer", "winery", "estate", "domaine", "brand", "name",
    "producer_name", "winery_name", "vendor",
}

PRICE_RE = re.compile(r"^\$?\d[\d,]*\.?\d*$")
SKU_RE = re.compile(r"^[A-Z0-9\-]{2,12}$")


@dataclass
class ParseResult:
    names: list[str] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)
    source_format: str = ""
    warnings: list[str] = field(default_factory=list)


def _accept(raw: str, *, allow_single_word: bool) -> str | None:
    if not raw:
        return None
    name = clean_producer_name(str(raw).strip().strip('"').strip("'"))
    if not name or PRICE_RE.match(name) or SKU_RE.match(name):
        return None
    if len(name) < 2 or len(name) > 80:
        return None
    if not validate_producer_name(name, allow_single_word=allow_single_word):
        return None
    return name


def _dedupe(names: list[str]) -> list[str]:
    seen = set()
    out = []
    for n in names:
        key = n.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(n)
    return out


def _parse_text_lines(text: str, allow_single_word: bool) -> tuple[list[str], list[str]]:
    accepted, rejected = [], []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        # CSV-ish: take first cell
        cell = line.split(",")[0].split("\t")[0].strip()
        name = _accept(cell, allow_single_word=allow_single_word)
        if name:
            accepted.append(name)
        elif cell:
            rejected.append(cell[:80])
    return accepted, rejected


def _parse_csv_bytes(data: bytes, allow_single_word: bool) -> tuple[list[str], list[str]]:
    text = data.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        return [], []
    header = [c.strip().lower() for c in rows[0]]
    col = 0
    start = 0
    for i, h in enumerate(header):
        if h in HEADER_HINTS or any(hint in h for hint in HEADER_HINTS):
            col = i
            start = 1
            break
    accepted, rejected = [], []
    for row in rows[start:]:
        if not row or col >= len(row):
            continue
        name = _accept(row[col], allow_single_word=allow_single_word)
        if name:
            accepted.append(name)
        elif row[col].strip():
            rejected.append(row[col].strip()[:80])
    return accepted, rejected


def _parse_xlsx(data: bytes, allow_single_word: bool) -> tuple[list[str], list[str]]:
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    if not rows:
        return [], []
    header = [str(c).strip().lower() if c is not None else "" for c in rows[0]]
    col = 0
    start = 0
    for i, h in enumerate(header):
        if h in HEADER_HINTS or any(hint in h for hint in HEADER_HINTS):
            col = i
            start = 1
            break
    accepted, rejected = [], []
    for row in rows[start:]:
        if not row or col >= len(row) or row[col] is None:
            continue
        name = _accept(str(row[col]), allow_single_word=allow_single_word)
        if name:
            accepted.append(name)
        else:
            rejected.append(str(row[col])[:80])
    return accepted, rejected


def _parse_pdf(data: bytes, allow_single_word: bool) -> tuple[list[str], list[str]]:
    import pdfplumber

    accepted, rejected = [], []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages:
            tables = page.extract_tables() or []
            for table in tables:
                for row in table or []:
                    if not row:
                        continue
                    cell = next((c for c in row if c and str(c).strip()), None)
                    if not cell:
                        continue
                    name = _accept(str(cell), allow_single_word=allow_single_word)
                    if name:
                        accepted.append(name)
            text = page.extract_text() or ""
            for line in text.splitlines():
                name = _accept(line, allow_single_word=allow_single_word)
                if name:
                    accepted.append(name)
                elif line.strip() and len(line.strip()) > 2:
                    rejected.append(line.strip()[:80])
    return accepted, rejected


def parse_portfolio(
    filename: str,
    data: bytes,
    *,
    allow_single_word: bool = True,
) -> ParseResult:
    """Detect format from filename and extract producer names."""
    result = ParseResult()
    suffix = Path(filename).suffix.lower()
    try:
        if suffix in {".xlsx", ".xlsm"}:
            result.source_format = "xlsx"
            accepted, rejected = _parse_xlsx(data, allow_single_word)
        elif suffix == ".pdf":
            result.source_format = "pdf"
            accepted, rejected = _parse_pdf(data, allow_single_word)
        elif suffix in {".csv", ".tsv"}:
            result.source_format = "csv"
            accepted, rejected = _parse_csv_bytes(data, allow_single_word)
        else:
            result.source_format = "txt"
            accepted, rejected = _parse_text_lines(
                data.decode("utf-8-sig", errors="replace"), allow_single_word
            )
    except Exception as exc:
        result.warnings.append(f"parse error: {exc}")
        return result

    result.names = _dedupe(accepted)
    result.rejected = rejected[:200]
    if suffix == ".pdf" and len(result.names) < 5:
        result.warnings.append(
            "PDF yielded few names. A CSV/XLSX with a Producer column is more reliable."
        )
    return result
