# Third-party inventory
- Runtime React 19.3.1 / React DOM 19.3.1: MIT; https://github.com/facebook/react
- fflate 0.8.4: MIT; https://github.com/101arrowz/fflate
- Tesseract.js 7.0.0 and tesseract.js-core 7.0.0: Apache-2.0; npm lockfile; https://github.com/naptha/tesseract.js ; https://github.com/naptha/tesseract.js-core
- Local traineddata from @tesseract.js-data/eng@1.0.0 and chi_sim@1.0.0, 4.0.0_best_int. The npm wrappers declare MIT; underlying OCR model is associated with Tesseract tessdata_best (Apache-2.0). Both upstream provenance and package metadata are recorded; no claim of changed licensing or derivative ownership. Public upstream source: https://github.com/tesseract-ocr/tessdata_best ; wrapper: https://github.com/naptha/tessdata
- OCR worker's distributed LICENSE notice included next to worker. Transitive browser bundle notices in this folder and lockfile; inspect before public distribution.
- Generated test images are original fictitious documents. Noto system fonts were used for synthetic tests, not redistributed.
- Published in the existing idea-products repository at the owner’s request. The repository root MIT license applies to original repository code/documentation insofar as covered by that license; this product creates no independent license grant. Third-party code, models and notices retain their own licenses. No real user data.
- tessdata_best/LICENSE verified through the official GitHub repository (blob d9a10c0d8e868ebf8da0b3dc95bb0be634c34bfe), copied to tessdata-best-Apache-2.0.txt. Upstream model bytes were not independently matched to the wrapper's compressed files; wrapper metadata and model hashes are recorded.
- Additional upstream dependency notices included: idb-keyval (Apache-2.0), is-url and zlibjs (MIT), node-fetch and whatwg-url (MIT), webidl-conversions (BSD-2-Clause). Development dependencies are installed by npm, not vendored as node_modules.
