# Changelog

## Unreleased

- Created an initial public-repository security and documentation baseline.
- Recorded the intended EVPN/VXLAN architecture and implementation phases.
- Added a pinned Containerlab/FRR renderer, endpoint image recipe, local Make
  targets, and renderer regression tests.
- Added post-start tenant L3-VNI binding, endpoint gateway learning, and a
  local acceptance validator for OSPF, EVPN, VNIs, forwarding, and isolation.
- Established native Docker Engine inside Ubuntu WSL; Docker Desktop WSL
  integration alone does not expose the namespaces Containerlab needs.
- Fixed generated post-start L3-VNI binding and endpoint EVPN host learning;
  clean deployment and acceptance checks now pass.
- No AWS resources or Buildkite pipeline have been created or validated.
