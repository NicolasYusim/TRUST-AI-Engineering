# Build the experiment site

Run these commands in `web/` with Node 24.

```sh
npm ci
npm run build
npx playwright install chromium
npm test
```

The production build serves static files from `dist/` with relative URLs and bundled font notices. Vite reads the four micrograd fixtures and the offline triage summary at build time. The archived Codex comparison comes from the [published report](../case-studies/codex-triage.md). The replay calculates scores in the browser and shows recorded Python test counts. No remote model or analytics integration is used.

See [film production](../media/studio/README.md). The test suite compares the replay JSON with the installed Python behavior. The docs build reads the same Markdown sources as the Wiki. Run with LENS=1 for an additional WebGL shader check.

The [Pages workflow](../.github/workflows/pages.yml) publishes a release tag only after main CI passes on the same commit. The Python package build is independent of Node.
