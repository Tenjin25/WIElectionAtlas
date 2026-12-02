# 2026 result sources

The April 7 spring-election workbooks and normalized CSVs are Wisconsin Elections Commission exports.

`November_3_2026_General_Election_Ward_by_Ward_Report.xlsx` is the Wisconsin Elections Commission's official November 3 general-election ward-by-ward canvass, released November 30, 2026. `scripts/import_wi_2026_general.py` normalizes its four statewide executive contests to `20261103__wi__general__ward.csv`. Each contest has 3,638 reporting units across all 72 counties. The generated CSV reconciles to the workbook's office totals:

| Contest | Democratic votes | Republican votes |
| --- | ---: | ---: |
| Governor | 1,441,175 | 1,227,984 |
| Attorney general | 1,451,302 | 1,204,388 |
| Secretary of state | 1,337,309 | 1,205,331 |
| Treasurer | 1,362,438 | 1,268,414 |

Official source: https://elections.wi.gov/election-result/november-3-2026-general-election-results

The workbook's eight congressional, 17 state Senate, and 99 Assembly contests are imported as exact district totals by `scripts/import_wi_2026_districts.py`. These district slices use the existing congressional and 2024 legislative boundaries. La Crosse County's new Village of French Island is matched to its former Town of Campbell wards in the current precinct geometry, following the state's May 2026 incorporation record: https://mds.wi.gov/View/Documents?ID=10725&Type=IncorporationFile

`scripts/aggregate_wi_2026_statewide_districts.py` also allocates the four statewide contests to all 8 congressional, 99 Assembly, and 33 Senate districts on those lines. It distributes combined ward reporting units through the atlas's ward-to-district area crosswalk and uses largest-remainder rounding so each district has whole votes and every scope sums to the certified statewide totals. The Village of Greenleaf was incorporated after the 2020 ward crosswalk; its three reporting units follow the districts identified in the 2026 WEC congressional and Assembly sheets. Greenleaf Wards 3-4 belong to Assembly 88 and therefore Senate 30. Zero-vote units in Lake Hallie and Fox Crossing do not affect the sums. These district allocations are modeled where a reporting unit spans multiple map wards or districts; the source office totals remain exact.

The 2025 precinct geometry has only Greenleaf Wards 1-2. Wards 3-4 and 5-6 are omitted from the 2026 precinct slices until a matching boundary file is available, so their votes are not painted onto the wrong precincts. County and district results include their certified votes.

`20261103__wi__general__county.csv` is the earlier provisional county-level governor file assembled from the Associated Press Wisconsin results display, updated November 9, 2026 at 9:52 a.m. It is retained for provenance but is superseded by the official ward CSV above.

Jefferson County was cross-checked against the county's November 3 results page, which reported 32 of 32 precincts and 20,749 votes for Tiffany and 17,338 for Crowley. Those county figures are used in the provisional file because the AP county-map control incorrectly resolves Jefferson to Waukesha.

Sources:

- https://www.wpr.org/elections/2026-general-election-results
- https://apps.jeffersoncountywi.gov/jc/election/results/11032026

The aggregate builder automatically ignores the county fallback when the matching `20261103__wi__general__ward.csv` exists.
