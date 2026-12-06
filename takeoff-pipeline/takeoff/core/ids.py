import hashlib
import uuid
from typing import Optional


def new_job_id():
    return "job-" + uuid.uuid4().hex[:12]


def new_invocation_id():
    """Per-invocation identifier. In production this is the Lambda request
    id, which is what CloudWatch shows against every log line."""
    return uuid.uuid4().hex


def receipt(job_id: str, page_no: int, invocation_id: Optional[str] = None) -> str:
    """Return the results-table key for one page.

    A retry is a new invocation of the same page, so the invocation id is not
    part of the key and the second delivery hits the existing row.
    ``invocation_id`` is accepted so callers can keep passing the request id
    they log.
    """
    raw = "/".join((str(job_id), str(page_no)))
    return hashlib.blake2b(raw.encode("utf-8"), digest_size=12).hexdigest()
