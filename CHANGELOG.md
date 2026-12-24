# Changelog

## Unreleased

- Stop unary retries on task cancellation. Pass an optional `std.tasks.CancelSource` to a writer or read wait to keep the session and its connection available for the next call.
- Cancel a nested task's wait without aborting the shared writer or losing other tasks' accepted writes.
- Use `stream.with_append_session()` to submit prepared batches concurrently while a worker handles acknowledgments and retries. Both scoped writers now support explicit `close()` and `abort()`.
- Include the current retry count in decoding, validation and session errors. Acknowledgments, read batches and heartbeats reset that count even on the same connection.
- On a resumed read, check waiting HTTP/2 frames before reporting a heartbeat timeout. Canceling a poll leaves the original deadline in effect.
- Keep the original status when a unary HTTP provider reports an incomplete error body after headers. The examples now use Blood's pooled HTTP client.
- Preserve a received HTTP error status when a streaming error body times out or is cut short. Discard incomplete bodies even if the prefix looks like valid error JSON.
- Fix a race where a short `with_producer` callback could lose an accepted write when the thread leaving the scope ran the queued worker.
- Drain manually driven producers and append sessions with `close()`, interrupt them with `abort()`, and inspect `state()` directly. Both writers support `flush()`.
- Send the package version in the User-Agent on both unary and streaming requests. Read it from `s2.VERSION`.
- **Upgrade from 0.2.0** — Management fields `created_at`, `deleted_at`, and `expires_at` now use `std.time.Timestamp`. Parse strings with `s2.dates.parse_datetime(text)?` and format with `std.time.format_rfc3339(t)`. Convert metrics query seconds with `s2.dates.from_metrics_seconds(n)`. Read gauge and accumulation samples as `MetricPoint` values with `timestamp` and `value`. Record metrics also expose a native timestamp. Stream record timestamps remain integer milliseconds.
- Reject malformed and out-of-range server dates and metric points. Allow callers to omit account metrics token filters on Blood 0.0.19.
- Take one read step with `poll_event()` or `poll_batch_event()`. Inspect producer or append tickets with `try_wait()` without waiting for network I/O.
- **Upgrade from 0.2.0** — `wait(ticket)` now retains the result for repeated waits. Call `forget(ticket)` once finished with a settled ticket to bound memory in long-lived sessions.
- Use the attempt timeout for HTTP/2 writes even on short polls. Discard queued request data when resetting a session.
- Iterate lazily with `list_all_basins`, `list_all_streams`, `list_all_access_tokens`, and `list_all_network_policies`.
- Provision resources with `ensure_basin` and `ensure_stream`. Inspect locations and manage the account default.
- Let the service validate a zero retention age, preserving the server's error code and status.
- Observe read heartbeats with `next_event()` and `next_batch_event()`. Switch between events, records, and batches on one cursor. Inspect `state()` or end a live read with `close()` or `abort()`.
- Start a read with `Query.from_timestamp()` or `Query.from_tail()`.
- Use `stream.with_producer()` to send batches and collect acknowledgments while the caller is idle. Scope exit drains accepted records.

## [0.2.0](https://github.com/s2-streamstore/s2-sdk-blood/releases/tag/v0.2.0) (2026-12-23)

- Append one record with `S2Stream.append_record()` and use the returned stream position to start a read with `Query.from_seq_num()`.
- Submit records and collect acknowledgments with the blocking producer and append session helpers. Read records or batches with `.UntilCaughtUp`, then follow new writes on the same session.
- Release the HTTP/2 request when a batch exhausts the count or byte limit. Buffered records remain available to the caller.
- Include the MIT license in the SDK package and starter archive.

### Upgrading from 0.1.0

The examples and starter now use `S2Client.from_env()`. Replace `S2_LITE_URL`
with the three exports printed by [S2 Lite](README.md#quick-start-with-s2-lite).
The original 0.1.0 starter still reads `S2_LITE_URL`.

## [0.1.0](https://github.com/s2-streamstore/s2-sdk-blood/releases/tag/v0.1.0) (2026-12-23)

Initial release for Blood 0.0.19 with management APIs, unary appends and reads,
HTTP/2 streaming sessions, batching, and a standalone starter.
