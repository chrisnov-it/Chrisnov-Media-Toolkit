"""Unit tests for app/archives.py — skip-duplicates archive file helpers."""

from pathlib import Path

from app.archives import read_archive, remove_entries, write_archive


def _archive(tmp_path: Path, lines: list[str]) -> Path:
    p = tmp_path / "archive_audio.txt"
    write_archive(p, lines)
    return p


class TestReadArchive:
    def test_missing_file_returns_empty(self, tmp_path):
        assert read_archive(tmp_path / "nope.txt") == []

    def test_reads_non_empty_stripped_lines(self, tmp_path):
        p = _archive(tmp_path, ["youtube abc", "  ", "vimeo 123"])
        assert read_archive(p) == ["youtube abc", "vimeo 123"]

    def test_skips_blank_lines(self, tmp_path):
        p = _archive(tmp_path, ["", "  ", "youtube x", ""])
        assert read_archive(p) == ["youtube x"]


class TestWriteArchive:
    def test_round_trip(self, tmp_path):
        p = tmp_path / "a.txt"
        write_archive(p, ["youtube abc", "vimeo 123"])
        assert read_archive(p) == ["youtube abc", "vimeo 123"]

    def test_writes_trailing_newline(self, tmp_path):
        p = tmp_path / "a.txt"
        write_archive(p, ["youtube abc"])
        assert p.read_text(encoding="utf-8") == "youtube abc\n"

    def test_creates_parent_dirs(self, tmp_path):
        p = tmp_path / "sub" / "dir" / "a.txt"
        write_archive(p, ["youtube abc"])
        assert p.exists()


class TestRemoveEntries:
    def test_removes_matching_entries(self, tmp_path):
        p = _archive(tmp_path, ["youtube abc", "youtube def", "vimeo 123"])
        removed = remove_entries(p, {"youtube abc"})
        assert removed == 1
        assert read_archive(p) == ["youtube def", "vimeo 123"]

    def test_absent_entries_ignored(self, tmp_path):
        p = _archive(tmp_path, ["youtube abc"])
        assert remove_entries(p, {"youtube zzz"}) == 0
        assert read_archive(p) == ["youtube abc"]

    def test_remove_all_empty_file(self, tmp_path):
        p = _archive(tmp_path, ["youtube abc", "youtube def"])
        assert remove_entries(p, {"youtube abc", "youtube def"}) == 2
        assert read_archive(p) == []
