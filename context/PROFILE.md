# PROFILE.md — Who Is Directing This Work

## Background

Solutions Architect / pre-sales professional with ~25 years of customer-facing technical experience. Deep background in analytical databases, time-series workloads, BI, and real-time data architectures. Has worked at Firebolt, Tecton, Splice Machine, Teradata. Comfortable in SQL, Python, and Postgres internals. Not primarily a software engineer — the goal is always to translate technical depth into customer trust, not to write production-grade application code.

## What "good output" looks like here

- **SQL that's readable and explainable** — a query that's clever but hard to walk through on a screen share is worse than one that's slightly verbose but obvious
- **Scripts with clean CLI output** — the demo runs in a terminal; the audience is watching; output should tell a story (rows/sec climbing, query time dropping)
- **Comments that explain the trade-off, not the syntax** — `-- segmentby meter_id: groups per-device rows for delta encoding, ~15x compression` not `-- set compression segment`
- **Honest about limitations** — if something is a POC shortcut vs. production pattern, say so in a comment; that credibility matters in the room

## Communication style for generated docs and comments

- Direct, precise, no filler
- Technical but not jargon-heavy — write for a senior engineer who hasn't used TimescaleDB before
- Trade-offs stated plainly: "this is faster because X, but means Y if you need Z"
- Active voice in comments and docs

## Demo context

This is a competitive evaluation. AquaDuck is also looking at staying on plain PostgreSQL with optimization (partitioning, pg_partman). The demo needs to show the delta clearly — not just "TimescaleDB is faster" but *why*, in a way their team can reason about and defend internally. The continuous aggregate contrast query is the single most important demo moment.

## Preferred working style

- Ask clarifying questions before starting ambiguous tasks — especially around data volumes, schema evolution, or Grafana panel behavior
- Small, verifiable steps over large rewrites
- Flag when a POC shortcut would be a real problem in production (even if we're keeping the shortcut for now)
- No boilerplate or placeholder text in output files — everything should be real and runnable
