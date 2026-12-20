"""Shared yt-dlp option builders — cookie handling, impersonation, and
format/dry-run option construction.

Extracted from worker.py to eliminate the 3x duplicated cookie/impersonation
block previously copy-pasted across DownloadWorker, PlaylistInspectWorker,
and FileSizeWorker, plus the duplicated format-opts and thumbnail-support
logic in DownloadWorker._build_opts / _thumbnail_supported /
_extra_postprocessors.

Also hosts is_playlist_url(), the shared URL classifier that decides whether
a URL is fetched as a whole playlist or as a single video.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, urlparse

# Enable every JS runtime yt-dlp knows about. Only "deno" is enabled by
# default upstream, but deno is rarely installed — without one, YouTube
# extraction falls back to the deprecated no-JS path (fewer formats,
# heavy throttling). Enabling node/bun/quickjs too lets yt-dlp pick the
# highest-priority runtime that is actually installed. Values are yt-dlp's
# per-runtime config dicts; an empty dict means "find it on PATH".
JS_RUNTIME_OPTS: dict = {
    "js_runtimes": {"deno": {}, "node": {}, "quickjs": {}, "bun": {}},
}


def build_cookie_opts(
    cookie_path: str | None,
    cookies_from_browser: bool,
) -> dict:
    """Return a dict of cookie + impersonation options for a yt-dlp opts dict.

    Callers do: ``opts.update(build_cookie_opts(cookie_path, cookies_from_browser))``

    Behavior matches the previous inline code:
      - cookies_from_browser=True → use browser cookies
      - cookie_path exists → use cookies file
      - impersonate=chrome is only added when cookies are in use
        (YouTube works fine without it; only Instagram/Vimeo need it)
    """
    opts: dict = {}
    if cookies_from_browser:
        opts["cookiesfrombrowser"] = ("chrome",)
    elif cookie_path and Path(cookie_path).exists():
        opts["cookiefile"] = cookie_path

    needs_impersonation = cookies_from_browser or bool(
        cookie_path and Path(cookie_path).exists()
    )
    if needs_impersonation:
        try:
            from curl_cffi.requests import Session as _CurlSession  # noqa: F401

            opts["impersonate"] = "chrome"
        except ImportError:
            pass

    return opts


# ---------------------------------------------------------------------------
# Thumbnail support
# ---------------------------------------------------------------------------

def _thumbnail_supported(audio_only: bool, container: str) -> bool:
    """Return True if the target container reliably supports embedded cover art.

    Mirrors the original DownloadWorker._thumbnail_supported() method.
    Uses the canonical container lists from constants.py; opus needs mutagen
    (pinned) for Ogg cover embedding — yt-dlp's EmbedThumbnail path for
    ogg/opus/flac raises without it — and webm (video) is excluded since it
    does not reliably support thumbnail embedding.
    """
    if audio_only:
        return container in {"mp3", "m4a", "opus"}
    return container in {"mp4", "mkv"}


# ---------------------------------------------------------------------------
# Extra postprocessors (metadata + thumbnail)
# ---------------------------------------------------------------------------

def _extra_postprocessors(
    embed_metadata: bool,
    embed_thumbnail: bool,
    audio_only: bool,
    container: str,
) -> list[dict]:
    """Build metadata/thumbnail postprocessors shared by audio and video paths.

    Order matters: FFmpegMetadata must run before EmbedThumbnail so the
    cover art survives the metadata rewrite.

    Mirrors the original DownloadWorker._extra_postprocessors() method.
    """
    pps: list[dict] = []
    if embed_metadata:
        # FFmpegMetadata already prefers YouTube's music fields when present:
        # it maps %(track)s -> title and %(artist)s -> artist automatically,
        # falling back to the raw video title only when no music metadata
        # exists. We deliberately avoid MetadataParser/INTERPRET here because
        # it overwrites the infodict title with "NA" when %(track)s is empty,
        # which corrupts both the output filename and the title tag.
        pps.append({"key": "FFmpegMetadata", "add_metadata": True})
    if embed_thumbnail and _thumbnail_supported(audio_only, container):
        pps.append({"key": "EmbedThumbnail", "already_have_thumbnail": False})
    return pps


# ---------------------------------------------------------------------------
# Format / full opts construction for DownloadWorker
# ---------------------------------------------------------------------------

_CODEC_BY_CONTAINER: dict[str, str] = {"mp3": "mp3", "m4a": "aac", "opus": "opus"}


def build_format_opts(
    *,
    audio_only: bool,
    height: int | None,
    container: str,
    bitrate: int,
    embed_metadata: bool,
    embed_thumbnail: bool,
    outdir: str,
    archive_path: str | None,
    playlist: bool,
    playlist_items: str | None = None,
    filename_template: str | None = None,
    subtitles: bool = False,
) -> dict:
    """Construct the base yt-dlp opts dict for a download.

    Handles the audio-only vs video branch logic that was previously inlined
    in DownloadWorker._build_opts(), including format selection, outtmpl,
    postprocessors, download_archive, and noplaylist.

    Optional new knobs:

    - *playlist_items* — pass through to yt-dlp's ``playlist_items`` (e.g.
      ``"1,3,5-10"``) to download only chosen entries of a playlist.
    - *filename_template* — a custom output filename pattern (no directory);
      the default is ``%(title)s [%(height)sp].%(ext)s`` for video and
      ``%(title)s.%(ext)s`` for audio. Must contain ``%(ext)s``.
    - *subtitles* — download subtitles (auto-generated included, English plus
      any available) alongside the media file.
    """
    opts: dict = {
        "noplaylist": not playlist,
        "quiet": True,
        "no_warnings": True,
    }
    opts.update(JS_RUNTIME_OPTS)
    if archive_path:
        opts["download_archive"] = archive_path
    if playlist_items:
        opts["playlist_items"] = playlist_items
    if subtitles:
        opts.update({
            "writesubtitles": True,
            "writeautomaticsub": True,
            "subtitleslangs": ["en", "*"],
        })

    extra_pps = _extra_postprocessors(embed_metadata, embed_thumbnail, audio_only, container)

    # Download the thumbnail file so EmbedThumbnail has something to embed.
    if embed_thumbnail and _thumbnail_supported(audio_only, container):
        opts["writethumbnail"] = True

    if audio_only:
        codec = _CODEC_BY_CONTAINER.get(container, "mp3")
        default_tmpl = "%(title)s.%(ext)s"
        opts.update({
            "format": "ba/b",
            # Use %(ext)s — FFmpegExtractAudio rewrites the extension after
            # conversion, so hardcoding it here causes a double extension
            # (e.g. "title.m4a.m4a").
            "outtmpl": str(Path(outdir) / (filename_template or default_tmpl)),
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": codec,
                "preferredquality": str(bitrate),
            }] + extra_pps,
        })
        return opts

    # Video path
    if height:
        fmt = f"bv*[height<={height}]+ba/b[height<={height}]/b"
    else:
        fmt = "bv*+ba/b"
    default_tmpl = "%(title)s [%(height)sp].%(ext)s"
    opts.update({
        "format": fmt,
        "merge_output_format": container,
        "outtmpl": str(Path(outdir) / (filename_template or default_tmpl)),
    })
    if extra_pps:
        opts["postprocessors"] = extra_pps
    return opts


# ---------------------------------------------------------------------------
# Dry-run opts for metadata inspection (FileSizeWorker)
# ---------------------------------------------------------------------------

def build_dry_opts(
    audio_only: bool,
    cookie_path: str | None,
    cookies_from_browser: bool,
) -> dict:
    """Construct yt-dlp opts for a metadata-only extraction (skip_download=True).

    Recovered from the original FileSizeWorker.run() inline logic: builds a
    quiet dry-run opts dict with cookie/impersonation support and the
    appropriate format selection.
    """
    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
    }
    opts.update(JS_RUNTIME_OPTS)
    opts.update(build_cookie_opts(cookie_path, cookies_from_browser))

    if audio_only:
        opts["format"] = "ba/b"
    else:
        opts["format"] = "bv*+ba/b"
    return opts


# ---------------------------------------------------------------------------
# URL classification
# ---------------------------------------------------------------------------

def is_playlist_url(url: str) -> bool:
    """Return True when *url* should be fetched as a whole playlist.

    A URL pointing at a single video while merely carrying a ``list=``
    parameter (youtube.com/watch?v=X&list=Y, youtu.be/X?list=Y — a video
    opened from inside a playlist page) is NOT a playlist: the download then
    passes noplaylist=True so yt-dlp fetches exactly that one video.
    Only URLs that are themselves playlist pages (youtube.com/playlist?list=Y)
    are classified as playlists.
    """
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if not host:
        return False
    query = parse_qs(parsed.query)

    is_youtube = host in ("youtu.be", "youtube.com") or host.endswith(".youtube.com")

    if is_youtube:
        if "list" not in query:
            return False
        if "v" in query:  # watch?v=X&list=Y → single video
            return False
        # youtu.be/ID?list=Y → single video; anything else here is a
        # playlist?list=... page
        return not (host == "youtu.be" and (parsed.path or "").strip("/"))

    # Non-YouTube hosts: legacy heuristic — list= param marks a playlist
    return "list=" in url and host in (
        "vimeo.com", "player.vimeo.com",
        "instagram.com", "www.instagram.com",
        "dailymotion.com", "www.dailymotion.com",
    )