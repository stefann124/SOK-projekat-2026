#!/bin/bash
#
# clean + reinstall + unit testovi.
#
# Testovi su u platform/tests/ i NE instaliraju se sa komponentom — pokreću se nad onim što je
# instalirano u venv-u, isto kao aplikacija. Zato se komponente prvo reinstaliraju: test nad
# zastarelom kopijom iz site-packages bi prolazio ili padao iz pogrešnog razloga.
#
# Dodatni argumenti se prosleđuju unittest-u, npr. ./test.sh -v

set -euo pipefail
cd "$(dirname "$0")"

TESTS=platform/tests

./install.sh

if [ ! -d "$TESTS" ]; then
  echo "== Testovi još ne postoje ($TESTS/) — preskačem =="
  exit 0
fi

echo "== Testovi =="
python -m unittest discover -s "$TESTS" "$@"
