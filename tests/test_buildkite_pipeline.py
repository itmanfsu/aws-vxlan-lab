import os
from pathlib import Path
import subprocess

import yaml


ROOT = Path(__file__).resolve().parents[1]


def test_buildkite_pipeline_validates_and_gates_aws_lifecycle():
    pipeline = yaml.safe_load(
        (ROOT / ".buildkite" / "pipeline.yml").read_text(encoding="utf-8")
    )
    assert all(
        step.get("block")
        or (isinstance(step.get("command"), str) and step["command"].strip())
        for step in pipeline["steps"]
    )
    commands = "\n".join(
        step["command"] for step in pipeline["steps"] if step.get("command")
    )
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
    aws_lifecycle = (
        ROOT / ".buildkite" / "scripts" / "aws-lab-lifecycle.sh"
    ).read_text(encoding="utf-8")
    aws_steps = [
        step
        for step in pipeline["steps"]
        if step.get("key", "").startswith("aws-lab")
    ]

    assert "bash .buildkite/scripts/validate-python.sh" in commands
    assert "bash .buildkite/scripts/terraform-check.sh" in commands
    assert "AWS_LAB_ACTION" in commands or any(
        "AWS_LAB_ACTION" in step.get("if", "") for step in pipeline["steps"]
    )
    assert "make " not in commands
    assert "powershell.exe" in python_launcher
    assert "pytest" in python_script
    assert "render_network" in python_script
    assert "wsl.exe" in python_script
    assert "terraform" in terraform_launcher
    assert "fmt" in terraform_script
    assert "validate" in terraform_script
    assert all(
        'build.branch == "main"' in step.get("if", "") for step in aws_steps
    )
    assert all(
        "build.pull_request.id == null" in step.get("if", "") for step in aws_steps
    )
    assert all(
        step["agents"]["queue"] == "default"
        for step in aws_steps
        if step.get("command")
    )
    approval_step = next(step for step in aws_steps if step.get("block"))
    assert all(
        f'build.env("AWS_LAB_ACTION") == "{action}"' in approval_step["if"]
        for action in ("deploy", "destroy", "start", "stop")
    )
    plan_step = next(
        step for step in aws_steps if step.get("key") == "aws-lab-plan"
    )
    apply_step = next(
        step for step in aws_steps if step.get("key") == "aws-lab-apply"
    )
    control_step = next(
        step for step in aws_steps if step.get("key") == "aws-lab-start-stop"
    )
    assert plan_step["artifact_paths"] == ["terraform/aws-vxlan-lab.tfplan"]
    assert "aws-lab-plan" in apply_step["depends_on"]
    assert "aws-lab-approval" in apply_step["depends_on"]
    assert "aws-lab-approval" in control_step["depends_on"]
    assert "validate-python" in plan_step["depends_on"]
    assert "validate-terraform" in plan_step["depends_on"]
    assert all(step.get("concurrency_group") == "aws-vxlan-lab" for step in aws_steps if step.get("command"))
    assert "buildkite-agent oidc request-token" in aws_lifecycle
    assert "terraform plan" in aws_lifecycle
    assert "terraform apply" in aws_lifecycle
    assert "aws ssm send-command" in aws_lifecycle
    assert "TF_VAR_aws_region" in aws_lifecycle
    assert "terraform -chdir=terraform destroy" not in aws_lifecycle


def test_aws_lifecycle_rejects_untrusted_branches_and_unknown_actions():
    lifecycle_script = ROOT / ".buildkite" / "scripts" / "aws-lab-lifecycle.sh"
    base_environment = os.environ.copy()

    non_main_environment = base_environment | {
        "BUILDKITE_BRANCH": "feature",
        "BUILDKITE_PULL_REQUEST": "",
        "AWS_LAB_ACTION": "deploy",
    }
    non_main = subprocess.run(
        ["bash", str(lifecycle_script), "plan"],
        cwd=ROOT,
        env=non_main_environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert non_main.returncode != 0
    assert "only from the main branch" in non_main.stderr

    pull_request_environment = base_environment | {
        "BUILDKITE_BRANCH": "main",
        "BUILDKITE_PULL_REQUEST": "42",
        "AWS_LAB_ACTION": "deploy",
    }
    pull_request = subprocess.run(
        ["bash", str(lifecycle_script), "plan"],
        cwd=ROOT,
        env=pull_request_environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert pull_request.returncode != 0
    assert "only from the main branch" in pull_request.stderr

    invalid_action_environment = base_environment | {
        "BUILDKITE_BRANCH": "main",
        "BUILDKITE_PULL_REQUEST": "",
        "AWS_LAB_ACTION": "apply-everything",
    }
    invalid_action = subprocess.run(
        ["bash", str(lifecycle_script), "plan"],
        cwd=ROOT,
        env=invalid_action_environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert invalid_action.returncode != 0
    assert "AWS_LAB_ACTION must be" in invalid_action.stderr


def test_aws_lifecycle_accepts_buildkite_non_pr_marker_without_credentials():
    lifecycle_script = ROOT / ".buildkite" / "scripts" / "aws-lab-lifecycle.sh"
    environment = os.environ.copy() | {
        "BUILDKITE_BRANCH": "main",
        "BUILDKITE_PULL_REQUEST": "false",
        "AWS_LAB_ACTION": "deploy",
    }
    result = subprocess.run(
        ["bash", str(lifecycle_script), "plan"],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "Required Buildkite environment variable" in result.stderr
