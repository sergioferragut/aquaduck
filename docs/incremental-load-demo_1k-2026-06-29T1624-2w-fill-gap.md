# AquaDuck Incremental Ingest — `demo_1k`

| | |
|---|---|
| **Schema** | `demo_1k` |
| **Date** | 2026-06-29 14:26 |
| **Dry run** | no |

## Service Cluster

| Property | Value |
|---|---|
| **Name** | aquaduck-demo |
| **Status** | READY |
| **CPU** | 8 cores (8000m) |
| **Memory** | 32 GB |
| **Region** | us-east-1 |
| **Environment** | DEV |

## Generation

| Parameter | Value |
|---|---|
| Meters | 1,000 |
| Rate | 5 readings / meter / hour |
| Hours covered | 2.24 |
| Rows generated | 11,000 |
| Previous high-water mark | `2026-06-29T16:12:00+00:00` |
| Window start | `2026-06-29T16:24:00+00:00` |
| Window end | `2026-06-29T18:24:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 2 |
| Rows ingested | 11,000 |
| Elapsed | 0.405 s |
| Throughput | 27,188 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 0.096 s |
| `district_hourly` | 0.037 s |
| `daily_usage` | 0.043 s |
| **Total** | **0.176 s** |

