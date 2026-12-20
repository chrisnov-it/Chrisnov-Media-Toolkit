# Browser helper (experimental)

The app can queue URLs from your browser through a small localhost HTTP
endpoint. This is an experimental, developer-oriented feature — it may
change or be removed, and everything stays on `127.0.0.1`.

## How it works

- The app runs a tiny HTTP server on `127.0.0.1:8765` (only when you turn
  the helper on).
- It exposes two endpoints:
  - `GET /health` → `{"ok": true}`
  - `POST /queue` → expects `{"url": "https://..."}` with an
    `Authorization: Bearer <token>` header (the token may also be sent in
    the JSON body as `{"token": ...}`).
- The token is generated per installation, stored in QSettings, and copied
  to your clipboard with the **Copy token** button. Only callers with the
  correct token can queue URLs, so a random web page cannot hijack the app.
- A companion Firefox extension lives in `browser-extension/`.

## Setup (Firefox)

1. Launch the app and open the **Downloader** tab.
2. Check **Browser helper (experimental)** — the status label should read
   `Listening on 127.0.0.1:8765`.
3. Click **Copy token**.
4. In Firefox, open `about:debugging#/runtime/this-firefox` → **Load
   Temporary Add-on…** → select `browser-extension/manifest.json`.
5. Open the extension's options page, paste the token, and save.
6. Right-click a link or page → **Download with Chrisnov Media Toolkit** —
   the URL is queued in the app.

## Security notes

- The server binds only to `127.0.0.1` (loopback) — it is never reachable
  from other machines.
- Token verification uses `secrets.compare_digest()` (constant-time).
- Payloads are limited to 64 KiB; malformed/unauthorised requests are
  rejected with `400`/`403`.
- Do not paste the token into a web page; it is meant only for the
  extension's local settings.
