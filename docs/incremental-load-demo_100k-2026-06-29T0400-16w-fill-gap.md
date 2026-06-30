# AquaDuck Incremental Ingest — `demo_100k`

| | |
|---|---|
| **Schema** | `demo_100k` |
| **Date** | 2026-06-29 04:00 |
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
| Hours covered | 4.20 |
| Rows generated | 2,100,000 |
| Previous high-water mark | `2026-06-29T03:48:00+00:00` |
| Window start | `2026-06-29T04:00:00+00:00` |
| Window end | `2026-06-29T08:00:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 16 |
| Rows ingested | 2,100,000 |
| Elapsed | 6.669 s |
| Throughput | 314,888 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 5.822 s |
| `daily_usage` | 1.318 s |
| **Total** | **7.140 s** |

