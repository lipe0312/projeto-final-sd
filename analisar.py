"""Junta os eventos dos três processos e compara pares pelo relógio vetorial.

Uso:
    python3 analisar.py              tabela com todos os eventos, ordenada por Lamport
    python3 analisar.py P1.2 P3.4    relação entre dois eventos
    python3 analisar.py exemplos     acha um par causal e um par concorrente
"""
import json
import sys
from urllib.request import urlopen

PORTAS = {"P1": 5001, "P2": 5002, "P3": 5003}


def buscar_eventos():
    todos = []
    for pid, porta in PORTAS.items():
        try:
            with urlopen(f"http://localhost:{porta}/eventos", timeout=3) as r:
                todos.extend(json.load(r))
        except OSError:
            sys.exit(f"{pid} nao respondeu na porta {porta}. Os conteineres estao rodando?")
    return {e["id"]: e for e in todos}


def fmt(v):
    return "[" + ",".join(str(x) for x in v) + "]"


def comparar(va, vb):
    a_le_b = all(x <= y for x, y in zip(va, vb))
    b_le_a = all(y <= x for x, y in zip(va, vb))
    if a_le_b and b_le_a:
        return "="
    if a_le_b:
        return "->"
    if b_le_a:
        return "<-"
    return "||"


def explicar(a, b):
    va, vb = a["vetor"], b["vetor"]
    rel = comparar(va, vb)
    print(f"a = {a['id']:<6} {a['tipo']:<11} L={a['lamport']:<3} V={fmt(va)}")
    print(f"b = {b['id']:<6} {b['tipo']:<11} L={b['lamport']:<3} V={fmt(vb)}")
    if rel == "->":
        print(f"V(a) <= V(b) em todas as posicoes e diferente em pelo menos uma: a -> b")
    elif rel == "<-":
        print(f"V(b) <= V(a) em todas as posicoes e diferente em pelo menos uma: b -> a")
    elif rel == "||":
        ka = next(k for k in range(len(va)) if va[k] > vb[k])
        kb = next(k for k in range(len(va)) if vb[k] > va[k])
        print(f"V(a)[{ka}]={va[ka]} > V(b)[{ka}]={vb[ka]}  e  V(b)[{kb}]={vb[kb]} > V(a)[{kb}]={va[kb]}")
        print("nenhum vetor domina o outro: a || b (concorrentes)")
        if a["lamport"] != b["lamport"]:
            print(f"repare que L(a)={a['lamport']} e L(b)={b['lamport']} sao diferentes, "
                  "mas Lamport sozinho nao prova causalidade")
    else:
        print("vetores iguais: e o mesmo evento")


def tabela(evs):
    ordem = sorted(evs.values(), key=lambda e: (e["lamport"], e["processo"]))
    print(f"{'evento':<7}{'tipo':<12}{'mensagem':<24}{'L':>4}   {'V antes':<11}{'V depois':<11}")
    for e in ordem:
        m = e["msg"]
        if e["tipo"] == "ENVIO":
            desc = f"{m['id']} -> {','.join(m['destinos'])}"
        elif e["tipo"] == "RECEBIMENTO":
            desc = f"{m['id']} <- {m['origem']}"
        else:
            desc = m["conteudo"]
        print(f"{e['id']:<7}{e['tipo']:<12}{desc:<24}{e['lamport']:>4}   "
              f"{fmt(e['vetor_antes']):<11}{fmt(e['vetor']):<11}")


def exemplos(evs):
    lista = list(evs.values())
    # causal: um evento de um processo que chegou, via mensagens, a outro processo
    causal = next(((a, b) for a in lista for b in lista
                   if a["processo"] != b["processo"] and b["tipo"] == "RECEBIMENTO"
                   and b["msg"]["origem"] != a["processo"]
                   and comparar(a["vetor"], b["vetor"]) == "->"), None)
    # concorrente: processos diferentes, vetores incomparáveis, de preferência com L(a) < L(b)
    conc = [(a, b) for a in lista for b in lista
            if a["processo"] < b["processo"] and comparar(a["vetor"], b["vetor"]) == "||"]
    conc.sort(key=lambda p: p[0]["lamport"] >= p[1]["lamport"])
    print("== relacao causal ==")
    explicar(*causal) if causal else print("nenhum ainda, deixe rodar mais um pouco")
    print("\n== eventos concorrentes ==")
    explicar(*conc[0]) if conc else print("nenhum ainda, deixe rodar mais um pouco")


if __name__ == "__main__":
    evs = buscar_eventos()
    args = sys.argv[1:]
    if not args:
        tabela(evs)
    elif args[0] == "exemplos":
        exemplos(evs)
    elif len(args) == 2:
        faltando = [a for a in args if a not in evs]
        if faltando:
            sys.exit(f"evento nao encontrado: {', '.join(faltando)}")
        explicar(evs[args[0]], evs[args[1]])
    else:
        print(__doc__)
