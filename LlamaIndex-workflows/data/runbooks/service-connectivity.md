# Investigate Service connectivity

## Verify the Service and backend endpoints

Run `kubectl get service <service> -n <namespace> -o yaml` and confirm the Service type, port, target port and selector. Run `kubectl get endpointslices -n <namespace> -l kubernetes.io/service-name=<service>` to verify there are suitable backend endpoints. Inspect the selected pods and their readiness.

## Isolate DNS and transport failures

From a suitable diagnostic pod, resolve the Service DNS name and attempt to connect to the Service port. Compare the result with a direct connection to an appropriate backend pod IP and port. If DNS fails, investigate cluster DNS and namespace qualification. If backend connectivity fails, inspect the application listening port and relevant network policies.

## Resolution and verification

Correct the identified Service selector, target port, readiness, DNS or network policy issue. Verify DNS resolution and application requests through the intended Service address from the affected namespace.

Reference: [Debug Services](https://kubernetes.io/docs/tasks/debug/debug-application/debug-service/).
