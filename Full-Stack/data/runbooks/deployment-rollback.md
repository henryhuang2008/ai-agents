+++
id = "deployment-rollback"
title = "Deployment rollback procedure"
services = []
tags = ["deployment", "rollback", "approval"]
+++

# Deployment rollback procedure

## Preconditions

Identify the exact service, environment, deployment, previous version, and suspected change.
Confirm that evidence supports rollback and consider migrations and compatibility. Rollback
is a proposal requiring authorized approval, not a default response to every error spike.

## Approval and execution

Present the exact version and configuration to restore, expected effect, and verification plan.
Record approval for those parameters. Rejection must not execute an action. Repeated delivery
of the same approved action must not execute it twice. Demo actions are simulations only.

## Verification

Compare post-action health windows and logs with the incident period. If symptoms continue,
report the failed verification and escalate rather than repeatedly performing rollback.
Preserve the investigation's evidence and action audit history.
