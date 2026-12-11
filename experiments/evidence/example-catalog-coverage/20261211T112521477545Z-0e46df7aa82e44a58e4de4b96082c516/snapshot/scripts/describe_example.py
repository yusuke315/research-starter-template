"""合成目録の発行年空欄率を全レコードについて集計する。"""

import csv
import io


EXPECTED_IDS = {f"C{number:02d}" for number in range(1, 9)}


def evaluate(data: bytes):
    """結果表と個別計画v1による判定を返す。"""
    reader = csv.reader(io.StringIO(data.decode("utf-8"), newline=""))
    if next(reader, None) != ["record_id", "publication_year"]:
        raise ValueError("unexpected catalog_years.csv header")

    seen = set()
    missing = 0
    for row in reader:
        if len(row) != 2:
            raise ValueError(f"expected two fields at row {reader.line_num}")
        identifier, year = row
        if identifier not in EXPECTED_IDS or identifier in seen:
            raise ValueError(f"unknown or duplicate record_id at row {reader.line_num}")
        seen.add(identifier)
        if year == "":
            missing += 1
        elif len(year) != 4 or not year.isascii() or not year.isdigit() or year.startswith("0"):
            raise ValueError(f"invalid publication_year at row {reader.line_num}")
    if seen != EXPECTED_IDS:
        raise ValueError("catalog census requires all eight records")

    count = len(seen)
    percent = missing * 100 / count
    table = f"catalog_records,missing_years,missing_percent\n{count},{missing},{percent:.1f}\n"
    return table, {
        "catalog_records": count,
        "missing_years": missing,
        "missing_percent": percent,
        "within_limit": percent <= 25,
    }
