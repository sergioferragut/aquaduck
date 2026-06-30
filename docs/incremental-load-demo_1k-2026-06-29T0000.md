# AquaDuck Incremental Ingest — `demo_1k`

| | |
|---|---|
| **Schema** | `demo_1k` |
| **Date** | 2026-06-29 03:09 |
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
| Rows generated | 5,000 |
| Previous high-water mark | `2026-06-28T23:48:00+00:00` |
| Window start | `2026-06-29T00:00:00+00:00` |
| Window end | `2026-06-29T00:48:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 4 |
| Rows ingested | 5,000 |
| Elapsed | 0.350 s |
| Throughput | 14,269 rows / sec |

