from pathlib import Path
from .private_sections import strip_private_sections
from .routes import claim, relative_path, under
import logging
import re
import frontmatter
from datetime import date, datetime
import os
from obsidian_se_hugo.markdown_util import (
    extract_single_wiki_link,
    get_hugo_section,
    is_published,
)
from obsidian_se_hugo.constants import code_block_pattern, inline_code_pattern
from slugify import slugify

default_allowed_frontmatter_keys_in_hugo = {
    "title",
    "draft",
    "date",
    "lastmod",
    "draft",
    "tags",
    "categories",
    "aliases",
    "difficulty",
    "companies",
    "topic",
    "prob_num",
    "video_ids",
    "subtopics",
    "curated_lists",
    "curated_list_map",
    "problem_links",
    "related_problems",
    "weight",
}

topic_to_category = {
    "database": ["database", "sql", "pandas"],
}


def convert_date_to_iso(date_val: str | date) -> str:
    """YAML dates without a time start at midnight in the export."""
    if isinstance(date_val, date):  # Includes datetime.
        dt = date_val
    else:
        if not isinstance(date_val, str):
            raise ValueError("Unsupported frontmatter date format")
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
            try:
                dt = datetime.strptime(date_val, fmt)
                break
            except ValueError:
                continue
        else:
            raise ValueError("Unsupported frontmatter date format")
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def change_front_matter(
    post: frontmatter.Post,
    allowed_keys: set[str],
    input_file_path: str,
    file_name_to_path_dict: dict[str, str],
) -> None:
    if "title" not in post.metadata:
        h1_match = re.search(r'^#\s+(.+)', post.content, re.MULTILINE)
        if h1_match:
            post.metadata["title"] = h1_match.group(1).strip()
        else:
            raise ValueError(f"Title is missing in front matter in {input_file_path}")

    # hugo_title overrides the displayed title without touching `title`, which
    # Obsidian's linter force-syncs to the filename on every save.
    if post.metadata.get("hugo_title"):
        post.metadata["title"] = post.metadata["hugo_title"]
        del post.metadata["hugo_title"]

    post.metadata["draft"] = False
    if "published" in post.metadata:
        del post.metadata["published"]

    if "date_created" in post.metadata:
        post.metadata["date"] = convert_date_to_iso(post.metadata["date_created"])
        del post.metadata["date_created"]

    if "date_modified" in post.metadata:
        post.metadata["lastmod"] = convert_date_to_iso(post.metadata["date_modified"])
        del post.metadata["date_modified"]

    # Add categories based on topic
    if "topic" in post.metadata:
        topic = post.metadata["topic"]
        if topic in topic_to_category:
            post.metadata["categories"] = topic_to_category[topic]
        else:
            post.metadata["categories"] = [topic]

    # Slugify aliases if present
    if "aliases" in post.metadata:
        aliases = post.metadata["aliases"]
        if aliases is not None and isinstance(aliases, list):
            post.metadata["aliases"] = [slugify(str(alias)) for alias in aliases if alias is not None]

    if (
        "related_problems" in post.metadata
        and post.metadata["related_problems"] is not None
    ):
        related_problems = post.metadata["related_problems"]
        new_related_problems = []
        for related_problem in related_problems:
            # Try to resolve the file path
            related_problem_name = extract_single_wiki_link(related_problem) + ".md"
            problem_file = file_name_to_path_dict.get(related_problem_name)
            if problem_file:
                is_related_problem_published = is_published(problem_file)
                if is_related_problem_published:
                    hugo_section = get_hugo_section(problem_file)
                    slug = slugify_filename(
                        os.path.splitext(os.path.basename(problem_file))[0]
                    )
                    if hugo_section:
                        if hugo_section.startswith("cs/problems"):
                            new_related_problems.append(f"/cs/problems/{slug}")
                        else:
                            new_related_problems.append(f"/{hugo_section}/{slug}")
                    else:
                        raise ValueError(
                            f"Related problem '{related_problem_name}' for '{input_file_path}' doesn't have a Hugo section"
                        )
                else:
                    raise ValueError(
                        f"Related problem '{related_problem_name}' not published for '{input_file_path}'"
                    )
            else:
                raise ValueError(
                    f"Related problem '{related_problem_name}' not found for '{input_file_path}'"
                )
        post.metadata["related_problems"] = new_related_problems

    # Remove extra keys from the markdown
    allowed_keys = allowed_keys.union(default_allowed_frontmatter_keys_in_hugo)
    keys_to_delete = [key for key in post.metadata if key not in allowed_keys]

    for key in keys_to_delete:
        del post.metadata[key]


