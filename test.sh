#!/bin/bash
#
# clean + reinstall + unit testovi.
#
# Testovi platforme su u platform/tests/, a testovi plugin-a u tests/ foldera tog plugin-a. NE
# instaliraju se sa komponentom — pokreću se nad onim što je instalirano u venv-u, isto kao
# aplikacija. Zato se komponente prvo reinstaliraju: test nad zastarelom kopijom iz site-packages
# bi prolazio ili padao iz pogrešnog razloga.
#
# Svaki folder sa testovima se pokreće u svom procesu. Testovi import-uju pomoćne module iz svog
# foldera po imenu (graphs.py, plugin_stubs.py, graph_checks.py), pa bi dva foldera u istom
# procesu delila jedan sys.path i mogla da učitaju tuđi modul istog imena. Rezultat je neuspeh
# ako padne bilo koji folder, ali se pokreću svi, da se vidi sve što ne radi.
#
# Posle njih idu testovi Django aplikacije (graph_explorer/webapp/tests.py), preko Django-ovog
# test runner-a, jer traže podešen Django i test bazu za sesije.
#
# Dodatni argumenti se prosleđuju unittest-u, npr. ./test.sh -v. Django-ov runner ih ne dobija,
# jer drugačije čita iste opcije (kod njega -v traži broj).

set -euo pipefail
cd "$(dirname "$0")"

DJANGO_PROJECT=graph_explorer

# Isti redosled kao u install.sh. Komponenta koja još nema testove se preskače.
TEST_DIRS=(
  platform/tests
  datasource_json/tests
  datasource_xml/tests
  simple_visualizer/tests
  block_visualizer/tests
)

./install.sh

failed=()
for tests in "${TEST_DIRS[@]}"; do
  [ -d "$tests" ] || continue
  echo "== Testovi: $tests =="
  python -m unittest discover -s "$tests" "$@" || failed+=("$tests")
done

if [ -f "$DJANGO_PROJECT/manage.py" ]; then
  echo "== Testovi: web aplikacija ($DJANGO_PROJECT/webapp) =="
  (cd "$DJANGO_PROJECT" && python manage.py test webapp) || failed+=("$DJANGO_PROJECT/webapp")
fi

if [ ${#failed[@]} -gt 0 ]; then
  echo "== PALI: ${failed[*]} =="
  exit 1
fi
