#!/usr/bin/env bash
# Transcode the six masters and extract a distinct poster from each edit.
set -euo pipefail
dest=web/public/films
mkdir -p "$dest"
for name in trailer vertical feed square guide workflow; do
  case "$name" in
    trailer) shot=2.8 ;;
    guide) shot=7 ;;
    workflow) shot=12 ;;
    feed) shot=14.5 ;;
    square) shot=4.5 ;;
    vertical) shot=3 ;;
  esac
  cp "$1/$name.vtt" "$dest/"
  ffmpeg -v error -y -ss "$shot" -i "$1/$name.mp4" -frames:v 1 -vf 'scale=960:-2' -q:v 2 -map_metadata -1 "$dest/$name.jpg"
  ffmpeg -v error -y -i "$1/$name.mp4" -vf 'fps=25,scale=960:960:force_original_aspect_ratio=decrease:force_divisible_by=2' \
    -map_metadata -1 -c:v libx264 -crf 23 -preset fast -pix_fmt yuv420p -c:a aac -b:a 96k -movflags +faststart "$dest/$name.mp4"
done
ffmpeg -loglevel error -y -i "$dest/trailer.mp4" -map_metadata -1 -fflags +bitexact -c:v libvpx-vp9 -row-mt 1 -cpu-used 5 -crf 33 -b:v 0 -c:a libopus -b:a 80k "$dest/trailer.webm"
