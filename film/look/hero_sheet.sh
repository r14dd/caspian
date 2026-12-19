#!/bin/sh
# hero_sheet.png: one frame per second of hero.mp4, 480 px wide, tiled 6 across.
set -e
cd "$(dirname "$0")/../.."
n=$(/usr/local/bin/ffprobe -v error -show_entries format=duration -of csv=p=0 out/film/hero.mp4 | awk '{printf "%d", ($1 + 0.999)}')
rows=$(( (n + 5) / 6 ))
nice -n 19 /usr/local/bin/ffmpeg -y -loglevel error -threads 4 -i out/film/hero.mp4 \
  -vf "fps=1,scale=480:-2,tile=6x${rows}" -frames:v 1 out/film/hero_sheet.png
