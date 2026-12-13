#!/usr/bin/env bash
set -euo pipefail

mode="${1:?Usage: aws-lab-lifecycle.sh plan|apply|control}"
action="${AWS_LAB_ACTION:-}"
pull_request="${BUILDKITE_PULL_REQUEST:-false}"

if [[ "${BUILDKITE_BRANCH:-}" != "main" || ( -n "$pull_request" && "$pull_request" != "false" ) ]]; then
  echo "AWS lab lifecycle is allowed only from the main branch, not pull requests." >&2
  exit 1
fi

case "$action" in
  deploy|destroy|start|stop) ;;
  *)
    echo "AWS_LAB_ACTION must be deploy, destroy, start, or stop." >&2
    exit 1
    ;;
esac

case "$mode:$action" in
  plan:deploy|plan:destroy|apply:deploy|apply:destroy|control:start|control:stop) ;;
  *)
    echo "Action '$action' is not valid for lifecycle mode '$mode'." >&2
    exit 1
    ;;
esac

for required_variable in AWS_DEPLOY_ROLE_ARN TF_STATE_BUCKET AWS_REGION; do
  if [[ -z "${!required_variable:-}" ]]; then
    echo "Required Buildkite environment variable $required_variable is missing." >&2
    exit 1
  fi
done

if [[ ! "${AWS_REGION}" =~ ^[a-z]{2}(-gov)?-[a-z]+-[0-9]+$ ]]; then
  echo "AWS_REGION is not a valid region identifier." >&2
  exit 1
fi

if [[ ! "${TF_STATE_BUCKET}" =~ ^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$ ]]; then
  echo "TF_STATE_BUCKET must be a valid S3 bucket name." >&2
  exit 1
fi

if [[ ! "${AWS_DEPLOY_ROLE_ARN}" =~ ^arn:aws:iam::[0-9]{12}:role/[A-Za-z0-9+=,.@_/-]+$ ]]; then
  echo "AWS_DEPLOY_ROLE_ARN must be an IAM role ARN in the standard AWS partition." >&2
  exit 1
fi

oidc_token_file="$(mktemp)"
plan_file="terraform/aws-vxlan-lab.tfplan"
trap 'rm -f "$oidc_token_file"' EXIT

buildkite-agent oidc request-token --audience sts.amazonaws.com > "$oidc_token_file"
chmod 600 "$oidc_token_file"
export AWS_ROLE_ARN="$AWS_DEPLOY_ROLE_ARN"
export AWS_WEB_IDENTITY_TOKEN_FILE="$oidc_token_file"
export AWS_ROLE_SESSION_NAME="aws-vxlan-lab-${BUILDKITE_BUILD_NUMBER:-manual}"
export TF_VAR_aws_region="$AWS_REGION"
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_PROFILE AWS_DEFAULT_PROFILE

aws sts get-caller-identity

terraform_init() {
  terraform -chdir=terraform init \
    -input=false \
    -reconfigure \
    -backend-config="bucket=${TF_STATE_BUCKET}" \
    -backend-config="key=aws-vxlan-lab/terraform.tfstate" \
    -backend-config="region=${AWS_REGION}" \
    -backend-config="encrypt=true" \
    -backend-config="use_lockfile=true"
}

wait_for_ssm() {
  local instance_id="$1"
  local attempt
  for attempt in $(seq 1 60); do
    local ping_status
    ping_status="$(aws ssm describe-instance-information \
      --filters "Key=InstanceIds,Values=${instance_id}" \
      --query 'InstanceInformationList[0].PingStatus' \
      --output text \
      --region "$AWS_REGION")"
    if [[ "$ping_status" == "Online" ]]; then
      return 0
    fi
    sleep 10
  done
  echo "Instance ${instance_id} did not become available in Systems Manager." >&2
  exit 1
}

