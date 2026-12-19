# Investigate OOMKilled containers

## Identify the failed container

Run `kubectl describe pod <pod> -n <namespace>` and inspect the container's last termination state. Confirm whether the reason is `OOMKilled`. Record the container name, restart count, and recent events. Check the node's memory pressure events if multiple workloads are affected.

## Inspect memory configuration and usage

Run `kubectl get pod <pod> -n <namespace> -o yaml` to compare the container's memory requests and limits with the deployment's intended configuration. If the metrics API is available, run `kubectl top pod <pod> -n <namespace> --containers`. Check historical memory metrics for the period before the restart because current usage may have reset.

Retrieve the previous container's logs with `kubectl logs <pod> -n <namespace> -c <container> --previous`. Look for workload changes, unexpected traffic, or application errors that correlate with memory growth.

## Resolution and verification

Investigate memory leaks and workload changes before modifying resource limits. If adjustment is justified, update the owning workload's configuration through its normal deployment process. Confirm the replacement pods are healthy and memory usage remains within available capacity.

Reference: [Resource Management for Pods and Containers](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/).
