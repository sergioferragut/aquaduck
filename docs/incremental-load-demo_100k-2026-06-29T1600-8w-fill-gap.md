# AquaDuck Incremental Ingest — `demo_100k`

| | |
|---|---|
| **Schema** | `demo_100k` |
| **Date** | 2026-06-29 14:30 |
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
| Hours covered | 2.70 |
| Rows generated | 1,300,000 |
| Previous high-water mark | `2026-06-29T15:48:00+00:00` |
| Window start | `2026-06-29T16:00:00+00:00` |
| Window end | `2026-06-29T18:24:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 8 |
| Rows ingested | 1,300,000 |
| Elapsed | 3.822 s |
| Throughput | 340,105 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 3.838 s |
| `district_hourly` | 1.144 s |
| `daily_usage` | 1.688 s |
| **Total** | **6.670 s** |

