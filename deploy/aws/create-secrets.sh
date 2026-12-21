#!/usr/bin/env bash
# Creates the production passwords in AWS Systems Manager Parameter Store
# (SecureString, encrypted with the AWS managed key). Run it once in AWS
# CloudShell, in the region of the stack: the values are generated there and
# never pass through a laptop, GitHub or the repository.
#
# Usage: bash create-secrets.sh [--prefix /kinetune/prod]
#
# Existing parameters are kept (the database was initialised with them;
# a new password would not match it). To change one, see docs/cloud/README.md.
set -euo pipefail

PREFIX="/kinetune/prod"
[ "${1:-}" = "--prefix" ] && PREFIX="${2:?--prefix needs a value}"

random() {
    # $1 = length; characters [A-Za-z0-9]: no quoting problems anywhere
    local value=""
    while [ "${#value}" -lt "$1" ]; do
        value="$value$(head -c 256 /dev/urandom | LC_ALL=C tr -dc 'A-Za-z0-9')"
    done
    printf '%s' "${value:0:$1}"
}

for name in postgres_password migrator_password api_password reader_password admin_password jwt_secret; do
    if aws ssm get-parameter --name "$PREFIX/$name" >/dev/null 2>&1; then
        echo "kept     $PREFIX/$name (exists)"
        continue
    fi
    length=32; [ "$name" = "jwt_secret" ] && length=48
    aws ssm put-parameter --name "$PREFIX/$name" --type SecureString \
        --value "$(random "$length")" --no-overwrite >/dev/null
    echo "created  $PREFIX/$name"
done