run_on_lab_host() {
  local instance_id="$1"
  local command_text="$2"
  local parameters_json
  local command_id
  local attempt
  local command_status
  parameters_json="$(python3 -c 'import json,sys; print(json.dumps({"commands":[sys.argv[1]]}))' \
    "$command_text")"
  command_id="$(aws ssm send-command \
    --document-name AWS-RunShellScript \
    --instance-ids "$instance_id" \
    --parameters "$parameters_json" \
    --timeout-seconds 3600 \
    --comment "aws-vxlan-lab ${action} build ${BUILDKITE_BUILD_NUMBER:-manual}" \
    --query 'Command.CommandId' \
    --output text \
    --region "$AWS_REGION")"

  for attempt in $(seq 1 360); do
    if ! command_status="$(aws ssm get-command-invocation \
      --command-id "$command_id" \
      --instance-id "$instance_id" \
      --query 'Status' \
      --output text \
      --region "$AWS_REGION" 2>&1)"; then
      if [[ "$command_status" == *"InvocationDoesNotExist"* ]]; then
        sleep 10
        continue
      fi
      echo "$command_status" >&2
      return 1
    fi
    case "$command_status" in
      Success)
        aws ssm get-command-invocation \
          --command-id "$command_id" \
          --instance-id "$instance_id" \
          --query 'StandardOutputContent' \
          --output text \
          --region "$AWS_REGION"
        return 0
        ;;
      Failed|Cancelled|TimedOut|Undeliverable|Terminated)
        aws ssm get-command-invocation \
          --command-id "$command_id" \
          --instance-id "$instance_id" \
          --query '[Status,StandardOutputContent,StandardErrorContent]' \
          --output text \
          --region "$AWS_REGION" >&2
        return 1
        ;;
    esac
    sleep 10
  done
  echo "SSM command ${command_id} did not complete before the polling timeout." >&2
  return 1
}

terraform_init

case "$mode" in
  plan)
    if [[ "$action" == "deploy" ]]; then
      terraform -chdir=terraform plan \
        -input=false \
        -lock-timeout=5m \
        -out="aws-vxlan-lab.tfplan"
    else
      terraform -chdir=terraform plan \
        -input=false \
        -lock-timeout=5m \
        -destroy \
        -out="aws-vxlan-lab.tfplan"
    fi
    terraform -chdir=terraform show -no-color "aws-vxlan-lab.tfplan"
    ;;
  apply)
    buildkite-agent artifact download "terraform/aws-vxlan-lab.tfplan" .
    trap 'rm -f "$oidc_token_file" "$plan_file"' EXIT
    terraform -chdir=terraform apply \
      -input=false \
      -lock-timeout=5m \
      -auto-approve \
      "aws-vxlan-lab.tfplan"
    if [[ "$action" == "deploy" ]]; then
      instance_id="$(terraform -chdir=terraform output -raw instance_id)"
      wait_for_ssm "$instance_id"
      run_on_lab_host "$instance_id" \
        'until test -f /var/lib/aws-vxlan-lab-bootstrap.complete; do sleep 10; done; cd /opt/aws-vxlan-lab && sudo make lab-deploy'
      echo "Lab is deployed. Connect with Session Manager to instance ${instance_id} in ${AWS_REGION}."
    fi
    ;;
  control)
    instance_id="$(terraform -chdir=terraform output -raw instance_id)"
    if [[ "$action" == "stop" ]]; then
      wait_for_ssm "$instance_id"
      run_on_lab_host "$instance_id" \
        'cd /opt/aws-vxlan-lab && sudo make lab-destroy CONFIRM_LAB_DESTROY=1'
      aws ec2 stop-instances --instance-ids "$instance_id" --region "$AWS_REGION" >/dev/null
      aws ec2 wait instance-stopped --instance-ids "$instance_id" --region "$AWS_REGION"
      echo "Lab host stopped. EBS/state/network resources remain and may continue to consume credits."
    else
      aws ec2 start-instances --instance-ids "$instance_id" --region "$AWS_REGION" >/dev/null
      aws ec2 wait instance-running --instance-ids "$instance_id" --region "$AWS_REGION"
      wait_for_ssm "$instance_id"
      run_on_lab_host "$instance_id" \
        'until test -f /var/lib/aws-vxlan-lab-bootstrap.complete; do sleep 10; done; cd /opt/aws-vxlan-lab && sudo make lab-deploy'
      echo "Lab is started and validated. Connect to instance ${instance_id} through Session Manager."
    fi
    ;;
esac
