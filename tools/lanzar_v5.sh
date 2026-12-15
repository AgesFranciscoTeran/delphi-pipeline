#!/usr/bin/env bash
# Corridas v5 en spark-adi: el prompt de v4f calibrado con la experta (configuración C2 de
# docs/experimento_calibracion.md): 3 ejemplos de la experta de la ronda 1 por pregunta (dejando
# fuera la propia respuesta) + la regla del total semanal (docs/calibracion_reglas.md).
# Todo lo demás (modelo, taxonomía, bandas, consenso) igual que v4f. Cambia el prompt de todas
# las respuestas, así que se reextraen las 775 en cada corrida.
# Log: ~/Delphi/Resultados_v5.pipeline.log
source ~/.delphi_env
source ~/.venvs/delphi/bin/activate
cd ~/Delphi
export DELPHI_EJEMPLOS=$PWD/datos/calibracion/ejemplos_r1.json DELPHI_N_EJEMPLOS=3 \
       DELPHI_REGLAS=$PWD/docs/calibracion_reglas.md DELPHI_WORKERS=${DELPHI_WORKERS:-12}
{
  echo "== inicio v5 $(date -Is)"
  tools/correr_k.sh Resultados_v4f Resultados_v5 3 \
  && mkdir -p Resultados_v5/argumentos \
  && cp Resultados_v4f/argumentos/corridas.json Resultados_v5/argumentos/ \
  && DELPHI_RESULTADOS=$HOME/Delphi/Resultados_v5 python -u tools/argumentos.py --k 3
  echo "FIN rc=$? $(date -Is)"
} > ~/Delphi/Resultados_v5.pipeline.log 2>&1
