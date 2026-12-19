#!/bin/sh
# Source files for the recorded effects, each in its own folder under downloads/sfx_src/. Data only, never executed.
# Licences and pages are in out/film/audio/licences.txt.
set -eu
cd "$(dirname "$0")/../../out/film/audio"
mkdir -p downloads/sfx_src
dl() {  # folder file url
  mkdir -p "downloads/sfx_src/$1"
  curl -s -A "sound-proof-script/1.0" -L -o "downloads/sfx_src/$1/$2" "$3"
}
dl commons_waves Waves.ogg "https://upload.wikimedia.org/wikipedia/commons/1/1f/Waves.ogg"
dl ia_beach457149 457149.mp3 "https://archive.org/download/soundica-fs-457149-binaural-beach-waves-4-wav/457149.mp3"
dl ia_viento viento.mp3 "https://archive.org/download/vientocollserolasobrechaparro/Viento%20Collserola%20sobre%20chaparro.mp3"
dl ia_shutter shutter.mp3 "https://archive.org/download/CameraShutterSound/shutter.mp3"
dl commons_holga holga.ogg "https://upload.wikimedia.org/wikipedia/commons/e/ec/Holga_shuttersound.ogg"
dl commons_slr1 slr1.oga "https://upload.wikimedia.org/wikipedia/commons/0/00/Ausl%C3%B6seger%C3%A4usch_SLR_Serienaufnahme_bis_Puffer_voll.oga"
