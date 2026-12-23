# S2 SDK for Blood

A Blood 0.0.19 library for [S2](https://s2.dev/), exposed under the `s2` namespace.
`S2Client`, `S2Basin`, and `S2Stream` provide unary tail checks, appends, and
reads, plus management APIs for basins, streams, access tokens, network policies,
and metrics. The package also provides `AppendSession`, `Producer`,
`ReadSession`, `Batcher`, and `BatchAccumulator`, with live `s2s` streaming over
HTTP/2 and codecs for the `s2.v1` protobuf messages.

## Quick start

Set `S2_ACCESS_TOKEN` in the environment. For a custom service, set both
`S2_ACCOUNT_ENDPOINT` and `S2_BASIN_ENDPOINT`; otherwise the SDK uses the
default S2 endpoints. Replace the basin and stream names below with existing
resources. The example appends one record, reads from its sequence number,
then reads the same record through an HTTP/2 session.

```blood
fn main() fails { s2.errors.S2Error } {
    provide { std.sys.Host, http.DnsLookup, http.ClientFetch(http.ClientFetchConfig.default()) } {
        let client = s2.S2Client.from_env()?
        defer {
            client.close()
            s2.S2Client.release(move client)
        }
        let basin = client.basin("my-basin")?
        defer s2.S2Basin.release(move basin)
        let stream = basin.stream("events")?
        defer s2.S2Stream.release(move stream)

        let record = s2.records.AppendRecord.new(b"hello".to_vec(), [], .None)?
        let batch = s2.records.AppendBatch.new([move record], .None, .None)?
        let ack = stream.append(batch)?
        let start = ack.start ?? fail s2.errors.validation("example", "missing append start")
        let query = s2.read_session.Query {
            start: s2.numbers.ReadStart { position: .SeqNum(start.seq_num) },
            stop: s2.numbers.ReadStop { count: .Some(1) },
        }
        let _ = stream.read(query)?

        let live = stream.read_session(query)?
        defer s2.LiveReadSession.release(move live)
        if live.session.start_pull(s2.read_session.Pull {}) {
            loop {
                live.drive()
                if live.session.take_item() is .Some(item) {
                    if item is .Error(error) { fail error.clone() }
                    break
                }
            }
        }
    }
}
```

Live sessions are caller-driven: call `drive()` to advance network I/O and
inspect the wrapped state machine for records or acknowledgments. Release the
session handle when finished.

For append sessions and producers, call `take_outcome(ticket)` to collect
and release a settled ticket. It returns `None` while the ticket is pending
or after it has been collected. Use `outcome(ticket)` for a non-consuming peek,
or `take_submission(ticket)` to collect a canceled or rejected submission.

## Tests and conformance

The conformance tests read fixtures from
[s2-specs](https://github.com/s2-streamstore/s2-specs). Clone it alongside
this repository and run the checks from the SDK checkout:

```sh
git clone https://github.com/s2-streamstore/s2-specs.git ../s2-specs
blood test
blood check
blood lint
```

If your checkout is elsewhere, set `S2_SPECS_DIR` to its root:

```sh
S2_SPECS_DIR=/path/to/s2-specs BLOOD_NO_VERDICT_CACHE=1 blood test
```

The shared vectors cover endpoints, names, keys, numbers, dates, records, errors,
retry-after, `s2s` framing, acknowledgments, batching, and append/read session
state. Additional tests exercise protobuf round trips, unary requests with an
HTTP stub, and append/read sessions over loopback HTTP/2.

To exercise the SDK against a local S2 Lite server, build and run it from the
S2 checkout:

```sh
cargo build --locked -p s2-lite
target/debug/server --bind-address 127.0.0.1 --port 18081 --no-dashboard
```

Then, from the SDK checkout, run:

```sh
BLOOD_NO_VERDICT_CACHE=1 S2_LITE_URL=http://127.0.0.1:18081 blood test --show-output
```

The live test creates and deletes a temporary basin and stream. It covers
management, unary appends and reads, and HTTP/2 append, producer, and read
sessions. Without `S2_LITE_URL`, it does not open a connection.

## Known limitations

- Blood 0.0.19 is pre-alpha; its TLS and cryptography are unaudited. Do not use
  this transport in production.
- Streaming opens an HTTP/2 connection per attempt rather than using a
  client-owned pool.
- `client.close()` sets a shared shutdown flag. It rejects new operations but
  does not immediately interrupt blocked unary I/O or settle undriven sessions.
- Use a unary HTTP layer that does not follow redirects, such as the one in the
  example. The SDK cannot override redirect handling inside a supplied layer.
