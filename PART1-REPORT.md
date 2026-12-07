# Part 1

I ran everything from `takeoff-pipeline/`. This machine only has `python3`, so that is what the commands use. The README writes the same commands with `python`.

Original code, commit `1ff337c`:

```text
python3 -m pytest -q
28 passed in 0.34s
```

Then one 200-page job, three times, still on that commit:

```text
python3 -m scripts.run_job --pages 200 --scale 48
```

Run 1 came back `complete` in 0.07s. `pages_done` was 200, `pages_failed` was 2, 200 pages were measured, total 41,688.82 sq ft. Run 2 was `stuck` after 20.01s, with `pages_done` 203, `pages_failed` 2, 203 measured pages, and 42,684.69 sq ft. Run 3 was `stuck` after 20.03s, with `pages_done` 210, `pages_failed` 2, 210 measured pages, and 44,887.03 sq ft. Median time was 20.01s. Same drawing, three different totals. Those runs have every bug below mixed together, so I am using them as the before picture for a whole job, not as the before number for any one bug.

After the fixes, the same command three times:

All three finished `complete`, with `pages_done` 198, `pages_failed` 2, and 41,700.99 sq ft. Times were 0.29s, 0.12s, and 0.09s. Median 0.12s. I also added up the vision formula myself over the rendered bytes for pages 1 through 200, skipping 97 and 194 because those two cannot be rendered. That sum is 41,700.99 sq ft across 198 pages, same as the job. The old runs do not match this number. They stored extra rows, and they treated two different sheets as one. The suite on this branch is 34 passed in 0.27s.

I left the memo, the progress events, and the flags on. I did not touch `takeoff/services/vision.py`. The entry points in the README still have the same signatures.

Ordered by how much this would bother a customer.

## 1. A retry stored the page twice

This is the one that makes a total untrustworthy. The key for a stored result included the invocation id, so a second attempt inserted another copy of the same area and bumped `pages_done`. The progress bar stops at 100%, so the job can look finished while the total keeps growing. Retries come from vision timeouts, throttling, and progress-event failures. Bigger jobs retry more, and so do mornings when more than one account is uploading. A set that never has to retry looks fine, which is why this sat there. The old tests use a handful of pages and often swap vision for a fixed number. One of them, `test_receipts_are_unique_per_invocation`, required a new receipt on every invocation. That test was checking for the bug. I renamed it to `test_receipt_is_stable_across_invocations`. The new storage test patches `progress.publish` because it is about the stored row. Progress is covered in its own tests.

On the original code:

```text
python3 -m pytest tests/test_worker.py::test_retry_of_the_same_page_stores_one_result -q
```

```text
assert 2 == 1
+  where 2 = len([(1, 191.3), (1, 191.3)])
```

One page was worth 382.6 sq ft. After `f50f1d8` the same test passes: one row, `pages_done` is 1, area stays 191.3. The receipt function still takes the invocation id, because callers pass it. The hash is only `job_id/page_no`.

## 2. Large sets measured two pages as one sheet

`sheet_label` tried to number 100 pages with 99 sheet numbers. Page 100 and page 199 both came out as `B-01`. Vision then measured them as the same drawing, and the memo could hand the same area to both. Anything under 100 pages never hits this, which is why the old suite stayed green. The accounts that complained are the ones uploading the big sets.

```text
python3 -m pytest tests/test_worker.py::test_sheet_labels_are_unique_across_a_large_set -q
```

```text
AssertionError: assert 'B-01' != 'B-01'
```

After `eb16fee`, page 1 is still `A-01` and page 150 is still `B-51`. Pages 100 and 199 now have different labels. A label is never `00`.

## 3. A failed page left the job stuck

A job counted as done only when `pages_done` equaled the page count. Pages 97, 194, and so on cannot be rendered. Those increment `pages_failed` and never increment `pages_done`, so any set that includes one of them sat until the 20 second timeout and came back `stuck`. The total was missing those sheets, and the job was slow every time it had a bad page, not only on a busy morning. The old tests stay under 97 pages, so they never saw it. The legacy runner had the same check. That runner is off by default. I fixed it too, so turning the flag on does not bring the bug back. I left the pool size and the poll interval as they were.

```text
python3 -m pytest tests/test_scheduler.py::test_failed_page_lets_the_job_complete -q
```

```text
AssertionError: assert 'stuck' == 'complete'
1 failed in 1.08s
```

The test used a 1 second timeout, and the job used the whole second. After `72fa567` it passes in 0.03s: status `complete`, `pages_done` 1, `pages_failed` 1.

## 4. A different scale reused the old area

The set fingerprint was `sheet_size|total_pages`, and the memo key was `fingerprint:page_no`. Upload the same page count again at another scale and you get the same key. The bytes are different (`ARCH_D|48|A-04` versus `ARCH_D|96|A-04`), but the cache returned the first area. The memo lasts an hour, so this shows up when someone re-uploads a set that was measured recently. The first upload of the morning misses and measures for real. The old cache test only re-uploaded the same scale. I left the memo on, and I left the hour alone.

```text
python3 -m pytest tests/test_cache.py::test_memo_key_changes_with_scale -q
```

```text
AssertionError: assert 'c5c497bf66c8ceed:4' != 'c5c497bf66c8ceed:4'
```

