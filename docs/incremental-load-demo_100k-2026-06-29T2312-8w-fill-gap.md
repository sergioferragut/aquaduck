# AquaDuck Incremental Ingest — `demo_100k`

| | |
|---|---|
| **Schema** | `demo_100k` |
| **Date** | 2026-06-29 19:53 |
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
| Hours covered | 0.90 |
| Rows generated | 400,000 |
| Previous high-water mark | `2026-06-29T23:00:00+00:00` |
| Window start | `2026-06-29T23:12:00+00:00` |
| Window end | `2026-06-29T23:48:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 8 |
| Rows ingested | 400,000 |
| Elapsed | 3.165 s |
| Throughput | 126,392 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 3.290 s |
| `district_hourly` | 0.720 s |
| `daily_usage` | 2.046 s |
| **Total** | **6.057 s** |

