# AquaDuck Incremental Ingest — `demo_10k`

| | |
|---|---|
| **Schema** | `demo_10k` |
| **Date** | 2026-06-29 11:44 |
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
| Hours covered | 7.54 |
| Rows generated | 370,000 |
| Previous high-water mark | `2026-06-29T08:12:00+00:00` |
| Window start | `2026-06-29T08:24:00+00:00` |
| Window end | `2026-06-29T15:36:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 2 |
| Rows ingested | 370,000 |
| Elapsed | 1.729 s |
| Throughput | 213,966 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 1.017 s |
| `daily_usage` | 0.157 s |
| **Total** | **1.174 s** |

