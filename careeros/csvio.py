"""The dashboard CSV dialect — the one place that reads and writes it.

The Node dashboard and Excel users both depend on this format, so the
dialect is a hard contract (docs/adr/0002): every field quoted, embedded
quotes doubled, CRLF line endings. This module hides that from callers:
they work with dict rows keyed by header names.

Interface:
    read_rows(path) -> (header: list[str], rows: list[dict])
    write_rows(path, header, rows)
    upsert(path, key_fields, row)   replace-or-insert one row by key
    append(path, header_fields, row)
"""

from __future__ import annotations

import csv
import os
from collections.abc import Iterable


class DashboardDialect(csv.excel):
    """The dashboard contract (docs/adr/0002): every field quoted, CRLF."""

    quoting = csv.QUOTE_ALL
    lineterminator = "\r\n"


DIALECT = DashboardDialect


class CsvError(Exception):
    """A CSV file did not match the expected schema or dialect."""


def _open_read(path: str):
    return open(path, "r", encoding="utf-8-sig", newline="")


def _open_write(path: str):
    return open(path, "w", encoding="utf-8", newline="")


def read_rows(path: str) -> tuple[list[str], list[dict]]:
    """Read a CSV file into (header, dict-rows). Header cells are stripped."""
    if not os.path.exists(path):
        raise CsvError(f"file not found: {path}")
    with _open_read(path) as f:
        reader = csv.reader(f, DIALECT)
        try:
            raw = [row for row in reader if any(cell.strip() for cell in row)]
        except csv.Error as e:
            raise CsvError(f"malformed CSV in {path}: {e}") from e
    if not raw:
        raise CsvError(f"CSV is empty: {path}")
    header = [h.strip() for h in raw[0]]
    if len(set(header)) != len(header):
        raise CsvError(f"duplicate columns in {path}: {header}")
    rows = []
    for i, cells in enumerate(raw[1:], start=2):
        if len(cells) != len(header):
            raise CsvError(
                f"row {i} in {path} has {len(cells)} cells, expected {len(header)}"
            )
        rows.append(dict(zip(header, cells)))
    return header, rows


def write_rows(path: str, header: Iterable[str], rows: Iterable[dict]) -> None:
    """Write dict rows under the given header, all fields quoted, CRLF."""
    header = list(header)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with _open_write(tmp) as f:
        writer = csv.DictWriter(f, fieldnames=header, dialect=DIALECT)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in header})
    os.replace(tmp, path)


def _key(row: dict, key_fields: list[str]) -> tuple:
    # Missing key fields are treated as empty strings: a lead without a
    # job URL is a legitimate row, and the canonical job key encodes it
    # as "no-url" at a higher layer (careeros/queue.py).
    return tuple(str(row.get(k, "")).strip() for k in key_fields)


def upsert(path: str, key_fields: list[str], row: dict) -> tuple[bool, list[str]]:
    """Replace the row matching key_fields, or append it if absent.

    Returns (inserted: bool, header). Extra keys in `row` are added as new
    columns at the end so forward-compatible files stay openable by older
    dashboards. Writes atomically (tmp + replace).
    """
    header, rows = read_rows(path)
    key = _key(row, key_fields)
    for k in row:
        if k not in header:
            header.append(k)
    idx = next(
        (i for i, r in enumerate(rows) if _key(r, key_fields) == key),
        None,
    )
    if idx is None:
        rows.append(dict(row))
        inserted = True
    else:
        merged = dict(rows[idx])
        merged.update(row)
        rows[idx] = merged
        inserted = False
    write_rows(path, header, rows)
    return inserted, header


def append(path: str, header_fields: list[str], row: dict) -> None:
    """Append one row. If the file is missing it is created with header_fields.

    The appended row is mapped to the file's *actual* header, so it stays
    well-formed even if the on-disk column order drifted from the caller's
    assumption.
    """
    if os.path.exists(path):
        header, _ = read_rows(path)  # validate before touching it
        with open(path, "a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=header, dialect=DIALECT)
            writer.writerow({k: row.get(k, "") for k in header})
        return
    write_rows(path, header_fields, [row])
