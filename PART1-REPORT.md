# Part 1: takeoff totals and morning slowness

Commands below were run from `takeoff-pipeline/`. This machine has `python3` on the path, so that is the command that produced the numbers. The README form is `python -m pytest` and `python -m scripts.run_job`.

On the original commit `1ff337c`, before any of these changes:

```text
python3 -m pytest -q
28 passed in 0.34s
```

The same original code, one 200-page job, three times:

```text
python3 -m scripts.run_job --pages 200 --scale 48
```

Run 1 finished `complete` in 0.07s with `pages_done` 200, `pages_failed` 2, 200 measured pages, and a total of 41,688.82 sq ft. Run 2 was `stuck` after 20.01s with `pages_done` 203, `pages_failed` 2, 203 measured pages, and 42,684.69 sq ft. Run 3 was `stuck` after 20.03s with `pages_done` 210, `pages_failed` 2, 210 measured pages, and 44,887.03 sq ft. The median elapsed time was 20.01s. The same drawing produced three different totals. Those runs mix every defect below. They are the before picture for the whole job.

After every fix, the same command three times:

```text
python3 -m scripts.run_job --pages 200 --scale 48
```

All three finished `complete` with `pages_done` 198, `pages_failed` 2, and 41,700.99 sq ft. Elapsed times were 0.29s, 0.12s, and 0.09s. The median was 0.12s. An independent sum of the vision formula over the rendered bytes of pages 1 through 200, skipping the two pages that cannot be rendered (97 and 194), is also 41,700.99 sq ft across 198 pages. The corrected total is not the same as the original runs, because those runs stored extra rows and counted two different sheets as one. The suite on this branch is 34 passed in 0.27s.

The defects are ranked by customer impact. The memo, the progress events, and the flags stay on. `takeoff/services/vision.py` was not modified. The grader entry points keep their signatures.

## 1. A retry stored the page twice

Highest impact. The stored-result key included the invocation id. A second attempt inserted another copy of the same area and incremented `pages_done`. The progress bar is capped at 100 percent, so the dashboard could look finished while the total grew. Retries come from vision timeouts, throttling, and progress-event failures. Larger jobs and overlapping mornings retry more, so those accounts saw it. Sets that never retry look fine. The old tests use a few pages and often replace vision with a fixed number. One of them, `test_receipts_are_unique_per_invocation`, required a new receipt per invocation, so it asserted the bug. It is now `test_receipt_is_stable_across_invocations`. The new storage test patches `progress.publish` because the test is about the stored row, and the progress path is covered elsewhere.

Before, on the original code:

```text
python3 -m pytest tests/test_worker.py::test_retry_of_the_same_page_stores_one_result -q
```

```text
assert 2 == 1
+  where 2 = len([(1, 191.3), (1, 191.3)])
```

One page was worth 382.6 square feet. After `f50f1d8` the same test passes: one row, `pages_done` is 1, and the area stays 191.3. The receipt still accepts the invocation id so callers can keep passing it, and the hash is `job_id/page_no` only.

## 2. Large sets measured two pages as one sheet

`sheet_label` numbered 100 pages with only 99 sheet numbers. Page 100 and page 199 were both `B-01`, so vision measured them as the same drawing and the memo could reuse one area for both. Sets under 100 pages do not collide, which is why the old suite stayed green. The accounts that complained run the larger sets.

Before:

```text
python3 -m pytest tests/test_worker.py::test_sheet_labels_are_unique_across_a_large_set -q
```

```text
AssertionError: assert 'B-01' != 'B-01'
```

After `eb16fee`, page 1 is still `A-01`, page 150 is still `B-51`, and pages 100 and 199 have different labels. A label is never `00`.

## 3. A failed page left the job stuck

A job was complete only when `pages_done` equaled the page count. Page 97, 194, and so on cannot be rendered. They increment `pages_failed` instead. Any set that contains one of those pages waited out the 20 second completion timeout and was marked `stuck`. The total was then short those sheets, and the job looked slow every time, not only on busy mornings. The old tests use fewer than 97 pages. The legacy runner had the same check. It is off by default. It was fixed so turning that flag on does not bring the bug back. The pool size and the poll interval were left alone.

Before:

```text
python3 -m pytest tests/test_scheduler.py::test_failed_page_lets_the_job_complete -q
```

```text
AssertionError: assert 'stuck' == 'complete'
1 failed in 1.08s
```

The test used a 1 second timeout. The job still waited the whole second. After `72fa567` the same test passes in 0.03 seconds: status `complete`, `pages_done` 1, `pages_failed` 1.

## 4. A different scale reused the old area

The set fingerprint was `sheet_size|total_pages`, and the memo key was `fingerprint:page_no`. A re-upload of the same page count at another scale hashed to the same key. The rendered bytes were different (`ARCH_D|48|A-04` versus `ARCH_D|96|A-04`), but the cache returned the first area. The memo lifetime is one hour, so this shows up on a second upload of a set that was measured recently. The first upload of the morning misses and measures fresh. The old cache test only re-uploaded the same scale. The memo was not bypassed and its lifetime was not shortened.

Before:

```text
python3 -m pytest tests/test_cache.py::test_memo_key_changes_with_scale -q
```

