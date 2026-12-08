# PdfRiot

**Your files. Your rules.** A dark, responsive, browser-first file utility studio for personal and family use. No accounts, no paid conversion APIs, no database, no external font or image CDN. 46 tool entries: 23 process locally, 23 use the conversion backend. Physical scanning is excluded.

## What is included

- React + TypeScript + Vite frontend, Tailwind base styling and a custom responsive dark UI; original lightning/document SVG logo, icons and install manifest.
- A searchable, categorized tool registry, favourites, drag-and-drop, page thumbnails/reordering, overlay placement preview, output previews, batch downloads, cancellation, and optional output filenames.
- Browser worker-based PDF and image engines, plus PDF.js for page rendering and text extraction. No file upload for local tools.
- FastAPI job server with a single subprocess worker, capped queue, upload validation, timeout, cancellation, rate limiting, unpredictable job IDs, restricted CORS, optional shared access key, and temporary-file cleanup.
- Dockerfile with native conversion programs, Render Blueprint, Cloudflare Pages configuration, test suite, and optional GitHub Actions build checks.

## Deployment (free hobby tiers)

You need free GitHub, Render and Cloudflare accounts. No payment method is needed for ordinary free-tier use according to the available hosting documentation; individual account verification requirements can vary. Do not select a paid plan or add a card if your goal is strictly zero spending. The URLs below are examples; use the URLs assigned to your project.

### 1. GitHub

1. Unzip the archive. Open the `PdfRiot` directory (the one containing this README).
2. Create a new repository at https://github.com/new. A private repository is suitable for your source; the deployed website will still be public.
3. Upload the entire directory **contents**, including `frontend`, `backend`, `render.yaml`, `.github`, and `.gitignore`. GitHub Desktop or Git is recommended so hidden files are not missed.

### 2. Render backend

1. Visit https://dashboard.render.com/. Select **New → Web Service** and connect the repository.
2. Use these settings:

