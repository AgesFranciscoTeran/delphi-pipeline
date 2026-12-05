#!/usr/bin/env bash
# Rehace v5 desde su propio caché después de cambiar ejemplos o reglas: sólo se reextraen las
# respuestas cuyo prompt cambió. Respaldo previo en Resultados_v5_previo*.
# Log: ~/Delphi/Resultados_v5.actualizar.log
set -uo pipefail
source ~/.delphi_env
source ~/.venvs/delphi/bin/activate
cd ~/Delphi
export DELPHI_EJEMPLOS=$PWD/datos/calibracion/ejemplos_r1.json DELPHI_N_EJEMPLOS=3 \
       DELPHI_REGLAS=$PWD/docs/calibracion_reglas.md DELPHI_WORKERS=${DELPHI_WORKERS:-12}
{
  echo "== inicio $(date -Is)"
  rm -rf Resultados_v5_previo Resultados_v5_previo_k1 Resultados_v5_previo_k2 Resultados_v5_previo_k3
  cp -r Resultados_v5 Resultados_v5_previo
  CARPETAS=""
  for k in 1 2 3; do
    cp -r Resultados_v5_k$k Resultados_v5_previo_k$k
    export DELPHI_RESULTADOS=$PWD/Resultados_v5_k$k
    python3 -u pipeline/extract_arguments.py > Resultados_v5_k$k/actualizar.log 2>&1 \
      && python3 pipeline/consensus_metrics.py >> Resultados_v5_k$k/actualizar.log 2>&1 \
      || { echo "ABORTADO k$k"; exit 1; }
    grep -E "Valid responses|^Done" Resultados_v5_k$k/actualizar.log
    CARPETAS="$CARPETAS Resultados_v5_k$k"
  done
  python3 tools/consolidar.py $CARPETAS --salida Resultados_v5 | grep -E "unánimes|sin mayoría"
  export DELPHI_RESULTADOS=$PWD/Resultados_v5
  ./run.sh --sin-llm > Resultados_v5/actualizar_consenso.log 2>&1
  echo "FIN rc=$? $(date -Is)"
} >> ~/Delphi/Resultados_v5.actualizar.log 2>&1
