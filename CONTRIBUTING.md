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
  "nodes": "studio/passing_nodes.py",
  "tags": ["passing", "training"],
  "license": "MIT",
  "cover": "cover.png",
  "gallery": ["start.webp", "finish.jpg", "replay.mp4"]
}
```

| Field | Contract |
| --- | --- |
| `id` | Lowercase letters, digits, and hyphens; 1–64 characters with a letter or digit at each end. Use the same ID in both repositories. |
| `name`, `author`, `description` | Plain text; up to 100, 100, and 400 characters. |
| `version` | Semantic version, e.g. `1.0.0` or `1.2.0-rc.1`. Can version the listing itself if the source does not publish releases; clarify this in `README.md`. |
| `README.md` | UTF-8 Markdown, up to 6,000 characters and 24 KiB. Clients receive the Markdown source in `details`. Use headings, lists, tables and code to describe setup, supported EFC tools and the expected result. Links may use HTTPS or relative paths within the repository. Markdown images may reference same-folder images declared in `cover` or `gallery`. Videos play through `gallery`; raw HTML and external embeds are unsupported. |
| `path` | Repository-relative file or directory, or `.` for the root. Segments accept ASCII letters, digits, `_`, `.`, and `-`; traversal and `.git` segments are invalid. |
| `kind` | `project`, `team`, `tactic`, `skill`, `motion`, `model`, `scenario`, `stadium`, `robot`, `replay`, `dataset`, `tool`, or `other`. |
| `nodes` | Optional for any `kind`. One repository-relative `.py` file at the pinned commit with one or more Studio SDK `@efc.node` or `@efc.task` declarations. Uses the path-segment rules of `path`, up to 300 characters, with a nonempty basename before lowercase `.py`. The file must be nonempty UTF-8 text, up to 512 KiB. The catalog keeps the path as written. |
| `tags` | Up to 12 distinct lowercase slugs (up to 32 characters each). |
| `license` | State the source license (prefer an SPDX expression), or use `NOASSERTION` when it is not declared. |
| `cover` | Optional image filename in the same folder as `asset.json`: `.png`, `.jpg`, `.jpeg`, `.webp`, or `.gif`, up to 2 MiB. WebP and GIF may be animated. |
| `gallery` | Optional array of up to five distinct filenames in the same folder as `asset.json`, in display order. Supports the same images as `cover` (up to 2 MiB each), plus up to two `.mp4` or `.webm` videos (up to 12 MiB each). |

Use spaces for indentation in the README, including code blocks. Tab characters are not accepted by the catalog or Studio.

Media names start with an ASCII letter or digit, followed by up to 95 ASCII letters, digits, underscores, periods or hyphens before the lowercase extension. Commit the files alongside `asset.json`. The catalog publishes their URLs at the pinned commit. External media URLs and embeds are unsupported.

The first gallery item opens in the viewer. To lead with a video, list it first and provide a still `cover` as its poster. Prefer H.264 MP4 or VP9 WebM and check playback in a browser before submitting. The catalog checks container signatures, not codecs.

An optional `download` object contains `url`, `sha256`, and `size` in bytes. Use a GitHub Release attachment in the same repository, e.g. `https://github.com/OWNER/REPOSITORY/releases/download/v1.0.0/model.onnx`. The tag and filename cannot start with a dot. Record the 64-character lowercase SHA-256 of the published bytes and the exact positive byte count. Upload the artifact to your own release; do not commit binaries here. Workshop records this metadata; it does not fetch the attachment during validation.

Contributors should keep their PR to `entries/<id>.json`. Submit catalog tooling or workflow changes in a separate PR for maintainer review.

## Studio SDK nodes

Studio builds with Workshop node support install the module declared in `nodes` into the project's `node/workshop_<id>.py` (hyphens become underscores). Without `nodes`, Studio provides `workshop_<id>_path() -> str`, returning the local Git file or folder at `path`. The installed source lives under `.efc/assets/<id>/source/` and moves with the project. Studio does not download release attachments, pull images or install Python dependencies.

Keep the module focused on declaring nodes and tasks. Prefix exported functions with the asset name to avoid conflicts with SDK and project nodes. Use absolute imports for dependencies installed in the player's Python environment. Accept asset paths explicitly when needed; don't rely on the repository's working directory or on resources next to the module. Include required license notices with the module and document dependencies in the asset README. The catalog reads the module as text and leaves SDK discovery and use to Studio.

## Team strategy images

An optional `image` is only for a `team` asset's Arena Quick Game strategy. Build the strategy from a source commit and pin the resulting GHCR image by digest (`ghcr.io/OWNER/IMAGE@sha256:<64 lowercase hex characters>`). In a later commit, record this reference as `image` and the commit used to build it as `imageRevision` (40 lowercase hex characters). The entry's `revision` pins that later commit with the manifest.

Set the image labels `org.opencontainers.image.source` to the canonical `repository`, `org.opencontainers.image.revision` to `imageRevision` and `org.embodied-fc.arena.pilot-protocol` to `1`. The strategy uses the Arena Pilot stdio JSON protocol. This does not qualify the image for League or real hardware. The catalog validator checks the reference format; it does not fetch or run the image.

## Playable opponents

See the [Quick Game policy protocol and sample](docs/quick-game-pilot.md). This is optional. A source-only asset is discoverable without a container image.
