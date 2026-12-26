"""Synthetic vault tests. No checkout or publishing credentials required."""

import tempfile
import unittest
from pathlib import Path

from obsidian_se_hugo.graph_util import grow_publish_list
from obsidian_se_hugo.hugo_util import convert_markdown_file_to_hugo_format
from obsidian_se_hugo.markdown_util import get_alternate_link_dict, get_explicit_publish_list
from obsidian_se_hugo.file_util import create_file_name_to_path_dictionary


class PublicationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.vault = self.root / "vault"
        self.vault.mkdir()

    def note(self, name, metadata, body):
        path = self.vault / (name + ".md")
        path.write_text(f"---\ntitle: {name}\nhugo_section: cs\n{metadata}\n---\n{body}")
        return str(path)

    def test_only_boolean_true_can_be_discovered_or_written(self):
        public = self.note("Public", "published: true", "public")
        for flag in ("", "published: false", "published: 'false'", "published: 'true'",
                     "published: 1", "published:", "published: [true]"):
            with self.subTest(flag=flag):
                private = self.note("Private", flag, "private")
                self.assertEqual(get_explicit_publish_list(self.vault), [public])
                with self.assertRaisesRegex(ValueError, "published: true"):
                    convert_markdown_file_to_hugo_format(private, str(self.root / "out.md"))
                self.assertFalse((self.root / "out.md").exists())

    def test_fallback_target_is_neither_emitted_nor_traversed(self):
        public = self.note("Public", "published: true\nalternate_link: https://stale.invalid",
                           "[[Private#Heading|Read more]]")
        self.note("Private", "published: false\nalternate_link: https://example.org/",
                  "[[Missing]] ![[secret.png]]")
        files = create_file_name_to_path_dictionary(self.vault)
        targets = get_alternate_link_dict(self.vault)
        self.assertEqual(targets, {"Private": "https://example.org/"})
        self.assertEqual(grow_publish_list([public], files), (["Public"], []))
        output = self.root / "out.md"
        convert_markdown_file_to_hugo_format(public, str(output), set(), targets, files)
        self.assertIn("[Read more](https://example.org/)", output.read_text())

    def test_private_target_requires_a_real_fallback(self):
        public = self.note("Public", "published: true", "[[Private]]")
        self.note("Private", "alternate_link: '  '", "private")
        with self.assertRaisesRegex(ValueError, "no alternate link"):
            grow_publish_list([public], create_file_name_to_path_dictionary(self.vault))

    def render(self, names):
        from obsidian_se_hugo.hugo_util import copy_markdown_files_using_hugo_section

        copy_markdown_files_using_hugo_section(
            names, str(self.root / "content"), create_file_name_to_path_dictionary(self.vault),
            slug_strip_prefixes={"cs/java": "java-"},
        )

    def test_ambiguous_names_are_rejected_only_when_used(self):
        self.note("Private", "published: false", "private")
        self.note("Public", "published: true", "public")
        (self.vault / "other").mkdir()
        (self.vault / "other/private.md").write_text("other")
        self.render(["Public"])
        with self.assertRaisesRegex(ValueError, "Ambiguous vault basename"):
            self.render(["Private"])

    def test_owners_are_checked_before_emission(self):
        for section, second, slug in [
            ("cs/java", "cs/java", "queue"),
            ("cs/problems/db", "cs/problems/algo", "java-queue"),
            ("cs", "cs/java-queue", "_index"),
        ]:
            with self.subTest(section=section):
                self.note("Java Queue", f"published: true\nhugo_section: {section}", "one")
                self.note("Other", f"published: true\nhugo_section: {second}\nslug: {slug}", "two")
                with self.assertRaisesRegex(ValueError, "Conflicting APNotes"):
                    self.render(["Java Queue", "Other"])
                self.assertFalse((self.root / "content").exists())

    def test_manual_index_cannot_be_overwritten(self):
        self.note("Public", "published: true\nslug: _index", "new")
        owner = self.root / "content/cs/_index.md"
        owner.parent.mkdir(parents=True)
        owner.write_text("original")
        with self.assertRaisesRegex(ValueError, "Conflicting manual and APNotes"):
            self.render(["Public"])
        self.assertEqual(owner.read_text(), "original")

    def test_slug_and_section_cannot_escape_output(self):
        for field in ("slug: ../outside", "slug: sub/note", "hugo_section: /escape",
                      "hugo_section: cs/../../outside", "hugo_section: .git"):
            with self.subTest(field=field):
                self.note("Public", "published: true\n" + field, "public")
                with self.assertRaises(ValueError):
                    self.render(["Public"])
                self.assertFalse((self.root / "content").exists())
