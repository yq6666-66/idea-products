# 实现架构 / Implementation
```text
browser File (immutable) -> signature + limits + orientation + SHA-256
  -> user rule revision + source ROI reference confirmation
  -> serial Canvas encoding of fresh source -> actual output Blob
  -> format/byte/dimension check -> up to six candidates ranked by pixel area and encoding quality (then actual byte size) retained
  -> decode actual candidate -> normalized ROI crop -> Tesseract.js local worker
  -> exact/diff/unknown, weakest word confidence -> manual region + whole review
  -> source/revision/run/selected-candidate consistency and rehashed Blob
  -> local file/ZIP download or anonymous report
```

- Files: src/domain.ts, pure constraints and decision gate; src/engine.ts, actual image decode, encoding and OCR; src/main.tsx, state/UI/export; src/style.css, responsive workflow; scripts/serve.mjs, localhost static manifest and routes.
- Data: transient React state, browser File/Blob/bitmap, no real data persistence. Model files are static local assets. Tesseract worker configured cacheMethod none. Object URLs revoked. Language switch doesn't replace task. OCR result raw text only visible inside current session.
- OCR candidate guard is conservative heuristic, not guarantee. Manual confirmation is a separate contractual step, script tests only simulate it. Exact/diff/unknown cannot be overridden. Header parse checks size before decode, and actual Blob is decoded on OCR and export.
- Bounded grid does not claim global optimality. Actual MIME must match planned encoder; all byte/dimension checks refer to actual files. Canvas is main-thread fallback with serial yields, not planned dedicated encoding worker. Limit peak candidate list to 6; active source and transient candidate decode impose memory cost not yet measured.
- Server checks project-produced build manifest if present, uses exact dist allowlist rather than arbitrary path joins and binds loopback only. License/provenance inventory separate. No cloud or upload.
