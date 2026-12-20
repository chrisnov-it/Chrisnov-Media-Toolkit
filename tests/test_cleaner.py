"""Tests for app.cleaner — title cleaning, tag parsing, rename, discovery."""

import sys
import time
from pathlib import Path

import pytest

from app.cleaner import (
    DEFAULT_CLEAN_TAGS,
    clean_title,
    discover_new_files,
    parse_tag_list,
    rename_with_cleanup,
)

# -- parse_tag_list ---------------------------------------------------------

class TestParseTagList:
    def test_simple_comma_separated(self):
        assert parse_tag_list("HD, MV, Live") == ["HD", "MV", "Live"]

    def test_strips_whitespace(self):
        assert parse_tag_list("  HD  ,   Live  ") == ["HD", "Live"]

    def test_drops_empty_entries(self):
        assert parse_tag_list("HD,, ,Live,") == ["HD", "Live"]

    def test_empty_string(self):
        assert parse_tag_list("") == []

    def test_whitespace_only(self):
        assert parse_tag_list("   ") == []

    def test_single_tag(self):
        assert parse_tag_list("Official Music Video") == ["Official Music Video"]


# -- clean_title ------------------------------------------------------------

class TestCleanTitle:
    """Test the title-cleaning regex chain against common real-world shapes."""

    @pytest.mark.parametrize("title,expected", [
        # Bracketed English tag
        ("Song Title (Official Music Video)", "Song Title"),
        ("Song Title [Official Video]",       "Song Title"),
        ("Song Title (Official Lyric Video)", "Song Title"),
        ("Song Title (Lyrics)",               "Song Title"),
        ("Song Title [Lyrics]",               "Song Title"),
        # Indonesian tags
        ("Lagu Bagus (Video Lirik)",          "Lagu Bagus"),
        ("Lagu Bagus [Lirik]",                "Lagu Bagus"),
        # Version / format markers
        ("Song Title (Studio Version)",       "Song Title"),
        ("Song Title (Album Version)",        "Song Title"),
        ("Song Title (Clean Version)",        "Song Title"),
        ("Song Title (Explicit Version)",     "Song Title"),
        ("Song Title (Radio Edit)",           "Song Title"),
        ("Song Title (Single Edit)",          "Song Title"),
        ("Song Title (Instrumental)",         "Song Title"),
        ("Song Title (Instrumental Version)", "Song Title"),
        ("Song Title (A Cappella)",           "Song Title"),
        ("Song Title (Acapella)",             "Song Title"),
        ("Song Title (Unplugged)",            "Song Title"),
        ("Song Title (Piano Version)",        "Song Title"),
        ("Song Title (Full Song)",            "Song Title"),
        ("Song Title (Full Video)",           "Song Title"),
        # Quality markers
        ("Song Title [8K]",         "Song Title"),
        ("Song Title [UHD]",        "Song Title"),
        ("Song Title [Ultra HD]",   "Song Title"),
        ("Song Title [HDR]",        "Song Title"),
        ("Song Title (High Quality)", "Song Title"),
        # Mixed forms
        ("Song Title (M/V)",        "Song Title"),
        ("Song Title (Video Clip)", "Song Title"),
        # Spanish / Portuguese
        ("Canción (En Vivo)",       "Canción"),
        ("Música (Ao Vivo)",        "Música"),
        ("Canción (Letra)",         "Canción"),
        ("Canción (Videoclip)",     "Canción"),
        # Separator forms
        ("Artist - Song | Official Music Video", "Artist - Song"),
        ("Artist - Song / Lyric Video",          "Artist - Song"),
        ("Song Name | ()",                       "Song Name"),
        ("Song Name | ( ) | Artist",             "Song Name - Artist"),
        ("Song  |  Official Video  |  Artist",   "Song - Artist"),
        # Multiple tags in one title
        ("Song (Official Music Video) [HD]",   "Song"),
        ("Song (Studio Version) [HDR]",        "Song"),
        # No tag — title unchanged
        ("Just A Song", "Just A Song"),
        # Empty
        ("", ""),
        # Pickup the non-bracketed tail
        ("Song - Official Music Video",        "Song"),
    ])
    def test_common_shapes(self, title, expected):
        assert clean_title(title, DEFAULT_CLEAN_TAGS) == expected

    @pytest.mark.parametrize("title", [
        # Words that must NOT be treated as fluff when they are part of a
        # real name — bare common words are deliberately not in the defaults.
        "Clean Bandit - Rather Be",
        "The Single Life",
        "Video Games",
        "Original Broadway Cast",
        "Studio Ghibli Medley",
        "Piano Man",
        "Radioactive",
        "High Hopes",
        "Album One",
    ])
    def test_real_names_survive(self, title):
        assert clean_title(title, DEFAULT_CLEAN_TAGS) == title

    def test_longest_tag_wins_first(self):
        """'Official Music Video' must beat 'Music Video'. If shorter comes
        first, the longer pattern has nothing left to match."""
        title = "Song Title (Official Music Video)"
        out = clean_title(title, ["Music Video", "Official Music Video"])
        assert out == "Song Title"

        out_reversed = clean_title(title, ["Official Music Video", "Music Video"])
        assert out_reversed == "Song Title"

    def test_unclosed_bracket_at_end(self):
        out = clean_title("Song Title (Official Music Video", DEFAULT_CLEAN_TAGS)
        assert out == "Song Title"

    def test_unclosed_bracket_at_start(self):
        out = clean_title("(Official Music Video) Song Title", DEFAULT_CLEAN_TAGS)
        assert out == "Song Title"

    def test_custom_tags(self):
        """Tags list is configurable — should respect whatever's passed."""
        out = clean_title("Hello (sample)", ["sample"])
        assert out == "Hello"

    def test_case_insensitive(self):
        out = clean_title("song (official music video)", DEFAULT_CLEAN_TAGS)
        assert out == "song"

    def test_orphan_brackets_cleaned_up(self):
        """A bare '(' or ')' left behind after stripping should be removed."""
        out = clean_title("Song Title [", DEFAULT_CLEAN_TAGS)
        assert "[" not in out and "(" not in out

    def test_trailing_separator_stripped(self):
        out = clean_title("Song Title - ", DEFAULT_CLEAN_TAGS)
        assert not out.endswith(" -")
        assert not out.endswith("-")

    @pytest.mark.parametrize("title,tag,expected", [
        # The raw-tag fallback (rule 5) used to run with no word boundaries,
        # so the tag "Live" ate the "Live" inside "Alive", "HD" the "HD" in
        # "UHD", etc. It must only match as a whole word.
        ("Alive Again",        "Live",  "Alive Again"),
        ("UHD Movie Night",    "HD",    "UHD Movie Night"),
        ("Topical News",       "Topic", "Topical News"),
        ("Audiobook Sampler",  "Audio", "Audiobook Sampler"),
    ])
    def test_bare_fallback_is_word_bounded(self, title, tag, expected):
        assert clean_title(title, [tag]) == expected

    def test_bracketed_and_separator_forms_still_stripped(self):
        """The word-bounded fallback must not break the real use cases."""
        assert clean_title("Song (Live)", ["Live"]) == "Song"
        assert clean_title("Song - Live", ["Live"]) == "Song"


