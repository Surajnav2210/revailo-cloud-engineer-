# Cloud proof

Region: us-east-2 (US East, Ohio). The new AWS project is pinned to that region.

UTC time of the second deploy attempt: 2026-12-07T09:15:37Z.

The account id is omitted.

## Commands that succeeded

From `cloud/`, before the deploy:

```text
terraform fmt -check
terraform init -input=false
terraform validate
```

`terraform validate` printed: `Success! The configuration is valid.`

## Deploy

```text
terraform apply -input=false -auto-approve
```

The plan was 8 resources to add. IAM role creation succeeded. DynamoDB and CloudWatch Logs failed, and the apply stopped:

```text
Error: creating AWS DynamoDB Table (takeoff-demo-results): operation error DynamoDB: CreateTable, https response error StatusCode: 400, RequestID: TRHUN8VE3LHBO2QKAN8M0G5KLRVV4KQNSO5AEMVJF66Q9ASUAAJG, api error SubscriptionRequiredException: The AWS Access Key Id needs a subscription for the service

Error: creating CloudWatch Logs Log Group (/aws/lambda/takeoff-demo-worker): operation error CloudWatch Logs: CreateLogGroup, https response error StatusCode: 400, RequestID: 13df4566-b87a-4aa8-b41f-2b6007add62b, api error SubscriptionRequiredException: The AWS Access Key Id needs a subscription for the service
```

The same pair of errors happened on the first attempt at 2026-12-07T09:05:32Z. This account was created a few minutes earlier with Sign up for AWS (new). DynamoDB and CloudWatch Logs are listed on that signup's free plan. The error is the account not having finished activating those services. The paid plan was not turned on.

## What the workflow was going to show

`smoke.sh` starts two Standard executions with different names and the same `job_id`, input `{"job_id":"...","pages":[1,2,3]}`, then queries the table by `job_id`. The Lambda stores `area_sqft = page_no * 10` and does not overwrite an existing page. That script did not run, because the table and the state machine were never created.

## Cleanup

```text
terraform destroy -input=false -auto-approve
```

```text
Destroy complete! Resources: 2 destroyed.
```

Those two resources were the IAM roles created before the apply failed. No table, function, state machine, or log group remained.

## What could not be verified

The execution never reached `SUCCEEDED`. The three DynamoDB rows (areas 10, 20, and 30), the second execution with the same job id, and a destroy of a fully applied stack were not observed.

The next cloud failure to test, once the account accepts DynamoDB, is a Lambda error on one page of the Map. The execution should show that page as failed, and the table should still contain only the pages that were written, with no duplicate row for a page that is retried.
