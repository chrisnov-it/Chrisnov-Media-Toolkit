"""Tests for app.yt_dlp_opts — cookie/impersonation option builders, format
opts, dry-run opts, and thumbnail/postprocessor helpers.

These cover the logic extracted out of worker.py during the workers refactor,
including the corrected yt-dlp option keys (cookiefile / cookiesfrombrowser).
"""

import sys

from app.yt_dlp_opts import (
    _extra_postprocessors,
    _thumbnail_supported,
    build_cookie_opts,
    build_dry_opts,
    build_format_opts,
    is_playlist_url,
)

# -- build_cookie_opts -------------------------------------------------------

class TestBuildCookieOpts:
    def test_browser_cookies(self):
        opts = build_cookie_opts(None, True)
        assert opts["cookiesfrombrowser"] == ("chrome",)
        assert opts["impersonate"] == "chrome"

    def test_cookie_file_when_exists(self, tmp_path):
        f = tmp_path / "cookies.txt"
        f.write_text("x")
        opts = build_cookie_opts(str(f), False)
        assert opts["cookiefile"] == str(f)
        assert opts["impersonate"] == "chrome"

    def test_missing_cookie_file_ignored(self, tmp_path):
        ghost = str(tmp_path / "nope.txt")
        assert build_cookie_opts(ghost, False) == {}

    def test_nothing_configured_yields_empty(self):
        assert build_cookie_opts(None, False) == {}

    def test_no_impersonation_without_curl_cffi(self, tmp_path, monkeypatch):
        f = tmp_path / "cookies.txt"
        f.write_text("x")
        # Force the optional curl_cffi import to fail → no impersonate key.
        monkeypatch.setitem(sys.modules, "curl_cffi.requests", None)
        opts = build_cookie_opts(str(f), False)
        assert "impersonate" not in opts
        assert opts["cookiefile"] == str(f)


# -- _thumbnail_supported ----------------------------------------------------

class TestThumbnailSupported:
    def test_audio_containers(self):
        assert _thumbnail_supported(True, "mp3") is True
        assert _thumbnail_supported(True, "m4a") is True
        # opus is supported now that mutagen is pinned (Ogg cover embedding
        # raises in yt-dlp without it)
        assert _thumbnail_supported(True, "opus") is True
        assert _thumbnail_supported(True, "aac") is False

    def test_video_containers(self):
        assert _thumbnail_supported(False, "mp4") is True
        assert _thumbnail_supported(False, "mkv") is True
        assert _thumbnail_supported(False, "webm") is False


# -- _extra_postprocessors ----------------------------------------------------

class TestExtraPostprocessors:
    def test_metadata_only(self):
        pps = _extra_postprocessors(True, False, True, "mp3")
        assert [p["key"] for p in pps] == ["FFmpegMetadata"]

    def test_metadata_runs_before_thumbnail(self):
        pps = _extra_postprocessors(True, True, True, "mp3")
        assert [p["key"] for p in pps] == ["FFmpegMetadata", "EmbedThumbnail"]

    def test_thumbnail_skipped_for_unsupported_container(self):
        assert _extra_postprocessors(False, True, False, "webm") == []

    def test_nothing_when_all_disabled(self):
        assert _extra_postprocessors(False, False, False, "mp4") == []

# -- build_format_opts -------------------------------------------------------

def _audio_opts(**kw):
    base = {
        "audio_only": True, "height": None, "container": "mp3", "bitrate": 192,
        "embed_metadata": False, "embed_thumbnail": False, "outdir": "/out",
        "archive_path": None, "playlist": False,
    }
    base.update(kw)
    return build_format_opts(**base)