# -- rename_with_cleanup ---------------------------------------------------

class TestRenameWithCleanup:
    def test_returns_none_when_tags_none(self, tmp_path: Path):
        f = tmp_path / "Song (Official Music Video).mp3"
        f.write_text("x")
        assert rename_with_cleanup(f, None) is None

    def test_returns_none_when_tags_empty(self, tmp_path: Path):
        f = tmp_path / "Song (Official Music Video).mp3"
        f.write_text("x")
        assert rename_with_cleanup(f, []) is None

    def test_returns_none_when_no_cleanup_needed(self, tmp_path: Path):
        f = tmp_path / "Song Title.mp3"
        f.write_text("x")
        assert rename_with_cleanup(f, DEFAULT_CLEAN_TAGS) is None

    def test_returns_none_when_file_missing(self, tmp_path: Path):
        f = tmp_path / "does-not-exist.mp3"
        assert rename_with_cleanup(f, DEFAULT_CLEAN_TAGS) is None

    def test_renames_file(self, tmp_path: Path):
        f = tmp_path / "Song (Official Music Video).mp3"
        f.write_text("x")
        out = rename_with_cleanup(f, DEFAULT_CLEAN_TAGS)
        assert out is not None
        assert out == tmp_path / "Song.mp3"
        assert out.exists()
        assert not f.exists()

    def test_collision_adds_numeric_suffix(self, tmp_path: Path):
        (tmp_path / "Song (Official Music Video).mp3").write_text("old")
        new = tmp_path / "Song.mp3"
        new.write_text("collision")
        out = rename_with_cleanup(tmp_path / "Song (Official Music Video).mp3",
                                  DEFAULT_CLEAN_TAGS)
        assert out is not None
        assert out.parent == tmp_path
        # "Song.mp3" is already taken, so the counter must hand out exactly
        # "Song (1).mp3" — the first free suffix, not just any number.
        assert out.name == "Song (1).mp3"
        assert out.read_text() == "old"

    def test_handles_path_string(self, tmp_path: Path):
        f = tmp_path / "Song (Official Music Video).mp3"
        f.write_text("x")
        out = rename_with_cleanup(str(f), DEFAULT_CLEAN_TAGS)
        assert out is not None
        assert out.exists()


