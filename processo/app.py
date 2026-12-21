import logging
import os
import random
import threading
import time

import requests
from flask import Flask, jsonify, request

from relogios import RelogioLamport, RelogioVetorial

PID = os.environ["PID"]                                  # ex.: P1
PROCESSOS = os.environ.get("PROCESSOS", "P1,P2,P3").split(",")
AUTO = os.environ.get("AUTO", "1") == "1"                # gera eventos sozinho
INTERVALO = (float(os.environ.get("INTERVALO_MIN", "1")), float(os.environ.get("INTERVALO_MAX", "4")))
ATRASO = (float(os.environ.get("ATRASO_MIN", "0.5")), float(os.environ.get("ATRASO_MAX", "3")))

I = PROCESSOS.index(PID)
OUTROS = [p for p in PROCESSOS if p != PID]

lamport = RelogioLamport()
vetor = RelogioVetorial(len(PROCESSOS), I)
eventos = []
trava = threading.Lock()  # protege lamport, vetor e eventos

app = Flask(__name__)
logging.getLogger("werkzeug").setLevel(logging.ERROR)  # esconde o log de acesso HTTP


def fmt(v):
    return "[" + ",".join(str(x) for x in v) + "]"


def registrar(tipo, msg, l_antes, v_antes, extra=""):
    """Chamada sempre com a trava segura."""
    ev = {
        "id": f"{PID}.{vetor.v[I]}",   # V[i] conta os eventos locais, serve de id
        "processo": PID,
        "tipo": tipo,
        "msg": msg,
        "lamport_antes": l_antes,
        "lamport": lamport.valor,
        "vetor_antes": v_antes,
        "vetor": vetor.copia(),
    }
    eventos.append(ev)
    print(
        f"{ev['id']:<6} {tipo:<11} {extra:<38} "
        f"L: {l_antes:>2} -> {ev['lamport']:<3} V: {fmt(v_antes)} -> {fmt(ev['vetor'])}",
        flush=True,
    )
    return ev


def evento_interno(descricao):
    with trava:
        l_antes, v_antes = lamport.valor, vetor.copia()
        lamport.tick()
        vetor.tick()
        return registrar("INTERNO", {"conteudo": descricao}, l_antes, v_antes, descricao)


def enviar(destinos, conteudo):
    with trava:
        l_antes, v_antes = lamport.valor, vetor.copia()
        lm = lamport.tick()
        vm = vetor.tick()
        msg = {
            "id": f"{PID}.{vm[I]}",   # a mensagem leva o id do evento de envio
            "origem": PID,
            "conteudo": conteudo,
            "lamport": lm,
            "vetor": vm,
        }
        ev = registrar("ENVIO", {**msg, "destinos": destinos}, l_antes, v_antes,
                       f"msg {msg['id']} -> {','.join(destinos)}")
    # a transmissão fica fora da trava: o processo segue vivo enquanto a rede "atrasa"
    for d in destinos:
        threading.Thread(target=transmitir, args=(d, msg), daemon=True).start()
    return ev


def transmitir(destino, msg):
    time.sleep(random.uniform(*ATRASO))  # atraso de rede simulado
    url = f"http://{destino.lower()}:5000/mensagem"
    for _ in range(5):
        try:
            requests.post(url, json=msg, timeout=5).raise_for_status()
            return
        except requests.ConnectionError:
            time.sleep(1)  # destino ainda não subiu: a mensagem não chegou, pode repetir
        except requests.RequestException:
            break          # timeout ou erro HTTP: não repete para não entregar duas vezes
    print(f"falha ao entregar {msg['id']} para {destino}", flush=True)


@app.post("/mensagem")
def receber():
    msg = request.get_json()
    with trava:
        l_antes, v_antes = lamport.valor, vetor.copia()
        lamport.receber(msg["lamport"])
        vetor.receber(msg["vetor"])
        ev = registrar("RECEBIMENTO", msg, l_antes, v_antes,
                       f"msg {msg['id']} <- {msg['origem']} Lm={msg['lamport']} Vm={fmt(msg['vetor'])}")
    return jsonify(ev)


@app.post("/interno")
def rota_interno():
    dados = request.get_json(silent=True) or {}
    return jsonify(evento_interno(dados.get("descricao", "processamento local")))


@app.post("/enviar")
def rota_enviar():
    dados = request.get_json(silent=True) or {}
    destinos = dados.get("para") or OUTROS
    if not isinstance(destinos, list) or not set(destinos) <= set(OUTROS):
        return jsonify({"erro": f"'para' deve ser uma lista com processos de {OUTROS}"}), 400
    return jsonify(enviar(destinos, dados.get("conteudo", f"mensagem de {PID}")))


@app.get("/eventos")
def rota_eventos():
    with trava:
        return jsonify(list(eventos))


@app.get("/estado")
def rota_estado():
    with trava:
        return jsonify({"processo": PID, "lamport": lamport.valor, "vetor": vetor.copia()})


def gerador():
    """Sorteia eventos: interno, unicast ou multicast."""
    time.sleep(3)  # espera os outros contêineres subirem
    n = 0
    while True:
        time.sleep(random.uniform(*INTERVALO))
        n += 1
        sorteio = random.random()
        if sorteio < 0.3:
            evento_interno(f"calculo local #{n}")
        elif sorteio < 0.75:
            enviar([random.choice(OUTROS)], f"msg {n} de {PID}")
        else:
            enviar(OUTROS, f"multicast {n} de {PID}")


if __name__ == "__main__":
    print(f"{PID} iniciado | posicao no vetor: {I} | processos: {PROCESSOS} | auto: {AUTO}", flush=True)
    if AUTO:
        threading.Thread(target=gerador, daemon=True).start()
    app.run(host="0.0.0.0", port=5000, threaded=True)