| Setting | Value |
|---|---|
| Name | `pdfriot-api` (or an available name) |
| Branch | `main` (or your repo's branch) |
| Root directory | `backend` |
| Language/runtime | Docker |
| Dockerfile path | `./Dockerfile` (relative to root directory) |
| Instance type | **Free** |
| Region | Closest available region to your family; choose once |
| Health check path | `/health` |
| Docker command | Leave blank |

3. Add these environment variables:

```dotenv
ALLOWED_ORIGINS=https://pdfriot.pages.dev
MAX_UPLOAD_MB=30
JOB_TIMEOUT_SECONDS=240
```

Use the actual Pages URL in `ALLOWED_ORIGINS` after deployment. Multiple origins (e.g. your custom domain and localhost) can be comma-separated, with no trailing slash. Render supplies `PORT`; do not set it manually unless necessary. The Docker entrypoint binds to `0.0.0.0:$PORT` and deliberately uses a single Uvicorn worker to share the in-memory job registry.

Optional: set `ACCESS_KEY` to a long random secret (never put it in the frontend environment or repo). Users can enter it via the settings icon; there is no registration, account or persistent login. For a public URL, this is strongly recommended to protect your tiny free-tier backend from anonymous abuse. Leave it unset only if you accept public conversion access. Browser-only tools do not require it.

4. Deploy. Once ready, copy your actual service URL (for example `https://pdfriot-api.onrender.com`) and open its `/health` endpoint. It should return a JSON object with `status: ok`.

Alternatively, use **New → Blueprint** with the included `render.yaml`; fill in `ALLOWED_ORIGINS` when prompted. Do not create both a Blueprint service and a manual service.

Official references: https://render.com/docs/your-first-deploy ; https://render.com/docs/docker ; https://render.com/docs/free

### 3. Cloudflare Pages frontend

1. Visit https://dash.cloudflare.com/ and open **Workers & Pages → Create application → Pages → Connect to Git** (or the equivalent Pages Git integration flow). Make sure you create a **Pages** project, not a serverless Worker.
2. Connect the same GitHub repo, pick your production branch and configure:

| Setting | Value |
|---|---|
| Project name | `pdfriot` (or any available name) |
| Framework preset | React (Vite), or None with manual settings |
| Root directory | `frontend` |
| Build command | `npm run build` |
| Build output directory | `dist` |
| Environment variable | `VITE_API_URL` = your actual Render HTTPS URL, no trailing slash |
| Environment variable | `NODE_VERSION` = `22` |

The Cloudflare build performs `npm install`, then `npm run build` (which also copies PDF.js font assets). If your build settings disable automatic dependency installation, use `npm install && npm run build` instead. The resulting static site uses a Cloudflare-provided `pages.dev` subdomain and HTTPS.

3. Open the deployed Pages URL. Update the Render `ALLOWED_ORIGINS` to exactly that origin, then redeploy if necessary. If you later change the backend URL, change `VITE_API_URL` and rebuild Pages. The frontend Content Security Policy permits the Render `onrender.com` domain; for an alternative API domain, also update `frontend/public/_headers`.
4. Test Merge PDF (local), then Text to PDF (server), then a small Office file, then OCR and media. Test desktop and mobile before sharing with family.

Official references: https://developers.cloudflare.com/pages/get-started/git-integration/ ; https://developers.cloudflare.com/pages/configuration/build-configuration/

### 4. Database, storage and server wake-up

- **No database to host.** Favourites are in browser local storage. Jobs are in backend memory; uploaded files and outputs live only in temporary directories. Input files are deleted when processing finishes; results are deleted after client retrieval when possible, or after 15 minutes. An instance restart loses jobs.
- Every website visit triggers an asynchronous `/health` request. A cold backend does not block browser-only operations. Before a server job, health is retried; the browser never automatically repeats an ambiguous POST (which could create duplicate jobs). The health indicator can be clicked to retry.
- Optional: configure your own https://cron-job.org/ GET request to `https://YOUR-RENDER-SERVICE.onrender.com/health` every 10 minutes only if permitted by Render's current terms and suitable for your quota. No cron service is required or configured automatically. It cannot guarantee uptime, and can consume instance hours. Do not rely on it to evade platform limits.
- Render free instances are 512 MB RAM / 0.1 CPU, sleep after 15 minutes and may be suspended/restarted; free services share compute, bandwidth and build allowances. If allowances run out without a payment method, services can be suspended. Cloudflare serves the UI separately; local tools continue to work without Render. Neither platform provides guaranteed uptime on the free plan.

## Local testing on Windows (Docker Desktop + Node.js 22)

From the project root, open two terminals. Terminal 1:

```powershell
cd backend
docker build -t pdfriot-api .
docker run --rm -p 8000:8000 -e ALLOWED_ORIGINS=http://localhost:5173 pdfriot-api
```

Terminal 2:

```powershell
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```

Open http://localhost:5173. Use `npm run build` to verify the production bundle. The archive does not include `node_modules`, build artifacts, Docker layers or a generated npm lockfile; `npm install` resolves dependencies and generates the lockfile. Commit the lockfile after a successful install, and use `npm ci` for subsequent reproducible builds. No platform credential or API key is included.

On Linux, the backend can also run without Docker if you install the system utilities in the Dockerfile and Python requirements:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Feature coverage and constraints

| Group | Browser tools | Server tools |
|---|---|---|
| PDF management (12) | Merge, split, remove/extract/reorder/rotate/crop/insert pages | Compress, target size, remove blank, repair |
| Convert to PDF (7) | Images to PDF | Word, Excel, PowerPoint, TXT, saved HTML, Markdown |
| Convert from PDF (4) | PDF to images, PDF to text | PDF to Word, extract embedded images |
| PDF editor (1) | Text, rectangle and image overlays | — |
| Image conversion (6) | JPG→PNG, PNG→JPG, WebP→JPG/PNG, JPG/PNG→WebP | Images→GIF, PNG→ICO |
| Image editing (7) | Compress, target size, crop, rotate/flip, merge, collage, grayscale | — |
| OCR (1) | — | Searchable PDF |
| Audio/video (8) | — | Video converter, trim, merge, video→MP3/GIF, audio converter, trim, merge |
| Total (46) | 23 | 23 |

Implementation decisions:

- HTML to PDF renders uploaded HTML files with embedded image resources only. It does not fetch live webpage URLs or external assets; this avoids arbitrary server-side web requests. Save a page as HTML first. Markdown HTML is disabled. Complex CSS/JavaScript and web apps will not render as a live browser screenshot.
- The PDF editor adds one overlay per run; it does not rewrite existing text. Text overlays support Helvetica/Latin characters and unrotated pages. Reopen the result for additional overlays. Cropping changes the page crop box, not secure redaction. PDF page copying can affect bookmarks, annotations, forms or signatures; inspect important output files.
- PDF-to-Word has text and layout modes. Layout is approximate and requires selectable text; for scans, run OCR first. OCR supports English, Hindi, and both, subject to installed language data. PDF blank detection is visual and threshold-based; inspect results. Repair is best-effort, and target-size compression reports failure if the limit cannot be safely reached.
- Browser tools use local device resources. Safety limits: 150 MB input total, 60 files, 24 MP images, max 200 split/render outputs, up to 100 preview thumbnails. These limits protect mobile browsers, not a subscription restriction. Modern Chrome, Edge, Firefox and Safari versions with OffscreenCanvas and PDF.js support are expected; actual mobile compatibility requires testing.
- Backend defaults: 30 MB combined upload, 12 input files, 100 MB output, one active job and up to three waiting; per-client submission limit 12/10 minutes. Most PDF server jobs allow 200 pages, OCR 40 pages, PDF-to-Word layout 30 pages. Video up to 5 minutes total, audio 30 minutes; GIF video excerpts up to 20 seconds. These are application safeguards, not promises that every maximum-size input can complete on 512 MB RAM. Server video conversion normalizes width up to 1280; merged video outputs 854×480 MP4 with 24 fps and stereo audio; merged audio outputs WAV; trim outputs MP4 or MP3. Larger, more complex jobs can time out or hit host resource limits. Files remain downloadable as separate files or a ZIP, as available.
- Installable manifest and service worker cache public static assets only. Previously loaded local tools can work offline when their chunks and PDF assets are cached; complete offline functionality on the first visit is not promised. No backend calls are cached.
- No heavy animation library. Subtle CSS motion honors reduced-motion preferences. Images and PDFs can be previewed locally; some media codecs are not playable by all browsers.

## Security and maintenance

This is a hobby release candidate, **not a security-audited public production service**. Public file conversion services have an inherently large attack surface. The worker is a separate process, not a strong per-job sandbox. Docker uses a non-root account, but the deployment does not enforce outbound network isolation or separate containers for each conversion. Office legacy formats and native parsers can have vulnerabilities. Limit the audience to trusted family members, use the optional shared access key, and process only trusted files. Do not publish or index the conversion backend as an unrestricted public service. CORS alone is not authentication. Keep native tools, Python packages and JavaScript dependencies patched; review advisories and licences (including PyMuPDF/Ghostscript AGPL and pdf2docx GPL obligations) before public distribution. A separate isolated, resource-capped worker and abuse protection would be appropriate for a broader public launch.

The API does not retain filenames in access logs by default. Files are temporarily present on Render for server jobs; do not submit sensitive material if you do not trust that provider. Process confidential files on the local-only tools when possible. Optional key is held in the page's memory rather than exposed in frontend build variables.

## Source layout

```text
PdfRiot/
├── frontend/
│   ├── src/tools.ts              # 46-tool registry and options
│   ├── src/main.tsx              # dashboard, workflows, previews
│   ├── src/local-pdf.ts          # PDF manipulation
│   ├── src/local-image.ts        # Canvas-based image operations
│   ├── src/pdf-render.ts         # PDF.js rendering, thumbnails, text
│   ├── src/processor.worker.ts   # browser processing worker
│   ├── src/api.ts                # health, upload, polling, download
│   ├── src/style.css
│   └── public/                   # logo, manifest, service worker, headers
├── backend/
│   ├── app/main.py               # FastAPI queue and job lifecycle
│   ├── app/engine.py             # server conversion implementations
│   ├── app/registry.py           # server tool allowlist
│   ├── tests/                    # conversion and API smoke tests
│   └── Dockerfile
├── render.yaml
└── TEST_REPORT.md
```

See `TEST_REPORT.md` for the actual validation status and release gates. Do not treat this as a tested deployment until the frontend build, container build and real mobile/desktop smoke tests pass.
