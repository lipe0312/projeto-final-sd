"""Relógio escalar de Lamport e relógio vetorial.

As duas classes não usam trava: quem chama (app.py) segura a trava do
processo antes de mexer nelas, assim o relógio e o registro do evento
mudam juntos.
"""


class RelogioLamport:
    def __init__(self):
        self.valor = 0

    def tick(self):
        # evento interno ou envio: L = L + 1
        self.valor += 1
        return self.valor

    def receber(self, lm):
        # recebimento: L = max(L, Lm) + 1
        self.valor = max(self.valor, lm) + 1
        return self.valor


class RelogioVetorial:
    def __init__(self, n, i):
        self.v = [0] * n
        self.i = i  # posição deste processo no vetor

    def copia(self):
        return list(self.v)

    def tick(self):
        # evento interno ou envio: V[i] = V[i] + 1
        self.v[self.i] += 1
        return self.copia()

    def receber(self, vm):
        # recebimento: V[k] = max(V[k], Vm[k]) para todo k, depois V[i] = V[i] + 1
        for k in range(len(self.v)):
            self.v[k] = max(self.v[k], vm[k])
        self.v[self.i] += 1
        return self.copia()
