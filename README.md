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

A Blood 0.0.19 library for [S2](https://s2.dev/), exposed under the `s2` namespace.
`S2Client`, `S2Basin`, and `S2Stream` provide unary tail checks, appends, and
reads, plus management APIs for basins, streams, access tokens, network policies,
and metrics. The package also provides `AppendSession`, `Producer`,
`ReadSession`, `Batcher`, and `BatchAccumulator`, with live `s2s` streaming over
HTTP/2 and codecs for the `s2.v1` protobuf messages.

The SDK targets [S2 SDK Specification, Revision 1 (Draft)](https://github.com/s2-streamstore/s2-specs/blob/main/sdk/spec.md).
See [known limitations](#known-limitations) and the [changelog](CHANGELOG.md).

Try [Afterimage](https://github.com/s2-streamstore/afterimage), a native Blood
pixel canvas built on this SDK. Draw in two windows, rewind the stream, and
fork an earlier frame into a new stream. Its `./demo` script starts S2 Lite
and both windows on macOS.

## Quick start with S2 Lite

Install [Blood 0.0.19](https://github.com/anomalyco/blood/releases/tag/v0.0.19)
and start [S2 Lite](https://github.com/s2-streamstore/s2#quickstart) with the S2 CLI:

```sh
s2 lite --bind-address 127.0.0.1 --port 8080
```

In a second terminal, copy the exports printed by Lite:

```sh
export S2_ACCOUNT_ENDPOINT=http://localhost:8080
export S2_BASIN_ENDPOINT=http://localhost:8080
export S2_ACCESS_TOKEN=ignored
```

Download the [released starter](https://github.com/s2-streamstore/s2-sdk-blood/releases/latest)
in a new directory:

```sh
curl -fsSLO https://github.com/s2-streamstore/s2-sdk-blood/releases/latest/download/hello-s2.tar.gz
tar -xzf hello-s2.tar.gz
blood pkg fetch
blood run
```

Expect `Read hello at sequence number 0`. The app creates and deletes its own
basin and stream. You can also [run the examples from a checkout](#run-the-examples-against-s2-lite).
If you're upgrading from v0.1.0, see the [upgrade notes](CHANGELOG.md#upgrading-from-010).

## Add S2 to an existing app

Copy the `s2` and `http` dependencies and the three grants from the
[starter manifest](starter/package.blood) into your `package.blood`.
In a workspace, put the grants in `workspace.blood`. Keep one copy of each
dependency and grant. Choose a [published tag](https://github.com/s2-streamstore/s2-sdk-blood/releases)
and keep `path: "sdk"`. Blood requires the app to grant capabilities to
transitive dependencies. The app also uses `http` directly to configure its transport.

Run `blood pkg lock` and `blood check`, then commit `package.lock`. On a fresh
checkout, run `blood pkg fetch`. To upgrade, change the tag and run
`blood pkg lock` again.

## Connect to S2

Set `S2_ACCESS_TOKEN` in the environment. For a custom service, set both
`S2_ACCOUNT_ENDPOINT` and `S2_BASIN_ENDPOINT`; otherwise the SDK uses the
default S2 endpoints. Replace the basin and stream names below with existing
resources. The example appends one record, reads from its sequence number,
then reads the same record through an HTTP/2 session.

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

`http.Client.Host` supplies Blood's task pool, DNS, system services, and
a pooled HTTP client for unary calls. If the app already provides those
services, add `http.Client.Live` in that scope. Both use HTTPS by default.
The [Lite example](examples/quickstart.blood) explicitly enables loopback
and plaintext HTTP for local development.

## Discover and provision resources

Page through matching streams without loading the full list into memory. A
listing borrows its client or basin and fetches the first page on `next()`.

```blood
let rooms = basin.list_all_streams(s2.types.ListOptions { prefix: .Some("afterimage/") })
while rooms.next()? is .Some(info) {
    std.sys.Stdio.write_out("${info.name}\n")?
}
```

The client also exposes `list_all_basins()`, `list_all_access_tokens()`, and
`list_all_network_policies()`. Pass `true` as the second argument to the basin
or stream listing to include resources awaiting deletion. A page error ends
iteration. Use `list_streams()` and the other single-page methods when you
want to manage the cursor yourself.

`client.ensure_basin()` and `basin.ensure_stream()` create a resource or
replace its configuration. **Omitted settings revert to their defaults.**
Use `reconfigure_basin()` or `reconfigure_stream()` to change specific fields.
An ensure call returns `info` and the last attempt's `result` (`.Created`,
`.Updated`, or `.Noop`).

Use `client.list_locations()` and `client.get_default_location()` to inspect
placement options. `client.set_default_location(name)` affects new basins for
the whole account.

## Dates and metrics

Use `std.time.Timestamp` for management dates and metrics. Stream record
timestamps and positions stay in integer milliseconds.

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

Metrics queries floor dates to whole Unix seconds in the range `0..=4294967295`.
Use `s2.dates.from_metrics_seconds(seconds)` to migrate an existing `u32`.
Blood represents dates as signed nanoseconds since the Unix epoch, spanning
part of 1677 through part of 2262. An invalid input to `parse_datetime` fails
with `ValidationError`. A response date outside that range or needing more
than nanosecond precision fails with `ProtocolError`.

## Streaming

Use `stream.with_producer()` to batch writes while your code does other work.
Provide `std.tasks.Tasks = std.tasks.PoolTasks` alongside `std.sys.Host`.
The worker sends batches when full or when linger expires. It processes
acknowledgments and frees capacity even while the caller is idle.

```blood
let ack = stream.with_producer() { producer =>
    let ticket = producer.submit(s2.records.AppendRecord.new(b"hello".to_vec())?)?
    let ack = producer.wait(ticket)?
    let _ = producer.forget(ticket)
    move ack
}?
```

`submit` waits for capacity. Inspect tickets in any order. Repeated calls to
`wait(ticket)` return the same result, including on failure. Call
`forget(ticket)` when you no longer need the result. It returns `false` for
pending or unknown tickets. A long-lived producer retains settled results
until you forget them or release the producer.

For prepared batches, use `stream.with_append_session()`. Each ticket
returns one acknowledgment covering the entire batch.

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

Both scoped writers can be shared between tasks within the callback. Put
concurrent work in a named function accepting `s2.ScopedProducer` or
`s2.ScopedAppendSession` and call it from the callback. Blood 0.0.19
restricts nested `fork` and `all` blocks inside inline callbacks.

Use `flush()` to send a producer's partial batch and wait for all work
accepted so far. Call `close()` to stop acceptance and drain writes, or
`abort()` to interrupt them. You can still inspect settled tickets. Leaving
the scope drains accepted writes even when the callback fails. The callback
error takes precedence over a drain error.

Canceling a nested task scope interrupts its pending waits with
`AbortedError`. A canceled submission accepts nothing. An accepted ticket
remains usable from the enclosing scope. If you cancel the wait for
`close()`, the writer continues draining and you can call `close()` again.
Canceling the owning scope or closing the client aborts pending work.

For manual control, use `stream.producer()` for records or
`stream.append_session()` for prepared batches. They make progress during
`drive()`, `wait()`, `flush()`, `close()`, and submissions waiting for space.
Inspect `state()` for pending bytes, acknowledgments, and the terminal error.

```blood
let writer = stream.producer()?
defer s2.LiveProducer.release(move writer)
let ticket = writer.submit(s2.records.AppendRecord.new(b"hello".to_vec())?)?
writer.close()?
let ack = writer.wait(ticket)?
```

`flush()` waits for accepted work and leaves the writer open. `close()`
stops accepting writes and drains the queue. Repeated closes preserve the
first result. `abort()` ends the request immediately. An in-flight write
may have reached S2. Always release the handle, even after close or abort.
Releasing alone discards pending work.

Start at a sequence number with `Query.from_seq_num(n)`, a timestamp in
milliseconds with `Query.from_timestamp(ms)`, or the current tail with
`Query.from_tail()`. Use `Query.from_tail(10)` to include the last ten records.

`next_record()` and `next_batch()` block for data and share a cursor. Pass
`.UntilCaughtUp` to stop at the observed tail. You can then follow new writes
on the same session. Errors propagate through `?`.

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

To observe heartbeats while waiting for writes, use `next_event()` or
`next_batch_event()` on the same reader. A heartbeat carries the tail position
and leaves your count and byte limits unchanged. Switching views keeps every
unread record. Inspect `reader.state()` for the next sequence number, last
observed tail, and whether the reader is open or caught up.

```blood
if reader.next_event()? is .Some(event) {
    match event {
        .Record(record) => std.sys.Stdio.eprintln("Record ${record.position.seq_num}"),
        .Heartbeat(tail) => std.sys.Stdio.eprintln("Tail ${tail.seq_num}"),
    }
}
```

On an open reader, `reader.close()` discards buffered records and ends the
request. Further normal reads fail with `SessionClosedError`. Use
`reader.abort()` to signal `AbortedError` instead. Closing is always safe
to repeat. If the reader already failed or was aborted, only iteration
reports that original error. When already caught up, `.UntilCaughtUp` still
returns `.None` immediately, even after shutdown. Keep the deferred `release`.

For a worker that alternates reads with other work, use `poll_event()` or
`poll_batch_event()`. Each call consumes a buffered event or takes one
transport step. `.Pending` leaves the next event available to any read view.

```blood
match reader.poll_batch_event(5)? {
    .Pending => (),
    .Ready(.Heartbeat(tail)) => std.sys.Stdio.eprintln("Tail ${tail.seq_num}"),
    .Ready(.Batch(batch)) => std.sys.Stdio.eprintln("Read ${batch.records.len()} records"),
    .Done => std.sys.Stdio.eprintln("Read complete"),
}
```

The argument is a socket polling interval in milliseconds. Connecting and
writing can take longer, so keep network work off the UI thread. On a scoped
producer, `writer.try_wait(ticket)?` returns the settled acknowledgment or
`.None` while the worker is still sending. On a manual producer or append session, call
`drive()` to make progress between checks.

### Cancel a wait

Pass a borrowed `std.tasks.CancelSource` to interrupt one pending wait.
For example, a worker can read until a window closes while another task
calls `stop.cancel()`. The same reader can continue with a fresh signal or
no signal.

```blood
let stop = std.tasks.CancelSource.new()
defer std.tasks.CancelSource.close(move stop)
scope {
    let timer = fork {
        std.sys.Clock.sleep(std.time.millis(100))
        stop.cancel()
    }
    defer std.tasks.Task.join_ok(move timer)
    let result = try reader.next_record(.Follow, .Some(stop))
    if result is .Err(error) && !(error is .AbortedError { .. }) { fail error.clone() }
    if result is .Ok(.Some(record)) { std.sys.Stdio.eprintln("Read ${record.position.seq_num}") }
}
```

The signal is an optional last argument on all live read methods that
retrieve records or events, and on `submit`, `wait`, `flush` and `close`
for manual and scoped writers. Canceling the wait for a flush or close
leaves the flush or close in progress. A settled ticket still returns its
original result. Canceling the signal never aborts the session.

Manual sessions observe signals between transport steps. A connect or
write can take longer than a read poll. Canceling the entire Blood task
during manual socket I/O can interrupt the underlying HTTP/2 connection.
Use a separate signal to keep that connection alive. A unary call observes
task cancellation before sending, between body reads and during backoff.
A canceled append may already have taken effect.

For lower-level control use `drive()` and the underlying state machine.
Finish a manual pull and collect its item before switching views. See the
[streaming example](examples/streaming.blood) for a runnable program.

## Tests and conformance

The conformance tests use the pinned
[s2-specs](https://github.com/s2-streamstore/s2-specs) submodule. From the SDK
checkout, run:

```sh
git submodule update --init
blood pkg fetch
blood test
blood check
blood lint
```

`blood lint` checks the SDK and examples. The lint config disables
`unwired_export` because the examples only call part of the public SDK API.

To test against a different spec checkout, set `S2_SPECS_DIR` to its root:

```sh
S2_SPECS_DIR=/path/to/s2-specs BLOOD_NO_VERDICT_CACHE=1 blood test
```

The shared vectors cover endpoints, names, keys, numbers, dates, records, errors,
retry-after, `s2s` framing, acknowledgments, batching, and append/read session
state. Additional tests exercise protobuf round trips, unary requests with an
HTTP stub, and append/read sessions over loopback HTTP/2.

Run `python3 tools/conformance.py` for an uncached audit, or add `--json` for
machine-readable output. It prints the pinned and tested spec commits, counts
distinct cases, verifies both batcher modes, and identifies each type-system
skip. Set `S2_SPECS_DIR` to compare a draft checkout. The report says whether
the optional Lite integration ran.

The command fails on broken tests, missing suites, inconsistent totals,
or unexplained skips. A successful audit still lists known implementation
gaps and rule IDs without tagged evidence. Tags indicate tests to inspect,
and do not establish full conformance.

## Run the examples against S2 Lite

Start Lite and set the [standard S2 environment variables](#quick-start-with-s2-lite).
From the SDK checkout, run:

```sh
blood pkg fetch
blood run examples.quickstart.main
blood run examples.streaming.main
BLOOD_NO_VERDICT_CACHE=1 blood test --show-output
```

The [unary example](examples/quickstart.blood) appends a record and reads it
back by sequence number. The [streaming example](examples/streaming.blood)
flushes a producer, checks the acknowledgments, and reads both records through
an HTTP/2 session until it catches up. Each example creates and deletes a
temporary basin and stream. Both use `S2Client.from_env()`.

The live test creates and deletes a temporary basin and stream. It covers
management, unary appends and reads, and HTTP/2 append, producer, and read
sessions. It runs when `S2_ACCOUNT_ENDPOINT` is set and `S2_ACCESS_TOKEN` is
`ignored`, the placeholder Lite prints at startup.

## Known limitations

- Blood 0.0.19 is pre-alpha; its TLS and cryptography are unaudited. Do not use
  this transport in production.
- `with_producer` and `with_append_session` each start a parked task on
  scope entry. The first request
  opens when a batch is ready. A blocked connection attempt can delay scope exit.
  If the task pool runs the fork inline at startup, the scope fails before
  calling your code. A queued worker that first runs during scope exit drains
  accepted records on the joining thread.
- The HTTP provider owns the unary connection pool. Streaming opens an
  HTTP/2 connection per attempt.
- Use a provider that returns response headers before reading the body,
  such as `http.Client.Live` or `http.Client.Reactor`. A buffering provider
  like `http.ClientFetch` can lose the HTTP status on a body timeout.
- `client.close()` sets a shared shutdown flag. It rejects new operations but
  does not immediately interrupt blocked unary I/O or settle undriven sessions.
- Use a unary HTTP layer that does not follow redirects, such as the one in the
  example. The SDK cannot override redirect handling inside a supplied layer.

## Feedback and contributions

[Report a bug or request a feature](https://github.com/s2-streamstore/s2-sdk-blood/issues),
join [Discord](https://discord.gg/vTCs7kMkAf), or email [hi@s2.dev](mailto:hi@s2.dev).
See [Contributing](CONTRIBUTING.md) for development and release instructions.

## License

[MIT](LICENSE)
