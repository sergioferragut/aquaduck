# AquaDuck Incremental Ingest — `demo_10k`

| | |
|---|---|
| **Schema** | `demo_10k` |
| **Date** | 2026-06-29 03:20 |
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
| Hours covered | 1.00 |
| Rows generated | 50,000 |
| Previous high-water mark | `2026-06-29T00:48:00+00:00` |
| Window start | `2026-06-29T01:00:00+00:00` |
| Window end | `2026-06-29T01:48:00+00:00` |

## Ingest

| Metric | Value |
|---|---|
| Workers | 4 |
| Rows ingested | 50,000 |
| Elapsed | 0.693 s |
| Throughput | 72,190 rows / sec |

