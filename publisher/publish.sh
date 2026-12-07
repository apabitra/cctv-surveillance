#!/usr/bin/env bash
set -euo pipefail
MODE="${INPUT_MODE:-auto}"
if [[ "$MODE" == "auto" ]]; then [[ -s "${VIDEO_FILE:-}" ]] && MODE=file || MODE=generated; fi
while true; do
  if [[ "$MODE" == "file" ]]; then
    [[ -s "$VIDEO_FILE" ]] || { echo "Missing $VIDEO_FILE"; sleep 5; continue; }
    ffmpeg -hide_banner -loglevel warning -re -stream_loop -1 -i "$VIDEO_FILE" -an -vf "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=15" -c:v libx264 -preset ultrafast -tune zerolatency -b:v 1200k -g 30 -f rtsp -rtsp_transport tcp "$RTSP_URL" || true
  else
    ffmpeg -hide_banner -loglevel warning -re -f lavfi -i "testsrc2=size=1280x720:rate=15" -an -c:v libx264 -preset ultrafast -tune zerolatency -b:v 1200k -g 30 -f rtsp -rtsp_transport tcp "$RTSP_URL" || true
  fi
  sleep 3
done
