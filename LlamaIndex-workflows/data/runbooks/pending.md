# Investigate Pending pods

## Identify the scheduling decision

Run `kubectl describe pod <pod> -n <namespace>` and inspect the events for `FailedScheduling`. Check whether the pod has a node name assigned. Events can identify insufficient CPU or memory, taints, affinity constraints and unbound persistent volume claims.

## Inspect capacity and constraints

Run `kubectl get nodes` and `kubectl describe node <node>`. Compare allocatable resources and requested resources. Review the pod's resource requests, node selector, affinity, tolerations and volume claims. Check `kubectl get pvc -n <namespace>` when storage is involved.

## Resolution and verification

Correct the constraint identified by the scheduler or provide the necessary capacity. Confirm the pod is assigned a node, its containers start and it becomes Ready.

Reference: [Debug Pods](https://kubernetes.io/docs/tasks/debug/debug-application/debug-pods/).
