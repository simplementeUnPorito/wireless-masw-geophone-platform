#!/bin/bash
# Espera a que termine la busqueda por etapas y encadena el barrido fino,
# despues las tier lists y el PDF. Cada paso deja su propio log.
cd "$(dirname "$0")"
while ! grep -q TOTAL cache/log_v2.txt 2>/dev/null; do sleep 20; done
echo "[$(date +%H:%M)] etapas 1-3 listas, arranca el barrido fino"
python -u buscar_fino.py > cache/log_fino.txt 2>&1
echo "[$(date +%H:%M)] barrido fino listo (exit $?)"
python -u tierlists.py > cache/log_tiers.txt 2>&1
python -u informe_final.py > cache/log_informe.txt 2>&1
echo "[$(date +%H:%M)] informe listo (exit $?)"
