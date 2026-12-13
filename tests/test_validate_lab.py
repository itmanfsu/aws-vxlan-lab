from scripts.validate_lab import (
    bgp_errors,
    evpn_route_errors,
    ospf_errors,
    vni_errors,
)


def test_ospf_requires_full_state_for_every_expected_neighbor():
    payload = {
        "neighbors": {
            "10.0.0.1": [{"converged": "Full", "nbrState": "Full/-"}],
            "10.0.0.2": [{"converged": "Full", "nbrState": "Full/-"}],
        }
    }

    assert ospf_errors(payload, expected_neighbors=2) == []
    assert ospf_errors(payload, expected_neighbors=3) == [
        "expected 3 OSPF neighbors, found 2"
    ]
    payload["neighbors"]["10.0.0.2"][0]["converged"] = "Down"
    assert ospf_errors(payload, expected_neighbors=2) == [
        "OSPF neighbors not Full: Down"
    ]


def test_bgp_requires_all_expected_peers_to_be_established():
    payload = {
        "peers": {
            "10.0.0.1": {"state": "Established"},
            "10.0.0.2": {"state": "Active"},
        }
    }

    assert bgp_errors(payload, {"10.0.0.1"}) == []
    assert bgp_errors(payload, {"10.0.0.1", "10.0.0.2"}) == [
        "EVPN peers not Established: 10.0.0.2"
    ]
    assert bgp_errors(payload, {"10.0.0.1", "10.0.0.3"}) == [
        "missing EVPN peers: 10.0.0.3"
    ]


def test_vni_validation_checks_type_tenant_and_remote_vtep():
    payload = {
        "100": {"type": "L2", "tenantVrf": "PROD", "numRemoteVteps": 1},
        "50000": {"type": "L3", "tenantVrf": "PROD"},
    }
    expected = {100: ("L2", "PROD"), 50000: ("L3", "PROD")}

    assert vni_errors(payload, expected) == []
    payload["100"]["numRemoteVteps"] = 0
    assert vni_errors(payload, expected) == ["L2 VNI 100 has no remote VTEP"]


def test_evpn_route_validation_checks_required_type_two_and_five_prefixes():
    payload = {
        "rd": {
            "route": {
                "paths": [
                    [
                        {
                            "routeType": 2,
                            "ip": "192.168.20.30",
                            "ipLen": 32,
                        }
                    ]
                ]
            }
        }
    }

    assert evpn_route_errors(payload, 2, {"192.168.20.30/32"}) == []
    assert evpn_route_errors(payload, 2, {"192.168.20.31/32"}) == [
        "missing EVPN Type 2 routes: 192.168.20.31/32"
    ]
    assert evpn_route_errors(
        {"routeType": 5, "ip": "172.20.100.0", "ipLen": 24},
        5,
        {"172.20.100.0/24"},
    ) == []