# -- discover_new_files ----------------------------------------------------

class TestDiscoverNewFiles:
    def test_returns_files_newer_than_cutoff(self, tmp_path: Path):
        old = tmp_path / "old.mp3"
        new = tmp_path / "new.mp3"
        old.write_text("a")
        new.write_text("b")

        # Backdate 'old' to two seconds before the cutoff, but 'new' stays at now
        cutoff = time.time() - 1
        import os
        os.utime(old, (cutoff - 10, cutoff - 10))

        found = discover_new_files(tmp_path, cutoff, {"mp3"})
        names = sorted(p.name for p in found)
        assert names == ["new.mp3"]

    def test_filters_by_extension(self, tmp_path: Path):
        cutoff = time.time() - 60
        for name in ("a.mp3", "b.txt", "c.MP3", "d.m4a"):
            (tmp_path / name).write_text("x")

        found = discover_new_files(tmp_path, cutoff, {"mp3"})
        names = sorted(p.name for p in found)
        # case-insensitive match
        assert "a.mp3" in names
        assert "d.m4a" not in names
        assert "b.txt" not in names

    def test_nonexistent_outdir_returns_empty(self, tmp_path: Path):
        ghost = tmp_path / "does-not-exist"
        assert discover_new_files(ghost, time.time() - 60, {"mp3"}) == []

    def test_skip_directories(self, tmp_path: Path):
        cutoff = time.time() - 60
        sub = tmp_path / "subdir"
        sub.mkdir()
        (sub / "nested.mp3").write_text("x")
        (tmp_path / "top.mp3").write_text("y")

        found = discover_new_files(tmp_path, cutoff, {"mp3"})
        names = [p.name for p in found]
        assert "top.mp3" in names
        assert "nested.mp3" not in names

    @pytest.mark.skipif(
        sys.platform != "win32",
        reason="st_ctime is creation time only on Windows",
    )
    def test_pre_existing_file_not_found_even_if_touched(self, tmp_path: Path):
        """A file that existed before the batch must not be reported, even
        when another process bumps its mtime while we download — renaming it
        would clobber something the app never created."""
        import os

        pre = tmp_path / "pre.mp3"
        pre.write_text("x")
        born = pre.stat().st_ctime  # Windows: creation time

        # Simulate a touch during the batch: mtime moves past the cutoff while
        # the file itself was created before it.
        os.utime(pre, (born + 10, born + 10))
        assert pre.stat().st_mtime >= born + 5 - 1

        # Control: cutoff before creation → discovered normally.
        assert [p.name for p in discover_new_files(tmp_path, born - 5, {"mp3"})] == ["pre.mp3"]
        # Cutoff after creation → excluded by the creation-time check.
        assert discover_new_files(tmp_path, born + 5, {"mp3"}) == []
