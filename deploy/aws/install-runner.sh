#!/usr/bin/env bash
# Installs the GitHub Actions self-hosted runner on the cloud server as a
# systemd service of the user "kinetune" (label kinetune-prod).
# Run in a Session Manager shell (docs/cloud/README.md):
#
#   sudo bash install-runner.sh <registration-token>
#
# The token comes from Repository -> Settings -> Actions -> Runners ->
# New self-hosted runner (valid one hour). The runner archive is pinned and
# checked against the hash published with the release.
set -euo pipefail

TOKEN="${1:?usage: sudo bash install-runner.sh <registration-token>}"
REPO_URL="${REPO_URL:-https://github.com/e-yankovich/diploma_kinetune}"
VERSION="2.339.1"
SHA256="e281e58381a03c67a5f4387b0323ac57c879e24872a46e14570b1ef0690f49d0"
DIR="/home/kinetune/actions-runner"

[ "$(id -u)" -eq 0 ] || { echo "run with sudo" >&2; exit 1; }
install -d -o kinetune -g kinetune "$DIR"
cd "$DIR"
archive="actions-runner-linux-arm64-$VERSION.tar.gz"
sudo -u kinetune curl -fsSL -o "$archive" \
    "https://github.com/actions/runner/releases/download/v$VERSION/$archive"
echo "$SHA256  $archive" | sha256sum -c -
sudo -u kinetune tar xzf "$archive"
rm -f "$archive"

sudo -u kinetune ./config.sh --url "$REPO_URL" --token "$TOKEN" \
    --name kinetune-aws --labels kinetune-prod --unattended --replace
./svc.sh install kinetune
./svc.sh start
echo "runner installed; it shows as Idle in Settings -> Actions -> Runners"
