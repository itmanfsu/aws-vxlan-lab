from copy import deepcopy

import yaml

from scripts.validate_network import DEFAULT_DATA, validate_lab


def load_data():
    with DEFAULT_DATA.open(encoding="utf-8") as source:
        return yaml.safe_load(source)


def test_repository_network_data_is_valid():
    assert validate_lab(load_data()) == []


def test_duplicate_fabric_address_is_rejected():
    data = load_data()
    data["fabric"]["fabric_links"][0]["spine_address"] = "10.0.0.1/31"

    errors = validate_lab(data)

    assert any("duplicates" in error for error in errors)
    assert any("peer addresses" in error for error in errors)


def test_duplicate_vni_is_rejected():
    data = load_data()
    data["fabric"]["tenants"]["DEV"]["vlans"][30]["l2_vni"] = 100

    errors = validate_lab(data)

    assert any("duplicate VNI 100" in error for error in errors)


def test_overlapping_tenant_subnets_are_rejected():
    data = deepcopy(load_data())
    data["fabric"]["tenants"]["DEV"]["vlans"][30]["subnet"] = "192.168.10.0/24"

    errors = validate_lab(data)

    assert any("tenant subnets overlap" in error for error in errors)


def test_endpoint_outside_subnet_is_rejected():
    data = load_data()
    data["fabric"]["endpoints"]["HOST-1"]["address"] = "192.168.20.10/24"

    errors = validate_lab(data)

    assert any("outside the tenant subnet" in error for error in errors)
