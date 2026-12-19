# Investigate ImagePullBackOff

## Inspect pull failures

Run `kubectl describe pod <pod> -n <namespace>` and inspect container waiting messages and events. Determine whether the registry returned an authorization error, an unknown image or tag, or a connectivity error.

## Verify the image and registry configuration

Run `kubectl get pod <pod> -n <namespace> -o yaml` and verify the full image reference and `imagePullSecrets`. Check that any referenced secret exists in the same namespace and is configured using the intended service account. Confirm the repository and tag exist in the registry. For network-related failures, investigate node connectivity, DNS, proxy settings and registry availability.

## Resolution and verification

Use the correct image reference or configure the required registry access through the normal deployment process. Confirm container creation succeeds and the pod reaches Ready.

Reference: [Images](https://kubernetes.io/docs/concepts/containers/images/).
