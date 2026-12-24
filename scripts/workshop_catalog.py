"""Validate Workshop entries and build or check the public catalog."""

import argparse
import json
import re
import subprocess
import sys
import unicodedata
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
MAX_ENTRY_BYTES = 24 * 1024
MAX_CATALOG_BYTES = 16 * 1024 * 1024
MAX_ENTRIES = 1000
MAX_NODES_BYTES = 512 * 1024
MAX_IMAGE_BYTES = 2 * 1024 * 1024
MAX_VIDEO_BYTES = 12 * 1024 * 1024
MAX_GALLERY_ITEMS = 5
MAX_GALLERY_VIDEOS = 2
SLUG = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?")
ENTRY = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?\.json")
REPOSITORY = re.compile(
    r"https://github\.com/[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9_.-]{1,100}"
)
SHA = re.compile(r"[a-f0-9]{40}")
SHA256 = re.compile(r"[a-f0-9]{64}")
PATH_PART = re.compile(r"[A-Za-z0-9_.-]+")
RELEASE_PART = re.compile(r"[A-Za-z0-9_.+~-]+")
MEDIA_FILENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}\.(png|jpe?g|webp|gif|mp4|webm)")
VIDEO_EXTENSIONS = {"mp4", "webm"}
SEMVER = re.compile(
    r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)
IMAGE_PART = r"[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*"
IMAGE = re.compile(rf"ghcr\.io/{IMAGE_PART}(?:/{IMAGE_PART})+@sha256:[a-f0-9]{{64}}")
KINDS = {"project", "team", "tactic", "skill", "motion", "model", "scenario",
         "stadium", "robot", "replay", "dataset", "tool", "other"}
INDEX_FIELDS = {"id", "repository", "revision"}
MANIFEST_FIELDS = {"id", "name", "version", "author", "description", "path", "kind", "tags", "license"}
FIELDS = ("id", "name", "version", "author", "description", "details", "repository",
          "revision", "path", "kind", "tags", "license")
OPTIONAL = ("download", "image", "imageRevision", "cover", "gallery", "nodes")


class CatalogError(ValueError):
    pass


