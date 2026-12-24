# Contributing

Contributions are welcome when you need a fix or feature for your own use. For larger changes, [open an issue](https://github.com/s2-streamstore/s2-sdk-blood/issues) or ask in [Discord](https://discord.gg/vTCs7kMkAf) first. If you plan to pick up an existing issue, comment there to coordinate.

## Development

Use Blood 0.0.19. See the README for [running tests](README.md#tests) and [running examples against S2 Lite](README.md#examples).

The installable package lives in `sdk/`, and `examples/` consumes its public API (`blood lint` disables `unwired_export` because the examples don't call every public function). Keep the examples working as standalone consumers.

Before changing SDK behavior, check `s2-specs/sdk/spec.md`. Propose cross-SDK spec changes in [s2-specs](https://github.com/s2-streamstore/s2-specs) and update the submodule once they merge. Tag tests with the spec rule IDs they cover (for example, `// spec: r1 R10c, T10`).

### Conformance report

Run `python3 tools/conformance.py` to check vector counts, documented skips, and untagged rules against the pinned spec. It checks `// spec: r1` comments in `sdk/*_tests.blood` and the rule IDs of executed vectors (excluding `lite_tests.blood` unless S2 Lite tests ran). Keep `GAPS` and `EXCLUDED` in `tools/conformance.py` up to date with the implementation.

To test the script itself:

```sh
python3 -B -m unittest discover -s tools
```

Python is only needed for this audit script.

### Pull requests

- Use conventional commit titles (for example, `fix(read): reset exhausted requests`).
- Explain why the change is needed and how you tested it.
- Review and test any AI-generated code before opening a PR.
- Add user-facing changes to [CHANGELOG.md](CHANGELOG.md), with upgrade steps for breaking changes.

## Cutting a release

1. Update the version in `sdk/package.blood`, `s2.VERSION` in `sdk/lib.blood`, and the `vX.Y.Z` tag in `starter/package.blood` together.
2. Move entries from `Unreleased` under the new version in [CHANGELOG.md](CHANGELOG.md).
3. After the PR passes CI and merges to `main`, tag the commit and push it:

   ```sh
   git tag vX.Y.Z <commit>
   git push origin vX.Y.Z
   ```

CI verifies that the tag matches the package version, tests the starter project against S2 Lite using the public tag, and publishes the GitHub release with the starter archive.
