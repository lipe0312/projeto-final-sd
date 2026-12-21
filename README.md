# Troca de mensagens com relógios lógicos

Projeto prático de Fundamentos de Sistemas Distribuídos (MATA88, UFBA, 2026.2), Prof. Raimundo J. de A. Macêdo.

Aluno: Filipe Santana (224116485). Equipe de um integrante.

Repositório: https://github.com/lipe0312/projeto-final-sd

Três processos independentes (P1, P2, P3), cada um em seu contêiner, trocam mensagens assíncronas por HTTP. Cada processo mantém um relógio escalar de Lamport e um relógio vetorial, registra os três tipos de evento (interno, envio e recebimento) e mostra no log como os dois relógios mudam a cada evento.

## Arquitetura

```
             rede do docker compose (bridge)
   ┌──────────────┬──────────────────┬──────────────┐
   │              │                  │              │
┌──┴───┐  POST /mensagem  ┌──────┐  POST /mensagem  ┌──┴───┐
│  P1  │ ───────────────> │  P2  │ ───────────────> │  P3  │
│ :5001│ <─────────────── │ :5002│ <─────────────── │ :5003│
└──────┘   (qualquer par, unicast ou multicast)     └──────┘
  L1, V1[3]                 L2, V2[3]                 L3, V3[3]
```

- Linguagem: Python 3.12 com Flask (servidor) e requests (cliente).
- Comunicação: REST/HTTP. Uma mensagem é um `POST /mensagem` com JSON.
- Isolamento: cada processo roda em um contêiner próprio, a partir da mesma imagem, e só conhece os outros pelo nome na rede do compose (`p1`, `p2`, `p3`). Não existe memória nem volume compartilhado; o estado de cada processo só sai dele dentro de mensagens.
- Atrasos: cada envio espera um tempo aleatório entre 0,5 e 3 s antes de chegar ao destino, simulando a rede. Com isso aparecem eventos concorrentes e mensagens chegando fora da ordem de envio.

Cada processo tem duas threads de trabalho: o servidor Flask, que atende os recebimentos, e um gerador que sorteia eventos (30% interno, 45% unicast, 25% multicast) a cada 1 a 4 s. Como as duas mexem nos relógios, todo acesso ao estado local passa por uma única trava (`threading.Lock`).

## Os relógios

O código das regras está em [`processo/relogios.py`](processo/relogios.py) e o uso delas em [`processo/app.py`](processo/app.py).

| Evento | Lamport | Vetorial | Onde |
|---|---|---|---|
| interno | `L = L + 1` | `V[i] = V[i] + 1` | `evento_interno()` |
| envio | `L = L + 1`, a mensagem leva `L` | `V[i] = V[i] + 1`, a mensagem leva `V` | `enviar()` |
| recebimento | `L = max(L, Lm) + 1` | `V[k] = max(V[k], Vm[k])` para todo k, depois `V[i] = V[i] + 1` | `receber()` |

No envio, o incremento, a montagem da mensagem com `lamport` e `vetor` e o registro do evento acontecem dentro da trava. A transmissão (com o atraso simulado) acontece fora dela, em outra thread, para o processo continuar recebendo e gerando eventos enquanto a mensagem "viaja". No recebimento, a atualização dos dois relógios e o registro também ficam dentro da trava, então o log nunca mostra um estado intermediário.

Formato de uma mensagem:

```json
{"id": "P1.2", "origem": "P1", "conteudo": "pedido", "lamport": 2, "vetor": [2, 0, 0]}
```

O id de um evento é `processo.V[i]`. Como `V[i]` conta os eventos do próprio processo, ele já serve de número de sequência local. A mensagem leva o id do evento de envio que a gerou.

Um multicast é um único evento de envio: um incremento só, e a mesma mensagem (mesmo `L` e mesmo `V`) vai para todos os destinos. Os canais não garantem ordem FIFO, porque cada envio sorteia o seu atraso. Os relógios não dependem disso: a regra do máximo vale em qualquer ordem de chegada.

### Por que os dois relógios

O relógio de Lamport garante só um sentido: se `a → b` então `L(a) < L(b)`. O contrário não vale. Pela regra RL1 cada processo incrementa o seu relógio em qualquer evento, mesmo nos puramente locais, então dois processos que nunca trocaram mensagem podem chegar a valores comparáveis por acaso. Um valor menor indica só que aquele processo tinha contado menos eventos até ali.

