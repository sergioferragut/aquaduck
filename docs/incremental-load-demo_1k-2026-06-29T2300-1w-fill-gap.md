# AquaDuck Incremental Ingest — `demo_1k`

| | |
|---|---|
| **Schema** | `demo_1k` |
| **Date** | 2026-06-29 19:50 |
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
| Hours covered | 1.04 |
| Rows generated | 5,000 |
| Previous high-water mark | `2026-06-29T22:48:00+00:00` |
| Window start | `2026-06-29T23:00:00+00:00` |
| Window end | `2026-06-29T23:48:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 1 |
| Rows ingested | 5,000 |
| Elapsed | 0.455 s |
| Throughput | 10,998 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 0.110 s |
| `district_hourly` | 0.066 s |
| `daily_usage` | 0.068 s |
| **Total** | **0.244 s** |

