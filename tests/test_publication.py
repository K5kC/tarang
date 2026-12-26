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
