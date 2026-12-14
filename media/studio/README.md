# Reproduce the film

On macOS with Metal, Clang, FFmpeg, Node 24 and Chromium for Playwright, install the locked web dependencies first. Use a new output directory. From the repository root run the following commands.

```sh
out=$(mktemp -d)
clang++ -std=c++17 -fobjc-arc media/studio/still.mm -framework Foundation -framework Metal -o "$out/still"
node media/studio/produce.mjs "$out" social states gallery teaser trailer vertical feed square guide hero
```

The shader evaluates the glass surfaces, light paths and camera for each frame. The titles use locally installed fonts. The score is synthesized from the edit timing. Review the social still and contact sheet before preparing distribution files. Compare the replay with `trust demo --fifth-case --json`. The site uses an optional WebGL version of the same material and a static fallback.
