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

    assert "make test" in commands
    assert "make terraform-check" in commands
    assert "terraform apply" not in commands
    assert "terraform plan" not in commands
    assert "make lab-deploy" not in commands
