# The CivicPulse quality score

A transparent heuristic from 0 to 100, computed by CivicPulse from its own validation of the latest version of each dataset.
**It is not an official rating by any government body or data publisher.** Implementation: `backend/app/services/quality.py`.

| Component | Weight | Definition |
|---|---|---|
| Completeness | 30% | 1 − (rows with a missing value ÷ rows received) |
| Validity | 20% | valid rows ÷ (valid + rejected rows) |
| Uniqueness | 10% | 1 − (duplicate rows in the batch ÷ rows received) |
| Timeliness | 20% | 1 while the newest observation is ≤1.5× the publisher's update cadence old, falling linearly to 0 at 10×. Not applied to static or decennial data. |
| Geographic match | 20% | 1 − (source rows that could not be linked to a region ÷ rows received) |

Components that do not apply are dropped and the remaining weights renormalised; the passport lists which were dropped.
Grades: **A** ≥ 90 · **B** ≥ 75 · **C** ≥ 60 · **D** below 60.

The score measures how cleanly a source could be ingested and linked, not whether the publisher's measurements are accurate.