wiki_link_pattern = re.compile(r"\[\[(.*?)(\|(.*?))?\]\]")
youtube_pattern = r"!\[(.*?)\]\((https:\/\/www\.youtube\.com\/watch\?v=([a-zA-Z0-9_-]+)|https:\/\/youtu\.be\/([a-zA-Z0-9_-]+))\)"


def replace_wikilinks_with_markdown_links(
    content: str,
    file_name_to_alternate_link_dict: dict[str, str] = {},
    input_file_path: str = "",
    file_name_to_path_dict: dict[str, str] = {},
    slug_strip_prefixes: dict[str, str] = {},
    slug_overrides: dict[str, str] = {},
) -> str:
    # Function to convert wiki link to Hugo format
    def is_inside_code_block(start_index: int, end_index: int, text: str) -> bool:
        """
        Checks if the given indices fall inside a code block or inline code.
        """
        for pattern in [code_block_pattern, inline_code_pattern]:
            for match in re.finditer(pattern, text):
                if (
                    match.start() <= start_index < match.end()
                    or match.start() < end_index <= match.end()
                ):
                    return True
        return False

    def wikilink_to_markdown_replacer(match: re.Match) -> str:

        if is_inside_code_block(match.start(), match.end(), content):
            return match.group(0)  # Return the original text if within a code block
        link = match.group(1).strip()
        alias = match.group(3) if match.group(2) else link

        link_parts = link.split("#", 1)
        section = ""
        if len(link_parts) > 1:
            link = link_parts[0]
            section = link_parts[1]

        # handle non published links as external links
        if link in file_name_to_alternate_link_dict:
            external_link = file_name_to_alternate_link_dict[link]
            return f"[{alias}]({external_link})"

        # Resolve slug using the same priority as the output filename:
        # 1. per-file slug override, 2. prefix strip, 3. plain slugify
        outgoing_file_path = file_name_to_path_dict.get(link + ".md")
        is_asset = outgoing_file_path and outgoing_file_path.endswith(".excalidraw.md")
        outgoing_hugo_section = get_hugo_section(outgoing_file_path) if outgoing_file_path and not is_asset else ""
        link_slug = resolve_slug(link, outgoing_hugo_section or "", slug_strip_prefixes, slug_overrides)
        section_slug = slugify_section(section) if section else ""

        if section_slug:
            section_slug = "#" + section_slug

        if link_slug.lower().endswith(".excalidraw"):
            link_slug = re.sub(
                r"\.excalidraw$", ".excalidraw.png", link_slug, flags=re.IGNORECASE
            )
            from obsidian_se_hugo.file_util import EXCALIDRAW_SUBDIR

            return "[{}]({})".format(
                alias, f"/images/obsidian/{EXCALIDRAW_SUBDIR}/" + link_slug
            )

        if re.search(r"\.(png|jpg|jpeg|gif|svg|webp)$", link_slug, re.IGNORECASE):
            from obsidian_se_hugo.file_util import REGULAR_IMAGES_SUBDIR

            return "[{}]({})".format(
                alias, f"/images/obsidian/{REGULAR_IMAGES_SUBDIR}/" + link_slug
            )

        if not link_slug:
            # Handle links like [[#header]]
            hugo_link = f"{section_slug}"
        else:
            section_slug = "/" + section_slug if section_slug else ""

            # outgoing_file_path and outgoing_hugo_section already computed above
            if outgoing_hugo_section:
                if outgoing_hugo_section.startswith("cs/problems"):
                    # Problems are served flat at /cs/problems/ regardless of source subdirectory
                    hugo_link = f"/cs/problems/{link_slug}.md{section_slug}"
                else:
                    # Always use absolute path — avoids ambiguity when same slug exists in multiple courses
                    hugo_link = f"/{outgoing_hugo_section}/{link_slug}.md{section_slug}"
            else:
                hugo_link = f"{link_slug}.md{section_slug}"

        # Replace with your actual Hugo shortcode format for links.
        # Here I'm assuming a hypothetical Hugo shortcode for links like: {{< link "url" "text" >}}
        return '[{}]({{{{< relref "{}" >}}}})'.format(alias, hugo_link)

    # PlantUML wrapper notes (*.puml.md) have no renderer on the site and no hugo_section;
    # drop the embed from the output instead of crashing the pull on the section lookup.
    content = re.sub(r"!\[\[[^\]|]*\.puml(?:\|[^\]]*)?\]\]", "", content)

    return wiki_link_pattern.sub(wikilink_to_markdown_replacer, content)


