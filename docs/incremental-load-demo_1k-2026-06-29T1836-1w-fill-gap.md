# AquaDuck Incremental Ingest — `demo_1k`

| | |
|---|---|
| **Schema** | `demo_1k` |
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
| Meters | 1,000 |
| Rate | 5 readings / meter / hour |
| Hours covered | 2.02 |
| Rows generated | 10,000 |
| Previous high-water mark | `2026-06-29T18:24:00+00:00` |
| Window start | `2026-06-29T18:36:00+00:00` |
| Window end | `2026-06-29T20:24:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 1 |
| Rows ingested | 10,000 |
| Elapsed | 0.471 s |
| Throughput | 21,243 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 0.097 s |
| `district_hourly` | 0.036 s |
| `daily_usage` | 0.042 s |
| **Total** | **0.175 s** |

