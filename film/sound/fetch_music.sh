#!/bin/bash
# Fetch the five music source files into out/film/audio/downloads/music (data only, never executed).
set -e
D="$HOME/dev/personal/caspian/out/film/audio/downloads/music"
UA='sound-proof-script/1.0'
cd "$D"
curl -sSL -A "$UA" -o chopin_prelude_op28_no6.mp3 'https://archive.org/download/musopen-chopin/Prelude%20Op.%2028%20no.%206.mp3'
curl -sSL -A "$UA" -o chopin_nocturne_op27_no1.mp3 'https://archive.org/download/musopen-chopin/Nocturne%20Op.%2027%20no.%201%20in%20C%20sharp%20minor.mp3'
curl -sSL -A "$UA" -o grieg_aase_death.flac 'https://upload.wikimedia.org/wikipedia/commons/3/35/Grieg_-_Peer_Gynt_Suite_No._1%2C_Op._46_-_II._The_Death_of_Aase_%28Musopen_Symphony%29.flac'
curl -sSL -A "$UA" -o mendelssohn_hebrides.flac 'https://upload.wikimedia.org/wikipedia/commons/2/24/Mendelssohn_-_Hebrides_Overture%2C_Op._26_%28Musopen_Symphony%29.flac'
curl -sSL -A "$UA" -o grieg_morning_mood.flac 'https://upload.wikimedia.org/wikipedia/commons/c/c2/Grieg_-_Peer_Gynt_Suite_No._1%2C_Op._46_-_I._Morning_Mood_%28Musopen_Symphony%29.flac'
ls -l
