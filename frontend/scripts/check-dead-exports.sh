#!/usr/bin/env bash
# Fail when ts-prune finds unused exports in app code.
#
# Scope: the ui barrel (src/components/ui/index.ts) is excluded — it is the
# registry/external surface, not the app's import path — and "(used in
# module)" hits are filtered (exported types consumed in their own module).
set -euo pipefail

out=$(pnpm -s dead-exports | grep -v "(used in module)" || true)
if [ -n "$out" ]; then
  echo "Dead exports found — delete them (or import them somewhere real):"
  echo "$out"
  exit 1
fi
echo "No dead exports."
