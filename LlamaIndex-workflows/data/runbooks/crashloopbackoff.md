# Investigate CrashLoopBackOff

## Identify the termination reason

Run `kubectl get pods -n <namespace>` and `kubectl describe pod <pod> -n <namespace>`. Inspect the affected container's current state, last termination reason, exit code, events and restart count. CrashLoopBackOff indicates repeated container restarts with backoff, so investigate the termination cause.

## Inspect application output and configuration

Run `kubectl logs <pod> -n <namespace> -c <container> --previous` to read the previous container's logs. Review startup arguments, required configuration, resource limits and liveness or startup probe settings using `kubectl get pod <pod> -n <namespace> -o yaml`. Compare the owning workload's recent rollout with the last known working revision.

## Resolution and verification

Apply the smallest justified configuration or application fix through the deployment process. Monitor `kubectl rollout status deployment/<deployment> -n <namespace>`, then confirm new pods become Ready and restart counts stabilize.

Reference: [Pod Lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/).
