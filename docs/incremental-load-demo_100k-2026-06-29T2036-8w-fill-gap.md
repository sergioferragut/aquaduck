# AquaDuck Incremental Ingest — `demo_100k`

| | |
|---|---|
| **Schema** | `demo_100k` |
| **Date** | 2026-06-29 19:01 |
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
| Hours covered | 2.61 |
| Rows generated | 1,300,000 |
| Previous high-water mark | `2026-06-29T20:24:00+00:00` |
| Window start | `2026-06-29T20:36:00+00:00` |
| Window end | `2026-06-29T23:00:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 8 |
| Rows ingested | 1,300,000 |
| Elapsed | 4.336 s |
| Throughput | 299,800 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 6.364 s |
| `district_hourly` | 1.518 s |
| `daily_usage` | 2.150 s |
| **Total** | **10.032 s** |

