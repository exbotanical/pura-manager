#!/usr/bin/env bash
#desc           :Writes the 0.2 s silent audio fixtures that the transform tests tag and compare.
#===============================================================================

set -euo pipefail

die() {
  printf 'make_fixtures.bash: %s\n' "$@" >&2
  exit 1
}

encode() {
  local codec=$1 output=$2
  ffmpeg -nostdin -loglevel error -y -f lavfi -i anullsrc=r=44100:cl=stereo -t 0.2 \
    -c:a "$codec" "$output" || die "ffmpeg failed for $output"
}

main() {
  local root audio
  root=$(CDPATH="" cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd) || die 'cannot find the repository'
  audio="$root/tests/fixtures/audio"
  mkdir -p -- "$audio"
  encode libmp3lame "$audio/mp3.mp3"
  encode aac "$audio/aac.m4a"
  encode alac "$audio/alac.m4a"
  encode flac "$audio/flac.flac"
  encode pcm_s16le "$audio/wave.wav"
}

main "$@"
