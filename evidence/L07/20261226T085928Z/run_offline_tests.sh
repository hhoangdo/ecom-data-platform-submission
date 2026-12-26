#!/bin/sh
# Run one part of the offline suite: llm-0..2, llm-3 (contract, property, integration, load), other-0..2, or rest.
part=$1; out=$(dirname "$0"); py=.venv/Scripts/python.exe; i=${part##*-}
skip="not live_mcp and not live_l05_citation_partial"
pick() { awk -v i="$i" 'NR % 3 == i'; }
case $part in
  llm-3) files="tests/contract tests/property tests/integration tests/load" ;;
  llm-*) files=$(ls tests/unit/llm/test_*.py | pick) ;;
  other-*) files=$(ls tests/unit/test_*.py | pick) ;;
esac
$py -m pytest -q -p no:cacheprovider -k "$skip" $files > "$out/pytest-$part.txt" 2>&1
echo "$part exit $? $(tail -1 "$out/pytest-$part.txt")"
