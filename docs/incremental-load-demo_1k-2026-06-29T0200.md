# AquaDuck Incremental Ingest — `demo_1k`

| | |
|---|---|
| **Schema** | `demo_1k` |
| **Date** | 2026-06-29 03:13 |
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
| Hours covered | 5.42 |
| Rows generated | 27,000 |
| Previous high-water mark | `2026-06-29T01:48:00+00:00` |
| Window start | `2026-06-29T02:00:00+00:00` |
| Window end | `2026-06-29T07:12:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 4 |
| Rows ingested | 27,000 |
| Elapsed | 0.496 s |
| Throughput | 54,409 rows / sec |

