# AquaDuck Incremental Ingest — `demo_100k`

| | |
|---|---|
| **Schema** | `demo_100k` |
| **Date** | 2026-06-29 03:24 |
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
| Hours covered | 1.00 |
| Rows generated | 500,000 |
| Previous high-water mark | `2026-06-28T23:48:00+00:00` |
| Window start | `2026-06-29T00:00:00+00:00` |
| Window end | `2026-06-29T00:48:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 2 |
| Rows ingested | 500,000 |
| Elapsed | 2.794 s |
| Throughput | 178,962 rows / sec |

