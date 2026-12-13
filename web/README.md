# Build the experiment site

Run these commands in `web/` with Node 24.

```sh
npm ci
npm run build
npx playwright install chromium
npm test
```

The production build serves static files from `dist/` with relative URLs and bundled font notices. Vite reads the four micrograd fixtures and the offline triage summary at build time. The archived Codex comparison comes from the [published report](../case-studies/codex-triage.md). The replay calculates scores in the browser and shows recorded Python test counts. No remote model or analytics integration is used.

For media generation, set `CAPTURE` to an existing temporary directory and `FILM=1` when running `npm test`. The capture produces a 1280 × 640 poster and 240 frames at 12 fps. Review the frames before replacing `public/social.png` and the README animation. Encode the release clip with FFmpeg using H.264, yuv420p and `-map_metadata -1`.

The [Pages workflow](../.github/workflows/pages.yml) publishes a release tag only after main CI passes on the same commit. The Python package build is independent of Node.
