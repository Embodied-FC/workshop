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

    def test_checks_image_type_and_size(self):
        folder = self.asset("sample", cover="cover.png")
        cover = folder / "cover.png"
        cover.write_bytes(b"<svg></svg>")
        self.cli(error="does not match its image format")
        cover.write_bytes(PNG + b"\0" * (2 * 1024 * 1024))
        self.cli(error="exceeds")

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
