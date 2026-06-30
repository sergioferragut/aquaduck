# AquaDuck Incremental Ingest — `demo_1k`

| | |
|---|---|
| **Schema** | `demo_1k` |
| **Date** | 2026-06-29 18:57 |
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
| Hours covered | 2.55 |
| Rows generated | 12,000 |
| Previous high-water mark | `2026-06-29T20:24:00+00:00` |
| Window start | `2026-06-29T20:36:00+00:00` |
| Window end | `2026-06-29T22:48:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 1 |
| Rows ingested | 12,000 |
| Elapsed | 0.474 s |
| Throughput | 25,333 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 0.154 s |
| `district_hourly` | 0.071 s |
| `daily_usage` | 0.075 s |
| **Total** | **0.300 s** |

