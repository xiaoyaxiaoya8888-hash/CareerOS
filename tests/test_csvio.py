"""CSV dialect contract: quoted fields, CRLF, schema checks, upsert."""

import pytest

from careeros import csvio


def _rows(path):
    header, rows = csvio.read_rows(path)
    return header, rows


def test_roundtrip_quotes_everything(tmp_path):
    path = tmp_path / "x.csv"
    csvio.write_rows(str(path), ["a", "b"], [{"a": "1", "b": "带,逗号"}, {"a": "2", "b": '带"引号'}])
    # Read raw (newline=""): the dialect contract is CRLF on disk.
    with open(path, "r", encoding="utf-8", newline="") as f:
        text = f.read()
    assert '"a","b"' in text
    assert '"带,逗号"' in text
    assert '"带""引号"' in text
    assert "\r\n" in text
    header, rows = _rows(str(path))
    assert header == ["a", "b"]
    assert rows[0] == {"a": "1", "b": "带,逗号"}
    assert rows[1] == {"a": "2", "b": '带"引号'}


def test_read_missing_file_raises(tmp_path):
    with pytest.raises(csvio.CsvError):
        csvio.read_rows(str(tmp_path / "nope.csv"))


def test_read_duplicate_columns_raises(tmp_path):
    path = tmp_path / "dup.csv"
    path.write_text("a,a\r\n1,2\r\n", encoding="utf-8")
    with pytest.raises(csvio.CsvError, match="duplicate"):
        csvio.read_rows(str(path))


def test_read_width_mismatch_raises(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text('"a","b"\r\n"1"\r\n', encoding="utf-8")
    with pytest.raises(csvio.CsvError, match="cells"):
        csvio.read_rows(str(path))


def test_upsert_insert_then_replace(tmp_path):
    path = tmp_path / "pool.csv"
    csvio.write_rows(str(path), ["company", "job_title", "status"],
                     [{"company": "A", "job_title": "T", "status": "Pending"}])
    inserted, header = csvio.upsert(str(path), ["company", "job_title"],
                                    {"company": "B", "job_title": "U", "status": "Review"})
    assert inserted
    assert csvio.read_rows(str(path))[1][1]["company"] == "B"
    # replace the A row and add a brand-new column at the same time
    inserted, header = csvio.upsert(str(path), ["company", "job_title"],
                                    {"company": "A", "job_title": "T", "match_score": "80"})
    assert not inserted
    _, rows = _rows(str(path))
    row_a = next(r for r in rows if r["company"] == "A")
    assert row_a["status"] == "Pending"  # untouched field preserved
    assert row_a["match_score"] == "80"  # new column added
    assert "match_score" in header


def test_upsert_missing_key_field_becomes_empty_string(tmp_path):
    # A lead without a job URL is legitimate: missing key fields are ""
    # and the canonical key layer encodes them as "no-url".
    path = tmp_path / "pool.csv"
    csvio.write_rows(str(path), ["company", "job_title", "job_url"], [])
    inserted, _ = csvio.upsert(str(path), ["company", "job_title", "job_url"],
                               {"company": "A", "job_title": "T", "status": "Pending"})
    assert inserted
    _, rows = _rows(str(path))
    assert rows[0]["job_url"] == ""


def test_append_creates_and_appends(tmp_path):
    path = tmp_path / "log.csv"
    csvio.append(str(path), ["a", "b"], {"a": "1", "b": "2"})
    csvio.append(str(path), ["a", "b"], {"a": "3", "b": "4"})
    _, rows = _rows(str(path))
    assert [r["a"] for r in rows] == ["1", "3"]
