"""Excel (.xlsx) statement ingestion.

The parser converts the active worksheet into canonical CSV text and delegates to
the battle-tested :func:`finpath_core.ingestion.bank_csv.parse_bank_csv` pipeline.
This keeps header aliases, date formats, debit/credit mapping, and row-error codes
identical across CSV and Excel imports.

Legacy binary ``.xls`` workbooks are not supported by openpyxl; upload ``.xlsx``
or export the sheet as CSV instead.
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime
from decimal import Decimal

from finpath_core.ingestion.bank_csv import ParseResult, UnsupportedStatementError, parse_bank_csv


def _cell_text(value: object) -> str:
    """Render a worksheet cell as the text the CSV parser expects."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, float):
        # Avoid scientific notation for large/small monetary cells.
        return format(value, "f")
    return str(value).strip()


def sheet_as_csv(data: bytes) -> str:
    """Convert the active worksheet of an ``.xlsx`` file into CSV text.

    This is the shared Excel front end: statement parsing and the record
    parsers (assets, liabilities, balances) all read the first sheet through
    this helper so cell rendering and row handling stay identical.
    """
    if not data:
        raise UnsupportedStatementError("The uploaded file is empty")

    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover - dependency is installed in the backend
        raise UnsupportedStatementError(
            "Excel imports require the openpyxl package"
        ) from exc

    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise UnsupportedStatementError(
            "Could not open the workbook. Upload a valid .xlsx file (legacy .xls is unsupported)."
        ) from exc

    worksheet = workbook.active
    rows: list[list[str]] = []
    try:
        for row in worksheet.iter_rows(values_only=True):
            cells = [_cell_text(value) for value in row]
            if any(cell for cell in cells):
                rows.append(cells)
    finally:
        workbook.close()

    if not rows:
        raise UnsupportedStatementError("The workbook contains no data rows")

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerows(rows)
    return buffer.getvalue()


def parse_statement_excel(data: bytes) -> ParseResult:
    """Parse the active worksheet of an ``.xlsx`` file into canonical transactions."""
    return parse_bank_csv(sheet_as_csv(data).encode("utf-8"))
