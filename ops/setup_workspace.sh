#!/usr/bin/env bash
set -euo pipefail

GROUP="analytics_team"
BASE_DIR="/srv/stats_pipeline"
TARGET_USER="${SUDO_USER:-$USER}"

# 1. Create dedicated group and add your Linux user to it
sudo groupadd -f "$GROUP"
sudo usermod -aG "$GROUP" "$TARGET_USER"

# 2. Create workspace subdirectories
sudo mkdir -p "$BASE_DIR"/{raw,clean,logs}

# 3. Assign group ownership and lock permissions to 3770 (SGID + Sticky Bit)
sudo chown root:"$GROUP" "$BASE_DIR" "$BASE_DIR/raw" "$BASE_DIR/clean" "$BASE_DIR/logs"
sudo chmod 3770 "$BASE_DIR" "$BASE_DIR/raw" "$BASE_DIR/clean" "$BASE_DIR/logs"

echo "Workspace ready at $BASE_DIR (group: $GROUP, perms: 3770)"
ls -ld "$BASE_DIR" "$BASE_DIR"/*