```text
AssertionError: assert 'c5c497bf66c8ceed:4' != 'c5c497bf66c8ceed:4'
```

After `55323b2` the fingerprint includes the scale and the memo key uses the sheet label. The same scale still hits. A different scale misses. `build_job` still takes `job_id`, `total_pages`, and optional `scale` and `sheet_size`.

## 5. Each job opened its own vision gate

Vision allows 10 calls in flight for the whole account. `shared_gate = true` was written under `[vision]`, next to `max_in_flight`. Flags are read only from `[flags]`, so `SHARED_GATE` stayed false and every job built a private gate of 10. One job stays inside the limit. Two jobs at once can put 20 calls in flight, get throttled, retry, and look slow. That matches "slow some mornings," when more than one large account is uploading, and fine when a single job runs. The suite never starts two jobs together, and it never asserted which section the flag lived in. `flags.py` was not taught to read `[vision]`. The pool stays at 24 workers. Raising it would send more calls at a limit of 10.

Before:

```text
python3 -m pytest tests/test_config.py::test_account_gate_flag_is_on -q
```

```text
AssertionError: assert 'shared_gate' not in Section('vision', {'max_in_flight': 10, 'timeout_s': 2.0, 'shared_gate': True})
```

After `8704279` the key is under `[flags]`, `SHARED_GATE` is true, and the test passes. Measurement cache and progress events stay on. I did not run two overlapping jobs and count throttles, so the morning symptom is explained by where the flag was. A counted drop in throttled calls is still unproved.

## 6. API times were Chicago clocks labeled as UTC

Stored timestamps are naive `America/Chicago` wall time. The API appended `Z` without converting. A job created at 21:11 local was returned as `21:11Z`, which is 03:11 UTC the next day in December (Central Standard Time, six hours behind). This does not change the area. It makes "when did this job run" wrong for anyone reading the API as UTC. The old API tests checked the status string, not the clock. The new test patches vision and progress because it is about the timestamp, and it waits for the job so the database is still open when the assertion runs.

Before:

```text
python3 -m pytest tests/test_api.py::test_api_timestamps_are_real_utc -q
```

```text
AssertionError: assert '2026-12-06T21:11:43Z' == '2026-12-07T03:11:43Z'
```

After `3c262ef` the same wall time is converted with the region zone and returned as `2026-12-07T03:11:43Z`.

## Ruled out

`vision.py` returns one area for a given byte string. The wrong totals came from which rows were stored and which pages were rendered. The file was not modified. The independent sum above matches the job total, 41,700.99 sq ft.

Square-foot display does not convert the number. `core/units.py` returns square feet unchanged. The serializer converts only when the caller asks for another unit. Area stays in square feet until that boundary.

`repo_jobs.increment_done` and `increment_failed` run inside `db.tx()`, which holds the connection lock, and the SQL is `UPDATE ... SET x = x + 1`. Concurrent pages do not lose that increment.

`legacy_runner._bump_done` reads a counter and writes it back, but nothing calls it. The live path uses `increment_done`. The function stays because the legacy runner is still a flag, and deleting an unused helper was not part of the completion fix.

The 0.25 second status cache can make one poll stale. It does not change the stored total or add the 20 second wait. `get_job` is still one status read behind that cache.

The memo lifetime stays at 3600 seconds. Progress-event failures are still retried. The dispatcher still stops after four attempts. A retry is safe once the receipt ignores the invocation id.

## Note for the accounts

Some of the takeoff numbers from the last month counted a sheet twice when the system had to try that page again, and some large plan sets treated two different sheets as the same sheet. A damaged page could also stop the whole job before it finished, so the total was short and the job sat for about 20 seconds. Uploading the same set again at a different scale could also reuse the earlier measurement for about an hour. The clock on a job could also show the wrong hour. The area was not affected by that.

Those are fixed. A 200-page set we ran three times after the fixes finished each time in under a second, with the same total, 41,700.99 square feet, and the two damaged pages left out. Please treat the next completed job as the number to use. If a finished job still disagrees with a total you add up by hand, send us that job and we will look again.

## Shared limit once each page is its own Lambda

The local gate lives in this process. It cannot cap calls from other Lambdas or other environments. The account limit of 10 needs a shared counter, such as a DynamoDB token, taken by every worker before it calls vision and released when the call finishes. The Step Functions Map concurrency in the small demo is not that counter.

The receipt fix still applies there. The stored key must be the job and the page, enforced with a conditional write, or a Lambda retry inserts a second area. The memo key must still include scale and sheet label, but a process-local cache does not survive the next Lambda, so a shared cache would need the same key or it will not help. Completion is the Map finishing every page, including the ones that fail, rather than a process polling `pages_done`. The UTC conversion belongs in whatever writes the timestamp the API returns. The sheet-label fix is inside the renderer and does not depend on Lambda.

## Confidence

High on the six defects above. Each one had a test that failed on the old behavior and passed after the change, and the 200-page job now returns one total that matches an independent sum.

I suspect, and have not proved, that two overlapping jobs were what made some mornings slow. The flag is now on, and I have not measured whether two jobs together still drive vision past 10 calls in flight. I would change this account if they did. I would also change it if a finished 200-page job produced a different total on two runs that both ended `complete`.
