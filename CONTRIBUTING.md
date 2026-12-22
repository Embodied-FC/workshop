# Add an asset to EFC Workshop

1. In your public GitHub repository, add `.efc/workshop/<id>/asset.json` and `.efc/workshop/<id>/README.md`. Put each asset in its own folder; one source repository can list multiple assets under different IDs.
2. Push that commit to your repository. Fork Workshop and create or update `entries/<id>.json` with exactly `id`, `repository` (`https://github.com/OWNER/REPOSITORY`), and `revision` (the full 40-character lowercase commit SHA).
3. Commit the entry and open a pull request. For a local preview, run `python3 scripts/workshop_catalog.py` in the Workshop checkout. Leave the resulting `catalog.json` out of your PR; Workshop rebuilds it after merge. Reviewers check relevance, authorship, provenance and license.

Example author manifest (replace the sample metadata with your own):

```json
{
  "id": "passing-drill",
  "name": "Passing Drill",
  "version": "1.0.0",
  "author": "Your team",
  "description": "A compact scenario for practicing two-player passes.",
  "path": "scenarios/passing.json",
  "kind": "scenario",
  "tags": ["passing", "training"],
  "license": "MIT",
  "cover": "cover.png",
  "gallery": ["start.webp", "finish.jpg"]
}
```

| Field | Contract |
| --- | --- |
| `id` | Lowercase letters, digits, and hyphens; 1–64 characters with a letter or digit at each end. Use the same ID in both repositories. |
| `name`, `author`, `description` | Plain text; up to 100, 100, and 400 characters. |
| `version` | Semantic version, e.g. `1.0.0` or `1.2.0-rc.1`. Can version the listing itself if the source does not publish releases; clarify this in `README.md`. |
| `README.md` | UTF-8 description, up to 6,000 characters and 24 KiB. Clients receive it in `details` as text. Describe setup, supported EFC tools and the expected result. |
| `path` | Repository-relative file or directory, or `.` for the root. Segments accept ASCII letters, digits, `_`, `.`, and `-`; traversal and `.git` segments are invalid. |
| `kind` | `project`, `team`, `tactic`, `skill`, `motion`, `model`, `scenario`, `stadium`, `robot`, `replay`, `dataset`, `tool`, or `other`. |
| `tags` | Up to 12 distinct lowercase slugs (up to 32 characters each). |
| `license` | State the source license (prefer an SPDX expression), or use `NOASSERTION` when it is not declared. |
| `cover`, `gallery` | Optional. Filenames in the same folder as `asset.json`: `.png`, `.jpg`, `.jpeg`, or `.webp`, up to 2 MiB each. Gallery allows up to five names. Clients receive URLs at the pinned commit. |

An optional `download` object contains `url`, `sha256`, and `size` in bytes. Use a GitHub Release attachment in the same repository, e.g. `https://github.com/OWNER/REPOSITORY/releases/download/v1.0.0/model.onnx`. The tag and filename cannot start with a dot. Record the 64-character lowercase SHA-256 of the published bytes and the exact positive byte count. Upload the artifact to your own release; do not commit binaries here. Workshop records this metadata; it does not fetch the attachment during validation.

Contributors should keep their PR to `entries/<id>.json`. Submit catalog tooling or workflow changes in a separate PR for maintainer review.

## Team strategy images

An optional `image` is only for a `team` asset's Arena Quick Game strategy. Build the strategy from a source commit and pin the resulting GHCR image by digest (`ghcr.io/OWNER/IMAGE@sha256:<64 lowercase hex characters>`). In a later commit, record this reference as `image` and the commit used to build it as `imageRevision` (40 lowercase hex characters). The entry's `revision` pins that later commit with the manifest.

Set the image labels `org.opencontainers.image.source` to the canonical `repository`, `org.opencontainers.image.revision` to `imageRevision` and `org.embodied-fc.arena.pilot-protocol` to `1`. The strategy uses the Arena Pilot stdio JSON protocol. This does not qualify the image for League or real hardware. The catalog validator checks the reference format; it does not fetch or run the image.

## Playable opponents

See the [Quick Game policy protocol and sample](docs/quick-game-pilot.md). This is optional. A source-only asset is discoverable without a container image.
