# TIGZIG holdings validation — 2026-12-07T03:41:06Z

- Source: `https://api.tigzig.com/downloads/mf_portfolio_holdings.csv`
- TIGZIG funds: **24** · rows: **24120**
- Latest month_end in file: **2026-10-31**
- Book schemes: **21** · matched: **12** · unmatched: **9**

## Matches

| Scheme | Our as_of | TIGZIG month_end | Status | Score |
|--------|----------|-----------------|--------|-------|
| Axis Large Cap Fund Direct Growth | 2026-10-31 | 2026-10-31 | same_as_of | 0.5 |
| DSP Large Cap Fund Growth | 2026-10-31 | 2026-10-31 | same_as_of | 0.5 |
| EDELWEISS MID CAP FUND - DIRECT PLAN | 2026-10-31 | 2026-10-31 | same_as_of | 0.5 |
| HDFC Large Cap Fund Growth - Regular | 2026-10-31 | 2026-10-31 | same_as_of | 1.0 |
| HDFC MID CAP FUND - DIRECT PLAN - GROWTH | 2026-10-31 | 2026-10-31 | same_as_of | 1.0 |
| ICICI PRUDENTIAL INFRASTRUCTURE FUND - D | 2026-10-31 | 2026-10-31 | same_as_of | 0.5 |
| ICICI Prudential Value Discovery Fund Di | 2026-10-31 | 2026-10-31 | same_as_of | 0.75 |
| INVESCO INDIA SMALL CAP FUND - DIRECT GR | 2026-10-31 | 2026-10-31 | same_as_of | 0.6 |
| ITI SMALL CAP FUND - DIRECT PLAN | 2026-10-31 | 2026-10-31 | same_as_of | 0.5 |
| PARAG PARIKH FLEXI CAP FUND - DIRECT PLA | 2026-10-31 | 2026-10-31 | same_as_of | 1.0 |
| Quant Small Cap Fund Direct Plan Growth | 2026-10-31 | 2026-10-31 | same_as_of | 0.5 |
| SBI Contra Direct Plan Growth | 2026-10-31 | 2026-10-31 | same_as_of | 1.0 |

## Unmatched (expected for non-overlap schemes)

- `133036` Kotak Hybrid Equity Fund Growth (score=0.2)
- `133801` Kotak Infrastructure & Economic Reform Fund Direct Growth (score=0.167)
- `143903` ICICI Prudential BHARAT 22 FOF Direct Growth (score=0.4)
- `115833` ICICI Prudential Gold ETF FoF Growth (score=0.333)
- `146381` DSP NIFTY NEXT 50 INDEX FUND - DIRECT PLAN (score=0.0)
- `119091` HDFC LIQUID FUND - DIRECT PLAN (score=0.333)
- `119132` HDFC Gold ETF Fund of Fund (score=0.25)
- `143269` PARAG PARIKH LIQUID FUND-DIRECT PLAN-GROWTH (score=0.4)
- `143341` UTI NIFTY NEXT 50 INDEX FUND - DIRECT GROWTH PLAN (score=0.0)

## Policy

- This job **never** overwrites `data/mf_holdings_cache.json` or `mf_holdings_meta.json`.
- Use matches with `tigzig_newer` as a signal to re-pull AMC/AMFI packs for those schemes.
