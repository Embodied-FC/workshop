# Workshop trust model

A Workshop listing links to public contributor content. A commit SHA pins the Git content; a GHCR digest pins a container image. Neither establishes trust in the content. Before running an asset, review its source and verify any downloaded file's SHA-256 and size. Listings with `NOASSERTION` do not convey usage or redistribution rights.

The catalog PR check runs from the target branch with read-only repository permission and without persisting credentials. It checks that the PR changes only index files, then reads those files as regular Git data blobs. It never checks out the PR branch, runs commands from the contribution, clones an asset repository, downloads release binaries, or pulls strategy containers. Submission metadata, descriptions and optional images are fetched only from `raw.githubusercontent.com` at the validated commit SHA. Requests disallow redirects; the validator limits file sizes and checks image signatures.

After a merge or a manual refresh on `main`, a read-only job generates the catalog from `main`. A separate job checks the artifact's checksum, stages only `catalog.json` and performs a regular fast-forward push. It does not execute catalog or asset code. Repository settings must allow that workflow to write `main` for automatic publication.

The check enforces the index and catalog format. Human review is still needed for authorship, license, asset behavior, file contents and compatibility. Present contributor descriptions as text, and verify binary attachments and team images separately before use. Report an incorrect or unsafe listing through the Workshop maintainers. Use a private channel for a report that contains sensitive details.
