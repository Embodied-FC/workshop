import base64
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "workshop_catalog.py"
REVISION = "a" * 40
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/kXcAAAAASUVORK5CYII="
)
# These exercise file signatures; the catalog does not decode frames.
ANIMATED_WEBP = b"RIFF\x10\0\0\0WEBPVP8X\x0a\0\0\0\x02"
GIF = b"GIF89a"
MP4 = b"\0\0\0\x18ftypisom\0\0\0\0isommp41"
WEBM = b"\x1a\x45\xdf\xa3\x8b\x42\x86\x81\x01\x42\x82\x84webm"


def write_json(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


class WorkshopCatalogTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name) / "checkout"
        self.entries = self.root / "entries"
        self.entries.mkdir(parents=True)
        self.fixtures = Path(scratch.name) / "authors"
        self.catalog = self.root / "catalog.json"

    def asset(self, asset_id, **fields):
        index = {"id": asset_id, "repository": "https://github.com/example/work",
                 "revision": REVISION}
        folder = self.fixtures / "example" / "work" / REVISION / ".efc" / "workshop" / asset_id
        folder.mkdir(parents=True, exist_ok=True)
        self.entries.mkdir(exist_ok=True)
        manifest = {
            "id": asset_id, "name": "测试资产", "version": "1.0.0-rc.1+example", "author": "EFC Example",
            "description": "An offline example.", "path": "scenarios/exercise.json", "kind": "scenario",
            "tags": ["arena"], "license": "NOASSERTION",
        } | fields
        write_json(self.entries / f"{asset_id}.json", index)
        write_json(folder / "asset.json", manifest)
        (folder / "README.md").write_text("第一段\n\n第二段\n", encoding="utf-8")
        return folder

    def cli(self, *flags, error=None):
        process = subprocess.run(
            (sys.executable, "-I", str(SCRIPT), "--root", str(self.root),
             "--fixtures", str(self.fixtures), *flags),
            capture_output=True, text=True,
        )
        if error:
            self.assertEqual(process.returncode, 1, process.stdout + process.stderr)
            self.assertIn(error, process.stderr)
        else:
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)

    def git(self, *args):
        return subprocess.check_output(("git", "-C", str(self.root), *args), text=True).strip()

    def commit(self):
        self.git("add", "--all")
        self.git("-c", "commit.gpgsign=false", "-c", "user.name=Workshop Tests",
                 "-c", "user.email=workshop-test@example.invalid", "commit", "-m", "test")
        return self.git("rev-parse", "HEAD")

    def test_generates_fixed_source_links_and_deterministic_catalog(self):
        self.asset("zebra")
        folder = self.asset(
            "apple", cover="cover.png", gallery=["gallery.png"],
            download={"url": "https://github.com/example/work/releases/download/v1.0.0/data.zip",
                      "sha256": "b" * 64, "size": 123},
        )
        for filename in ("cover.png", "gallery.png"):
            (folder / filename).write_bytes(PNG)
        self.cli()
        generated = json.loads(self.catalog.read_text(encoding="utf-8"))
        self.assertEqual(generated["version"], 1)
        self.assertEqual([asset["id"] for asset in generated["assets"]], ["apple", "zebra"])
        first = generated["assets"][0]
        self.assertNotIn("nodes", first)
        self.assertNotIn("nodes", generated["assets"][1])
        self.assertEqual(first["details"], "第一段\n\n第二段")
        self.assertEqual(first["path"], "scenarios/exercise.json")
        media = f"https://raw.githubusercontent.com/example/work/{REVISION}/.efc/workshop/apple/"
        self.assertEqual(first["cover"], media + "cover.png")
        self.assertEqual(first["gallery"], [media + "gallery.png"])
        self.assertEqual(first["download"]["size"], 123)
        self.cli("--check")
        self.catalog.write_text('{"version": 1, "assets": []}\n', encoding="utf-8")
        self.cli("--check", error="catalog.json is out of date")

    def test_index_only_accepts_canonical_pinned_github_source(self):
        self.asset("sample")
        entry = self.entries / "sample.json"
        valid = json.loads(entry.read_text())
        for field, invalid, message in (
            ("repository", "https://github.com.example.org/example/work", "repository"),
            ("repository", "https://github.com/example/work.GIT", ".git suffix"),
            ("repository", "https://github.com/example/..", "repository name"),
            ("revision", "main", "40"),
            ("description", "injected", "unexpected fields"),
            ("id", "different", "match the entry filename"),
        ):
            with self.subTest(field=field, invalid=invalid):
                write_json(entry, valid | {field: invalid})
                self.cli(error=message)
        entry.write_text('{"id":"sample","id":"another"}', encoding="utf-8")
        self.cli(error="duplicate field")

    def test_rejects_unsafe_metadata(self):
        for values, message in (
            ({"path": "assets/../secrets"}, "safe relative"),
            ({"path": "assets/.GIT/config"}, "safe relative"),
            ({"version": "01.0.0"}, "SemVer"),
            ({"version": "1.0.0-rc.01"}, "SemVer"),
            ({"image": f"ghcr.io/example/work@sha256:{'a' * 64}"}, "team"),
            ({"kind": "team", "image": "ghcr.io/example/work:latest"}, "ghcr.io"),
            ({"cover": "../cover.png"}, "filenames"),
            ({"gallery": ["cover.svg"]}, "filenames"),
            ({"download": {"url": "https://github.com/another/work/releases/download/v1/data.zip",
                           "sha256": "a" * 64, "size": 123}}, "entry repository"),
            ({"download": {"url": "https://github.com/example/work/releases/download/v1/data.zip",
                           "sha256": "a" * 64, "size": True}}, "positive safe integer"),
            ({"download": {"url": "https://github.com/example/work/releases/download/.tag/data.zip",
                           "sha256": "a" * 64, "size": 123}}, "entry repository"),
        ):
            with self.subTest(values=values):
                self.asset("sample", **values)
                self.cli(error=message)

    def test_nodes_path_is_kept_and_source_is_read_from_the_pinned_repository_root(self):
        nodes = f"{'a' * 150}/{'b' * 146}.py"
        folder = self.asset("sample", kind="dataset", nodes=nodes)
        wrong_root = folder / nodes
        wrong_root.parent.mkdir()
        wrong_root.write_text("import efc\n", encoding="utf-8")
        self.cli(error="must be a regular file")
        module = folder.parents[2] / nodes
        module.parent.mkdir()
        # Existence and UTF-8 are checked; even syntactically invalid Python stays data here.
        module.write_text("def 采样(:\n", encoding="utf-8")
        self.cli()
        asset = json.loads(self.catalog.read_text(encoding="utf-8"))["assets"][0]
        self.assertEqual(asset["nodes"], nodes)
        self.assertEqual(asset["revision"], REVISION)
        self.cli("--check")

    def test_rejects_unsafe_nodes_paths(self):
        for nodes in ("", None, ["nodes.py"], ".", ".py", "code/.py", "nodes.PY",
                      "nodes.pyc", "nodes.py/", "/nodes.py", "../nodes.py", "./nodes.py",
                      "code/../nodes.py", ".GiT/nodes.py", "code//nodes.py",
                      "code\\nodes.py", "code%2fnodes.py", "nodes.py?raw=1",
                      f"{'a' * 150}/{'b' * 147}.py"):
            with self.subTest(nodes=nodes):
                self.asset("sample", nodes=nodes)
                self.cli(error="nodes must be")

    def test_checks_node_file_type_encoding_and_size(self):
        module = self.asset("sample", nodes="nodes.py").parents[2] / "nodes.py"
        module.mkdir()
        self.cli(error="must be a regular file")
        module.rmdir()
        target = module.with_name("target.py")
        target.write_bytes(b"# Target")
        module.symlink_to(target.name)
        self.cli(error="must be a regular file")
        module.unlink()
        for content, message in ((b"", "non-empty"), (b" \r\n\t", "non-empty"),
                                 (b"\xff", "UTF-8")):
            with self.subTest(content=content):
                module.write_bytes(content)
                self.cli(error=message)
        module.write_bytes(b"#" * (512 * 1024))
        self.cli()
        with module.open("ab") as handle:
            handle.write(b"x")
        self.cli(error="exceeds 524288 bytes")

    def test_checks_image_type_and_size(self):
        folder = self.asset("sample", cover="cover.png")
        cover = folder / "cover.png"
        cover.write_bytes(b"<svg></svg>")
        self.cli(error="does not match its image format")
        cover.write_bytes(PNG + b"\0" * (2 * 1024 * 1024))
        self.cli(error="exceeds")

    def test_mixed_gallery_keeps_order_and_pins_media_to_the_asset_commit(self):
        files = {"demo.mp4": MP4, "motion.webp": ANIMATED_WEBP, "replay.webm": WEBM,
                 "detail.gif": GIF, "overview.jpg": b"\xff\xd8\xff"}
        folder = self.asset("sample", cover="cover.gif", gallery=list(files))
        for name, content in (files | {"cover.gif": GIF}).items():
            (folder / name).write_bytes(content)
        self.cli()
        asset = json.loads(self.catalog.read_text())["assets"][0]
        prefix = f"https://raw.githubusercontent.com/example/work/{REVISION}/.efc/workshop/sample/"
        self.assertEqual(asset["cover"], prefix + "cover.gif")
        self.assertEqual(asset["gallery"], [prefix + name for name in files])
        self.cli("--check")

    def test_rejects_invalid_media_lists_and_filenames(self):
        for values, message in (
            ({"cover": "clip.mp4"}, "cover must be an image"),
            ({"gallery": ["clip.mp4", "second.webm", "third.mp4"]}, "at most 2 videos"),
            ({"gallery": [f"{n}.png" for n in range(6)]}, "up to 5 distinct"),
            ({"gallery": ["clip.mp4", "clip.mp4"]}, "up to 5 distinct"),
            ({"gallery": [{"url": "clip.mp4"}]}, "up to 5 distinct"),
            ({"gallery": ["https://example.org/clip.mp4"]}, "same-folder"),
            ({"gallery": ["clip.mp4?download=1"]}, "same-folder"),
            ({"gallery": ["../clip.mp4"]}, "same-folder"),
            ({"gallery": ["a" * 97 + ".mp4"]}, "same-folder"),
        ):
            with self.subTest(values=values):
                self.asset("sample", **values)
                self.cli(error=message)

    def test_checks_video_signatures_and_size(self):
        folder = self.asset("sample", gallery=["apple.mp4", "avc.mp4"])
        (folder / "apple.mp4").write_bytes(b"\0\0\0\x1cftypM4V \0\0\0\0isomiso2avc1")
        (folder / "avc.mp4").write_bytes(MP4.replace(b"mp41", b"avc1"))
        self.cli()
        for name, invalid in (
            ("clip.mp4", PNG),
            ("clip.mp4", MP4.replace(b"mp41", b"avif")),
            ("clip.mp4", b"\0\0\0\x20" + MP4[4:]),
            ("clip.webm", WEBM.replace(b"\x8b", b"\x8f").replace(b"\x84webm", b"\x88matroska")),
            ("clip.webm", WEBM[:-1]),
        ):
            with self.subTest(name=name, invalid=invalid):
                folder = self.asset("sample", gallery=[name])
                (folder / name).write_bytes(invalid)
                self.cli(error="does not match its video format")
        folder = self.asset("sample", gallery=["clip.mp4"])
        clip = folder / "clip.mp4"
        with clip.open("wb") as fixture:
            fixture.write(MP4)
            fixture.truncate(12 * 1024 * 1024)
        self.cli()
        with clip.open("r+b") as fixture:
            fixture.truncate(12 * 1024 * 1024 + 1)
        self.cli(error="exceeds 12582912 bytes")

    def test_team_image_pins_its_own_build_revision(self):
        image = f"ghcr.io/example/work@sha256:{'e' * 64}"
        self.asset("sample", kind="team", image=image)
        self.cli(error="imageRevision must pin")
        self.asset("sample", kind="team", imageRevision="b" * 40)
        self.cli(error="imageRevision requires an image")
        self.asset("sample", kind="team", image=image, imageRevision="b" * 40)
        self.cli()
        asset = json.loads(self.catalog.read_text())["assets"][0]
        self.assertEqual(asset["image"], image)
        self.assertEqual(asset["imageRevision"], "b" * 40)
        self.assertEqual(asset["revision"], REVISION)

    def test_pr_reads_only_regular_blobs_from_the_candidate(self):
        self.git("init", "-q")
        self.git("config", "core.hooksPath", "/dev/null")
        self.cli()
        base = self.commit()
        self.asset("sample")
        candidate = self.commit()
        # Deliberately dirty the working tree. Validation must read the candidate's Git object.
        entry = self.entries / "sample.json"
        original = entry.read_bytes()
        entry.write_text("invalid current working tree", encoding="utf-8")
        self.cli("--check-pr", base, candidate)
        entry.write_bytes(original)
        self.catalog.write_text("untrusted generated catalog", encoding="utf-8")
        catalog_edit = self.commit()
        self.cli("--check-pr", base, catalog_edit, error="may only modify")
        self.git("restore", f"--source={base}", "catalog.json")
        (self.root / "run.sh").write_text("echo cannot execute", encoding="utf-8")
        mixed = self.commit()
        self.cli("--check-pr", base, mixed, error="may only modify")
        (self.root / "run.sh").unlink()
        entry.unlink()
        entry.symlink_to("/should-not-be-read")
        symlink = self.commit()
        self.cli("--check-pr", base, symlink, error="regular, non-executable Git blob")

    def test_pr_remains_valid_after_main_regenerates_the_catalog(self):
        self.git("init", "-q")
        self.git("config", "core.hooksPath", "/dev/null")
        self.cli()
        base = self.commit()
        self.asset("candidate")
        candidate = self.commit()
        self.git("switch", "--quiet", "--detach", base)
        self.asset("other")
        self.cli()
        newer_main = self.commit()
        self.cli("--check-pr", newer_main, candidate)


if __name__ == "__main__":
    unittest.main()
