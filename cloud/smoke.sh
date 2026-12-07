#!/bin/bash
# Run the state machine twice for one job and query that job's rows.
set -euo pipefail

cd "$(dirname "$0")"

region="${AWS_REGION:-us-east-2}"
state_machine_arn="$(terraform output -raw state_machine_arn)"
table_name="$(terraform output -raw table_name)"
job_id="job-$(date -u +%Y%m%dT%H%M%SZ)"
input="$(printf '{"job_id":"%s","pages":[1,2,3]}' "$job_id")"

echo "region $region"
echo "utc $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "job_id $job_id"
echo "state_machine_arn $state_machine_arn"
echo "table_name $table_name"

run_execution() {
  name="$1"
  execution_arn="$(aws stepfunctions start-execution \
    --region "$region" \
    --state-machine-arn "$state_machine_arn" \
    --name "$name" \
    --input "$input" \
    --query executionArn \
    --output text)"
  echo "started $name"
  echo "$execution_arn"
  status="RUNNING"
  while [ "$status" = "RUNNING" ]; do
    sleep 2
    status="$(aws stepfunctions describe-execution \
      --region "$region" \
      --execution-arn "$execution_arn" \
      --query status \
      --output text)"
    echo "status $status"
  done
  if [ "$status" != "SUCCEEDED" ]; then
    aws stepfunctions describe-execution \
      --region "$region" \
      --execution-arn "$execution_arn"
    exit 1
  fi
}

query_job() {
  label="$1"
  echo "---- query after $label ----"
  aws dynamodb query \
    --region "$region" \
    --table-name "$table_name" \
    --key-condition-expression "job_id = :job_id" \
    --expression-attribute-values "{\":job_id\":{\"S\":\"$job_id\"}}"
}

run_execution "${job_id}-first"
query_job first
run_execution "${job_id}-second"
query_job second
