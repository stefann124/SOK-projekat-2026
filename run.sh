#!/bin/bash
#
# clean + reinstall + runserver.
#
# Posle svake izmene komponente ona mora ponovo da se instalira da bi se promena videla u
# site-packages — ova skripta je taj ciklus u jednom koraku. Sama reinstalacija je u
# install.sh, koji koristi i test.sh.

set -euo pipefail
cd "$(dirname "$0")"

DJANGO_PROJECT=graph_explorer

if [ -z "${VIRTUAL_ENV:-}" ]; then
  echo "GREŠKA: aktiviraj virtuelno okruženje prvo — source venv/bin/activate"
  exit 1
fi

# D3.js se namerno NE čuva na gitu (spec 2.1.1), pa sveža kopija repozitorijuma nema
# lokalnu kopiju biblioteke — skida se pri prvom pokretanju, čim Django projekat postoji.
D3_FILE="$DJANGO_PROJECT/webapp/static/d3.v7.min.js"
D3_URL="https://d3js.org/d3.v7.min.js"

if [ -f "$DJANGO_PROJECT/manage.py" ] && [ ! -f "$D3_FILE" ]; then
  echo "== Preuzimanje D3.js v7 (ne čuva se na gitu) =="
  mkdir -p "$(dirname "$D3_FILE")"
  if ! curl -sS -f -L -o "$D3_FILE" "$D3_URL"; then
    rm -f "$D3_FILE"
    echo "GREŠKA: preuzimanje nije uspelo. Skini $D3_URL ručno u $D3_FILE"
    exit 1
  fi
fi

./install.sh

if [ -f "$DJANGO_PROJECT/manage.py" ]; then
  echo "== Pokretanje Django servera =="
  cd "$DJANGO_PROJECT"
  python manage.py migrate
  python manage.py runserver
else
  echo "== Django projekat još ne postoji ($DJANGO_PROJECT/manage.py) — preskačem runserver =="
fi
