#!/bin/sh
set -eu
npm run typecheck
npm run lint
npm run build
if [ "$#" -gt 0 ]; then npm run test -- "$@"; else npm run test; fi
printf '\nPASS: typecheck, lint, build and domain tests\n'
