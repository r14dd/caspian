#!/bin/bash
# Joins the segment files of film/shots.json with 1 s cross-dissolves and lays the final mix under them.
# Usage: film/assemble.sh [audio.wav]   (without audio the picture is written silent)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/out/film/v2"
AUDIO="${1:-}"
FF=/usr/local/bin/ffmpeg
ENC=(-c:v libx264 -preset medium -crf 18 -maxrate 20M -bufsize 40M -pix_fmt yuv420p
     -colorspace bt709 -color_primaries bt709 -color_trc bt709 -movflags +faststart)

# The closing card: the approved still, 6 s, fading to black over the last 1.5 s.
nice -n 19 "$FF" -y -loglevel error -loop 1 -framerate 30 -t 6 -i "$ROOT/out/film/frame_c.png" \
  -vf "fade=t=out:st=4.5:d=1.5,format=yuv420p" -threads 4 "${ENC[@]}" -an "$OUT/seg/s8_close.mp4"

SEGS=("$OUT/seg/s1_flight95.mp4" "$OUT/seg/s2_method.mp4" "$OUT/seg/s3_network.mp4" "$ROOT/out/film/hero.mp4"
      "$OUT/seg/s5_neriman.mp4" "$OUT/seg/s6_flight26.mp4" "$OUT/seg/s7_whole.mp4" "$OUT/seg/s8_close.mp4")
STARTS=(17.5 40.5 54.0 71.5 78.0 96.0 117.0)   # film time at which each later segment begins (shots.json start_s)

inputs=()
filter=""
for i in "${!SEGS[@]}"; do
  [ -s "${SEGS[$i]}" ] || { echo "missing segment: ${SEGS[$i]}" >&2; exit 1; }
  inputs+=(-i "${SEGS[$i]}")
  filter+="[$i:v]fps=30,scale=1920:1080,format=yuv420p,settb=AVTB,setpts=PTS-STARTPTS[v$i];"
done
prev="v0"
for i in "${!STARTS[@]}"; do
  n=$((i + 1))
  filter+="[$prev][v$n]xfade=transition=fade:duration=1:offset=${STARTS[$i]}[x$n];"
  prev="x$n"
done
filter="${filter%;}"

if [ -n "$AUDIO" ]; then
  nice -n 19 "$FF" -y -loglevel error "${inputs[@]}" -i "$AUDIO" -filter_complex "$filter" \
    -map "[$prev]" -map "${#SEGS[@]}:a" -threads 4 "${ENC[@]}" -c:a aac -b:a 192k -t 123 "$OUT/caspian_film.mp4"
else
  nice -n 19 "$FF" -y -loglevel error "${inputs[@]}" -filter_complex "$filter" \
    -map "[$prev]" -threads 4 "${ENC[@]}" -an -t 123 "$OUT/caspian_film_silent.mp4"
fi
echo "written"
