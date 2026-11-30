#!/usr/bin/env bash
#desc           :Runs every gate: the runtime source, lock file, format, lint, type check, import contracts, and the unit tests with coverage.
#===============================================================================

set -euo pipefail

readonly RUNTIME_URL='https://github\.com/exbotanical/music-manager-runtime'
readonly RELEASE_TAG='v[0-9]+\.[0-9]+\.[0-9]+'
readonly RUNTIME_REFERENCE="^  \"music-manager-runtime @ git\+${RUNTIME_URL}@${RELEASE_TAG}\",\$"
readonly RUNTIME_LOCKED="source = \{ git = \"${RUNTIME_URL}\?rev=${RELEASE_TAG}#[0-9a-f]{40}\" \}"

die() {
  printf 'check.bash: %s\n' "$@" >&2
  exit 1
}

# A path or branch source would install a library commit that no tag records.
check_runtime_source() {
  local locked
  grep -Eq -- "$RUNTIME_REFERENCE" pyproject.toml ||
    die 'pyproject.toml must name music-manager-runtime as a git reference to a release tag'
  locked=$(grep -A 2 -- '^name = "music-manager-runtime"$' uv.lock) ||
    die 'uv.lock does not lock music-manager-runtime'
  [[ $locked =~ $RUNTIME_LOCKED ]] ||
    die 'uv.lock must lock music-manager-runtime from a release tag on GitHub'
}

main() {
  local root
  root=$(CDPATH="" cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
  cd -- "$root"
  check_runtime_source
  uv lock --check
  uv run --frozen ruff format --check .
  uv run --frozen ruff check .
  uv run --frozen basedpyright
  uv run --frozen lint-imports
  uv run --frozen pytest --cov --cov-report=term-missing
}

main "$@"
