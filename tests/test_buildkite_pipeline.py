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
    python_launcher = (
        ROOT / ".buildkite" / "scripts" / "validate-python.sh"
    ).read_text(encoding="utf-8")
    terraform_launcher = (
        ROOT / ".buildkite" / "scripts" / "terraform-check.sh"
    ).read_text(encoding="utf-8")

    assert "bash .buildkite/scripts/validate-python.sh" in commands
    assert "bash .buildkite/scripts/terraform-check.sh" in commands
    assert "make " not in commands
    assert "powershell.exe" in python_launcher
    assert "pytest" in python_script
    assert "render_network" in python_script
    assert "wsl.exe" in python_script
    assert "terraform" in terraform_launcher
    assert "fmt" in terraform_script
    assert "validate" in terraform_script
    assert "terraform apply" not in terraform_script
    assert "terraform plan" not in terraform_script
    assert "terraform apply" not in (
        ROOT / ".buildkite" / "scripts" / "terraform-check.sh"
    ).read_text(encoding="utf-8")
