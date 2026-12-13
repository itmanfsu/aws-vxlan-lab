from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def test_buildkite_pipeline_runs_only_credentialless_validation():
    pipeline = yaml.safe_load(
        (ROOT / ".buildkite" / "pipeline.yml").read_text(encoding="utf-8")
    )
    assert all(
        isinstance(step.get("command"), str) and step["command"].strip()
        for step in pipeline["steps"]
    )
    commands = "\n".join(step["command"] for step in pipeline["steps"])
    python_script = (ROOT / ".buildkite" / "scripts" / "validate-python.ps1").read_text(
        encoding="utf-8"
    )
    terraform_script = (ROOT / ".buildkite" / "scripts" / "terraform-check.ps1").read_text(
        encoding="utf-8"
    )

    assert ".buildkite/scripts/validate-python.ps1" in commands
    assert ".buildkite/scripts/terraform-check.ps1" in commands
    assert "make " not in commands
    assert "set -euo pipefail" not in commands
    assert "pytest" in python_script
    assert "render_network" in python_script
    assert "fmt" in terraform_script
    assert "validate" in terraform_script
    assert "terraform apply" not in terraform_script
    assert "terraform plan" not in terraform_script
