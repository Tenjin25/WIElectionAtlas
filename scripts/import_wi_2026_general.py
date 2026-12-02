"""Normalize the WEC November 2026 ward workbook for the atlas builders."""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/2026/November_3_2026_General_Election_Ward_by_Ward_Report.xlsx"
OUTPUT = ROOT / "data/2026/20261103__wi__general__ward.csv"
SHEETS = {
    "Sheet2": "Governor",
    "Sheet3": "Attorney General",
    "Sheet4": "Secretary of State",
    "Sheet5": "State Treasurer",
}
FIELDNAMES = ("county", "ward", "office", "district", "total.votes", "party", "candidate", "votes")


def clean_label(value: object) -> str:
    return " ".join(str(value or "").split())


def import_sheet(sheet, office: str) -> tuple[list[dict[str, object]], dict[str, int]]:
    header_row = 10 if office == "Governor" else 9
    party_headers = [cell.value for cell in sheet[header_row]]
    candidate_headers = [cell.value for cell in sheet[header_row + 1]]
    candidates = [
        (
            column,
            clean_label(party_headers[column]),
            clean_label(str(candidate).splitlines()[0] if office == "Governor" else candidate),
        )
        for column, candidate in enumerate(candidate_headers)
        if column >= 3 and candidate is not None and clean_label(candidate)
    ]
    rows: list[dict[str, object]] = []
    totals: dict[str, int] = defaultdict(int)
    county = ""
    office_totals: tuple[object, ...] | None = None
    for values in sheet.iter_rows(min_row=header_row + 2, values_only=True):
        if values[0] == "Office Totals:":
            office_totals = values
            break
        if values[0] and clean_label(values[0]):
            county = clean_label(values[0]).title()
        ward = clean_label(values[1]).title()
        if not ward or ward.lower() == "county totals:":
            continue
        if not county or not isinstance(values[2], int):
            raise ValueError(f"Invalid reporting unit: {office}, {county}, {ward}")
        total_votes = values[2]
        candidate_total = 0
        for column, party, candidate in candidates:
            votes = values[column] or 0
            if not isinstance(votes, int) or votes < 0:
                raise ValueError(f"Invalid vote count: {office}, {county}, {ward}, {candidate}")
            candidate_total += votes
            totals[party] += votes
            rows.append({
                "county": county,
                "ward": ward,
                "office": office,
                "district": "",
                "total.votes": total_votes,
                "party": party,
                "candidate": candidate,
                "votes": votes,
            })
        if candidate_total != total_votes:
            raise ValueError(f"Vote sum mismatch: {office}, {county}, {ward}: {candidate_total} != {total_votes}")
    if office_totals is None:
        raise ValueError(f"Missing office totals: {office}")
    for column, party, candidate in candidates:
        expected = office_totals[column] or 0
        actual = sum(int(row["votes"]) for row in rows if row["candidate"] == candidate)
        if actual != expected:
            raise ValueError(f"Office total mismatch: {office}, {candidate}: {actual} != {expected}")
    if len({(row["county"], row["ward"]) for row in rows}) != 3638:
        raise ValueError(f"Unexpected ward reporting unit count: {office}")
    return rows, totals


def main() -> None:
    workbook = load_workbook(SOURCE, read_only=True, data_only=True)
    output_rows: list[dict[str, object]] = []
    for name, office in SHEETS.items():
        rows, totals = import_sheet(workbook[name], office)
        output_rows.extend(rows)
        print(f"{office}: {len(rows)} candidate rows; DEM={totals['DEM']:,}, REP={totals['REP']:,}")
    with OUTPUT.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(output_rows)
    print(f"Wrote {OUTPUT} ({len(output_rows)} rows)")


if __name__ == "__main__":
    main()
