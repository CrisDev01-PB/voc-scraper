#!/bin/bash
# Run BDFR (bulk downloader for reddit) on a list of (subreddit, query) jobs.
# Writes JSON files into the output directory and a progress log.
#
# Usage:
#   ./run_bdfr_batch.sh <output-dir> <jobs-file>
#
# jobs-file format — one job per line, "subreddit|query":
#   dogs|dog suddenly peeing in the house
#   Dogtraining|potty regression
#
# Requires: bdfr installed in the active Python env (pip install bdfr).
# Throttles to 90s between jobs to stay under Reddit's anti-abuse caps.

set -u

if [ "$#" -ne 2 ]; then
  echo "Usage: $0 <output-dir> <jobs-file>"
  exit 1
fi

OUT="$1"
JOBS_FILE="$2"
LOG="$OUT/scrape.log"
PROGRESS="$OUT/progress.txt"
SLEEP_SEC=90
LIMIT=10

if ! command -v bdfr >/dev/null 2>&1; then
  echo "ERROR: bdfr not found on PATH. Run: pip install bdfr"
  exit 1
fi

mkdir -p "$OUT"
rm -f "$LOG" "$PROGRESS"

echo "=== Scrape started: $(date) ===" > "$LOG"
echo "Throttle: ${SLEEP_SEC}s between jobs, -L ${LIMIT} per query" >> "$LOG"

mapfile -t JOBS < "$JOBS_FILE"
TOTAL=${#JOBS[@]}
COUNT=0
FAILS=0

for job in "${JOBS[@]}"; do
  # Skip blank lines and comments
  [[ -z "$job" || "$job" =~ ^# ]] && continue

  IFS='|' read -r sub query <<< "$job"
  COUNT=$((COUNT + 1))

  echo "" >> "$LOG"
  echo "[$COUNT/$TOTAL] $(date +%H:%M:%S) :: r/$sub :: \"$query\"" >> "$LOG"

  BEFORE=$(find "$OUT" -name "*.json" 2>/dev/null | wc -l | tr -d ' ')

  bdfr archive "$OUT" \
    --subreddit "$sub" \
    --search "$query" \
    --sort top \
    --time all \
    -L "$LIMIT" \
    -f json \
    >> "$LOG" 2>&1

  AFTER=$(find "$OUT" -name "*.json" 2>/dev/null | wc -l | tr -d ' ')
  GAINED=$((AFTER - BEFORE))

  if [ "$GAINED" -eq 0 ]; then
    FAILS=$((FAILS + 1))
    echo "  no new files (fail #$FAILS)" >> "$LOG"
  else
    echo "  + $GAINED new files (total: $AFTER)" >> "$LOG"
  fi

  echo "$COUNT / $TOTAL  |  files: $AFTER  |  fails: $FAILS" > "$PROGRESS"

  if [ "$COUNT" -lt "$TOTAL" ]; then
    sleep "$SLEEP_SEC"
  fi
done

echo "" >> "$LOG"
echo "=== Scrape finished: $(date) ===" >> "$LOG"
echo "Total files: $AFTER  |  job failures: $FAILS / $TOTAL" >> "$LOG"
echo "DONE  |  files: $AFTER  |  fails: $FAILS" > "$PROGRESS"
