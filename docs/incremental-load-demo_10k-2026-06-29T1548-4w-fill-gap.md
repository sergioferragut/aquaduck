# AquaDuck Incremental Ingest — `demo_10k`

| | |
|---|---|
| **Schema** | `demo_10k` |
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
| Meters | 10,000 |
| Rate | 5 readings / meter / hour |
| Hours covered | 2.85 |
| Rows generated | 140,000 |
| Previous high-water mark | `2026-06-29T15:36:00+00:00` |
| Window start | `2026-06-29T15:48:00+00:00` |
| Window end | `2026-06-29T18:24:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 4 |
| Rows ingested | 140,000 |
| Elapsed | 0.815 s |
| Throughput | 171,779 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 0.577 s |
| `district_hourly` | 0.090 s |
| `daily_usage` | 0.160 s |
| **Total** | **0.827 s** |

