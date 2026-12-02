"""Build exact 2026 district contest totals from WEC's certified workbook."""

from __future__ import annotations

import json
import re
from pathlib import Path

from openpyxl import load_workbook

from build_wi_district_results import build_result_node


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/2026/November_3_2026_General_Election_Ward_by_Ward_Report.xlsx"
DATA_DIR = ROOT / "data"
SCOPE_BY_PREFIX = {
    "REPRESENTATIVE IN CONGRESS": ("congressional", "us_house"),
    "STATE SENATOR": ("state_senate", "state_senate"),
    "REPRESENTATIVE TO THE ASSEMBLY": ("state_house", "state_house"),
}


def parse_sheet(sheet) -> tuple[str, str, str, dict[str, object]]:
    title = str(sheet["A7"].value or "")
    match = re.fullmatch(r"(.+) DISTRICT (\d+)", title)
    if not match or match.group(1) not in SCOPE_BY_PREFIX:
        raise ValueError(f"Unexpected district sheet: {sheet.title}: {title}")
    scope, office = SCOPE_BY_PREFIX[match.group(1)]
    district = str(int(match.group(2)))
    parties = [cell.value for cell in sheet[9]]
    candidates = [cell.value for cell in sheet[10]]
    office_totals = [row for row in sheet.iter_rows(min_row=11, values_only=True) if row[0] == "Office Totals:"]
    if len(office_totals) != 1:
        raise ValueError(f"Expected one office total: {title}")
    total_row = office_totals[0]
    total_votes = int(total_row[2] or 0)
    dem_votes = rep_votes = other_votes = 0
    dem_candidate = rep_candidate = ""
    for column, candidate in enumerate(candidates):
        if column < 3 or not candidate or not str(candidate).strip():
            continue
        party = str(parties[column] or "").strip().upper()
        votes = int(total_row[column] or 0)
        if votes < 0:
            raise ValueError(f"Negative vote total: {title}, {candidate}")
        if party == "DEM":
            dem_votes += votes
            if not dem_candidate:
                dem_candidate = " ".join(str(candidate).split())
        elif party == "REP":
            rep_votes += votes
            if not rep_candidate:
                rep_candidate = " ".join(str(candidate).split())
        else:
            other_votes += votes
    if dem_votes + rep_votes + other_votes != total_votes:
        raise ValueError(f"Candidate totals do not reconcile: {title}")
    return scope, office, district, build_result_node(
        dem_votes, rep_votes, other_votes, total_votes, dem_candidate, rep_candidate, office
    )


def write_slices(directory: Path, results: dict[tuple[str, str], dict[str, dict[str, object]]]) -> None:
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = [entry for entry in manifest["files"] if not (
        entry.get("year") == 2026 and (entry.get("scope"), entry.get("contest_type")) in results
    )]
    for (scope, office), districts in sorted(results.items()):
        filename = f"{scope}_{office}_2026.json"
        payload = {"general": {"results": dict(sorted(districts.items(), key=lambda item: int(item[0])))}}
        (directory / filename).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        entries.append({
            "scope": scope,
            "contest_type": office,
            "year": 2026,
            "election_type": "general",
            "file": filename,
            "rows": len(districts),
        })
    entries.sort(key=lambda entry: (entry["year"], entry["scope"], entry["contest_type"]))
    manifest_path.write_text(json.dumps({"files": entries}, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    workbook = load_workbook(SOURCE, read_only=True, data_only=True)
    results: dict[tuple[str, str], dict[str, dict[str, object]]] = {}
    for sheet in workbook.worksheets[5:129]:
        scope, office, district, payload = parse_sheet(sheet)
        bucket = results.setdefault((scope, office), {})
        if district in bucket:
            raise ValueError(f"Duplicate district: {scope} {district}")
        bucket[district] = payload
    expected = {("congressional", "us_house"): 8, ("state_senate", "state_senate"): 17, ("state_house", "state_house"): 99}
    if {key: len(value) for key, value in results.items()} != expected:
        raise ValueError("District coverage does not match the certified workbook")
    for directory in (DATA_DIR / "district_contests", DATA_DIR / "district_contests_2024_lines"):
        write_slices(directory, results)
        print(f"Wrote 2026 district contests to {directory}")


if __name__ == "__main__":
    main()
