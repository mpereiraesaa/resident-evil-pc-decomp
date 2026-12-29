#!/usr/bin/env bash
# Trailer audio master: in.wav (any rate) -> out.wav (48 kHz float32), loud and safe.
#   master_audio.sh in.wav out.wav [target_LUFS=-10] [ceiling_dBTP=-1.5]
# Chain: soxr resample to 48 kHz -> 25 Hz high-pass -> glue compressor (3:1)
#        -> make-up gain driven into a 4x-oversampled brickwall limiter.
# The gain is iterated (measure, correct, up to 4 passes) until integrated
# loudness is within 0.3 LU of the target. The limiter sits 0.7 dB under the
# ceiling so that resampling and a later AAC encode stay below it; check the
# encoded file with ebur128=peak=true and lower the ceiling if it overshoots.
set -euo pipefail
in=$1; out=$2; I=${3:--10}; TP=${4:--1.5}
pre="aresample=48000:resampler=soxr:precision=28,highpass=f=25,acompressor=threshold=-20dB:ratio=3:attack=8:release=160:makeup=4dB:knee=4"
lim=$(python3 -c "print(10**(($TP-0.7)/20))")
loud() { ffmpeg -hide_banner -nostats -i "$1" -af ebur128=peak=true -f null - 2>&1 | grep -A20 Summary | awk '/ I:/{print $2}'; }
stats() { ffmpeg -hide_banner -nostats -i "$1" -af ebur128=peak=true -f null - 2>&1 | grep -A20 "Summary" | grep -E "I:|LRA:|Peak:" | tr -s ' ' | tr '\n' ' '; echo; }
tmp=$(mktemp --suffix=.wav)
trap 'rm -f "$tmp"' EXIT
ffmpeg -hide_banner -loglevel error -y -i "$in" -af "$pre" -c:a pcm_f32le "$tmp"
gain=$(python3 -c "print($I - ($(loud "$tmp")))")
for pass in 1 2 3 4; do
  ffmpeg -hide_banner -loglevel error -y -i "$tmp" -af "volume=${gain}dB,aresample=192000,alimiter=limit=$lim:attack=1:release=60:level=false:asc=1,aresample=48000:resampler=soxr:precision=28" -c:a pcm_f32le "$out"
  got=$(loud "$out")
  err=$(python3 -c "print($I - ($got))")
  echo "pass $pass: gain ${gain} dB -> ${got} LUFS"
  python3 -c "import sys; sys.exit(0 if abs($err) <= 0.3 else 1)" && break
  gain=$(python3 -c "print($gain + $err)")
done
echo "before: $(stats "$in")"
echo "after:  $(stats "$out")"
