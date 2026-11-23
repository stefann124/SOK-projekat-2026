#!/bin/bash
#
# clean + reinstall svih komponenti.
#
# Posle svake izmene komponente ona mora ponovo da se instalira da bi se promena videla u
# site-packages. Ovaj korak dele run.sh (pa pokreće server) i test.sh (pa pokreće testove).

set -euo pipefail
cd "$(dirname "$0")"

# Redosled prati zavisnosti: api prvi (od njega zavise svi), pa platforma, pa plugini.
COMPONENTS=(
  api
  platform
  datasource_json
  datasource_xml
  simple_visualizer
  block_visualizer
)

if [ -z "${VIRTUAL_ENV:-}" ]; then
  echo "GREŠKA: aktiviraj virtuelno okruženje prvo — source venv/bin/activate"
  exit 1
fi

./clean.sh

echo "== Instalacija komponenti =="
for component in "${COMPONENTS[@]}"; do
  if [ -f "$component/pyproject.toml" ]; then
    pip install "./$component"
  else
    echo "   preskačem ./$component (još nije napravljena)"
  fi
done
