#!/usr/bin/env bash
set -euo pipefail

# Finch APT repository setup
# Usage:
#   curl -fsSL https://finch-devsoft.github.io/finch-apt/setup.sh | bash
#   curl -fsSL https://finch-devsoft.github.io/finch-apt/setup.sh | sudo bash

REPO_URL="https://finch-devsoft.github.io/finch-apt"
LIST_FILE="/etc/apt/sources.list.d/finch-code.list"

SUDO=""
if [ "${EUID:-$(id -u)}" -ne 0 ]; then
  if command -v sudo >/dev/null 2>&1; then
    SUDO="sudo"
  else
    echo "This script needs root privileges to write $LIST_FILE and run apt-get." >&2
    echo "Please re-run as root or install sudo." >&2
    exit 1
  fi
fi

echo "==> Adding Finch APT repository..."
echo "deb [trusted=yes] ${REPO_URL} stable main" | $SUDO tee "$LIST_FILE" >/dev/null

echo "==> Updating package index..."
$SUDO apt-get update -o Dir::Etc::sourcelist="$LIST_FILE" -o Dir::Etc::sourceparts="-" -o APT::Get::List-Cleanup="0" || $SUDO apt-get update

echo ""
echo "Finch APT repository is configured!"
echo ""
echo "Available Finch packages:"
if command -v apt-cache >/dev/null 2>&1; then
  apt-cache search '^finch-' || true
else
  echo "  (apt-cache not found; run 'apt-cache search ^finch-' on a Debian/Ubuntu system)"
fi

cat <<'EOF'

Install an IDE (example):
  sudo apt install finch-code

Other packages:
  sudo apt install finch-script finch-pyde finch-rustygo finch-cmonster finch-cup-of-java finch-database finch-webby finch-shell finch-docker-ide finch-php finch-etcetera

Upgrades:
  Once installed from this repo, future updates arrive through your normal system upgrades:
    sudo apt update && sudo apt upgrade

Notes:
  - Packages are currently published for amd64 and arm64.
  - This repo is served over HTTPS via GitHub Pages (trusted=yes for simplicity; no GPG key required).
EOF
