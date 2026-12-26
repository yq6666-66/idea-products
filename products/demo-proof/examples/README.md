# 合成样例 / Synthetic examples

- `game.json`: fictional in-engine workflow with a screenshot, a two-second video, and timing text. Change just the clip's declared commit after seal to demonstrate the outdated-evidence route.
- `web-before.json` and `web-after.json`: same project, different versions. Submit changes from failed to passed; the layout result remains the same with different evidence; legacy is removed and keyboard navigation is added.

Media were drawn from boxes and text, without assets from existing games or sites. No copies of fonts or media libraries are distributed. Optional regeneration: run `sh examples/generate-media.sh` on a system with FFmpeg, libvpx-vp9 and DejaVu Sans (or set FONT to another appropriately licensed local font), then `python examples/generate.py`. The checked-in files are ready to use without these generation tools.
