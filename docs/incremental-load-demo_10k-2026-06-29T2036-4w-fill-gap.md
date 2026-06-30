# AquaDuck Incremental Ingest — `demo_10k`

| | |
|---|---|
| **Schema** | `demo_10k` |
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
| Meters | 10,000 |
| Rate | 5 readings / meter / hour |
| Hours covered | 2.56 |
| Rows generated | 120,000 |
| Previous high-water mark | `2026-06-29T20:24:00+00:00` |
| Window start | `2026-06-29T20:36:00+00:00` |
| Window end | `2026-06-29T22:48:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 4 |
| Rows ingested | 120,000 |
| Elapsed | 0.777 s |
| Throughput | 154,489 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 0.541 s |
| `district_hourly` | 0.111 s |
| `daily_usage` | 0.223 s |
| **Total** | **0.875 s** |

