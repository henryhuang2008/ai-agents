+++
id = "database-connection-exhaustion"
title = "Database connection exhaustion"
services = ["checkout-api"]
tags = ["database", "connections", "timeouts"]
+++

# Database connection exhaustion

## Symptoms

Connection exhaustion may produce DB_POOL_TIMEOUT errors, rising checkout error ratios,
and increased request latency. Active connections may reach the configured pool maximum.
These symptoms alone do not establish why connections are exhausted.

## Investigation

Compare the first timeouts with deployment times. Inspect DB_POOL_SIZE configuration changes.
Compare active and maximum connections before and after that time. Check database query latency
to distinguish a smaller application pool from slow queries holding existing connections.
Use the same service, environment, and time window for every comparison. Missing samples are
unknown observations, not evidence that a service is healthy.

## Recovery

If evidence connects a recent pool-size reduction to connection exhaustion, propose reverting
the configuration or the deployment. Confirm the previous configuration and obtain approval.
Do not increase connection limits blindly; check database capacity first. In this demo, recovery
must be simulated and must not change real infrastructure.

## Verification and escalation

After an approved action, compare subsequent timeout logs, error ratios, request latency,
active connections, and configured maximum connections. Escalate to the database team if
exhaustion continues or the evidence does not explain it. Include exact evidence references.
