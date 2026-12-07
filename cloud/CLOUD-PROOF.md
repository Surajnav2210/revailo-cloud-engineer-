# Cloud proof

Region: us-east-2 (US East, Ohio). Account id redacted.

UTC time of this run: 2026-12-07T18:47:31Z.

An earlier apply, at 2026-12-07T09:15:37Z, failed while the new account was still activating. DynamoDB and CloudWatch returned `SubscriptionRequiredException`. A later run the same day succeeded and was destroyed. The commands below are a second successful run after signing in again.

## Format and validate

From `cloud/`:

```text
terraform fmt -check -recursive
```

Exit code 0.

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
utc 2026-12-07T18:47:31Z
job_id job-20261207T184731Z
state_machine_arn arn:aws:states:us-east-2:<account>:stateMachine:takeoff-demo-pages
table_name takeoff-demo-results
started job-20261207T184731Z-first
arn:aws:states:us-east-2:<account>:execution:takeoff-demo-pages:job-20261207T184731Z-first
status RUNNING
status SUCCEEDED
```

The rows were read with `aws dynamodb query` and a key condition on `job_id`. `ScannedCount` here is the items that query read in that job's partition.

```text
---- query after first ----
{
    "Items": [
        {
            "job_id": { "S": "job-20261207T184731Z" },
            "area_sqft": { "N": "10" },
            "page_no": { "N": "1" }
        },
        {
            "area_sqft": { "N": "20" },
            "job_id": { "S": "job-20261207T184731Z" },
            "page_no": { "N": "2" }
        },
        {
            "area_sqft": { "N": "30" },
            "job_id": { "S": "job-20261207T184731Z" },
            "page_no": { "N": "3" }
        }
    ],
    "Count": 3,
    "ScannedCount": 3,
    "ConsumedCapacity": null
}
```

## Second execution, same job id

```text
started job-20261207T184731Z-second
arn:aws:states:us-east-2:<account>:execution:takeoff-demo-pages:job-20261207T184731Z-second
status SUCCEEDED
---- query after second ----
{
    "Items": [
        {
            "job_id": { "S": "job-20261207T184731Z" },
            "area_sqft": { "N": "10" },
            "page_no": { "N": "1" }
        },
        {
            "area_sqft": { "N": "20" },
            "job_id": { "S": "job-20261207T184731Z" },
            "page_no": { "N": "2" }
        },
        {
            "area_sqft": { "N": "30" },
            "job_id": { "S": "job-20261207T184731Z" },
            "page_no": { "N": "3" }
        }
    ],
    "Count": 3,
    "ScannedCount": 3,
    "ConsumedCapacity": null
}
```

The second execution used a new name and the same job id. The table still has exactly those three rows. The areas did not change.

## Destroy

```text
terraform destroy -input=false -auto-approve
```

```text
Destroy complete! Resources: 8 destroyed.
```

Checks at 2026-12-07T18:49:08Z:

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

```text
aws logs describe-log-groups --region us-east-2 --log-group-name-prefix /aws/lambda/takeoff-demo-worker
```

No log groups returned.

```text
aws iam get-role --role-name takeoff-demo-worker
aws iam get-role --role-name takeoff-demo-states
```

```text
NoSuchEntity: The role with name takeoff-demo-worker cannot be found.
NoSuchEntity: The role with name takeoff-demo-states cannot be found.
```

Terraform state lists 0 resources.

## What could not be verified

A Lambda error on one page of the Map was not run. The next failure to test is a worker error on page 2: the execution should record that page as failed, and a retry of the same job id should still leave one row per page, with page 2 either absent or unchanged.
