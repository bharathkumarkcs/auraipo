# Performance profile: 554-page Tonbo RHP

- Document: `samples/tonbo_imaging/Tonbo_RHP_2026-10_BSE.pdf` (554 pages)
- Total elapsed: **18.24 s**
- Peak traced Python heap: **20.9 MB**
- Peak process RSS (`ru_maxrss`): **126.1 MB**

| Stage | Elapsed (s) | Traced peak so far (MB) | Output count |
|---|---:|---:|---:|
| 1. pdf.all_text (554p) | 2.121 | 3.8 | 554 |
| 2. page_router (554p) | 6.322 | 4.2 | 554 |
| 3. extract_facts | 0.586 | 4.2 | 137 |
| 4. statement_pages | 0.253 | 4.2 | 9 |
| 5. PlumberWords + read_tables | 8.880 | 20.9 | 9 |
| 6. extract_financials | 0.056 | 20.9 | 348 |
| 7. check_footings | 0.002 | 20.9 | 32 |

## Hot spot analysis
- Stages > 10.0 s: **none**.