O relógio vetorial resolve isso guardando uma posição por processo. O processo `pi` só incrementa a sua própria posição, e a posição de outro processo só cresce dentro de `Vi` quando chega uma mensagem que carregou esse valor. Por isso:

- `a → b` se e somente se `V(a) ≤ V(b)` em todas as posições e `V(a) ≠ V(b)`;
- `a ∥ b` quando nenhum vetor domina o outro.

Essa é a comparação feita em [`analisar.py`](analisar.py).

## Como executar

Requisitos: Docker com Docker Compose. Para o script de análise, Python 3.8 ou mais novo no host (só biblioteca padrão).

```sh
git clone https://github.com/lipe0312/projeto-final-sd.git
cd projeto-final-sd

# modo automático: os processos geram eventos sozinhos
docker compose up --build
```

O log de cada processo aparece no terminal com o prefixo do contêiner. Para parar: `Ctrl+C` e depois `docker compose down`.

### Cenário fixo (usado na demonstração)

Sobe os processos sem o gerador automático e dispara uma sequência conhecida de eventos:

```sh
AUTO=0 docker compose up --build      # terminal 1
./cenario.sh                          # terminal 2
```

### Disparo manual

Cada processo expõe uma API pequena nas portas 5001, 5002 e 5003:

| Rota | O que faz |
|---|---|
| `POST /interno` | evento interno. Corpo opcional: `{"descricao": "..."}` |
| `POST /enviar` | envio. Corpo opcional: `{"para": ["P2"], "conteudo": "..."}`. Sem `para`, faz multicast para os outros |
| `POST /mensagem` | usada entre os processos para entregar uma mensagem |
| `GET /eventos` | todos os eventos registrados no processo |
| `GET /estado` | valor atual de L e V |

```sh
curl -X POST localhost:5001/enviar -H 'Content-Type: application/json' -d '{"para": ["P3"], "conteudo": "oi"}'
curl localhost:5003/estado
```

## Saída esperada

Log do `cenario.sh` (agrupado por contêiner com `docker compose logs`). Cada linha traz o id do evento, o tipo, a mensagem envolvida (no recebimento, também o `Lm` e o `Vm` que vieram nela), Lamport antes e depois e o vetor antes e depois:

```
p1  | P1.1   INTERNO     P1 prepara pedido                      L:  0 -> 1   V: [0,0,0] -> [1,0,0]
p1  | P1.2   ENVIO       msg P1.2 -> P2                         L:  1 -> 2   V: [1,0,0] -> [2,0,0]
p1  | P1.3   RECEBIMENTO msg P3.3 <- P3 Lm=6 Vm=[2,2,3]         L:  2 -> 7   V: [2,0,0] -> [3,2,3]
p2  | P2.1   RECEBIMENTO msg P1.2 <- P1 Lm=2 Vm=[2,0,0]         L:  0 -> 3   V: [0,0,0] -> [2,1,0]
p2  | P2.2   ENVIO       msg P2.2 -> P3                         L:  3 -> 4   V: [2,1,0] -> [2,2,0]
p2  | P2.3   INTERNO     P2 registra repasse                    L:  4 -> 5   V: [2,2,0] -> [2,3,0]
p2  | P2.4   RECEBIMENTO msg P3.3 <- P3 Lm=6 Vm=[2,2,3]         L:  5 -> 7   V: [2,3,0] -> [2,4,3]
p3  | P3.1   INTERNO     P3 trabalhando sozinho                 L:  0 -> 1   V: [0,0,0] -> [0,0,1]
p3  | P3.2   RECEBIMENTO msg P2.2 <- P2 Lm=4 Vm=[2,2,0]         L:  1 -> 5   V: [0,0,1] -> [2,2,2]
p3  | P3.3   ENVIO       msg P3.3 -> P1,P2                      L:  5 -> 6   V: [2,2,2] -> [2,2,3]
```

Visão unificada dos três processos, ordenada por Lamport (`python3 analisar.py`):

