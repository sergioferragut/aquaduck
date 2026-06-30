# AquaDuck Incremental Ingest — `demo_10k`

| | |
|---|---|
| **Schema** | `demo_10k` |
| **Date** | 2026-06-29 16:25 |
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
| Hours covered | 2.03 |
| Rows generated | 100,000 |
| Previous high-water mark | `2026-06-29T18:24:00+00:00` |
| Window start | `2026-06-29T18:36:00+00:00` |
| Window end | `2026-06-29T20:24:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 4 |
| Rows ingested | 100,000 |
| Elapsed | 0.739 s |
| Throughput | 135,344 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 0.404 s |
| `district_hourly` | 0.082 s |
| `daily_usage` | 0.168 s |
| **Total** | **0.654 s** |

