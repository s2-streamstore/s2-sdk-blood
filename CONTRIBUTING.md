# Contributing to the Blood SDK

If you need a fix or feature for your own use, contributions are welcome.
For larger changes, [open an issue](https://github.com/s2-streamstore/s2-sdk-blood/issues)
or ask in [Discord](https://discord.gg/vTCs7kMkAf) first. If you want to work
on an existing issue, comment there to coordinate.

## Development

Use Blood 0.0.19. Follow the [setup and test instructions](README.md#tests-and-conformance)
and [run the examples against S2 Lite](README.md#run-the-examples-against-s2-lite).
The installable package lives in `sdk/`. Keep the examples runnable as consumers
of its public API.

Check the pinned `s2-specs/sdk/spec.md` before changing SDK behavior. Tag tests
with the rule IDs they cover, for example `// spec: r1 R10c, T10`. Propose
shared changes in [s2-specs](https://github.com/s2-streamstore/s2-specs)
and update the submodule once they land.

Use a conventional commit title such as `fix(read): reset exhausted requests`.
Explain why you need the change and how you tested it. Review and test any
AI-generated changes before submitting. Document user-facing changes in
[the changelog](CHANGELOG.md) and include upgrade steps for breaking changes.

## Cutting a release

Update the version in `sdk/package.blood`, the `s2.VERSION` constant in
`sdk/lib.blood`, and the matching `vX.Y.Z` tag in `starter/package.blood`
together. Move the unreleased changelog entries under the new version.
Once the change passes CI and lands on
`main`, tag the tested commit and push the tag (for example,
`git tag vX.Y.Z <commit>` and `git push origin vX.Y.Z`).

CI checks that the tag matches the package version and runs the starter
against S2 Lite using the public Git tag. After the checks pass, GitHub
publishes the release with generated notes and the tested starter archive.
