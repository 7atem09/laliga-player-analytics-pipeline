#!/usr/bin/env bash
set -euo pipefail

# Override via PIPELINE_PROJECT_DIR if deploying outside $HOME/projects
PROJECT_DIR="${PIPELINE_PROJECT_DIR:-$HOME/projects/laliga-player-analytics-pipeline}"
PYTHON_BIN="$PROJECT_DIR/.venv/bin/python"
SCRIPT="$PROJECT_DIR/src/run_pipeline.py"

BASE_DIR="/srv/stats_pipeline"
RAW_DIR="$BASE_DIR/raw"
CLEAN_DIR="$BASE_DIR/clean"
LOG_DIR="$BASE_DIR/logs"

TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
LOG_FILE="$LOG_DIR/pipeline_${TIMESTAMP}.log"

# Run pipeline and redirect both stdout and stderr to the timestamped log
"$PYTHON_BIN" "$SCRIPT" --raw-dir "$RAW_DIR" --out-dir "$CLEAN_DIR" >> "$LOG_FILE" 2>&1

# Use piping to find the newest generated files and update symlinks atomically
LATEST_CSV="$(ls -t "$CLEAN_DIR"/laliga_26_27_clean_*.csv | head -n 1)"
LATEST_CHART="$(ls -t "$CLEAN_DIR"/vini_style_shift_*.png | head -n 1)"

ln -sfn "$LATEST_CSV" "$CLEAN_DIR/latest_output.csv"
ln -sfn "$LATEST_CHART" "$CLEAN_DIR/latest_chart.png"

echo "[$(date +%Y%m%d_%H%M%S)] Updated symlinks -> $(basename "$LATEST_CSV"), $(basename "$LATEST_CHART")" >> "$LOG_FILE"
