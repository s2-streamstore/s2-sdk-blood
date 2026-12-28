<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/s2-streamstore/s2/main/assets/s2-white.png">
    <img src="https://raw.githubusercontent.com/s2-streamstore/s2/main/assets/s2-black.png" height="60" alt="S2">
  </picture>
  <h1>Blood SDK for S2</h1>

[![Release](https://img.shields.io/github/v/release/s2-streamstore/s2-sdk-blood)](https://github.com/s2-streamstore/s2-sdk-blood/releases/latest)
[![CI](https://github.com/s2-streamstore/s2-sdk-blood/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/s2-streamstore/s2-sdk-blood/actions/workflows/ci.yml)
[![Discord](https://img.shields.io/discord/1209937852528599092?logo=discord)](https://discord.gg/vTCs7kMkAf)
[![MIT License](https://img.shields.io/github/license/s2-streamstore/s2-sdk-blood)](LICENSE)

</div>

Blood 0.0.26 SDK for [S2](https://s2.dev/). It covers management APIs, single-request appends and reads, and HTTP/2 streaming sessions under the `s2` namespace.

This experimental SDK targets [Revision 1 (Draft) of the S2 SDK Specification](https://github.com/s2-streamstore/s2-specs/blob/main/sdk/spec.md). See the [changelog](CHANGELOG.md) and [limitations](#limitations) before using it.

For a full app built on this SDK, see [Afterimage](https://github.com/s2-streamstore/afterimage), a Blood pixel canvas that syncs two windows, rewinds history, and forks earlier frames into new streams.

## Quick start

Install [Blood 0.0.26](https://github.com/anomalyco/blood/releases/tag/v0.0.26) and start [S2 Lite](https://github.com/s2-streamstore/s2#quickstart) locally:

```sh
s2 lite --bind-address 127.0.0.1 --port 8080
```

In another terminal, set the environment variables S2 Lite prints:

```sh
export S2_ACCOUNT_ENDPOINT=http://localhost:8080
export S2_BASIN_ENDPOINT=http://localhost:8080
export S2_ACCESS_TOKEN=ignored
```

Download and run the starter project from the [latest release](https://github.com/s2-streamstore/s2-sdk-blood/releases/latest):

```sh
curl -fsSLO https://github.com/s2-streamstore/s2-sdk-blood/releases/latest/download/hello-s2.tar.gz
tar -xzf hello-s2.tar.gz
blood pkg fetch
blood run
```

It creates a temporary basin and stream, appends a record, reads it back, prints `Read hello at sequence number 0`, and cleans up.

See the upgrade notes if you're coming from [v0.3.0](CHANGELOG.md#upgrading-from-030), [v0.2.0](CHANGELOG.md#breaking-changes-upgrading-from-020), or [v0.1.0](CHANGELOG.md#upgrading-from-010).

## Installation

Copy the `s2` and `http` dependencies and the three capability grants from [`starter/package.blood`](starter/package.blood) into your `package.blood` (in a workspace, put the grants in `workspace.blood`).

Pick a [release tag](https://github.com/s2-streamstore/s2-sdk-blood/releases) and follow the README at that tag (the examples below track `main`). To use unreleased changes, replace `tag` with `rev` pinned to a full commit SHA, as in [Afterimage](https://github.com/s2-streamstore/afterimage/blob/4ea4f69a0ce9926b999a0adffddc005baff10fc2/package.blood#L9-L17).

Keep `path: "sdk"`. Blood requires apps to grant capabilities to transitive dependencies, and your app configures the `http` client directly.

Then lock and check your project:

```sh
blood pkg lock
blood check
```

Commit `package.lock`, and run `blood pkg fetch` on fresh checkouts. To upgrade later, update the tag and re-run `blood pkg lock`.

## Usage

### Connect, append, and read

Set `S2_ACCESS_TOKEN` to connect to S2. To target S2 Lite or another custom host, also set both `S2_ACCOUNT_ENDPOINT` and `S2_BASIN_ENDPOINT`.

```blood
namespace examples.quickstart

pub fn main() fails { s2.errors.S2Error } {
    provide { http.Client.Host } {
        let client = s2.S2Client.from_env()?
        defer {
            client.close()
            s2.S2Client.release(move client)
        }
        let basin = client.basin("my-basin")?
        defer s2.S2Basin.release(move basin)
        let stream = basin.stream("events")?
        defer s2.S2Stream.release(move stream)

        let record = s2.records.AppendRecord.new(b"hello".to_vec())?
        let position = stream.append_record(move record)?

        let query = s2.read_session.Query.from_seq_num(position.seq_num, .{ count: .Some(1) })
        let batch = stream.read(query)?

        let reader = stream.read_session(query)?
        defer s2.LiveReadSession.release(move reader)
        let first = reader.next_record()?
        if batch.records.len() != 1 || !(first is .Some(item) && item.body == batch.records[0].body) {
            fail s2.errors.validation("example", "reads did not return the same record")
        }
    }
}
```

`http.Client.Host` provides Blood's task pool, DNS, system services, and a pooled HTTPS client. If your app already provides those services, supply `http.Client.Live` inside that scope instead. For local plaintext HTTP against S2 Lite, see [`examples/quickstart.blood`](examples/quickstart.blood).

Client, basin, and stream handles can be shared across tasks. Call `client.close()` to shut down the client and its sessions; releasing a handle alone leaves existing sessions open.

### Access token overrides

Call `with_access_token(token)` on a client, basin, or stream to get a new handle with the same settings. The SDK validates the token immediately. Child handles and new sessions inherit it. Existing calls and sessions keep their original token across retries and reconnects.

```blood
let scoped = stream.with_access_token(read_token)?
defer s2.S2Stream.release(move scoped)
let tail = scoped.check_tail()?
```

Single-request calls share the HTTP client's connection pool. Calling `close()` on either client shuts down both. Use `release()` to drop just the derived handle.

### Streaming writes

Use `stream.with_producer()` to batch records in the background while your code does other work (requires `std.tasks.Tasks = std.tasks.PoolTasks` and `std.sys.Host`):

```blood
let ack = stream.with_producer() { producer =>
    let ticket = producer.submit(s2.records.AppendRecord.new(b"hello".to_vec())?)?
    let ack = producer.wait(ticket)?
    let _ = producer.forget(ticket)
    move ack
}?
```

For pre-built batches, use `stream.with_append_session()`. Each ticket resolves to one `AppendAck` for the whole batch:

```blood
let ack = stream.with_append_session() { writer =>
    let batch = s2.records.AppendBatch.new([
        s2.records.AppendRecord.new(b"first".to_vec())?,
        s2.records.AppendRecord.new(b"second".to_vec())?,
    ])?
    let ticket = writer.submit(move batch)?
    writer.wait(ticket)?
}?
```

- `submit()` waits when the write buffer is full. Check tickets in any order with `wait()` or `try_wait()`, and call `forget()` on settled tickets in long-lived sessions so old results aren't kept in memory.
- Exiting the callback drains accepted writes (if the callback fails, its error takes precedence over a drain error). Use `flush()`, `close()`, or `abort()` for explicit control.
- To share a writer across tasks inside the callback, bind a local `view` before using `all` or `fork` (see [the streaming example](examples/streaming.blood)). Canceling a child task only cancels its own waits with `AbortedError`. The writer stays open for other tasks.

If you want manual control without a background worker, use `stream.producer()` or `stream.append_session()`. They advance during `drive()`, `wait()`, `flush()`, `close()`, and backpressured `submit()` calls. Always call `close()` before releasing the handle so queued writes are drained:

```blood
let writer = stream.producer()?
defer s2.LiveProducer.release(move writer)
let ticket = writer.submit(s2.records.AppendRecord.new(b"hello".to_vec())?)?
writer.close()?
let ack = writer.wait(ticket)?
```

### Streaming reads

Open a read session starting at a sequence number (`Query.from_seq_num(n)`), a millisecond timestamp (`Query.from_timestamp(ms)`), or the tail (`Query.from_tail()`, or `Query.from_tail(10)` for the last 10 records).

Pass `.UntilCaughtUp` to stop at the current tail, then keep reading on the same session to follow new writes:

```blood
let reader = stream.read_session(s2.read_session.Query.from_seq_num(0))?
defer s2.LiveReadSession.release(move reader)

while reader.next_record(.UntilCaughtUp)? is .Some(record) {
    std.sys.Stdio.write_out("Read sequence number ${record.position.seq_num}\n") catch {
        _ => fail s2.errors.validation("example", "could not write output"),
    }
}
let next = reader.next_record()?
```

All read methods share one cursor, so you can switch between them freely:

- `next_record()` and `next_batch()` block for the next record or batch.
- `next_event()` and `next_batch_event()` also return tail heartbeats while waiting for new records.
- `poll_event(ms)` and `poll_batch_event(ms)` return a buffered event or run one transport step (useful in loops doing other work; keep network I/O off UI threads since connects and writes can take longer than `ms`).
- `state()` returns the next sequence number, last observed tail, and open/caught-up flags.
- `close()` and `abort()` stop an open reader and discard unread records (further reads fail with `SessionClosedError` or `AbortedError`).
- `reader.control()` creates a handle before reading so another task can call `control.close()` or `control.abort()` (release it with `s2.ReadControl.release(move control)`).

See [`examples/streaming.blood`](examples/streaming.blood) for a complete runnable example.

### Canceling a wait

Pass a `std.tasks.CancelSource` as the last argument to a read or writer wait (for example, `reader.next_record(.Follow, .Some(stop))` or `writer.wait(ticket, .Some(stop))`). Calling `stop.cancel()` interrupts that wait with `AbortedError` while keeping the session open, so you can keep reading, wait on the ticket again, or re-run `close()` to finish draining.

Manual sessions check for cancellation between I/O steps; canceling the whole task mid-request can break the connection.

### Errors

Use `"$error"` for a short description such as `ServerError (HTTP 404)`. `error.message()` includes more detail and may contain the server's response body. Use `error.server_error()` to check the status and code.

### Management

List resources lazily with `list_all_streams()`, `list_all_basins()`, `list_all_access_tokens()`, and `list_all_network_policies()`:

```blood
let rooms = basin.list_all_streams(s2.types.ListOptions { prefix: .Some("afterimage/") })
while rooms.next()? is .Some(info) {
    std.sys.Stdio.write_out("${info.name}\n")?
}
```

Pass `true` as the second argument on basin or stream listings to include resources pending deletion, or use single-page `list_*()` methods to handle pagination yourself.

`client.ensure_basin()` and `basin.ensure_stream()` create a resource or replace its full configuration. Omitted settings reset to defaults; use `reconfigure_basin()` or `reconfigure_stream()` for partial changes. You can also list placement locations and view or set the account default with `list_locations()`, `get_default_location()`, and `set_default_location()`.

Management dates and metrics use `std.time.Timestamp`, while stream record timestamps stay integer milliseconds. Parse RFC 3339 timestamps with `s2.dates.parse_datetime()`, or convert Unix seconds from older metrics code with `s2.dates.from_metrics_seconds()`:

```blood
let start = s2.dates.parse_datetime("2026-01-01T00:00:00Z")?
let window = s2.types.MetricsOptions { start: .Some(start) }
let metrics = client.account_metrics(.ActiveBasins, window)?
for metric in metrics.values {
    if metric is .Gauge(gauge) {
        for point in gauge.values {
            let when = std.time.format_rfc3339(point.timestamp)
            std.sys.Stdio.write_out("$when ${point.value}\n")?
        }
    }
}
```

## Examples

With S2 Lite running and the [environment variables](#quick-start) set, run the examples and live test from a checkout:

```sh
blood pkg fetch
blood run examples.quickstart.main
blood run examples.streaming.main
BLOOD_NO_VERDICT_CACHE=1 blood test --show-output
```

- [`examples/quickstart.blood`](examples/quickstart.blood): appends a record and reads it back by sequence number.
- [`examples/streaming.blood`](examples/streaming.blood): writes records with `with_producer()` and `with_append_session()`, then reads them back over HTTP/2 until caught up.

Each example creates and deletes its own temporary basin and stream. The live integration test runs automatically when `S2_ACCOUNT_ENDPOINT` is set and `S2_ACCESS_TOKEN=ignored`.

## Tests

Tests use the pinned [`s2-specs`](https://github.com/s2-streamstore/s2-specs) submodule for shared conformance vectors, along with protobuf, mock HTTP, and loopback HTTP/2 tests:

```sh
git submodule update --init
blood pkg fetch
blood test
blood check
blood lint
```

To test against another `s2-specs` checkout, set `S2_SPECS_DIR`:

```sh
S2_SPECS_DIR=/path/to/s2-specs BLOOD_NO_VERDICT_CACHE=1 blood test
```

Run `python3 tools/conformance.py` (or `--json`) for an uncached conformance report showing vector counts, skips, and known gaps.

## Limitations

- Blood 0.0.26 is pre-alpha and its TLS and cryptography are unaudited. Do not use it in production.
- Single-request calls share the HTTP client's connection pool; streaming opens a new HTTP/2 connection per attempt.
- Use an HTTP provider that returns headers before reading the body (such as `http.Client.Live` or `http.Client.Reactor`) and does not follow redirects. Buffering providers like `http.ClientFetch` can drop the HTTP status if a body read times out.
- `client.close()` rejects new operations and closes idle session sockets, though in-flight DNS lookups, connects, and active I/O may finish first.
- `with_producer()` and `with_append_session()` need an available worker thread in `PoolTasks`, and a stalled connection attempt can delay scope exit.

## Feedback and contributing

Open a [GitHub issue](https://github.com/s2-streamstore/s2-sdk-blood/issues), join [Discord](https://discord.gg/vTCs7kMkAf), or email [hi@s2.dev](mailto:hi@s2.dev).

See [CONTRIBUTING.md](CONTRIBUTING.md) for development and release instructions.

## License

[MIT](LICENSE)
