# Changelog

## Unreleased

## [0.4.1](https://github.com/s2-streamstore/s2-sdk-blood/releases/tag/v0.4.1) (2026-12-28)

### Changed

- Single-request calls reuse the encoded request across retries and keep the original response buffer when the server sends an uncompressed body.
- Streaming appends write the frame header and protobuf payload into one buffer before optional compression.
- You can omit the timestamp in `s2.records.fence(token)` and `s2.records.trim(seq_num)`.

## [0.4.0](https://github.com/s2-streamstore/s2-sdk-blood/releases/tag/v0.4.0) (2026-12-28)

### Upgrading from 0.3.0

Install [Blood 0.0.26](https://github.com/anomalyco/blood/releases/tag/v0.0.26), set `toolchain: "0.0.26"` in your package or workspace, and update the `s2` tag to `v0.4.0`. Run `blood pkg update` and `blood check`. Keep the three grants shown in [the starter](starter/package.blood).

Blood 0.0.26 requires packages to declare every dependency they use directly. The SDK now declares `tls` for streaming connections. No new app permissions are required.

### Added

- `with_access_token()` on clients, basins, and streams. The new handle uses its own token and shares the original client's settings and shutdown state.
- `BatchAccumulator.push_owned()` takes ownership of a record and returns it unchanged if the batch is full. Use `push()` to keep the original.

### Changed

- The producer moves records into batches, and `next_record()` moves bodies and headers out of buffered batches. The streaming decoder reuses the payload buffer for uncompressed frames.

## [0.3.0](https://github.com/s2-streamstore/s2-sdk-blood/releases/tag/v0.3.0) (2026-12-24)

### Breaking changes (upgrading from 0.2.0)

- `client.close()` now closes idle session sockets and requires `std.sys.Net`, `std.sys.Poll`, and `std.sys.Clock` (all provided by `http.Client.Host` or `std.sys.Host`). Releasing a handle still needs no services.
- Management timestamps (`created_at`, `deleted_at`, `expires_at`) and metrics timestamps now use `std.time.Timestamp` instead of raw strings or integers. Use `s2.dates.parse_datetime()` to parse RFC 3339 strings, `std.time.format_rfc3339()` to format them, and `s2.dates.from_metrics_seconds()` to convert `u32` epoch seconds. Gauge and accumulation points now return `MetricPoint` (`timestamp`, `value`). Stream record timestamps stay integer milliseconds.
- `wait(ticket)` keeps settled results so repeated calls return the same outcome. Call `forget(ticket)` after reading a settled ticket to bound memory in long-lived sessions.

### Added

- `std.Show` for handles, client configuration, keys, issued tokens, records, batches, and errors. String interpolation omits credentials, record contents, and server response text.
- `reader.control()` to close or abort a read session from another task.
- Optional `std.tasks.CancelSource` on read and writer waits to interrupt a wait while keeping the session open.
- Scoped background writers: `stream.with_producer()` for automatic record batching and `stream.with_append_session()` for prepared batches. Both drain accepted writes on scope exit, support `flush()`, `close()`, `abort()`, and `try_wait()`, and allow concurrent tasks (canceling a child task's wait does not abort the shared writer).
- Manual lifecycle controls on `LiveProducer` and `LiveAppendSession`: `flush()`, `close()`, `abort()`, `state()`, and `try_wait()`.
- Streaming read helpers: `Query.from_timestamp()` and `Query.from_tail()`, heartbeat support via `next_event()` and `next_batch_event()`, non-blocking polling via `poll_event()` and `poll_batch_event()`, plus `state()`, `close()`, and `abort()`. All read views share one cursor.
- Lazy pagination via `list_all_basins()`, `list_all_streams()`, `list_all_access_tokens()`, and `list_all_network_policies()`.
- Resource provisioning (`ensure_basin()`, `ensure_stream()`) and location management (`list_locations()`, `get_default_location()`, `set_default_location()`).
- `s2.VERSION` constant, sent in the HTTP `User-Agent` header on unary and streaming requests.

### Fixed

- Allow `fork` to borrow a client, basin, or stream handle.
- Stop unary retries when the task is canceled during backoff.
- Report the current retry count on decoding, validation, and session errors, and reset it after successful acknowledgments, read batches, or heartbeats on the same connection.
- Keep the HTTP error status when unary or streaming error bodies time out or are truncated, and discard incomplete error bodies instead of parsing partial JSON.
- Check buffered HTTP/2 frames on resumed reads before reporting a heartbeat timeout, and preserve the original deadline after canceling a poll.
- Use the attempt timeout for HTTP/2 writes even during short polls, and discard queued request data when resetting a session.
- Fix a race where a short `with_producer()` callback could drop an accepted write when the exiting thread ran the queued worker.
- Reject malformed or out-of-range server timestamps and metric points, and allow omitting `token_ids` in `account_metrics()` on Blood 0.0.19.
- Let the server validate a zero retention age instead of rejecting it client-side.
- Update examples to use Blood's pooled HTTP client.

## [0.2.0](https://github.com/s2-streamstore/s2-sdk-blood/releases/tag/v0.2.0) (2026-12-23)

- Append one record with `S2Stream.append_record()` and use the returned stream position to start a read with `Query.from_seq_num()`.
- Submit records and collect acknowledgments with the blocking producer and append session helpers. Read records or batches with `.UntilCaughtUp`, then follow new writes on the same session.
- Release the HTTP/2 request when a batch exhausts the count or byte limit. Buffered records remain available to the caller.
- Include the MIT license in the SDK package and starter archive.

### Upgrading from 0.1.0

The examples and starter now use `S2Client.from_env()`. Replace `S2_LITE_URL`
with the three exports printed by [S2 Lite](README.md#quick-start).
The original 0.1.0 starter still reads `S2_LITE_URL`.

## [0.1.0](https://github.com/s2-streamstore/s2-sdk-blood/releases/tag/v0.1.0) (2026-12-23)

Initial release for Blood 0.0.19 with management APIs, unary appends and reads,
HTTP/2 streaming sessions, batching, and a standalone starter.
