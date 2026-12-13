# Testing strategy

The renderer and offline network-data tests run without Docker. Their latest
results and environment are recorded in [project status](project-status.md).
Run the local checks from the repository root in the pinned Python environment:

```sh
make validate-network
make test
make render
```

Generated files go under the ignored `artifacts/network/` directory.
Successful rendering and unit tests do not validate Containerlab's runtime
topology, FRR configuration syntax, Linux networking, or packet forwarding.
`make lab-deploy` now invokes `make lab-validate` after deployment; run
`make lab-validate` separately to repeat the checks against a running lab.

## Static validation

- Terraform formatting and offline validation.
- YAML/Ansible lint and shell checks.
- Secret scanning and Terraform security analysis.
- Network data validation: IP/prefix collisions, duplicate VLAN/VNI, invalid
  route targets, and missing links.
- Deterministic rendering followed by FRR configuration syntax checks.

Static checks do not prove forwarding or isolation.
The current renderer tests parse the generated YAML and check important
topology, VNI, route-policy, and firewall invariants. Containerlab runtime
validation and FRR syntax checks require a Linux host where Containerlab can
access Docker container network namespaces. Docker Desktop's WSL integration
alone makes its Docker API available inside Ubuntu WSL, but its daemon-owned
network namespace paths are not visible there. A native Docker Engine running
inside Ubuntu WSL works because Containerlab and Docker use the same Linux host.

## Linux functional validation

On a supported Linux host with Docker Engine and Containerlab, validate:

- OSPF neighbors are Full and all EVPN BGP peers are Established.
- The border/firewall BGP peer is Established, required L2/L3 VNIs are present
  in the intended tenant VRFs, and L2 VNIs have remote VTEPs.
- EVPN Type 5 external routes and remote endpoint Type 2 MAC/IP routes are
  present.
- Same-subnet bridging, PROD inter-subnet routing, and PROD external access
  through the simulated firewall.
- DEV isolation from PROD and the external network.
- Each endpoint sends a bounded startup probe to its anycast gateway. The
  acceptance validator repeats these probes after the routing control plane is
  ready, then confirms remote Type 2 MAC/IP advertisement before data-plane
  tests. This accounts for endpoints whose first probe occurs before FRR has
  converged.
- Six routed fabric links, OSPF adjacency, loopback/VTEP reachability, ECMP,
  and MTU.
- EVPN BGP sessions, route reflection, Type 2/3/5 routes, VNI state, remote
  VTEP and MAC/IP learning.
- Spine/link loss and restoration, endpoint mobility, large packets, and
  cleanup after failure.
- VXLAN UDP destination port 4789, outer VTEP addresses, VNI, inner Ethernet,
  and inner IP headers using a local capture.

Disruptive failover tests require an isolated lab and explicit opt-in. Captures
are private by default and must be sanitized before publication.

## AWS acceptance checks (future)

Only run after explicit approval and a reviewed plan. Verify account/region,
public ingress policy, IMDSv2, encrypted storage, IAM scope, restart recovery,
host bootstrap, network acceptance tests, costs, and teardown. A failed
acceptance test must never automatically destroy infrastructure.
