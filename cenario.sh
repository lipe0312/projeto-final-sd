#!/bin/sh
set -e
# Sequência fixa de eventos para a demonstração.
# Suba os processos sem o gerador automático:  AUTO=0 docker compose up --build
# Em outro terminal:                           ./cenario.sh

DIR=$(dirname "$0")

p() { curl -sf -o /dev/null -X POST -H 'Content-Type: application/json' -d "$3" "http://localhost:$1/$2"; }

echo "P3: evento interno"
p 5003 interno '{"descricao": "P3 trabalhando sozinho"}'

echo "P1: evento interno"
p 5001 interno '{"descricao": "P1 prepara pedido"}'

echo "P1: envia para P2"
p 5001 enviar '{"para": ["P2"], "conteudo": "pedido"}'
sleep 4

echo "P2: repassa para P3"
p 5002 enviar '{"para": ["P3"], "conteudo": "pedido repassado"}'
sleep 4

echo "P2: evento interno"
p 5002 interno '{"descricao": "P2 registra repasse"}'

echo "P3: multicast para P1 e P2"
p 5003 enviar '{"para": ["P1", "P2"], "conteudo": "confirmacao"}'
sleep 4

echo
python3 "$DIR/analisar.py"
echo
python3 "$DIR/analisar.py" P1.1 P3.2
echo
python3 "$DIR/analisar.py" P3.1 P2.2
