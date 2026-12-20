"""Skip-duplicates archive file helpers (pure, Qt-free).

Each archive file stores one video per line in yt-dlp's format, e.g.
``youtube Ls63tfMgE5A``. The Downloader writes these via yt-dlp's
``download_archive``; this module is the read/manage side used by the
Archives manager dialog so users can see what is recorded and remove
entries (to allow a previously-downloaded video to download again).
"""

from __future__ import annotations

from pathlib import Path

from .constants import CONFIG_DIR

#: Archive filename per download mode.
ARCHIVE_FILES = {
    "audio": "archive_audio.txt",
    "video": "archive_video.txt",
}


def archive_path(mode: str) -> Path:
    """Return the archive file path for *mode* ("audio" | "video")."""
    return CONFIG_DIR / ARCHIVE_FILES[mode]


def read_archive(path: str | Path) -> list[str]:
    """Return the non-empty, stripped lines of an archive file.

    Missing/unreadable files yield [] — the archives are optional and are
    created lazily by yt-dlp on the first download.
    """
    try:
        return [
            line.strip()
            for line in Path(path).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    except OSError:
        return []


def write_archive(path: str | Path, lines: list[str]) -> None:
    """Atomically write archive entries (one per line, trailing newline)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    payload = "".join(line + "\n" for line in lines if line.strip())
    tmp.write_text(payload, encoding="utf-8")
    tmp.replace(p)


def remove_entries(path: str | Path, to_remove: set[str]) -> int:
    """Remove *to_remove* entries from the archive file; return how many
    were actually removed (absent entries are ignored)."""
    current = read_archive(path)
    removed = {e for e in current if e in to_remove}
    if removed:
        write_archive(path, [e for e in current if e not in removed])
    return len(removed)
