#!/usr/bin/env bash
set +e
for file in "$@"; do
  printf '\n===== %s =====\n' "$file"
  if [ -f "$file" ]; then
    sed -n '1,500p' "$file"
  else
    printf 'MISSING\n'
  fi
done
