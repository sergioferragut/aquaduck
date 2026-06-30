# AquaDuck Incremental Ingest — `demo_100k`

| | |
|---|---|
| **Schema** | `demo_100k` |
| **Date** | 2026-06-29 11:48 |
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
| Hours covered | 7.80 |
| Rows generated | 3,900,000 |
| Previous high-water mark | `2026-06-29T08:00:00+00:00` |
| Window start | `2026-06-29T08:12:00+00:00` |
| Window end | `2026-06-29T15:48:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 8 |
| Rows ingested | 3,900,000 |
| Elapsed | 8.644 s |
| Throughput | 451,167 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 11.756 s |
| `daily_usage` | 1.536 s |
| **Total** | **13.292 s** |

