+++
id = "checkout-error-spike"
title = "Checkout error spike"
services = ["checkout-api"]
tags = ["checkout", "errors", "database", "latency"]
+++

# Checkout error spike

## Establish scope

Confirm the checkout service, environment, and time range. Compare the HTTP error ratio and
request rate with the preceding observed windows. Inspect request IDs and trace IDs in logs.
A p95 measurement describes its own window; averaging p95 values does not produce an overall p95.

## Recent changes

List deployments in the incident window and compare their changes with the first error logs.
A recent deployment is a possible correlation, not proof of causation. Do not roll back merely
because a deployment exists. Check dependency health and whether the change explains the symptoms.

## Database slowdown

For DB_QUERY_SLOW and database query latency spikes, compare database query p95 with request
p95 and connection utilization. Slow queries can increase response times without exhausting the
connection pool. If no recent service deployment explains the evidence, escalate to the database
owner with timings and trace references. Seek reviewed query plans and capacity information.

## Incomplete telemetry

UPSTREAM_TIMEOUT and isolated 502 responses can have multiple explanations. If logs are incomplete
or relevant database and dependency metrics are unavailable, report insufficient evidence.
State which observations are missing and request them or escalate. Do not invent a root cause,
claim missing metrics are normal, or execute a speculative rollback.
