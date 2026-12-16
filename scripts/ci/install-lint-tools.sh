#!/usr/bin/env bash
# Installs the infrastructure linters of the CI job "lint-infra" from their
# GitHub releases: shellcheck, hadolint, actionlint. Each file is checked
# against a pinned SHA-256, so a changed download fails the job.
#
# Why not their Docker Hub images (used until 16 Dec 2026): anonymous pulls
# from GitHub-hosted runners hit the Docker Hub limits, and every linter step
# failed with "docker run" exit code 125 although nothing in the code changed.
#
# Usage: scripts/ci/install-lint-tools.sh <directory>   (then add it to PATH)
# Linux x86-64 only (the GitHub-hosted ubuntu runners).
set -euo pipefail

BIN="${1:?usage: $0 <directory>}"
mkdir -p "$BIN"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

# name|version|url|sha256 (versions pinned, never "latest")
TOOLS="
shellcheck|0.10.0|https://github.com/koalaman/shellcheck/releases/download/v0.10.0/shellcheck-v0.10.0.linux.x86_64.tar.xz|6c881ab0698e4e6ea235245f22832860544f17ba386442fe7e9d629f8cbedf87
hadolint|2.15.1|https://github.com/hadolint/hadolint/releases/download/v2.15.1/hadolint-linux-x86_64|c7187db94eeeeca956519a6af171adc31453941a1e777961f6e680f697c8c507
actionlint|1.7.12|https://github.com/rhysd/actionlint/releases/download/v1.7.12/actionlint_1.7.12_linux_amd64.tar.gz|8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8
"

for line in $TOOLS; do
    IFS='|' read -r name version url sha <<< "$line"
    file="$WORK/$(basename "$url")"
    curl -fsSL --retry 3 --retry-delay 5 -o "$file" "$url"
    echo "$sha  $file" | sha256sum -c --quiet - || { echo "checksum mismatch: $name $version" >&2; exit 1; }
    case "$file" in
        *.tar.xz) tar -xJf "$file" -C "$WORK" && find "$WORK" -type f -name "$name" -exec mv {} "$BIN/$name" \; ;;
        *.tar.gz) tar -xzf "$file" -C "$WORK" "$name" && mv "$WORK/$name" "$BIN/$name" ;;
        *) mv "$file" "$BIN/$name" ;;
    esac
    chmod 755 "$BIN/$name"
    echo "installed $name $version"
done
