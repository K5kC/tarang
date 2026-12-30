import frontmatter
import pytest

from obsidian_se_hugo.hugo_util import convert_date_to_iso


@pytest.mark.parametrize(
    ("raw", "time"),
    [
        ("2024-02-29", "00:00:00"),
        ("'2024-02-29'", "00:00:00"),
        ("2024-02-29 12:34", "12:34:00"),
        ("2024-02-29 12:34:56", "12:34:56"),
        ("'2024-02-29 12:34:56'", "12:34:56"),
    ],
)
def test_yaml_dates(raw, time):
    note = frontmatter.loads(f"---\ndate_modified: {raw}\n---\nLesson")
    assert convert_date_to_iso(note["date_modified"]) == f"2024-02-29T{time}Z"


@pytest.mark.parametrize("value", ["2024-02-30", "2024-01-01 25:00", "today", None, True])
def test_invalid_dates_stop_export(value):
    with pytest.raises(ValueError):
        convert_date_to_iso(value)
