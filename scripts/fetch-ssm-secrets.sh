#!/usr/bin/env bash
# Writes the Docker secret files of the production stack from AWS Systems
# Manager Parameter Store (cloud deployment, docs/cloud/README.md). Runs on the
# server with its instance role; the role may read only this prefix.
#
# Usage: scripts/fetch-ssm-secrets.sh DEPLOY_DIR
# Reads AWS_REGION and SSM_PREFIX from the environment or /etc/kinetune.env.
#
# The files are 0644 inside a 0700 directory: Compose mounts them unchanged
# and the services read them as other users inside the containers.
set -euo pipefail

DEPLOY_DIR="${1:?usage: fetch-ssm-secrets.sh DEPLOY_DIR}"
# shellcheck disable=SC1091
[ -f /etc/kinetune.env ] && . /etc/kinetune.env
: "${AWS_REGION:?AWS_REGION is not set}" "${SSM_PREFIX:?SSM_PREFIX is not set}"
export AWS_REGION

mkdir -p "$DEPLOY_DIR/secrets"
chmod 700 "$DEPLOY_DIR/secrets"
for name in postgres_password migrator_password api_password reader_password admin_password jwt_secret; do
    value="$(aws ssm get-parameter --name "$SSM_PREFIX/$name" --with-decryption \
        --query Parameter.Value --output text)" || {
        echo "cannot read $SSM_PREFIX/$name (created by deploy/aws/create-secrets.sh?)" >&2; exit 1; }
    [ -n "$value" ] || { echo "$SSM_PREFIX/$name is empty" >&2; exit 1; }
    file="$DEPLOY_DIR/secrets/$name.txt"
    (umask 022; printf '%s' "$value" > "$file.new")
    mv "$file.new" "$file"
    echo "ok   secret $name"
done

# Optional: the key of the language model, created by hand (docs/cloud/README.md).
# Without the parameter the file is empty and the platform works without AI.
file="$DEPLOY_DIR/secrets/openai_api_key.txt"
if value="$(aws ssm get-parameter --name "$SSM_PREFIX/openai_api_key" --with-decryption \
        --query Parameter.Value --output text 2>"$file.err")"; then
    echo "ok   secret openai_api_key"
elif grep -q ParameterNotFound "$file.err"; then
    value=""
    echo "ok   no openai_api_key: the platform runs without AI"
else
    cat "$file.err" >&2; rm -f "$file.err"; exit 1
fi
rm -f "$file.err"
(umask 022; printf '%s' "$value" > "$file.new")
mv "$file.new" "$file"
