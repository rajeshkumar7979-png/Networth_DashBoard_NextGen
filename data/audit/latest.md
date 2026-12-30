# Northline daily self-audit — 2026-12-30T12:53:21Z

- Critical: **0**
- Warning: **1**
- Info: **10**
- Auto-fixes: **1**
- Healthy: **True**

## Issues
- `info` **BOOK_COMMITTED**: Committed-size book present (36159 bytes)
- `info` **CASH_SHEET_OK**: Cash sheet present: 'Cash in Hand' (6 data rows)
- `warning` **HAD_INDIAN_COMMAS**: Found and fixed 3 non-plain numeric cell(s) in FD/book
- `info` **HISTORY_LAST**: Last history row date=2026-12-30 rows=70
- `info` **HOLDINGS_COUNT**: Holdings cache has 21 fund key(s)
- `info` **HOLDINGS_ASOF**: Holdings as_of values: ['2026-11-30', '2026-12-15']
- `info` **HOLDINGS_ASOF_DIST**: Holdings as_of distribution: 2026-11-30:19, 2026-12-15:2
- `info` **HOLDINGS_FRESH**: All cached fund holdings within 40 days of as_of
- `info` **AMFI_SAVED**: AMFI cache saved_at=2026-12-30 12:09
- `info` **WORKFLOW_BOOK_GUARD**: Holdings workflow has committed-book size guard
- `info` **GUARD_OK**: check_critical_files.py passed

## Fixes applied
- `2026-12-30T12:53:21Z` **NORMALIZE_INDIAN_COMMAS**: Normalized 3 numeric cell(s) in workbook (Indian commas / quotes)

