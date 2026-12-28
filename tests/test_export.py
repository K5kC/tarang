"""End-to-end staging checks with the real nested directory layout and fake sources."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from obsidian_se_hugo.config import load_config
from obsidian_se_hugo.export import run


class ExportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.vault = self.root / "vault"
        self.site = self.root / "site"
        self.vault.mkdir()
        self.config = load_config(Path(__file__).resolve().parents[1] / "conf/hconfig.yaml")
        self.config.obsidian.root_path = str(self.vault)
        self.config.hugo.root_path = str(self.site)
        self.source = self.vault / "Public.md"
        self.source.write_text("---\npublished: true\ntitle: Public\nhugo_section: cs/database\n---\nhello")
        self.manual = self.site / "manual-content/cs/database/_index.md"
        self.manual.parent.mkdir(parents=True)
        self.manual.write_text("manual")
        self.old = self.site / "content/cs/old.md"
        self.old.parent.mkdir(parents=True)
        self.old.write_text("old")
        self.images = self.site / self.config.hugo.images_dir
        self.images.mkdir(parents=True)
        (self.images / "old.png").write_bytes(b"old")
        self.other = self.site / "content/other"
        self.other.symlink_to(self.manual)

    def snapshot(self):
        return {p.relative_to(self.site): p.read_bytes() if p.is_file() else None
                for p in self.site.rglob("*")}

    def test_read_only_checks_and_successful_export(self):
        before = self.snapshot()
        self.source.write_text(self.source.read_text() + " ![[Picture.png]]")
        (self.vault / "Picture.png").write_bytes(b"png")
        with contextlib.redirect_stdout(io.StringIO()):
            run(self.config, "doctor")
            run(self.config, "validate")
            self.assertEqual(self.snapshot(), before)
            run(self.config, "export")
        self.assertFalse(self.old.exists())
        self.assertEqual(self.other.read_text(), "manual")
        self.assertTrue(self.other.is_symlink())
        self.assertEqual((self.site / "content/cs/database/_index.md").read_text(), "manual")
        self.assertIn("hello", (self.site / "content/cs/database/public.md").read_text())
        self.assertEqual((self.images / "regular/picture.png").read_bytes(), b"png")
        self.assertFalse((self.images / "old.png").exists())

    def test_gif_embed_points_to_copied_regular_asset(self):
        self.source.write_text(self.source.read_text() + " ![[Step One.GIF|First step]]")
        (self.vault / "Step One.GIF").write_bytes(b"GIF89a")
        run(self.config, "export")
        page = (self.site / "content/cs/database/public.md").read_text()
        self.assertIn("![First step](/images/obsidian/regular/step-one.gif)", page)
        self.assertEqual((self.images / "regular/step-one.gif").read_bytes(), b"GIF89a")

    def test_late_failure_does_not_disturb_existing_content_or_assets(self):
        before = self.snapshot()
        self.source.write_text(self.source.read_text() + " ![[Missing.png]]")
        with self.assertRaisesRegex(ValueError, "Missing asset"):
            run(self.config, "export")
        self.assertEqual(self.snapshot(), before)

    def test_all_manual_conflicts_reported_together(self):
        before = self.snapshot()
        for name in ("One", "Two"):
            (self.vault / f"{name}.md").write_text(
                f"---\npublished: true\nhugo_section: cs/database\nslug: _index\n---\n# {name}")
        with self.assertRaises(ValueError) as exc:
            run(self.config, "export")
        self.assertEqual(str(exc.exception).count("Conflicting manual and APNotes"), 2)
        self.assertEqual(self.snapshot(), before)

    def test_symlink_in_managed_tree_stops_before_install(self):
        (self.site / "content/cs/link").symlink_to(self.vault)
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "Symlink"):
            run(self.config, "export")
        self.assertEqual(self.snapshot(), before)

    def test_unsafe_config_never_touches_checkout(self):
        before = self.snapshot()
        for value in (".", "../vault", "/tmp", ".git", "manual-content", "content/cs"):
            with self.subTest(value=value):
                self.config.hugo.images_dir = value
                with self.assertRaises(ValueError):
                    run(self.config, "export")
                self.assertEqual(self.snapshot(), before)

    def test_empty_export_rejected(self):
        before = self.snapshot()
        self.source.write_text("# private")
        with self.assertRaisesRegex(ValueError, "empty publication"):
            run(self.config, "export")
        self.assertEqual(self.snapshot(), before)

    def test_mid_install_failure_restores_old_trees(self):
        before = self.snapshot()
        rename = Path.rename

        def fail_once(path, target):
            if target == self.site / "content/cs" and not any(
                name.startswith(".tarang-backup-") for name in path.parts
            ):
                raise OSError("injected")
            return rename(path, target)

        with patch.object(Path, "rename", fail_once), self.assertRaisesRegex(OSError, "injected"):
            run(self.config, "export")
        self.assertEqual(self.snapshot(), before)

    def test_raw_diff_only_reports_managed_relative_paths(self):
        (self.old.parent / "database").mkdir()
        (self.old.parent / "database/_index.md").write_text("different")
        before = self.snapshot()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            run(self.config, "diff")
        report = out.getvalue()
        self.assertIn("A content/cs/database/public.md", report)
        self.assertIn("D content/cs/old.md", report)
        self.assertIn("M content/cs/database/_index.md", report)
        self.assertNotIn("content/other", report)
        self.assertNotIn(str(self.root), report)
        self.assertNotIn("hello", report)
        self.assertEqual(self.snapshot(), before)

    def test_private_suffix_is_removed_before_discovery_and_conversion(self):
        public = self.source.read_text() + "\n![[Shared.png]]\n"
        (self.vault / "Shared.png").write_bytes(b"shared")
        (self.vault / "Hidden.png").write_bytes(b"private-sentinel")
        (self.vault / "Hidden.md").write_text("---\npublished: false\n---\nprivate-sentinel")
        self.source.write_text(public)
        run(self.config, "export")
        expected = self.snapshot()
        self.source.write_text(public + "\n## Original Problem\nprivate-sentinel\n"
                               "### Examples\n[[Hidden]] ![[Hidden.png]] ![[Shared.png]]")
        for mode in ("validate", "diff", "export"):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                run(self.config, mode)
            self.assertNotIn("private-sentinel", out.getvalue())
            self.assertEqual(self.snapshot(), expected)
        self.assertEqual((self.images / "regular/shared.png").read_bytes(), b"shared")
        self.assertFalse((self.images / "regular/hidden.png").exists())

    def test_reserved_markers_fail_closed_before_installation(self):
        public = self.source.read_text() + "\n"
        marker = "## Original Problem"
        before = self.snapshot()
        for suffix in (
            "## original problem", "### Original Problem", "# Original Problem",
            "## Original Problem notes", "## Original  Problem", "##Original Problem",
            "## My Original Problem", "## **Original Problem**", "> ## Original Problem",
            marker + "\n" + marker, marker + "\n# Next", marker + "\n## Next",
            "```py\n" + marker, "~~~~\n" + marker + "\n~~~",
        ):
            self.source.write_text(public + suffix + "\nprivate-sentinel")
            for mode in ("validate", "diff", "export"):
                with self.subTest(suffix=suffix, mode=mode):
                    with self.assertRaisesRegex(ValueError, "Public.md") as exc:
                        run(self.config, mode)
                    self.assertNotIn("private-sentinel", str(exc.exception))
                    self.assertEqual(self.snapshot(), before)

    def test_manual_private_marker_stops_export(self):
        self.manual.write_text("manual\n## Original Problem\nprivate-sentinel")
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "_index.md"):
            run(self.config, "export")
        self.assertEqual(self.snapshot(), before)

    def test_closed_fences_are_literal_and_public_prefix_is_unchanged(self):
        from obsidian_se_hugo.private_sections import strip_private_sections
        for fence in ("```", "~~~~", "````"):
            text = f"hello\r\n{fence}md\r\n## Original Problem\r\n{fence}\r\n"
            self.assertEqual(strip_private_sections(text, self.source, staged=True), text)
            self.assertEqual(strip_private_sections(
                text + "## Original Problem\r\nprivate-sentinel", self.source), text)
