#!/bin/bash
# S5 tarea 36 · Prueba del proyecto en Linux (sección 11 de la P6).
#
# Instala requirements.txt en un contenedor python:3.12-slim (Debian) y corre ahí las comprobaciones del proyecto,
# con el repositorio montado en solo lectura: no cambia nada del repositorio salvo las dos salidas de abajo.
#   docs/evidencias/11_prueba_linux.txt                 todo lo que imprime la prueba
#   docs/infraestructura/ficha_linux_docker.md y .json  ficha del contenedor
#
# Requisitos: Docker y data/processed/ completo. Para que la ficha lea la base, PostgreSQL de esta computadora
# en el puerto PGPORT (5432 por omisión); si hace falta contraseña se toma de PGPASSWORD.
# Uso, desde la raíz del repositorio:   bash docs/infraestructura/linux/correr_prueba.sh   (un par de minutos)
set -uo pipefail
AQUI="$(cd "$(dirname "$0")" && pwd)"
RAIZ="$(cd "$AQUI/../../.." && pwd)"
mkdir -p "$RAIZ/docs/evidencias"
TEMPORAL="$(mktemp -d)"
VARIABLES=(-e PGHOST=host.docker.internal -e "PGPORT=${PGPORT:-5432}" -e "PGUSER=${PGUSER:-postgres}")
[ -n "${PGPASSWORD:-}" ] && VARIABLES+=(-e PGPASSWORD)
docker run --rm "${VARIABLES[@]}" -v "$RAIZ":/src:ro -v "$AQUI":/scripts:ro -v "$TEMPORAL":/out \
    python:3.12-slim bash /scripts/dentro_del_contenedor.sh | tee "$RAIZ/docs/evidencias/11_prueba_linux.txt"
cp "$TEMPORAL"/ficha_linux_docker.md "$TEMPORAL"/ficha_linux_docker.json "$RAIZ/docs/infraestructura/" 2>/dev/null
rm -rf "$TEMPORAL"
