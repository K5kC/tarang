# Handoff: Remove private sections during the export

**Written**: 28 December 2026
**Audience**: a Tarang session on the owner's machine.
**Goal**: a published note can hold a private section, and nothing of it reaches Koshika.

## Why

LeetCode notes get their own problem statement. The original stays in the note as a reference, in a private section. The decision is in Koshika, `docs/leetcode/decisions.md`. Tarang has no way to drop a section today, so no note uses it yet. The vault work waits for this change.

## Format in the note

```md
## Problem
(own text, public)

## Solution
(methods, public)

## Original Problem

(original statement, examples and pictures, private)
```

- The heading is exactly `## Original Problem`.
- It is the last level-2 section. Everything from the heading to the end of the file is private.

## Behaviour

1. Add one function, for example `strip_private_sections(content)`, that returns the text without the section. Ignore the heading inside fenced code blocks.
2. Raise an error, and don't guess, when:
   - another `# ` or `## ` heading follows the private section, because public text would be lost
   - the heading appears twice
   - the heading has another level, other capitals or extra words, such as `### Original problem`
   - a code fence is still open where the section starts
3. Use it in **both** places that read a note:
   - `get_outgoing_links` in `src/obsidian_se_hugo/graph_util.py`. Without this, pictures and notes that are linked only from the private section are still copied to Koshika.
   - `convert_markdown_file_to_hugo_format` in `src/obsidian_se_hugo/hugo_util.py`, before any other change to the text.
4. Add a last check in `build` in `src/obsidian_se_hugo/export.py`: if a Markdown file in the staging folder has such a heading at any level, stop the export. This also covers `manual-content`.
5. An error names the file, never its text.

## Tests

Use invented notes in a temporary folder:

- [ ] The section is gone, and the text before it is unchanged.
- [ ] A picture used only in the private section is not copied. One that the public part also uses is copied.
- [ ] A link to an unpublished note inside the private section does not stop the export.
- [ ] Each error case from point 2 stops the export, and the old output stays in place.
- [ ] The heading inside a code block is normal text.
- [ ] A note without the section gives the same output as before.
- [ ] `validate`, `diff` and `export` behave the same way.

Then run `diff` before and after the change on the real vault. The two lists must be equal, because no note has the section yet.

## Also check

- `scripts/selected_vault.py` in Prabha builds previews with Tarang's functions. Confirm that a preview has no private section either.
- The LeetCode publisher in dhata reads only up to the next `## ` heading after the Solution. It needs no change, as long as the section comes last.

## Rules

- Don't export, sync, deploy or push. Commit only the files of this change.
- Don't edit notes in APNotes. When this is done, tell the owner. The LeetCode session then adds the originals to the notes from Git.
