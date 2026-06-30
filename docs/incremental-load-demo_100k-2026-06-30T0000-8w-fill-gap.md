# AquaDuck Incremental Ingest — `demo_100k`

| | |
|---|---|
| **Schema** | `demo_100k` |
| **Date** | 2026-06-29 22:07 |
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
| Hours covered | 2.32 |
| Rows generated | 1,100,000 |
| Previous high-water mark | `2026-06-29T23:48:00+00:00` |
| Window start | `2026-06-30T00:00:00+00:00` |
| Window end | `2026-06-30T02:00:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 8 |
| Rows ingested | 1,100,000 |
| Elapsed | 3.005 s |
| Throughput | 366,097 rows / sec |

## CAgg Refresh

| View | Elapsed |
|---|---|
| `hourly_usage` | 4.397 s |
| `district_hourly` | 1.176 s |
| `daily_usage` | 1.143 s |
| **Total** | **6.716 s** |

