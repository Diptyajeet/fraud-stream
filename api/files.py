"""Read uploaded transactions, and write tables, as CSV, JSON or Excel.

A problem is reported by row and column. The value itself is never repeated, because
it could be a real card number.
"""

import csv
import io
import json
import zipfile
from datetime import UTC, date, datetime

from openpyxl import Workbook, load_workbook

from features.card import hash_card, load_key
from features.wording import CATEGORIES
from streaming.messages import BadMessage, Transaction, check

MAX_BYTES = 5 * 2**20
MAX_UNZIPPED = 50 * 2**20  # an Excel file is a zip, and a tiny one can unpack to gigabytes
MAX_ROWS = 5_000
FORMATS = {
    "csv": "text/csv; charset=utf-8",
    "json": "application/json",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
# Our names, and the names used in the Kaggle files.
NAMES = {
    "time": ("time", "unix_time"),
    "amount": ("amount", "amt"),
    "category": ("category",),
    "card": ("card", "cc_num"),
}


class BadFile(ValueError):
    """The whole file cannot be used. The message is shown to the user."""


def _table(rows) -> list[tuple[int, dict]]:
    """Rows of cells, the first being the header, as (row number, values)."""
    rows = iter(rows)
    header = [str(h or "").strip().lower() for h in next(rows, [])]
    table = []
    for number, row in enumerate(rows, start=2):  # the header is row 1
        if any(cell not in (None, "") for cell in row):
            table.append((number, dict(zip(header, row))))
        if len(table) > MAX_ROWS:
            raise BadFile(f"The file has more than {MAX_ROWS:,} rows.")
    return table


def read_rows(data: bytes, file_format: str) -> list[tuple[int, dict]]:
    """Every transaction with its row number, as the user would count it."""
    if len(data) > MAX_BYTES:
        raise BadFile(f"The file is larger than {MAX_BYTES // 2**20} MB.")
    try:
        if file_format == "xlsx":
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if sum(item.file_size for item in archive.infolist()) > MAX_UNZIPPED:
                    raise BadFile("The Excel file is too large when unpacked.")
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            rows = _table(book.worksheets[0].iter_rows(values_only=True))
        elif file_format == "json":
            rows = json.loads(data.decode("utf-8-sig"))
            if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
                raise BadFile("The JSON must be a list of objects, one per transaction.")
            if len(rows) > MAX_ROWS:
                raise BadFile(f"The file has more than {MAX_ROWS:,} rows.")
            rows = [
                (number, {str(k).strip().lower(): v for k, v in row.items()})
                for number, row in enumerate(rows, start=1)
            ]
        else:
            rows = _table(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")))
    except BadFile:
        raise
    except Exception:  # each format fails in many ways, and the user needs one clear answer
        raise BadFile(f"This does not look like a valid {file_format.upper()} file.") from None
    if not rows:
        raise BadFile("The file has no transactions.")
    present = {name for _, row in rows for name in row}
    missing = [name for name in ("time", "amount", "category") if not present & {*NAMES[name]}]
    if missing:
        raise BadFile(f"Missing columns: {', '.join(missing)}.")
    return rows


def _time(value) -> int:
    """Seconds, from a date and time or Unix seconds. A time without a zone means UTC."""
    if isinstance(value, bool):
        raise ValueError
    if isinstance(value, int | float):
        return int(value)
    if not isinstance(value, date):
        text = str(value).strip()
        if text.isdigit():
            return int(text)
        value = datetime.fromisoformat(text)
    if not isinstance(value, datetime):
        value = datetime(value.year, value.month, value.day)
    return int((value if value.tzinfo else value.replace(tzinfo=UTC)).timestamp())


def to_transactions(rows: list[tuple[int, dict]]) -> tuple[list[Transaction], list[dict]]:
    """Valid transactions in time order, and a list of problems. Ids are row numbers."""
    key, good, problems = load_key(), [], []

    def cell(row, column):
        value = next((row[n] for n in NAMES[column] if row.get(n) not in (None, "")), None)
        if value is None:
            raise ValueError(f"{column} is empty")
        return value

    for number, row in rows:
        try:
            try:
                when = _time(cell(row, "time"))
            except (ValueError, OverflowError, OSError) as error:
                raise ValueError(str(error) if "empty" in str(error) else "time is not a date") from None
            try:
                amount = float(cell(row, "amount"))
            except (ValueError, TypeError) as error:
                raise ValueError(
                    str(error) if "empty" in str(error) else "amount is not a number"
                ) from None
            category = str(cell(row, "category")).strip()
            if category not in CATEGORIES:
                raise ValueError("category is not one the model knows")
            try:
                card = str(cell(row, "card")).strip()
            except ValueError:
                card = f"row {number}"  # no card column: every row is its own card
            good.append(
                check(Transaction(str(number), when, hash_card(card, key), category, amount))
            )
        except BadMessage as error:
            text = str(error).replace("unix_time must be whole seconds", "time is out of range")
            problems.append({"row": number, "problem": text.replace("amt", "amount")})
        except ValueError as error:
            problems.append({"row": number, "problem": str(error)})
    good.sort(key=lambda tx: (tx.unix_time, int(tx.trans_num)))
    return good, problems


def _safe(value):
    """Stop a spreadsheet from running text as a formula."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def write_rows(rows: list[dict], columns: list[str], file_format: str) -> bytes:
    if file_format == "json":
        picked = [{c: row[c] for c in columns} for row in rows]
        return json.dumps(picked, indent=2, default=str).encode()
    table = [columns] + [
        [_safe("; ".join(v) if isinstance(v := row[c], list) else v) for c in columns]
        for row in rows
    ]
    if file_format == "csv":
        text = io.StringIO(newline="")
        csv.writer(text).writerows(table)
        return text.getvalue().encode("utf-8-sig")  # the mark makes Excel read UTF-8
    book = Workbook(write_only=True)
    sheet = book.create_sheet("fraud-stream")
    for row in table:
        sheet.append(row)
    data = io.BytesIO()
    book.save(data)
    return data.getvalue()
