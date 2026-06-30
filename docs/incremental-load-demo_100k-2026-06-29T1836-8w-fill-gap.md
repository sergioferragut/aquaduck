# AquaDuck Incremental Ingest — `demo_100k`

| | |
|---|---|
| **Schema** | `demo_100k` |
| **Date** | 2026-06-29 16:28 |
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
| Meters | 100,000 |
| Rate | 5 readings / meter / hour |
| Hours covered | 2.07 |
| Rows generated | 1,000,000 |
| Previous high-water mark | `2026-06-29T18:24:00+00:00` |
| Window start | `2026-06-29T18:36:00+00:00` |
| Window end | `2026-06-29T20:24:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 8 |
| Rows ingested | 1,000,000 |
| Elapsed | 3.917 s |
| Throughput | 255,283 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 3.992 s |
| `district_hourly` | 1.177 s |
| `daily_usage` | 1.672 s |
| **Total** | **6.840 s** |

