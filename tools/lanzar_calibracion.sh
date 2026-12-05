#!/usr/bin/env bash
# Experimento de calibración (docs/experimento_calibracion.md) en spark-adi, dentro de tmux.
#   tools/lanzar_calibracion.sh <nombre> <ids.json> [n_ejemplos] [reglas.md] [k]
#   tools/lanzar_calibracion.sh C1_dev datos/calibracion/ids_dev.json 3
#   tools/lanzar_calibracion.sh C2_dev_it1 datos/calibracion/ids_dev.json 3 docs/calibracion_reglas.md
# n_ejemplos = 0 -> sin ejemplos. k corridas en Resultados_cal_<nombre>_k<i>, voto en
# Resultados_cal_<nombre>. Log: ~/Delphi/Resultados_cal_<nombre>.log
set -uo pipefail
NOMBRE=$1; IDS=$2; N=${3:-3}; REGLAS=${4:-}; K=${5:-3}
source ~/.delphi_env
source ~/.venvs/delphi/bin/activate
cd ~/Delphi
LOG=$HOME/Delphi/Resultados_cal_$NOMBRE.log
{
  echo "== inicio $NOMBRE ids=$IDS n=$N reglas=${REGLAS:-no} k=$K $(date -Is)"
  export DELPHI_SOLO_IDS=$PWD/$IDS DELPHI_WORKERS=${DELPHI_WORKERS:-12}
  if [ "$N" -gt 0 ]; then
    export DELPHI_EJEMPLOS=$PWD/datos/calibracion/ejemplos_r1.json DELPHI_N_EJEMPLOS=$N
  fi
  [ -n "$REGLAS" ] && export DELPHI_REGLAS=$PWD/$REGLAS
  CARPETAS=""
  for k in $(seq 1 "$K"); do
    D=$PWD/Resultados_cal_${NOMBRE}_k$k
    mkdir -p "$D"                       # si existe, se reanuda desde su caché
    export DELPHI_RESULTADOS=$D
    python3 pipeline/preprocess.py > "$D/run.log" 2>&1 \
      && python3 pipeline/classify_questions.py >> "$D/run.log" 2>&1 \
      && python3 -u pipeline/extract_arguments.py >> "$D/run.log" 2>&1 \
      || { echo "ABORTADO en k$k (ver $D/run.log)"; exit 1; }
    grep -E "Calibración|SOLO_IDS|^Done" "$D/run.log"
    CARPETAS="$CARPETAS $D"
  done
  python3 tools/consolidar.py $CARPETAS --salida "$PWD/Resultados_cal_$NOMBRE"
  echo "FIN rc=$? $(date -Is)"
} >> "$LOG" 2>&1
