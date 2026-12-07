"""Store one page result. A second write of the same page leaves the row as it is."""

import os

import boto3
from botocore.exceptions import ClientError

_table = None


def _results_table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    return _table


def handler(event, _context):
    """Return the measurement for one page. area_sqft is page_no times 10."""
    job_id = str(event["job_id"])
    page_no = int(event["page_no"])
    area_sqft = page_no * 10
    try:
        _results_table().put_item(
            Item={
                "job_id": job_id,
                "page_no": page_no,
                "area_sqft": area_sqft,
            },
            ConditionExpression="attribute_not_exists(job_id)",
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
    return {"job_id": job_id, "page_no": page_no, "area_sqft": area_sqft}
