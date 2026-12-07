# Cloud proof

Region: us-east-2 (US East, Ohio). Account id redacted.

UTC time of the successful run: 2026-12-07T18:24:23Z.

An earlier apply, at 2026-12-07T09:15:37Z, failed while the new account was still activating. DynamoDB and CloudWatch returned `SubscriptionRequiredException`. Those roles were destroyed. The run below is after the account accepted the services. The paid plan was not turned on.

## Format and validate

From `cloud/`:

```text
terraform fmt -check -recursive
```

Exit code 0. No files were reformatted.

```text
terraform validate
```

```text
Success! The configuration is valid.
```

## Apply

```text
terraform apply -input=false -auto-approve
```

```text
Apply complete! Resources: 8 added, 0 changed, 0 destroyed.

Outputs:

state_machine_arn = "arn:aws:states:us-east-2:<account>:stateMachine:takeoff-demo-pages"
table_name = "takeoff-demo-results"
```

## First execution

```text
./smoke.sh
```

```text
region us-east-2
utc 2026-12-07T18:24:23Z
job_id job-20261207T182423Z
started job-20261207T182423Z-first
arn:aws:states:us-east-2:<account>:execution:takeoff-demo-pages:job-20261207T182423Z-first
status RUNNING
status SUCCEEDED
```

The rows were read with `aws dynamodb query` and a key condition on `job_id`, not a table scan.

```text
---- query after first ----
Count: 3
page_no 1  area_sqft 10
page_no 2  area_sqft 20
page_no 3  area_sqft 30
job_id job-20261207T182423Z
```

## Second execution, same job id

```text
started job-20261207T182423Z-second
arn:aws:states:us-east-2:<account>:execution:takeoff-demo-pages:job-20261207T182423Z-second
status SUCCEEDED
---- query after second ----
Count: 3
page_no 1  area_sqft 10
page_no 2  area_sqft 20
page_no 3  area_sqft 30
job_id job-20261207T182423Z
```

The second execution used a new name and the same job id. The table still has exactly those three rows. The areas did not change.

## Destroy

```text
terraform destroy -input=false -auto-approve
```

```text
Destroy complete! Resources: 8 destroyed.
```

UTC time of destroy completion: 2026-12-07T18:26:57Z.

Checks after destroy:

```text
aws dynamodb describe-table --region us-east-2 --table-name takeoff-demo-results
```

```text
ResourceNotFoundException: Requested resource not found: Table: takeoff-demo-results not found
```

```text
aws stepfunctions describe-state-machine --region us-east-2 --state-machine-arn arn:aws:states:us-east-2:<account>:stateMachine:takeoff-demo-pages
```

```text
StateMachineDoesNotExist: State Machine Does Not Exist
```

```text
aws lambda get-function --region us-east-2 --function-name takeoff-demo-worker
```

```text
ResourceNotFoundException: Function not found
```

## What could not be verified

A Lambda error on one page of the Map was not run. The next failure to test is a worker error on page 2: the execution should record that page as failed, and a retry of the same job id should still leave one row per page, with page 2 either absent or unchanged.