def members(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise CatalogError(f"duplicate field {key!r}")
        result[key] = value
    return result


def invalid_constant(value):
    raise CatalogError(f"invalid JSON constant {value!r}")


def parse_record(content, fields, optional=()):
    record = json.loads(content.decode("utf-8"), object_pairs_hook=members,
                        parse_constant=invalid_constant)
    if not isinstance(record, dict):
        raise CatalogError("expected a JSON object")
    missing = fields - record.keys()
    extra = record.keys() - fields - set(optional)
    if missing or extra:
        raise CatalogError(f"missing fields: {sorted(missing)!r}; unexpected fields: {sorted(extra)!r}")
    return record


def text(record, key, limit, *, multiline=False):
    value = record[key]
    if (not isinstance(value, str) or not 1 <= len(value) <= limit or value != value.strip()
            or any(unicodedata.category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"}
                   and not (multiline and c == "\n") for c in value)):
        raise CatalogError(f"{key} must be plain text (1–{limit} characters)")
    return value


def download_metadata(record, repository):
    download = record["download"]
    fields = ("url", "sha256", "size")
    if not isinstance(download, dict) or download.keys() != set(fields):
        raise CatalogError("download must have url, sha256 and size")
    url = text(download, "url", 512)
    prefix = repository + "/releases/download/"
    parts = url[len(prefix):].split("/")
    if not url.startswith(prefix) or len(parts) != 2 or any(
        part.startswith(".") or not RELEASE_PART.fullmatch(part) for part in parts
    ):
        raise CatalogError("download.url must be a release attachment of the entry repository")
    matches(download, "sha256", SHA256, 64, "download.sha256 must be 64 lowercase hex characters")
    size = download["size"]
    if type(size) is not int or not 0 < size <= 2**53 - 1:
        raise CatalogError("download.size must be a positive safe integer byte count")
    return {key: download[key] for key in fields}


def matches(record, key, pattern, limit, message):
    value = text(record, key, limit)
    if not pattern.fullmatch(value):
        raise CatalogError(message)
    return value


def safe_relative_path(value):
    return all(part.lower() not in {".", "..", ".git"} and PATH_PART.fullmatch(part)
               for part in value.split("/"))


def parse_index(filename, content):
    try:
        record = parse_record(content, INDEX_FIELDS)
        if matches(record, "id", SLUG, 64, "id must be a lowercase slug") != filename[:-5]:
            raise CatalogError("id must match the entry filename")
        repository = matches(record, "repository", REPOSITORY, 160,
                             "repository must be https://github.com/OWNER/REPOSITORY")
        repo_name = repository.rsplit("/", 1)[1]
        if repo_name in {".", ".."} or repo_name.lower().endswith(".git"):
            raise CatalogError("repository must have a repository name without a .git suffix")
        matches(record, "revision", SHA, 40, "revision must be a 40-character lowercase commit SHA")
    except (ValueError, RecursionError) as exc:
        raise CatalogError(f"entries/{filename}: {exc}") from exc
    return record


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def is_mp4(content):
    # Check the major and compatible brands, skipping the four-byte minor version.
    # Some AVC encoders write M4V / isom / iso2 / avc1 without an mp41/mp42 brand.
    size = int.from_bytes(content[:4], "big")
    if not 16 <= size <= min(512, len(content)) or size % 4 or content[4:8] != b"ftyp":
        return False
    brands = [content[8:12], *(content[i:i + 4] for i in range(16, size, 4))]
    return any(brand.startswith(b"mp4") or brand in {b"M4V ", b"avc1"} for brand in brands)


def ebml_vint(data, start, *, size=False):
    width = 9 - data[start].bit_length() if start < len(data) else 9
    if width > (8 if size else 4) or start + width > len(data):
        raise ValueError("invalid EBML header")
    value = int.from_bytes(data[start:start + width], "big")
    if size:
        mask = (1 << (7 * width)) - 1
        value &= mask
        if value == mask:
            raise ValueError("unknown EBML element size")
    return value, start + width


def is_webm(content):
    # Check DocType in the bounded EBML header to distinguish WebM from other EBML files.
    if not content.startswith(b"\x1a\x45\xdf\xa3"):
        return False
    header = content[:512]
    try:
        size, start = ebml_vint(header, 4, size=True)
        end = start + size
        if end > len(header):
            return False
        header = header[:end]
        while start < end:
            element, start = ebml_vint(header, start)
            size, start = ebml_vint(header, start, size=True)
            if start + size > end:
                return False
            if element == 0x4282:
                return header[start:start + size].rstrip(b"\0") == b"webm"
            start += size
    except ValueError:
        return False
    return False


class AuthorSource:
    def __init__(self, index, fixtures):
        owner, repo = index["repository"].removeprefix("https://github.com/").split("/")
        self.path = Path(owner, repo, index["revision"])
        self.folder = f".efc/workshop/{index['id']}"
        self.fixtures = fixtures

    def url(self, path):
        return f"https://raw.githubusercontent.com/{self.path.as_posix()}/{path}"

    def read(self, filename, limit, *, repository_root=False):
        path = filename if repository_root else f"{self.folder}/{filename}"
        if self.fixtures is not None:
            return read_local(self.fixtures / self.path / path, limit)
        request = urllib.request.Request(self.url(path), headers={"User-Agent": "EFC-Workshop-Catalog"})
        try:
            with urllib.request.build_opener(NoRedirect()).open(request, timeout=15) as response:
                content = response.read(limit + 1)
        except urllib.error.HTTPError as exc:
            raise CatalogError(f"cannot fetch {filename!r}: HTTP {exc.code}") from exc
        except OSError as exc:
            raise CatalogError(f"cannot fetch {filename!r}: {exc}") from exc
        if len(content) > limit:
            raise CatalogError(f"{filename!r} exceeds {limit} bytes")
        return content

    def media_url(self, filename, *, cover=False):
        match = MEDIA_FILENAME.fullmatch(filename) if isinstance(filename, str) else None
        if not match:
            raise CatalogError("media must use same-folder PNG, JPEG, WebP, GIF, MP4 or WebM filenames")
        suffix = match[1]
        video = suffix in VIDEO_EXTENSIONS
        if cover and video:
            raise CatalogError("cover must be an image (PNG, JPEG, WebP or GIF)")
        content = self.read(filename, MAX_VIDEO_BYTES if video else MAX_IMAGE_BYTES)
        if suffix == "png":
            matches_type = content.startswith(b"\x89PNG\r\n\x1a\n")
        elif suffix in {"jpg", "jpeg"}:
            matches_type = content.startswith(b"\xff\xd8\xff")
        elif suffix == "webp":
            matches_type = content.startswith(b"RIFF") and content[8:12] == b"WEBP"
        elif suffix == "gif":
            matches_type = content.startswith((b"GIF87a", b"GIF89a"))
        elif suffix == "mp4":
            matches_type = is_mp4(content)
        else:
            matches_type = is_webm(content)
        if not matches_type:
            kind = "video" if video else "image"
            raise CatalogError(f"{filename!r} does not match its {kind} format")
        return self.url(f"{self.folder}/{filename}")


def materialize(index, fixtures):
    source = AuthorSource(index, fixtures)
    try:
        record = parse_record(source.read("asset.json", MAX_ENTRY_BYTES), MANIFEST_FIELDS, OPTIONAL)
        if record["id"] != index["id"]:
            raise CatalogError("asset.json id must match the Workshop entry")
        record.update(index)
        text(record, "name", 100)
        version = text(record, "version", 64)
        if (not (semver := SEMVER.fullmatch(version))
                or any(part.isdigit() and len(part) > 1 and part.startswith("0")
                       for part in (semver[4] or "").split("."))):
            raise CatalogError("version must be a SemVer version such as 1.0.0")
        text(record, "author", 100)
        text(record, "description", 400)
        path = text(record, "path", 300)
        if path != "." and not safe_relative_path(path):
            raise CatalogError("path must be '.' or a safe relative file or directory")
        if "nodes" in record:
            nodes = text(record, "nodes", 300)
            name = nodes.rsplit("/", 1)[-1]
            if not safe_relative_path(nodes) or not name.endswith(".py") or name == ".py":
                raise CatalogError("nodes must be a safe relative path to a .py file")
            content = source.read(nodes, MAX_NODES_BYTES, repository_root=True)
            try:
                module = content.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise CatalogError("nodes must be a UTF-8 file") from exc
            if not module.strip():
                raise CatalogError("nodes must be a non-empty file")
        if text(record, "kind", 8) not in KINDS:
            raise CatalogError(f"kind must be one of {', '.join(sorted(KINDS))}")
        tags = record["tags"]
        if not isinstance(tags, list) or len(tags) > 12 or any(
            not isinstance(tag, str) or len(tag) > 32 or not SLUG.fullmatch(tag) for tag in tags
        ):
            raise CatalogError("tags must contain up to 12 lowercase slugs of up to 32 characters")
        if len(set(tags)) != len(tags):
            raise CatalogError("tags must be unique")
        text(record, "license", 120)
        if "image" in record:
            if record["kind"] != "team":
                raise CatalogError("image is only available for team assets")
            matches(record, "image", IMAGE, 340,
                    "image must be ghcr.io/OWNER/IMAGE@sha256:<64 lowercase hex characters>")
            if "imageRevision" not in record:
                raise CatalogError("imageRevision must pin the source commit used to build image")
            matches(record, "imageRevision", SHA, 40, "imageRevision must be a 40-character lowercase commit SHA")
        elif "imageRevision" in record:
            raise CatalogError("imageRevision requires an image")
        if "download" in record:
            record["download"] = download_metadata(record, record["repository"])
        record["details"] = source.read("README.md", MAX_ENTRY_BYTES).decode("utf-8").replace("\r\n", "\n").strip()
        text(record, "details", 6000, multiline=True)
        if "cover" in record:
            record["cover"] = source.media_url(record["cover"], cover=True)
        if "gallery" in record:
            gallery = record["gallery"]
            if (not isinstance(gallery, list) or len(gallery) > MAX_GALLERY_ITEMS
                    or not all(isinstance(item, str) for item in gallery)
                    or len(gallery) != len(set(gallery))):
                raise CatalogError(f"gallery must contain up to {MAX_GALLERY_ITEMS} distinct media filenames")
            if sum(name.rsplit(".", 1)[-1] in VIDEO_EXTENSIONS for name in gallery) > MAX_GALLERY_VIDEOS:
                raise CatalogError(f"gallery must contain at most {MAX_GALLERY_VIDEOS} videos")
            record["gallery"] = [source.media_url(name) for name in gallery]
    except (ValueError, RecursionError) as exc:
        raise CatalogError(f"{index['id']} ({index['revision']}): {exc}") from exc
    return {key: record[key] for key in (*FIELDS, *OPTIONAL) if key in record}


def check_entry_names(names):
    if len(names) > MAX_ENTRIES:
        raise CatalogError(f"entries/ may contain at most {MAX_ENTRIES} assets")
    for name in names:
        if not ENTRY.fullmatch(name):
            raise CatalogError(f"unexpected entries/ member: {name!r}; use <id>.json")


def read_local(path, limit):
    if path.is_symlink() or not path.is_file():
        raise CatalogError(f"{path.name!r} must be a regular file")
    with path.open("rb") as source:
        content = source.read(limit + 1)
    if len(content) > limit:
        raise CatalogError(f"{path.name!r} exceeds {limit} bytes")
    return content


def local_entries(root):
    path = root / "entries"
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise CatalogError("entries/ must be a directory")
    names = sorted(member.name for member in path.iterdir()) if path.exists() else []
    check_entry_names(names)
    return [(name, read_local(path / name, MAX_ENTRY_BYTES)) for name in names]


def git(root, *args):
    result = subprocess.run(
        ("git", "-C", str(root), *args), capture_output=True, check=False,
    )
    if result.returncode:
        raise CatalogError(f"Git {args[0]} failed; confirm both commits are fetched")
    return result.stdout


def ls_tree(root, tree, *paths):
    objects = {}
    for item in git(root, "ls-tree", "-z", tree, "--", *paths).split(b"\0"):
        if item:
            attrs, name = item.split(b"\t", 1)
            mode, kind, oid = attrs.decode("ascii").split()
            objects[name.decode("utf-8", "backslashreplace")] = (mode, kind, oid)
    return objects


def read_blob(root, name, obj, limit):
    if obj is None or obj[:2] != ("100644", "blob"):
        raise CatalogError(f"{name!r} must be a regular, non-executable Git blob")
    oid = obj[2]
    if int(git(root, "cat-file", "-s", oid)) > limit:
        raise CatalogError(f"{name!r} exceeds {limit} bytes")
    return git(root, "cat-file", "blob", oid)


def git_entries(root, base, head):
    for ref in (base, head):
        if not SHA.fullmatch(ref):
            raise CatalogError("base and head must be full lowercase commit SHAs")
        if git(root, "cat-file", "-t", ref).strip() != b"commit":
            raise CatalogError(f"{ref} must identify a commit")
    fork = git(root, "merge-base", base, head).decode("ascii").strip()
    changes = git(root, "diff", "--no-ext-diff", "--no-renames", "--name-only", "-z",
                  fork, head, "--").decode("utf-8", "backslashreplace").split("\0")[:-1]
    if not any(path in {"entries", "catalog.json"} or path.startswith("entries/") for path in changes):
        return None
    for path in changes:
        if not (path.startswith("entries/") and ENTRY.fullmatch(path.removeprefix("entries/"))):
            raise CatalogError(f"catalog submissions may only modify entries/<id>.json: {path!r}")
    objects = ls_tree(root, head, "entries")
    entries_object = objects.get("entries")
    if entries_object is not None and entries_object[:2] != ("040000", "tree"):
        raise CatalogError("entries/ must be a Git tree")
    entries = ls_tree(root, f"{head}:entries") if entries_object is not None else {}
    names = sorted(entries)
    check_entry_names(names)
    return [(name, read_blob(root, f"entries/{name}", entries[name], MAX_ENTRY_BYTES)) for name in names]


def render(entries, fixtures):
    indexes = [parse_index(name, content) for name, content in entries]
    with ThreadPoolExecutor(max_workers=4) as pool:
        assets = list(pool.map(lambda index: materialize(index, fixtures), indexes))
    return (json.dumps({"version": 1, "assets": assets}, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="Workshop checkout (default: this repository)")
    parser.add_argument("--fixtures", type=Path, help="read author assets from a local mirror; for tests")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="check the working tree's generated catalog")
    mode.add_argument("--check-pr", nargs=2, metavar=("BASE", "HEAD"), help="check a submission as Git objects")
    args = parser.parse_args()
    try:
        if args.check_pr:
            entries = git_entries(args.root, *args.check_pr)
            if entries is None:
                print("No Workshop catalog changes in this pull request")
                return 0
        else:
            entries = local_entries(args.root)
            current = read_local(args.root / "catalog.json", MAX_CATALOG_BYTES) if args.check else None
        generated = render(entries, args.fixtures)
        if len(generated) > MAX_CATALOG_BYTES:
            raise CatalogError(f"generated catalog exceeds {MAX_CATALOG_BYTES} bytes")
        if args.check:
            if generated != current:
                raise CatalogError("catalog.json is out of date; run python3 scripts/workshop_catalog.py")
        elif not args.check_pr:
            output = args.root / "catalog.json"
            if output.is_symlink() or (output.exists() and not output.is_file()):
                raise CatalogError("catalog.json must be a regular file")
            output.write_bytes(generated)
    except (CatalogError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"{'Checked' if args.check or args.check_pr else 'Generated'} {len(entries)} Workshop assets")
    return 0


if __name__ == "__main__":
    sys.exit(main())
