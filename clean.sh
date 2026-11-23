#!/bin/bash
#
# Vraća projekat u čisto stanje:
#   1. deinstalira sve komponente projekta iz venv-a,
#   2. briše generisane artefakte build-a (build/, dist/, *.egg-info/, __pycache__/).
#
# Zašto je (1) bitno: pip pri deinstalaciji briše samo fajlove iz RECORD-a te distribucije,
# pa zaostali fajlovi iz ranijih instalacija ostaju u site-packages i prave "duh" greške.
# Zašto je (2) bitno: setuptools sklapa wheel iz sadržaja build/ i NE briše ga između
# build-ova — stari sadržaj ume da završi u novom wheel-u iako je izvorni kod ispravljen.

set -euo pipefail
cd "$(dirname "$0")"

# Redosled je obrnut od instalacionog (prvo zavisni, pa api na kraju).
COMPONENTS=(
  graph_explorer
  block_visualizer
  simple_visualizer
  datasource_xml
  datasource_json
  platform
  api
)

if [ -z "${VIRTUAL_ENV:-}" ]; then
  echo "UPOZORENJE: virtuelno okruženje nije aktivirano (source venv/bin/activate)."
  echo "Prekidam da ne bih dirao sistemski Python."
  exit 1
fi

echo "== Deinstalacija komponenti =="
for component in "${COMPONENTS[@]}"; do
  [ -f "$component/pyproject.toml" ] || continue
  # Ime distribucije (sa crticom) se razlikuje od imena foldera — čita se iz pyproject.toml.
  dist_name=$(sed -n 's/^name *= *"\(.*\)"/\1/p' "$component/pyproject.toml" | head -1)
  [ -n "$dist_name" ] || continue
  pip uninstall -y "$dist_name" 2>/dev/null || true
done

echo "== Brisanje artefakata build-a =="
for component in "${COMPONENTS[@]}"; do
  [ -d "$component" ] || continue
  rm -rf "$component/build" "$component/dist"
  rm -rf "$component"/*.egg-info
done
find . -path ./venv -prune -o -name '__pycache__' -type d -print0 | xargs -0 rm -rf 2>/dev/null || true

# Zaostatak iz ranijih instalacija: graph_explorer je PEP 420 namespace paket i nijedna
# komponenta ne sme da isporuči graph_explorer/__init__.py (vidi dokumentaciju).
site_packages=$(python -c 'import site; print(site.getsitepackages()[0])')
if [ -e "$site_packages/graph_explorer" ]; then
  echo "   uklanjam zaostali $site_packages/graph_explorer"
  rm -rf "$site_packages/graph_explorer"
fi

echo "Čisto."
