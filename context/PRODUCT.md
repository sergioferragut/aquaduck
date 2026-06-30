# PRODUCT.md — Product & Business Context

## What AquaDuck.io does

Residential water consumption monitoring and metering. Deploys flow sensors at the house level across multiple cities. Today: ~100K sensors. Target by 2028: ~500K. Each sensor reports 5 readings/hour (one every 12 minutes).

**This is a POC engagement.** We are proving that TigerData Cloud handles their current workload and the 5× growth trajectory — both on ingestion throughput and query performance for dashboards.

## Two primary users

**1. Operations team** — monitors ingestion health, sensor status, anomaly detection, city-level consumption  
**2. Residential customers** — views their own usage, daily/monthly trends, comparison to neighborhood average

## Key use cases to demo

### Operational dashboard (internal)
- Real-time ingestion rate (rows/sec, last 5 min) — proves ingestion is keeping up
- Sensor health: meters not reporting in the last hour — early warning
- City-level daily consumption: which districts are spiking
- Rolling 30-day usage trend across all meters in a city

### Customer analytics dashboard (external-facing)
- My usage today vs. yesterday, this week vs. last week
- 30-day rolling total for billing period
- Comparison to district average (anonymized)
- Anomaly flag: usage spike > 2× 7-day average

## What "fast" means to this customer

- **Point lookup** (specific meter, specific time): < 10ms
- **Operational dashboard load** (city-level, last 7 days): < 500ms
- **Customer portal query** (single meter, 30-day rolling): < 50ms
- **Ingestion lag**: < 30 seconds from sensor report to queryable in dashboard

## The PostgreSQL pain points we're solving

1. **Ingestion degradation at peak load** — single-writer bottleneck, WAL pressure, autovacuum contention above ~3K rows/sec sustained
2. **Query degradation on analytical patterns** — full table scans for daily averages across large device subsets; no partition pruning
3. **Storage growth anxiety** — no compression, no tiering, no retention automation
4. **Dashboard latency** — no materialized aggregates; every panel re-scans raw data

## Demo narrative arc

1. Show the schema — explain the design decisions (hypertable, dimension table, index choice)
2. Run the ingestion benchmark — show rows/sec at 1 worker, 4 workers, 8 workers
3. Show the "before" query (raw scan on meter_readings) vs. "after" (continuous agg) — same result, orders of magnitude faster
4. Open Grafana — show operational dashboard populated with real data
5. Dial up the scale slider (500K projection) — explain the architecture path without rewriting anything
6. Close with the lakehouse angle: TigerData for the operational window, S3/Parquet for history > 12 months

## Out of scope for this POC

- Authentication / multi-tenancy in Grafana
- Alerting rules or notification channels
- Actual sensor connectivity / MQTT ingestion
- Production HA setup or backup configuration
