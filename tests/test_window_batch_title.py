"""Unit tests for MainWindow batch-title ownership.

Multiple tabs can run batches at once (download + convert); the window
title must follow the most recently started batch and only show "Done"
when nothing else is still running. These handlers are exercised with a
lightweight stand-in that exposes just the attributes/methods they touch,
so no QApplication or full widget tree is needed.
"""

from app.window import MainWindow


class _FakeTab:
    def __init__(self, active: bool = False):
        self.active = active
        self.is_active = active


class _FakeWindow:
    def __init__(self):
        self._base_title = "Chrisnov Media Toolkit v9"
        self._title_owner = None
        self._active_batch_pct: dict = {}
        self.download_tab = _FakeTab()
        self.audio_tab = _FakeTab()
        self.video_tab = _FakeTab()
        self._title = self._base_title

    def windowTitle(self) -> str:
        return self._title

    def setWindowTitle(self, text: str) -> None:
        self._title = text


def _make(monkeypatch):
    monkeypatch.setattr("app.window.QApplication.alert", lambda *a, **k: None)
    monkeypatch.setattr("app.window.notify_finished", lambda *a, **k: None)
    return _FakeWindow()


def test_started_sets_owner_and_resets_title(monkeypatch):
    w = _make(monkeypatch)
    w.setWindowTitle("✓ Done (1/1) — base")
    tab = _FakeTab(True)
    MainWindow._on_batch_started(w, tab)
    assert w._title_owner is tab
    assert w.windowTitle() == w._base_title


def test_progress_only_updates_owner_title(monkeypatch):
    w = _make(monkeypatch)
    owner = _FakeTab(True)
    other = _FakeTab(True)
    MainWindow._on_batch_started(w, owner)
    w.audio_tab = other
    # Non-owner progress must not change the title.
    MainWindow._on_batch_progress(w, 42, other)
    assert w.windowTitle() == w._base_title
    # Owner progress sets the live percentage.
    MainWindow._on_batch_progress(w, 55, owner)
    assert w.windowTitle() == "55% — " + w._base_title


def test_finish_of_owner_with_no_other_batch_shows_done(monkeypatch):
    w = _make(monkeypatch)
    owner = _FakeTab(True)
    MainWindow._on_batch_started(w, owner)
    MainWindow._on_batch_progress(w, 100, owner)
    MainWindow._on_batch_finished(w, 3, 5, owner)
    assert w.windowTitle() == "✓ Done (3/5) — " + w._base_title


def test_finish_of_owner_with_other_batch_keeps_progress(monkeypatch):
    w = _make(monkeypatch)
    owner = _FakeTab(True)
    still = _FakeTab(True)
    w.audio_tab = still
    MainWindow._on_batch_started(w, owner)
    MainWindow._on_batch_progress(w, 100, owner)
    MainWindow._on_batch_finished(w, 2, 2, owner)
    # Another batch is still running: no "Done" stamp over it.
    assert "✓ Done" not in w.windowTitle()


def test_finish_of_non_owner_leaves_owner_title(monkeypatch):
    w = _make(monkeypatch)
    owner = _FakeTab(True)
    other = _FakeTab(True)
    MainWindow._on_batch_started(w, owner)
    w.audio_tab = other
    MainWindow._on_batch_progress(w, 60, owner)
    MainWindow._on_batch_finished(w, 1, 1, other)
    assert w.windowTitle() == "60% — " + w._base_title
