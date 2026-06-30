# AquaDuck Incremental Ingest — `demo_10k`

| | |
|---|---|
| **Schema** | `demo_10k` |
| **Date** | 2026-06-29 03:37 |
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
| Hours covered | 1.00 |
| Rows generated | 50,000 |
| Previous high-water mark | `2026-06-29T02:48:00+00:00` |
| Window start | `2026-06-29T03:00:00+00:00` |
| Window end | `2026-06-29T03:48:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 4 |
| Rows ingested | 50,000 |
| Elapsed | 0.741 s |
| Throughput | 67,485 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 0.167 s |
| `daily_usage` | 0.118 s |
| **Total** | **0.285 s** |

