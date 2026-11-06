#!/bin/bash
cd "$(dirname "$0")"
# 1) esperar a que termine el barrido de parametros corregido
while pgrep -f "etapa4_params\|buscar_fino" >/dev/null 2>&1; do sleep 20; done
while [ ! -f cache/experimentos_e4_par_v2.csv ]; do sleep 20; done
echo "[$(date +%H:%M)] parametros v2 listos"
# 2) rehacer la etapa 1 con la mascara de apertura corregida
python -u buscar.py > cache/log_todo_v2.txt 2>&1
echo "[$(date +%H:%M)] etapas 1-3 v2 listas (exit $?)"
# 3) informe solo con datos v2
python -u tierlists.py > cache/log_tiers_v2.txt 2>&1
python -u informe_final.py > cache/log_informe_v2.txt 2>&1
echo "[$(date +%H:%M)] informe v2 listo (exit $?)"
