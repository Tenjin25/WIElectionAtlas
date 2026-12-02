"""Allocate certified 2026 statewide ward returns to atlas district lines."""

from __future__ import annotations

import csv
import math
from collections import defaultdict
from pathlib import Path

from build_wi_district_results import (
    build_precinct_lookup,
    build_precinct_records,
    build_result_node,
    load_crosswalk_assignments,
    match_row_precincts,
    normalize_county,
    normalize_token,
)
from import_wi_2026_districts import write_slices


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/2026/20261103__wi__general__ward.csv"
OFFICES = {
    "Governor": "governor",
    "Attorney General": "attorney_general",
    "Secretary of State": "secretary_of_state",
    "State Treasurer": "treasurer",
}
SCOPES = {
    "congressional": "2022",
    "state_house": "2024",
    "state_senate": "2024",
}
# Greenleaf incorporated after the 2020 VTD crosswalk. The official 2026
# congressional and Assembly sheets identify these reporting units. Assembly
# district 88 belongs to Senate district 30 (not on the 2026 ballot).
WARD_DISTRICT_OVERRIDES = {
    ("Brown", "Village Of Greenleaf Wards 1-2"): ("8", "2", "1"),
    ("Brown", "Village Of Greenleaf Wards 3-4"): ("8", "88", "30"),
    ("Brown", "Village Of Greenleaf Wards 5-6"): ("8", "2", "1"),
}


def main() -> None:
    precincts_by_county, _ = build_precinct_records()
    by_kind, by_any_kind = build_precinct_lookup(precincts_by_county)
    crosswalks = load_crosswalk_assignments()
    rows_by_district = defaultdict(lambda: {
        "dem_votes": 0.0, "rep_votes": 0.0, "other_votes": 0.0, "total_votes": 0.0,
        "dem_candidate": "", "rep_candidate": "",
    })
    source_totals = defaultdict(lambda: defaultdict(int))
    ward_cache: dict[tuple[str, str], dict[str, dict[str, float]]] = {}
    seen_totals: set[tuple[str, str, str, str, str]] = set()
    missing: set[tuple[str, str]] = set()

    with SOURCE.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            office = OFFICES.get(row["office"])
            if not office:
                continue
            county = normalize_county(row["county"])
            ward = " ".join(row["ward"].split())
            source_totals[office][row["party"]] += int(row["votes"])
            cache_key = (county, ward)
            shares_by_scope = ward_cache.get(cache_key)
            if shares_by_scope is None:
                override = WARD_DISTRICT_OVERRIDES.get(cache_key)
                if override:
                    shares_by_scope = {
                        "congressional": {override[0]: 1.0},
                        "state_house": {override[1]: 1.0},
                        "state_senate": {override[2]: 1.0},
                    }
                else:
                    matched = match_row_precincts(
                        normalize_token(county), ward, by_kind, by_any_kind,
                        allow_municipality_fallback=True,
                    )
                    shares_by_scope = {}
                    if not matched and int(row["total.votes"]):
                        missing.add(cache_key)
                if not override and matched:
                    population = sum(float(item.get("persons") or 0) for item in matched)
                    for scope, lines_year in SCOPES.items():
                        mapping = crosswalks[(scope, lines_year)]
                        district_shares: dict[str, float] = defaultdict(float)
                        for precinct in matched:
                            precinct_share = (
                                float(precinct.get("persons") or 0) / population
                                if precinct.get("_municipality_fallback") and population > 0
                                else 1.0 / len(matched)
                            )
                            weights = mapping.get(str(precinct["geoid"])) or {}
                            weight_sum = sum(weights.values())
                            if not weight_sum:
                                missing.add(cache_key)
                                continue
                            for district, weight in weights.items():
                                district_shares[str(int(district))] += precinct_share * weight / weight_sum
                        if abs(sum(district_shares.values()) - 1) > 1e-6 and int(row["total.votes"]):
                            missing.add(cache_key)
                        shares_by_scope[scope] = dict(district_shares)
                ward_cache[cache_key] = shares_by_scope
            votes = int(row["votes"])
            total_votes = int(row["total.votes"])
            party = row["party"]
            for scope, district_shares in shares_by_scope.items():
                for district, share in district_shares.items():
                    node = rows_by_district[(scope, office, district)]
                    key = "dem_votes" if party == "DEM" else "rep_votes" if party == "REP" else "other_votes"
                    node[key] += votes * share
                    if party == "DEM" and not node["dem_candidate"]:
                        node["dem_candidate"] = row["candidate"]
                    elif party == "REP" and not node["rep_candidate"]:
                        node["rep_candidate"] = row["candidate"]
                    total_key = (office, county, ward, scope, district)
                    if total_key not in seen_totals:
                        node["total_votes"] += total_votes * share
                        seen_totals.add(total_key)

    if missing:
        raise ValueError(f"Ward-to-district mapping incomplete for {len(missing)} units: {sorted(missing)[:20]}")
    results: dict[tuple[str, str], dict[str, dict[str, object]]] = defaultdict(dict)
    for scope in SCOPES:
        for office in OFFICES.values():
            districts = sorted(
                (district for s, o, district in rows_by_district if s == scope and o == office),
                key=int,
            )
            nodes = [rows_by_district[(scope, office, district)] for district in districts]
            raw_dem = sum(node["dem_votes"] for node in nodes)
            raw_rep = sum(node["rep_votes"] for node in nodes)
            if abs(raw_dem - source_totals[office]["DEM"]) > 1e-5 or abs(raw_rep - source_totals[office]["REP"]) > 1e-5:
                raise ValueError(f"District vote reconciliation failed: {scope}, {office}")
            targets = {
                "dem_votes": source_totals[office]["DEM"],
                "rep_votes": source_totals[office]["REP"],
                "other_votes": sum(votes for party, votes in source_totals[office].items() if party not in {"DEM", "REP"}),
            }
            if abs(sum(node["other_votes"] for node in nodes) - targets["other_votes"]) > 1e-5:
                raise ValueError(f"Other-vote reconciliation failed: {scope}, {office}")
            # Largest-remainder rounding keeps every district integral while
            # preserving the certified statewide candidate totals exactly.
            for key, target in targets.items():
                floors = [math.floor(node[key]) for node in nodes]
                remaining = target - sum(floors)
                if not 0 <= remaining <= len(nodes):
                    raise ValueError(f"Invalid rounding remainder: {scope}, {office}, {key}")
                order = sorted(range(len(nodes)), key=lambda index: (-(nodes[index][key] - floors[index]), int(districts[index])))
                for index, node in enumerate(nodes):
                    node[key] = floors[index]
                for index in order[:remaining]:
                    nodes[index][key] += 1
            for district, node in zip(districts, nodes):
                node["total_votes"] = node["dem_votes"] + node["rep_votes"] + node["other_votes"]
                results[(scope, office)][district] = build_result_node(
                    node["dem_votes"], node["rep_votes"], node["other_votes"], node["total_votes"],
                    node["dem_candidate"], node["rep_candidate"], office,
                )
            print(f"{scope} {office}: {len(districts)} districts, DEM={raw_dem:.0f}, REP={raw_rep:.0f}")
    for directory in (ROOT / "data/district_contests", ROOT / "data/district_contests_2024_lines"):
        write_slices(directory, results)


if __name__ == "__main__":
    main()
