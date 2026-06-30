# AquaDuck Incremental Ingest — `demo_10k`

| | |
|---|---|
| **Schema** | `demo_10k` |
| **Date** | 2026-06-29 22:42 |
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
| Hours covered | 0.70 |
| Rows generated | 30,000 |
| Previous high-water mark | `2026-06-30T02:00:00+00:00` |
| Window start | `2026-06-30T02:12:00+00:00` |
| Window end | `2026-06-30T02:36:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 4 |
| Rows ingested | 30,000 |
| Elapsed | 0.619 s |
| Throughput | 48,466 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 0.235 s |
| `district_hourly` | 0.066 s |
| `daily_usage` | 0.135 s |
| **Total** | **0.435 s** |

