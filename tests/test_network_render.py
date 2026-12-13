import yaml

from scripts.render_network import FIREWALL_IMAGE, FRR_IMAGE, render_lab
from scripts.validate_network import DEFAULT_DATA, load_lab


def render(tmp_path):
    return render_lab(load_lab(DEFAULT_DATA), tmp_path / "generated")


def test_renderer_outputs_all_nodes_and_point_to_point_links(tmp_path):
    topology_path = render(tmp_path)
    topology = yaml.safe_load(topology_path.read_text(encoding="utf-8"))

    assert set(topology["topology"]["nodes"]) == {
        "SPINE-1",
        "SPINE-2",
        "LEAF-1",
        "LEAF-2",
        "BORDER-1",
        "FIREWALL-1",
        "HOST-1",
        "HOST-2",
        "HOST-3",
        "HOST-4",
        "EXTERNAL-HOST",
    }
    assert len(topology["topology"]["links"]) == 12
    assert topology["topology"]["nodes"]["SPINE-1"]["image"] == FRR_IMAGE
    assert "sha256:" in FRR_IMAGE
    assert topology["topology"]["nodes"]["FIREWALL-1"]["image"] == FIREWALL_IMAGE
    assert "exec" in topology["topology"]["nodes"]["SPINE-1"]
    assert "exec" in topology["topology"]["nodes"]["HOST-1"]


def test_leaf_binds_l3_vnis_after_kernel_configuration(tmp_path):
    topology_path = render(tmp_path)
    init_script = topology_path.parent / "LEAF-1" / "init.sh"
    startup = init_script.read_text(encoding="utf-8")

    assert "vtysh -b" not in startup
    assert startup.index("ip link set dev vni50000 up") < startup.index(
        "vtysh -c 'configure terminal' -c 'vrf PROD' -c 'vni 50000' -c 'exit-vrf'"
    )
    assert "vtysh -c 'configure terminal' -c 'no vni 50000'" in startup
    assert "vtysh -c 'configure terminal' -c 'vrf DEV' -c 'vni 50001' -c 'exit-vrf'" in startup


def test_endpoint_initialization_primes_evpn_gateway_learning(tmp_path):
    topology_path = render(tmp_path)
    init_script = topology_path.parent / "HOST-3" / "init.sh"
    startup = init_script.read_text(encoding="utf-8")

    assert "ip route replace default via 192.168.20.1 dev eth1" in startup
    assert "until ping -n -I eth1 -c 1 -W 1 192.168.20.1" in startup
    assert "HOST-3: gateway 192.168.20.1 did not respond" in startup


def test_spines_reflect_evpn_routes_without_tenant_vnis(tmp_path):
    topology_path = render(tmp_path)
    router_config = topology_path.parent / "SPINE-1" / "frr.conf"

    config = router_config.read_text(encoding="utf-8")

    assert config.count("route-reflector-client") == 3
    assert "address-family l2vpn evpn" in config
    assert "advertise-all-vni" not in config
    assert "\n  vni " not in config


def test_leaf_renders_l2_l3_vnis_and_dynamic_replication(tmp_path):
    topology_path = render(tmp_path)
    router_config = topology_path.parent / "LEAF-1" / "frr.conf"

    config = router_config.read_text(encoding="utf-8")

    assert "vni 100" in config
    assert "vrf PROD\nexit-vrf" in config
    assert "vrf DEV\nexit-vrf" in config
    assert " vni 50000" not in config
    assert " vni 50001" not in config
    assert "route-target both 65000:100" in config
    assert "flooding head-end-replication" in config
    assert "advertise-all-vni" in config
    assert "advertise ipv4 unicast" in config
    assert "route-map PROD-CONNECTED" in config
    assert "route-map DEV-CONNECTED" in config
    assert "remote " not in config


def test_border_exports_only_prod_and_firewall_policy_drops_dev(tmp_path):
    topology_path = render(tmp_path)
    border_config = (topology_path.parent / "BORDER-1" / "frr.conf").read_text(
        encoding="utf-8"
    )
    firewall_filter = (
        topology_path.parent / "FIREWALL-1" / "nftables.conf"
    ).read_text(encoding="utf-8")

    assert "router bgp 65000 vrf PROD" in border_config
    assert "vrf DEV" not in border_config
    assert "route-map BORDER-IN in" in border_config
    assert "route-map BORDER-OUT out" in border_config
    assert "neighbor 172.16.0.1 remote-as 65100" in border_config
    assert "route-map PROD-CONNECTED permit 10" in border_config
    assert "route-map BORDER-OUT permit 10" in border_config
    border_init = (topology_path.parent / "BORDER-1" / "init.sh").read_text(
        encoding="utf-8"
    )
    assert "vtysh -c 'configure terminal' -c 'vrf PROD' -c 'vni 50000'" in border_init
    assert "192.168.10.0/24" in firewall_filter
    assert "192.168.20.0/24" in firewall_filter
    assert "192.168.30.0/24" not in firewall_filter
    assert "policy drop" in firewall_filter


def test_endpoint_isolation_uses_distinct_linux_namespaces(tmp_path):
    topology_path = render(tmp_path)
    topology = yaml.safe_load(topology_path.read_text(encoding="utf-8"))

    for endpoint in ("HOST-1", "HOST-2", "HOST-3", "HOST-4", "EXTERNAL-HOST"):
        assert topology["topology"]["nodes"][endpoint]["kind"] == "linux"
        assert "exec" in topology["topology"]["nodes"][endpoint]
