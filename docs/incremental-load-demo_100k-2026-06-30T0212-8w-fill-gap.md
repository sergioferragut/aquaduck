# AquaDuck Incremental Ingest — `demo_100k`

| | |
|---|---|
| **Schema** | `demo_100k` |
| **Date** | 2026-06-29 22:45 |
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
| Hours covered | 0.76 |
| Rows generated | 300,000 |
| Previous high-water mark | `2026-06-30T02:00:00+00:00` |
| Window start | `2026-06-30T02:12:00+00:00` |
| Window end | `2026-06-30T02:36:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 8 |
| Rows ingested | 300,000 |
| Elapsed | 1.062 s |
| Throughput | 282,370 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 3.096 s |
| `district_hourly` | 0.673 s |
| `daily_usage` | 1.534 s |
| **Total** | **5.303 s** |

