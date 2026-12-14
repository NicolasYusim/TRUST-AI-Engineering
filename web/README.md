# Build the experiment site

Run these commands in `web/` with Node 24.

```sh
npm ci
npm run build
npx playwright install chromium
npm test
```

The production build serves static files from `dist/` with relative URLs and bundled font notices. Vite reads the four micrograd fixtures and the offline triage summary at build time. The archived Codex comparison comes from the [published report](../case-studies/codex-triage.md). The replay calculates scores in the browser and shows recorded Python test counts. No remote model or analytics integration is used.

See [film production](../media/studio/README.md). The test suite compares the replay JSON with the installed Python behavior. The docs build reads the same Markdown sources as the Wiki. Run with LENS=1 to verify WebGL motion, a paused frame and the active chapter. The browser suite checks the exact three-line clipboard payload, per-page sharing metadata, the video fallback with WebGL disabled, a delayed poster, chapter history and in-page playback. Run with WEBKIT=1 after installing Playwright WebKit to repeat the suite in that engine.

To sync a separate Wiki checkout, run `python3 .github/wiki.py PATH` from the repository root. Review the Markdown diff, then use `python3 .github/wiki.py PATH --check` before committing the Wiki. Generated pages share the filenames of their Markdown sources.

The [Pages workflow](../.github/workflows/pages.yml) requires successful main CI for the exact commit. Dispatch it on a release tag. A one-time exception allows the site cleanup immediately after 0.3.3 from main. The workflow checks the exact parent commit and limits the diff to the site, media tooling and Pages checks. The package workflow still requires a release tag.

The build reads `films.json` from this directory. Keep the catalog, original artwork and master exports outside `public/`. The public player uses only the web encodings, posters and captions.