def replace_youtube_links_with_hugo_format_links(content: str) -> str:
    # Function to convert youtube link to Hugo format
    def youtube_to_markdown_replacer(match: re.Match) -> str:
        alias = match.group(1).strip()
        # Extract video id from either type of URL
        youtube_id = match.group(3) if match.group(3) is not None else match.group(4)
        youtube_id = youtube_id.strip()
        title_part = f' title="{alias}"' if alias else ""
        return f'{{{{< youtube id="{youtube_id}"{title_part} >}}}}'

    return re.sub(youtube_pattern, youtube_to_markdown_replacer, content)


def replace_latex_syntax(content: str) -> str:
    """
    Replace LaTeX expressions in the content by changing "\\" to "\\\".
    LaTeX expressions are found between $$ ... $$.
    """

    def latex_replacer(match: re.Match) -> str:
        latex_content = match.group(1)
        # Replace "\\" with "\\\\"
        updated_latex_content = latex_content.replace("\\\\", "\\\\\\\\")
        updated_latex_content = re.sub(r"\\\$", r"\\\\$", updated_latex_content)
        updated_latex_content = re.sub(r"\\\#", r"\\\\#", updated_latex_content)
        updated_latex_content = updated_latex_content.replace(
            "\\cellcolor", "\\colorbox"
        )
        updated_latex_content = re.sub(r"YellowOrange", r"orange", updated_latex_content)
        return f"$${updated_latex_content}$$"

    # Regex pattern to find LaTeX expressions between $$
    latex_pattern = re.compile(r"\$\$(.*?)\$\$", re.DOTALL)
    updated_content = re.sub(latex_pattern, latex_replacer, content)

    return updated_content


def insert_code_tabs(content: str) -> str:
    # Regex to find "#### Code" sections and insert `{{< code_tabs >}}` and `{{< /code_tabs >}}`
    # Match content after "#### Code"
    # until the next "#### " or "### " OR "## " end of file
    pattern = r"(#### Code\s*\n\n)(.*?)(?=\n## |\n### |\n#### |\Z)"

    def replacer(match):
        code_section = match.group(2).strip()
        # Wrap the code section with `{{< code_tabs >}}` and `{{< /code_tabs >}}`
        return f"{match.group(1)}{{{{< code_tabs >}}}}\n{code_section}\n{{{{< /code_tabs >}}}}"

    # Replace all matches in the content
    updated_content = re.sub(pattern, replacer, content, flags=re.DOTALL)

    return updated_content


def insert_related_problems(content: str) -> str:
    # Insert before the first '## Solution'
    pattern = r"(^|\n)(## Solution)"
    replacement = r"\1{{< related_problems_expander >}}\n\2"
    new_content, count = re.subn(pattern, replacement, content, count=1)
    if count == 0:
        # If '## Solution' not found, optionally insert at the end or skip
        pass
    return new_content


