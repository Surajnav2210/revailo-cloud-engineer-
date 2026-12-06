from unittest.mock import patch

import pytest

from takeoff.api.schemas import build_job
from takeoff.core.errors import RenderError
from takeoff.core.models import PageContext
from takeoff.services import limiter
from takeoff.storage import repo_jobs, repo_results
from takeoff.workers import handler, render
from takeoff.workers.page_worker import process_page


def _ctx(job, page_no, attempt=1, rid="rid-1"):
    return PageContext(job=job, page_no=page_no, attempt=attempt, invocation_id=rid, gate=limiter.local(4))


def test_single_page_produces_a_result(db):
    job = build_job("w-1", 1)
    repo_jobs.create(db, job)
    with patch("takeoff.workers.page_worker.progress.publish"):
        measurement = process_page(db, _ctx(job, 1))
    assert measurement.area_sqft > 0
    assert len(repo_results.rows(db, "w-1")) == 1
    assert repo_jobs.get(db, "w-1")["pages_done"] == 1


def test_corrupt_page_is_rejected(db):
    job = build_job("w-2", 100)
    repo_jobs.create(db, job)
    with pytest.raises(RenderError):
        process_page(db, _ctx(job, 97))


def test_sheet_labels_are_unique_across_a_large_set():
    assert render.sheet_label(1) == "A-01"
    assert render.sheet_label(150) == "B-51"
    assert render.sheet_label(100) != render.sheet_label(199)
    labels = [
        render.sheet_label(n)
        for n in range(1, 201)
        if n % render.CORRUPT_EVERY != 0
    ]
    assert all(not label.endswith("-00") for label in labels)
    assert len(labels) == len(set(labels))


def test_render_is_stable_for_the_same_page():
    job = build_job("w-3", 10)
    assert render.render_page(job, 4).data == render.render_page(job, 4).data


def test_retry_of_the_same_page_stores_one_result(db):
    job = build_job("w-retry", 1)
    repo_jobs.create(db, job)
    with patch("takeoff.workers.page_worker.progress.publish"):
        first = process_page(db, _ctx(job, 1, attempt=1, rid="inv-1"))
        second = process_page(db, _ctx(job, 1, attempt=2, rid="inv-2"))
    assert first.area_sqft == second.area_sqft
    rows = repo_results.rows(db, "w-retry")
    assert len(rows) == 1
    assert repo_jobs.get(db, "w-retry")["pages_done"] == 1
    assert rows[0][1] == pytest.approx(first.area_sqft)


def test_receipt_is_stable_across_invocations():
    """The old test required a new receipt per invocation. That asserted the
    wrong thing: a retry must hit the existing row, not insert a second area."""
    job = build_job("w-4", 10)
    a = _ctx(job, 5, attempt=1, rid="aaa").receipt
    b = _ctx(job, 5, attempt=2, rid="bbb").receipt
    other = _ctx(job, 6, attempt=1, rid="aaa").receipt
    assert a == b
    assert a != other
    assert len(a) == 24


def test_handler_builds_a_context_with_a_request_id(db):
    job = build_job("w-5", 2)
    repo_jobs.create(db, job)
    with patch("takeoff.workers.page_worker.progress.publish"):
        measurement = handler.invoke(db, job, 2, 1, limiter.local(2))
    assert measurement.area_sqft > 0
