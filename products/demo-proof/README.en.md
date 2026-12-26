# Demo Proof · 演示验收卡

[中文](README.md) · [Implementation plan (中文)](docs/plan/README.md)

Build a shareable, bilingual dashboard covering a particular demo version, its acceptance checks, and the evidence that goes with them. The reviewer opens the extracted HTML without an account, server, or Python.

## Authoring

Run the commands below in `products/demo-proof`. Requires Python 3.11+ and a browser; no Python packages to install.

```sh
python -m demo_proof edit --workspace ./workspace/my-project
```

Open the loopback address printed in the terminal. Enter a stable project ID and full Git commit, then add acceptance checks and local screenshots, short videos or UTF-8 logs. Save and reopen the same workspace to resume. Register evidence deliberately; preview and export never silently renew its digest. A prior-version, changed, missing, or unregistered file cannot support a passing check. The original source remains unmodified when removing an evidence entry. Ctrl+C ends the local server.

## Review and CLI

Extract a ZIP from a source you trust and open `index.html` or `index.en.html`. The dashboard, language links, media, and check anchors work offline. UI labels change language; user-entered text is not translated.

```sh
python -m demo_proof seal examples/game.json --out examples/game-sealed.local.json
python -m demo_proof build examples/game-sealed.local.json --out out/game
python -m demo_proof verify out/game
python -m unittest discover -s tests -v
```

The examples are original synthetic fixtures, not recordings of a real game or live web product. To compare versions, build both Web manifests, then run `python -m demo_proof compare out/web-before/report.json out/web-after/report.json --out out/changes`, or select the two records in the editor. Matching uses stable check IDs; reports remain read-only.

Exit 1 can mean a valid report with failed checks or evidence problems, or a checksum mismatch on verification. Exit 2 means an input or I/O failure. File digests do not attest to a capture's origin, original operator, or authenticity against someone replacing the entire bundle. User evidence is not sent anywhere.

Supported: PNG/JPEG/WebP images (8 MiB), MP4/WebM video (40 MiB), UTF-8 logs (256 KiB), and 128 MiB total evidence before export. The browser must support the media codec. [MIT](LICENSE)