```
evento tipo        mensagem                   L   V antes    V depois
P1.1   INTERNO     P1 prepara pedido          1   [0,0,0]    [1,0,0]
P3.1   INTERNO     P3 trabalhando sozinho     1   [0,0,0]    [0,0,1]
P1.2   ENVIO       P1.2 -> P2                 2   [1,0,0]    [2,0,0]
P2.1   RECEBIMENTO P1.2 <- P1                 3   [0,0,0]    [2,1,0]
P2.2   ENVIO       P2.2 -> P3                 4   [2,1,0]    [2,2,0]
P2.3   INTERNO     P2 registra repasse        5   [2,2,0]    [2,3,0]
P3.2   RECEBIMENTO P2.2 <- P2                 5   [0,0,1]    [2,2,2]
P3.3   ENVIO       P3.3 -> P1,P2              6   [2,2,2]    [2,2,3]
P1.3   RECEBIMENTO P3.3 <- P3                 7   [2,0,0]    [3,2,3]
P2.4   RECEBIMENTO P3.3 <- P3                 7   [2,3,0]    [2,4,3]
```

### Um caso causal

```
$ python3 analisar.py P1.1 P3.2
a = P1.1   INTERNO     L=1   V=[1,0,0]
b = P3.2   RECEBIMENTO L=5   V=[2,2,2]
V(a) <= V(b) em todas as posicoes e diferente em pelo menos uma: a -> b
```

P1.1 e P3.2 estão em processos que nunca trocaram mensagem diretamente, mas existe a cadeia P1.1 → P1.2 (envio) → P2.1 (recebimento) → P2.2 (envio) → P3.2 (recebimento). O vetor de P3.2 tem `V[0] = 2` justamente porque essa informação veio de P1 passando por P2.

### Um caso concorrente

```
$ python3 analisar.py P3.1 P2.2
a = P3.1   INTERNO     L=1   V=[0,0,1]
b = P2.2   ENVIO       L=4   V=[2,2,0]
V(a)[2]=1 > V(b)[2]=0  e  V(b)[0]=2 > V(a)[0]=0
nenhum vetor domina o outro: a || b (concorrentes)
repare que L(a)=1 e L(b)=4 sao diferentes, mas Lamport sozinho nao prova causalidade
```

Aqui `L(P3.1) < L(P2.2)`, e mesmo assim os eventos são concorrentes: P2 ainda não sabia de nada que P3 fez, e P3 não sabia de P1 nem de P2. É o caso em que olhar só para Lamport levaria à conclusão errada. Outro par concorrente do mesmo cenário é P2.3 e P3.2, que têm o mesmo `L = 5`.

Com o modo automático rodando, `python3 analisar.py exemplos` procura sozinho um par causal e um par concorrente nos eventos que já aconteceram.

## Estrutura

```
.
├── docker-compose.yml     três serviços (p1, p2, p3) a partir da mesma imagem
├── processo/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── relogios.py        RelogioLamport e RelogioVetorial
│   └── app.py             servidor, envio, recebimento, gerador de eventos e log
├── analisar.py            junta os eventos dos três processos e compara vetores
└── cenario.sh             sequência fixa de eventos para a demonstração
```

Variáveis de ambiente do processo: `PID`, `PROCESSOS` (lista na ordem das posições do vetor), `AUTO`, `INTERVALO_MIN`/`INTERVALO_MAX` (entre eventos gerados) e `ATRASO_MIN`/`ATRASO_MAX` (atraso de rede simulado), todos com padrão em `app.py`.

## Uso de IA generativa

Conforme a seção 5 do enunciado: usei uma ferramenta de IA generativa (Claude, da Anthropic) como apoio na escrita do código (serviço Flask, Dockerfile, docker-compose e script de análise) e na redação e revisão deste README. Também usei IA para gerar as imagens e os diagramas dos slides da apresentação e para montar o layout dos slides a partir de templates. As explicações sobre relógios lógicos partem da atividade de Tempo Lógico e Relógios Lógicos que escrevi para a disciplina, baseada na seção 14.4 do Coulouris et al. Revisei e testei cada arquivo do repositório e explico o código no vídeo.

## Referência

COULOURIS, G.; DOLLIMORE, J.; KINDBERG, T.; BLAIR, G. *Sistemas Distribuídos: Conceitos e Projeto*. 5. ed. Porto Alegre: Bookman, 2013. Seção 14.4.