def strip_flagged_download_images(content: str, any_todo: bool = False) -> str:
    """Hide raster embeds the author has flagged as downloaded/not original.

    The vault keeps the embed (backlinks) next to a `<!-- TODO(user): ... -->`
    comment saying the image is a download. Until that is replaced, leave the
    image and the comment out of the generated site content.
    """
    todo = re.compile(r"<!--\s*TODO\(user\)")
    flagged = re.compile(r"." if any_todo else r"download|not an original|hash-named", re.I)
    image = re.compile(r"^\s*!(\[\[[^\]]+\]\]|\[[^\]]*\]\([^)]*\))\s*$")
    lines = content.split("\n")
    drop: set[int] = set()
    for i, line in enumerate(lines):
        if not (todo.search(line) and flagged.search(line)):
            continue
        drop.add(i)
        for j in range(max(0, i - 2), min(len(lines), i + 3)):
            if image.match(lines[j]) and "excalidraw" not in lines[j].lower():
                drop.add(j)
                if j + 2 < len(lines) and re.match(r"^#{4,6} Figure \d", lines[j + 2]):
                    drop.add(j + 2)
    return "\n".join(l for k, l in enumerate(lines) if k not in drop)


def convert_markdown_file_to_hugo_format(
    input_file_path: str,
    output_file_path: str,
    allowed_keys: set[str] = set(),
    file_name_to_alternate_link_dict: dict[str, str] = {},
    file_name_to_path_dict: dict[str, str] = {},
    slug_strip_prefixes: dict[str, str] = {},
    slug_overrides: dict[str, str] = {},
) -> None:
    post = frontmatter.load(input_file_path)
    post.content = strip_private_sections(post.content, input_file_path)
    # Check the exact post we emit, even if discovery or graph traversal was bypassed.
    if post.get("published") is not True:
        raise ValueError("Refusing to emit a note without published: true")
    try:
        change_front_matter(post, allowed_keys, input_file_path, file_name_to_path_dict)
    except Exception as e:
        logging.error(f"Error in front matter of {input_file_path}: {e}")
        raise e

    content = post.content
    section = get_hugo_section(input_file_path) or ""
    if section.startswith(("cs/system-design", "cs/network")):
        content = strip_flagged_download_images(content)
    elif section.startswith("cs/java"):
        # every TODO(user) in the Java vault flags a non-original image
        content = strip_flagged_download_images(content, any_todo=True)
    # replace wikilinks with markdown links
    new_content = replace_wikilinks_with_markdown_links(
        content,
        file_name_to_alternate_link_dict,
        input_file_path,
        file_name_to_path_dict,
        slug_strip_prefixes,
        slug_overrides,
    )
    # replace youtube links with hugo format
    new_content = replace_youtube_links_with_hugo_format_links(new_content)
    new_content = replace_latex_syntax(new_content)
    new_content = insert_code_tabs(new_content)

    # Insert related_posts partial if conditions are met
    hugo_section = get_hugo_section(input_file_path)
    if (
        hugo_section
        and hugo_section.startswith("cs/problems/")
        and post.metadata.get("related_problems")
    ):
        new_content = insert_related_problems(new_content)

    post.content = new_content

    output_dir = os.path.dirname(output_file_path)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    with open(output_file_path, "x", encoding="utf-8") as output_file:
        # Manually serialize the front matter and content
        front_matter_str = frontmatter.dumps(post)
        output_file.write(front_matter_str)


def slugify_filename(input_filename: str) -> str:
    # Lowercase the filename
    input_filename = input_filename.lower()

    # Find the first dot in the filename to determine where the extension starts
    first_dot_index = input_filename.find(".")

    # Separate the filename from the extension
    if first_dot_index != -1:
        filename_base = input_filename[:first_dot_index]
        file_extension = input_filename[first_dot_index:]
    else:
        filename_base = input_filename
        file_extension = ""

    # Replace any sequence of non-alphanumeric characters (except hyphens) with a hyphen
    slugified = re.sub(r"[^a-z0-9]+", "-", filename_base)

    # Return the slugified filename with the extension preserved
    return slugified + file_extension


