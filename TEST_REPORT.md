# PdfRiot validation report

## Executed in the available local environment

- Tool registry: 46 entries (23 browser, 23 backend). The physical-scanner feature is absent.
- Python syntax compilation and application import: passed.
- Server engine smoke tests: all 23 server operations passed using small generated fixtures. PDF-to-Word was tested in text mode. OCR was tested using the Tesseract fallback rather than OCRmyPDF. PDF repair was tested on a readable PDF, not every type of corrupt file.
- API workflow: health, invalid tool and file type, disallowed origin, job submission, worker execution, temporary input deletion, download, explicit cleanup, and job expiry response passed.
- Additional validation tests: server registry parity and invalid compression target passed.
- Full local pytest result: **27 passed, 1 skipped**. Layout-mode pdf2docx test skipped because that dependency was unavailable in this environment.
- Nine TypeScript / TSX source/config files passed TypeScript syntax transpilation (not dependency-aware type checking). JavaScript service worker and build script passed Node syntax checks.

## Not verified here

- npm registry access failed with DNS/network error. React, Vite and the browser-processing packages could not be installed; hence no completed frontend build, browser automation run, screenshots, mobile compatibility test, bundle-size measurement or dependency lockfile generation.
- Docker was unavailable, so the final production container could not be built. The local system versions of conversion libraries differ from the Docker-pinned versions.
- OCRmyPDF and pdf2docx layout engine were unavailable locally. Their installed Docker paths must be validated after deployment.
- Render/Cloudflare account signup, deployment, uptime and performance were not tested. No services have been created or deployed on the user's accounts.
- No security audit or load/stress test has been performed. The code is a release candidate for trusted hobby use, not a production availability or security guarantee.

## Acceptance checklist before family sharing

1. Run `npm install` and `npm run build` from `frontend`; resolve any build errors before deploying.
2. Build the Docker container and run its `/health` endpoint. Run the backend tests with all optional dependencies installed.
3. Deploy both free services. Check CORS, cold-start behaviour, and exact frontend API URL.
4. Test each browser tool on a small real file; test phone file selection, download, preview and orientation. Repeat with ordinary family documents and media. Test result ZIP and individual downloads.
5. Verify PDF-to-Word layout mode, English and Hindi OCR, actual corrupted-PDF repair and target-size edge cases. Verify video formats and mixed audio/video files on the actual Render plan.
6. Confirm server access settings, quota usage and free instance limits; enable the optional shared access key if the backend will be reachable publicly.
7. Inspect dependency advisories, apply appropriate patch updates, and commit the generated npm lockfile.
