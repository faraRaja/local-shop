#!/bin/sh
# Check that a pull request follows Git Flow: check-branch.sh TARGET SOURCE
target=$1
source=$2

case "$target:$source" in
  main:release/?* | main:hotfix/?*) ;;
  develop:feature/?* | develop:bugfix/?* | develop:main) ;;
  main:*)
    echo "main only accepts release/... or hotfix/... branches, not '$source'."
    exit 1 ;;
  develop:*)
    echo "develop only accepts feature/... or bugfix/... branches, or main, not '$source'."
    exit 1 ;;
  *)
    echo "Open pull requests into develop or main, not '$target'."
    exit 1 ;;
esac
echo "OK: '$source' can go into '$target'."
