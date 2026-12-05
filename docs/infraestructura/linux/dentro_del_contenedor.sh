#!/bin/bash
# Lo corre correr_prueba.sh dentro de python:3.12-slim. /src es el repositorio (solo lectura) y /out la salida.
set -uo pipefail
paso() { echo; echo "=================== $1"; }
paso "sistema"
grep -E '^PRETTY_NAME=' /etc/os-release; uname -srm; python --version; echo "procesadores: $(nproc)"; date -u '+%F %H:%M UTC'
paso "apt-get install libgomp1 (OpenMP; LightGBM lo necesita en Linux)"
t0=$(date +%s)
apt-get update -qq > /out/apt.log 2>&1 && apt-get install -y -qq --no-install-recommends libgomp1 >> /out/apt.log 2>&1
echo "exit=$? en $(( $(date +%s) - t0 )) s"
paso "copia del repositorio (sin .venv, .git, data/raw ni la cache de osmnx)"
mkdir -p /repo
tar -C /src --exclude=./.venv --exclude=./.git --exclude=./data/raw --exclude=./data/processed/cache_osmnx -cf - . \
    | tar -C /repo -xf -
du -sh /repo | cut -f1
cd /repo
paso "pip install -r requirements.txt"
t0=$(date +%s)
pip install --no-cache-dir --disable-pip-version-check --root-user-action=ignore -q -r requirements.txt > /out/pip.log 2>&1
echo "exit=$? en $(( $(date +%s) - t0 )) s"
paso "python src/verificar_entorno.py"
python src/verificar_entorno.py 2>/dev/null; echo "exit=$?"
paso "python src/ficha_infraestructura.py --equipo linux_docker (base de la computadora por host.docker.internal)"
python src/ficha_infraestructura.py --equipo linux_docker 2>&1 | grep -v "^Guardado"; echo "exit=${PIPESTATUS[0]}"
cp docs/infraestructura/ficha_linux_docker.* /out/ 2>/dev/null
paso "modelos ajustados en la Mac, cargados en Linux"
python /scripts/comparar_predicciones.py; echo "exit=$?"
paso "python src/verificar_ruteo.py"
t0=$(date +%s); python src/verificar_ruteo.py; echo "exit=$? en $(( $(date +%s) - t0 )) s"
paso "python src/verificar_knox.py"
t0=$(date +%s); python src/verificar_knox.py; echo "exit=$? en $(( $(date +%s) - t0 )) s"
paso "fin"
