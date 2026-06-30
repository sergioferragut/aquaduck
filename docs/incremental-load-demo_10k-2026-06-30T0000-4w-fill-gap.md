# AquaDuck Incremental Ingest — `demo_10k`

| | |
|---|---|
| **Schema** | `demo_10k` |
| **Date** | 2026-06-29 22:04 |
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
| Hours covered | 2.27 |
| Rows generated | 110,000 |
| Previous high-water mark | `2026-06-29T23:48:00+00:00` |
| Window start | `2026-06-30T00:00:00+00:00` |
| Window end | `2026-06-30T02:00:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 4 |
| Rows ingested | 110,000 |
| Elapsed | 0.813 s |
| Throughput | 135,308 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 0.419 s |
| `district_hourly` | 0.138 s |
| `daily_usage` | 0.131 s |
| **Total** | **0.688 s** |

