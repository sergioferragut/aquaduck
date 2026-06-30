# AquaDuck Incremental Ingest — `demo_10k`

| | |
|---|---|
| **Schema** | `demo_10k` |
| **Date** | 2026-06-29 04:14 |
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
| Hours covered | 4.44 |
| Rows generated | 220,000 |
| Previous high-water mark | `2026-06-29T03:48:00+00:00` |
| Window start | `2026-06-29T04:00:00+00:00` |
| Window end | `2026-06-29T08:12:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 2 |
| Rows ingested | 220,000 |
| Elapsed | 1.206 s |
| Throughput | 182,373 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 0.580 s |
| `daily_usage` | 0.141 s |
| **Total** | **0.721 s** |