After `55323b2` the fingerprint includes the scale, and the memo key uses the sheet label. Same scale still hits. A different scale misses. `build_job` still takes `job_id`, `total_pages`, and optional `scale` and `sheet_size`.

## 5. Each job opened its own vision gate

Vision allows 10 calls in flight for the whole account. `shared_gate = true` was under `[vision]`, next to `max_in_flight`. Flags are only read from `[flags]`, so `SHARED_GATE` stayed false and every job built its own gate of 10. One job stays inside the limit. Two jobs at once can put 20 calls in flight, get throttled, retry, and look slow. That fits "slow some mornings," when more than one large account is uploading, and fine when a single job is running. The suite never starts two jobs together, and it never checked which section the flag was in. I did not change `flags.py` to read `[vision]`. I moved the setting. The pool stays at 24. A bigger pool would only throw more calls at a limit of 10.

```text
python3 -m pytest tests/test_config.py::test_account_gate_flag_is_on -q
```

```text
AssertionError: assert 'shared_gate' not in Section('vision', {'max_in_flight': 10, 'timeout_s': 2.0, 'shared_gate': True})
```

After `8704279` the key is under `[flags]`, `SHARED_GATE` is true, and the test passes. The measurement cache and progress events stay on. I did not actually run two jobs at once and count throttles. The morning slowness follows from where the flag was sitting. I have not measured a drop in throttled calls.

## 6. API times were Chicago clocks labeled as UTC

Stored timestamps are naive `America/Chicago` wall time. The API stuck a `Z` on the end and did not convert. A job created at 21:11 local came back as `21:11Z`. In December that is 03:11 UTC the next day, Central Standard Time, six hours behind. This does not change the area. It makes "when did this job run" wrong for anyone reading the API as UTC. The old API tests checked the status string, not the clock. The new test patches vision and progress because it is about the timestamp, and it waits for the job so the database is still open when the assertion runs.

```text
python3 -m pytest tests/test_api.py::test_api_timestamps_are_real_utc -q
```

```text
AssertionError: assert '2026-12-06T21:11:43Z' == '2026-12-07T03:11:43Z'
```

After `3c262ef` that same wall time is converted with the region zone and comes back as `2026-12-07T03:11:43Z`.

## Ruled out

`vision.py` returns one area for a given byte string. The bad totals came from which rows got stored and which pages got rendered. I did not change the file. The sum I did by hand matches the job total, 41,700.99 sq ft.

Displaying square feet does not change the number. `core/units.py` returns square feet as-is. The serializer converts only when the caller asks for another unit. Area stays in square feet until then.

`repo_jobs.increment_done` and `increment_failed` run inside `db.tx()`, which holds the connection lock, and the SQL is `UPDATE ... SET x = x + 1`. Two pages finishing at once do not drop an increment.

`legacy_runner._bump_done` reads a counter and writes it back. Nothing calls it. The live path uses `increment_done`. I left the function there. The legacy runner is still a flag, and deleting an unused helper was not part of fixing completion.

The 0.25 second status cache can make one poll look stale. It does not change the stored total, and it is not the 20 second wait. `get_job` is still one status read behind that cache.

The memo still lasts 3600 seconds. Progress-event failures are still retried. The dispatcher still stops after four attempts. A retry is safe now that the receipt ignores the invocation id.

## Note for the accounts

A few of the takeoff numbers from the last month counted a sheet twice when that page had to be tried again. On the larger plan sets, two different sheets were sometimes measured as the same sheet. A page we could not read could also stop the whole job, so the total was short and the job sat for about 20 seconds. Uploading the same set again at a different scale could reuse the earlier measurement for about an hour. The time shown on a job could also be the wrong hour. That last one does not change the area.

Those are fixed. I ran a 200-page set three times afterward. Each run finished in under a second, with the same total, 41,700.99 square feet, and the two unreadable pages left out. The next job that finishes is the number to use. If a finished job still does not match a total you add up by hand, send us that job and we will look at it.

## The 10-call limit once each page is its own Lambda

The gate in this code only covers one process. It cannot cap calls coming from other Lambdas or other environments. The account limit of 10 needs a counter that all of them share. A DynamoDB token would do it: each worker takes one before it calls vision and puts it back when the call finishes. The Map concurrency on the small Step Functions demo is not that counter, and I did not build one.

The receipt change still matters there. The stored key has to be the job and the page, with a conditional write, or a Lambda retry inserts a second area. The memo key still has to include scale and sheet label, but a cache that lives in the process dies with that Lambda, so a shared cache would need the same key or it does nothing. Completion there is the Map finishing every page, including the ones that fail, rather than a process sitting in a loop on `pages_done`. The UTC conversion belongs in whatever writes the timestamp the API returns. The sheet-label fix is in the renderer and does not depend on Lambda.

## How sure I am

Pretty sure about the six above. Each one had a test that failed on the old code and passed after the change, and the 200-page job now returns one total that matches the sum I did separately.

I think the slow mornings were two jobs overlapping, and I have not proved that. The flag is on now. I never ran two jobs together and counted whether vision still goes past 10 calls in flight. If it did, I would change this writeup. I would also change it if a finished 200-page job came back with a different total on two runs that both ended `complete`.
