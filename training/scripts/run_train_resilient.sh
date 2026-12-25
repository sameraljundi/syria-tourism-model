#!/usr/bin/env bash
set -u
# Resilient wrapper: automatically resumes train_lora.py on transient macOS Metal watchdog (exit 42)
MAX_RETRIES=25
RETRY=0
while true; do
  .venv/bin/python training/scripts/train_lora.py "$@" --resume
  RC=$?
  if [ "$RC" -eq 0 ]; then
    echo "=== train_lora.py finished cleanly (exit 0) ==="
    exit 0
  elif [ "$RC" -eq 42 ]; then
    RETRY=$((RETRY + 1))
    if [ "$RETRY" -gt "$MAX_RETRIES" ]; then
      echo "Exceeded max Metal watchdog retries ($MAX_RETRIES)."
      exit 1
    fi
    echo "=== Transient Metal watchdog (retry $RETRY/$MAX_RETRIES); cooling down 4s and resuming ==="
    sleep 4
  else
    echo "=== train_lora.py exited with non-recoverable code $RC ==="
    exit "$RC"
  fi
done