class TestBuildFormatOpts:
    def test_noplaylist_default(self):
        assert _audio_opts()["noplaylist"] is True

    def test_playlist_sets_noplaylist_false(self):
        assert _audio_opts(playlist=True)["noplaylist"] is False

    def test_audio_format_and_outtmpl(self):
        opts = _audio_opts()
        assert opts["format"] == "ba/b"
        assert opts["outtmpl"].endswith("%(title)s.%(ext)s")

    def test_audio_codec_by_container(self):
        assert _audio_opts(container="m4a")["postprocessors"][0]["preferredcodec"] == "aac"
        assert _audio_opts(container="opus")["postprocessors"][0]["preferredcodec"] == "opus"
        assert _audio_opts(container="mp3")["postprocessors"][0]["preferredcodec"] == "mp3"

    def test_audio_bitrate(self):
        pp = _audio_opts(bitrate=320)["postprocessors"][0]
        assert pp["preferredquality"] == "320"
        assert pp["key"] == "FFmpegExtractAudio"

    def test_archive_path(self):
        opts = _audio_opts(archive_path="/x/arch.txt")
        assert opts["download_archive"] == "/x/arch.txt"

    def test_video_format_with_height(self):
        opts = build_format_opts(
            audio_only=False, height=720, container="mp4", bitrate=0,
            embed_metadata=False, embed_thumbnail=False, outdir="/out",
            archive_path=None, playlist=False,
        )
        assert opts["format"] == "bv*[height<=720]+ba/b[height<=720]/b"
        assert opts["merge_output_format"] == "mp4"
        assert "[%(height)sp]" in opts["outtmpl"]

    def test_video_format_without_height(self):
        opts = build_format_opts(
            audio_only=False, height=None, container="mp4", bitrate=0,
            embed_metadata=False, embed_thumbnail=False, outdir="/out",
            archive_path=None, playlist=False,
        )
        assert opts["format"] == "bv*+ba/b"

    def test_writethumbnail_when_supported(self):
        opts = _audio_opts(embed_thumbnail=True, container="mp3")
        assert opts["writethumbnail"] is True

    def test_writethumbnail_enabled_for_opus_now(self):
        opts = _audio_opts(embed_thumbnail=True, container="opus")
        assert opts["writethumbnail"] is True

    def test_writethumbnail_skipped_for_unsupported_container(self):
        opts = _audio_opts(embed_thumbnail=True, container="aac")
        assert "writethumbnail" not in opts

    def test_custom_filename_template_video(self):
        opts = build_format_opts(
            audio_only=False, height=None, container="mp4", bitrate=0,
            embed_metadata=False, embed_thumbnail=False, outdir="/out",
            archive_path=None, playlist=False,
            filename_template="%(title)s [%(id)s].%(ext)s",
        )
        assert opts["outtmpl"].endswith("%(title)s [%(id)s].%(ext)s")

    def test_custom_filename_template_audio(self):
        opts = _audio_opts(filename_template="%(artist)s - %(title)s.%(ext)s")
        assert opts["outtmpl"].endswith("%(artist)s - %(title)s.%(ext)s")

    def test_subtitles_opts_enabled(self):
        opts = _audio_opts(subtitles=True)
        assert opts["writesubtitles"] is True
        assert opts["writeautomaticsub"] is True
        assert "en" in opts["subtitleslangs"]

    def test_subtitles_absent_by_default(self):
        opts = _audio_opts()
        assert "writesubtitles" not in opts

    def test_playlist_items_passthrough(self):
        opts = _audio_opts(playlist=True, playlist_items="1,3,5-10")
        assert opts["playlist_items"] == "1,3,5-10"

    def test_no_playlist_items_by_default(self):
        assert "playlist_items" not in _audio_opts()


# -- build_dry_opts ----------------------------------------------------------

class TestBuildDryOpts:
    def test_audio_only_format(self):
        opts = build_dry_opts(True, None, False)
        assert opts["skip_download"] is True
        assert opts["format"] == "ba/b"
        assert opts["quiet"] is True and opts["no_warnings"] is True

    def test_video_format(self):
        opts = build_dry_opts(False, None, False)
        assert opts["format"] == "bv*+ba/b"

    def test_merges_cookie_opts(self, tmp_path):
        f = tmp_path / "cookies.txt"
        f.write_text("x")
        opts = build_dry_opts(False, str(f), False)
        assert opts["cookiefile"] == str(f)


# -- is_playlist_url ---------------------------------------------------------

class TestIsPlaylistUrl:
    def test_youtube_watch_with_list_is_single_video(self):
        # A video opened from inside a playlist page — must NOT fetch the playlist
        assert is_playlist_url("https://www.youtube.com/watch?v=abc123&list=PLxyz") is False

    def test_youtube_playlist_page(self):
        assert is_playlist_url("https://www.youtube.com/playlist?list=PLxyz") is True

    def test_bare_youtube_host_playlist(self):
        assert is_playlist_url("https://youtube.com/playlist?list=PLxyz") is True

    def test_youtu_be_video_with_list(self):
        assert is_playlist_url("https://youtu.be/abc123?list=PLxyz") is False

    def test_music_youtube_watch_with_list(self):
        assert is_playlist_url("https://music.youtube.com/watch?v=abc123&list=RDxyz") is False

    def test_music_youtube_playlist_page(self):
        assert is_playlist_url("https://music.youtube.com/playlist?list=RDxyz") is True

    def test_watch_without_list(self):
        assert is_playlist_url("https://www.youtube.com/watch?v=abc123") is False

    def test_param_order_reversed(self):
        assert is_playlist_url("https://www.youtube.com/watch?list=PLxyz&v=abc123") is False

    def test_vimeo_album_with_list(self):
        # Non-YouTube hosts keep the legacy list= heuristic
        assert is_playlist_url("https://vimeo.com/album/1?list=x") is True

    def test_vimeo_plain_video(self):
        assert is_playlist_url("https://vimeo.com/123456") is False

    def test_unknown_host_ignored(self):
        assert is_playlist_url("https://example.com/watch?v=abc&list=PLxyz") is False

    def test_no_host(self):
        assert is_playlist_url("not a url") is False

