# AquaDuck Incremental Ingest — `demo_1k`

| | |
|---|---|
| **Schema** | `demo_1k` |
| **Date** | 2026-06-29 04:10 |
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
| Hours covered | 0.58 |
| Rows generated | 2,000 |
| Previous high-water mark | `2026-06-29T07:36:00+00:00` |
| Window start | `2026-06-29T07:48:00+00:00` |
| Window end | `2026-06-29T08:00:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 4 |
| Rows ingested | 2,000 |
| Elapsed | 0.303 s |
| Throughput | 6,597 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 0.117 s |
| `daily_usage` | 0.066 s |
| **Total** | **0.184 s** |

