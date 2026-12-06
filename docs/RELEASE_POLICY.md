# Cross-language release policy

DProvenanceKit Swift and DProvenanceKitPython are language-specific SDKs for one product. Starting with the coordinated 0.9.2 release, both SDKs use the same product release version.

## What a shared version means

- The version identifies the coordinated DProvenanceKit product release.
- Each SDK retains its own package artifact, API surface, dependency requirements, platform support, and release validation.
- A shared version does not promise feature parity, source compatibility across languages, or that a capability available in one SDK exists in the other.
- The capability matrices in the Swift and Python READMEs are authoritative for language-specific support.

## Release coordination

1. Prepare both release candidates against the same product version.
2. Require each repository's full CI and release-specific checks to pass independently.
3. Publish each SDK through its own release process: Swift GitHub Release and Python GitHub Release/PyPI Trusted Publishing.
4. Announce a coordinated release only after both publication paths are confirmed.

If one language's validation or publication fails, report the other SDK's status accurately and do not describe the product release as complete. Never reuse or rewrite an existing release tag or published package version.

## 0.9.2 status

The coordinated 0.9.2 release has been published: [Python v0.9.2](https://github.com/Therealdk8890/DProvenanceKitPython/releases/tag/v0.9.2)
and [Swift 0.9.2](https://github.com/Therealdk8890/DProvenanceKit/releases/tag/0.9.2).
The Python [publish workflow](https://github.com/Therealdk8890/DProvenanceKitPython/actions/runs/42661357851)
completed successfully, including PyPI publication.

## 0.10.0 status

The coordinated **0.10.0** release is published for both SDKs:
[Python v0.10.0](https://github.com/Therealdk8890/DProvenanceKitPython/releases/tag/v0.10.0),
[PyPI](https://pypi.org/project/dprovenancekit/0.10.0/) and
[Swift 0.10.0](https://github.com/Therealdk8890/DProvenanceKit/releases/tag/0.10.0).
The [Python Trusted Publishing workflow](https://github.com/Therealdk8890/DProvenanceKitPython/actions/runs/43797953686)
succeeded, a fresh PyPI install passed both offline demos, and both tags resolve to
the validated merge commits. See [the publication record](RELEASE_0.10.0.md).

## 0.11.0 status

Python **0.11.0** was published to [PyPI](https://pypi.org/project/dprovenancekit/0.11.0/) on 2026-11-25. The [Python GitHub Release](https://github.com/Therealdk8890/DProvenanceKitPython/releases/tag/v0.11.0) tag resolves to the source commit in PyPI's publishing provenance. The [Swift GitHub Release](https://github.com/Therealdk8890/DProvenanceKit/releases/tag/0.11.0) was published on 2026-11-22 and its tag resolves to a separate Swift commit. See the [0.11.0 publication record](RELEASE_0.11.0.md) for the evidence and remaining qualification checks.
