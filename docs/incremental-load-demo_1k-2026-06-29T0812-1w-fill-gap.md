# AquaDuck Incremental Ingest — `demo_1k`

| | |
|---|---|
| **Schema** | `demo_1k` |
| **Date** | 2026-06-29 12:13 |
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
| Hours covered | 8.23 |
| Rows generated | 41,000 |
| Previous high-water mark | `2026-06-29T08:00:00+00:00` |
| Window start | `2026-06-29T08:12:00+00:00` |
| Window end | `2026-06-29T16:12:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 1 |
| Rows ingested | 41,000 |
| Elapsed | 1.052 s |
| Throughput | 38,986 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 0.153 s |
| `daily_usage` | 0.043 s |
| **Total** | **0.196 s** |

