# S2 SDK for Blood

A Blood 0.0.19 library for [S2](https://s2.dev/), exposed under the `s2` namespace.
`S2Client`, `S2Basin`, and `S2Stream` provide unary tail checks, appends, and
reads, plus management APIs for basins, streams, access tokens, network policies,
and metrics. The package also provides `AppendSession`, `Producer`,
`ReadSession`, `Batcher`, and `BatchAccumulator`, with live `s2s` streaming over
HTTP/2 and codecs for the `s2.v1` protobuf messages.

## Quick start with S2 Lite

Install [Blood 0.0.19](https://github.com/anomalyco/blood/releases/tag/v0.0.19)
and [start S2 Lite](#run-the-examples-against-s2-lite). From a new directory,
download the starter from the [latest release](https://github.com/s2-streamstore/s2-sdk-blood/releases/latest).

```sh
curl -fsSLO https://github.com/s2-streamstore/s2-sdk-blood/releases/latest/download/hello-s2.tar.gz
tar -xzf hello-s2.tar.gz
blood pkg fetch
S2_LITE_URL=http://127.0.0.1:18081 blood run
```

Expect `Read hello at sequence number 0`. The app creates and deletes its own
basin and stream. Edit `quickstart.blood` and run it again. To try the SDK from
a checkout, [run the examples directly](#run-the-examples-against-s2-lite).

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

## Run the examples against S2 Lite

Build and start the server from an [S2 checkout](https://github.com/s2-streamstore/s2):

```sh
cargo build --locked -p s2-lite
target/debug/server --bind-address 127.0.0.1 --port 18081 --no-dashboard
```

Then, from the SDK checkout, run:

```sh
blood pkg fetch
export S2_LITE_URL=http://127.0.0.1:18081
blood run examples.quickstart.main
blood run examples.streaming.main
BLOOD_NO_VERDICT_CACHE=1 blood test --show-output
```

The [unary example](examples/quickstart.blood) appends a record and reads it
back by sequence number. The [streaming example](examples/streaming.blood)
flushes a producer, checks the acknowledgments, and reads both records through
an HTTP/2 session until it catches up. Each example creates and deletes a
temporary basin and stream. Neither needs an S2 access token.

The live test creates and deletes a temporary basin and stream. It covers
management, unary appends and reads, and HTTP/2 append, producer, and read
sessions. Without `S2_LITE_URL`, it does not open a connection.

## Cutting a release

Update the version in `sdk/package.blood` and the matching `vX.Y.Z` tag in
`starter/package.blood` together. Once the change passes CI and lands on
`main`, tag the tested commit and push the tag (for example,
`git tag v0.1.0 <commit>` and `git push origin v0.1.0`).

CI checks that the tag matches the package version and runs the starter
against S2 Lite using the public Git tag. After the checks pass, GitHub
publishes the release with generated notes and the tested starter archive.

## Known limitations

- Blood 0.0.19 is pre-alpha; its TLS and cryptography are unaudited. Do not use
  this transport in production.
- Streaming opens an HTTP/2 connection per attempt rather than using a
  client-owned pool.
- `client.close()` sets a shared shutdown flag. It rejects new operations but
  does not immediately interrupt blocked unary I/O or settle undriven sessions.
- Use a unary HTTP layer that does not follow redirects, such as the one in the
  example. The SDK cannot override redirect handling inside a supplied layer.