def slugify_section(input: str) -> str:
    output = input.lower()

    # Replace spaces with a single hyphen
    output = re.sub(r"\s+", "-", output)

    return output


def _strip_slug_prefix(slug: str, hugo_section: str, slug_strip_prefixes: dict[str, str]) -> str:
    """Strip a configured course prefix from slug if the section matches a configured path."""
    for section_path, prefix in slug_strip_prefixes.items():
        if hugo_section == section_path or hugo_section.startswith(section_path + "/"):
            if slug.startswith(prefix):
                return slug[len(prefix):]
    return slug


def resolve_slug(
    note_name: str,
    hugo_section: str,
    slug_strip_prefixes: dict[str, str],
    slug_overrides: dict[str, str],
) -> str:
    """Resolve the final URL slug for a note via 3-tier priority:
    1. Per-file override  (slug frontmatter field)
    2. Auto-strip prefix  (slug_strip_prefixes config)
    3. Plain slugified filename
    """
    if note_name in slug_overrides:
        return slug_overrides[note_name]
    slug = slugify_filename(note_name)
    return _strip_slug_prefix(slug, hugo_section, slug_strip_prefixes)


def copy_markdown_files_in_hugo_format(
    reachable_links: set[str],
    notes_destination_dir: str,
    file_name_to_path_dict: dict[str, str],
    allowed_keys=set[str](),
):
    for link in reachable_links:
        logging.info(f"Converting ({link}) to hugo format")
        file_path = file_name_to_path_dict[link + ".md"]
        new_file_name = slugify_filename(link)
        new_file_name = new_file_name + ".md"
        new_path = os.path.join(notes_destination_dir, new_file_name)
        convert_markdown_file_to_hugo_format(file_path, new_path, allowed_keys)


def copy_markdown_files_using_hugo_section(
    reachable_links: list[str],
    hugo_content_dir: str,
    file_name_to_path_dict: dict[str, str],
    allowed_keys=set[str](),
    file_name_to_alternate_link_dict: dict[str, str] = {},
    slug_strip_prefixes: dict[str, str] = {},
):
    outputs = {}
    owners = {}
    conflicts = []

    def register(path, owner):
        try:
            claim(owners, path, owner)
        except ValueError as exc:
            conflicts.append(str(exc))

    content = Path(hugo_content_dir)
    if content.is_symlink():
        raise ValueError("Symlink in managed path")
    # Fresh staging tree contains only the manual writer at this point.
    for manual in sorted(content.rglob("*")):
        if manual.is_file():
            register(manual.relative_to(content), "manual")

    slug_overrides = {}
    for link in sorted(reachable_links):
        file_path = file_name_to_path_dict[link + ".md"]
        post = frontmatter.load(file_path)
        if post.get("published") is not True:
            raise ValueError("Refusing to plan a note without published: true")
        section = relative_path(post.get("hugo_section"))
        if post.get("slug") is not None:
            slug_overrides[link] = str(post["slug"])
        slug = resolve_slug(link, section.as_posix(), slug_strip_prefixes, slug_overrides)
        if relative_path(slug).name != slug:
            raise ValueError("Slug must be a single filename")
        path = section / (slug + ".md")
        register(path, "APNotes")
        outputs[file_path] = under(content, path)

    if conflicts:
        raise ValueError("\n".join(sorted(conflicts)))
    for file_path, new_path in outputs.items():
        convert_markdown_file_to_hugo_format(
            file_path,
            new_path,
            allowed_keys,
            file_name_to_alternate_link_dict,
            file_name_to_path_dict=file_name_to_path_dict,
            slug_strip_prefixes=slug_strip_prefixes,
            slug_overrides=slug_overrides,
        )
