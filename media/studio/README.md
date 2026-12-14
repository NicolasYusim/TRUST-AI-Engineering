# Reproduce the film

On macOS with Metal, Clang, FFmpeg, Node 24 and Chromium for Playwright, install the locked web dependencies first. Use a new output directory. From the repository root run the following commands.

```sh
out=$(mktemp -d)
clang++ -std=c++17 -fobjc-arc media/studio/still.mm -framework Foundation -framework Metal -o "$out/still"
node media/studio/produce.mjs "$out" social banner readme states gallery teaser trailer vertical feed square guide hero
bash media/studio/web.sh "$out"
for i in 1 2 3 4; do cwebp -q 90 "$out/states-$i.png" -o "web/public/state-$i.webp"; done
for i in 1 2 3 4 5 6; do cwebp -q 89 "$out/gallery-$i.png" -o "web/public/shot-$i.webp"; done
cp "$out/social-1.png" web/public/social.png
cp "$out/hero.mp4" web/public/orbit.mp4
ffmpeg -y -i "$out/hero.mp4" -map_metadata -1 -c:v libvpx-vp9 -speed 5 -row-mt 1 -crf 30 -b:v 0 web/public/orbit.webm
cwebp -q 93 "$out/readme-1.png" -o assets/fifth-case.webp
ffmpeg -y -i "$out/teaser.mp4" -filter_complex "fps=10,scale=680:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer:bayer_scale=4" assets/demo.gif
python3 media/studio/pack.py "$out" "$out/release"
python3 .github/check_media.py "$out/release"
```

The shader evaluates the glass surfaces, light paths and camera for each frame. The titles use locally installed fonts. The score is synthesized from the edit timing. Review the social still and contact sheet before preparing distribution files. Compare the replay with `trust demo --fifth-case --json`. The site uses the shared camera core in WebGL, with a loop for browsers without WebGL and stills for reduced motion. The guide typesets captured CLI output and identifies the historical GitHub Actions run. Verify that reference before changing the edit.
