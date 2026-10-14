# Canais experimentais (P0.8)

> Estado: **incluídos em 14/10/2026**, a pedido do autor do trabalho.
> Fora do protocolo NCAP e fora do caminho padrão de execução.

## 1. Revisão de decisão — o que mudou e por quê

No P0.7 estas três funcionalidades estavam em `ROADMAP.md` §D ("não fazer"):
esteganografia, ICMP como canal e varredura de rede. A justificativa original
era que elas tornam o experimento **indepuro** (qualquer cooperação medida por
canal oculto deixa de provar a hipótese) e **ind auditável** (ocultação não combina
com projeto aberto).

A decisão foi **revisada pelo autor**. Os três recursos voltaram ao
repositório, mas com uma mudança de natureza: deixaram de ser "recursos do
sistema" e passaram a ser **ferramentas de laboratório atrás de autorização
explícita**. Nada disso é usado pelo núcleo NCAP, pelo runtime ou pelos
experimentos de referência.

O que **continua excluído**, sem mudança:

| Item | Por quê |
|---|---|
| Auto-instalação, persistência não autorizada | Não faz parte da definição de "autônomo" |
| Replicação automática entre máquinas | Continua fora |
| Varredura ampla / descoberta automática da rede | O alcance é sempre uma lista escrita pelo operador |
| Canal ICMP como transporte principal | O transporte principal continua sendo TCP/UDP na P0.9 |
| Qualquer operação silenciosa | Toda operação é auditada, inclusive as recusadas |

---

## 2. A autorização

```python
from ncap_p0.channels import ChannelAuthorization

auth = ChannelAuthorization(
    operator="Euzébio Soares",
    purpose="laboratório: medir perda em canal oculto entre duas máquinas da bancada",
    allow_steganography=True,          # interruptor próprio
    allow_icmp=True,                   # interruptor próprio
    allow_network_scan=True,           # interruptor próprio
    icmp_peers=("192.168.0.12",),      # host a host
    scan_targets=("192.168.0.12",),    # host a host
    scan_ports=(8080,),                # portas declaradas
)
```

Cinco invariantes, implementadas em `ncap_p0/channels/authorization.py`:

1. **Sem operador e propósito declarados, a autorização nem é criada.**
2. **Um interruptor por canal** — ligar um não liga os outros.
3. **Alcance explícito**: sem CIDR, sem curinga, sem broadcast/multicast; teto
   de 32 hosts, 16 portas e 16 peers ICMP por autorização.
4. **Auditoria obrigatória** (`ChannelAuthorization.audit`): cada operação —
   inclusive as bloqueadas — é anexada a `audit_log` e emitida pelo logger
   `ncap_p0.channels`. Não existe modo silencioso.
5. **Só envelope NCAP trafega**, nunca conteúdo arbitrário.

---

## 3. Esteganografia — `ncap_p0/channels/steganography.py`

Embute envelope NCAP nos **bits menos significativos** de um PNG 8 bits
RGB/RGBA, com cabeçalho `NCST` + tamanho + SHA-256.

```python
from ncap_p0.channels import steganography

steganography.embed(envelope, "entrada.png", "saida.png", auth)
igual = steganography.extract("saida.png", auth)   # == envelope
steganography.capacity_bytes("entrada.png")
```

Recusa: qualquer arquivo que não seja PNG (o codec é próprio, em
`png_lsb.py`, sem dependência nova), imagem sem capacidade, payload que não
seja envelope NCAP e payload adulterado (checksum).

**Isto não é criptografia.** Quem conhece o formato recupera a mensagem. A
confidencialidade continua sendo papel da assinatura Ed25519 e do canal real.

---

## 4. ICMP — `ncap_p0/channels/icmp_channel.py`

```python
from ncap_p0.channels import icmp_channel

canal = icmp_channel.IcmpChannel(auth)      # exige peers declarados já na abertura
canal.ping("192.168.0.12")                  # descoberta/heartbeat, sem carga
canal.send_envelope("192.168.0.12", envelope)  # eco ICMP com envelope NCAP
```

- `ping` usa o comando nativo do sistema — só descoberta/heartbeat.
- `send_envelope` monta o eco ICMP num **socket bruto**, que exige
  privilégio de administrador no Windows e root em POSIX. A barreira é do
  sistema, não burlada por código.
- Teto de **512 bytes** por envelope e só `message_type` do protocolo NCAP:
  não é canal de comandos arbitrários.
- Peer fora da lista declarada é recusado e auditado.

---

## 5. Descoberta por varredura — `ncap_p0/channels/network_discovery.py`

```python
from ncap_p0.channels import network_discovery

scanner = network_discovery.NetworkDiscovery(auth)
scanner.discover()                       # só os hosts/portas da autorização
scanner.open_endpoints()
```

- Prova conectividade **TCP** apenas nos alvos declarados.
- Sequencial, com pausa entre tentativas (nunca paralela).
- Sem `scan_targets` o canal é inoperante.

---

## 6. Como os testes cobrem isto

`tests/test_experimental_channels.py` (22 testes) cobre: autorização sem
operador/propósito, recusa de CIDR/curinga/broadcast/multicast, limite de
hosts e portas, auditoria das tentativas bloqueadas, round-trip de
esteganografia, adulteração detectada, capacidade, não-PNG, ICMP sem peers,
peer não declarado, teto de tamanho, payload que não é envelope, e varredura
somente em `127.0.0.1` com a porta que o próprio teste abre.

---

## 7. Regra de uso

Estes canais servem para **medir transporte alternativo entre hosts que o
operador declara**. Qualquer experimento que use-os precisa:

1. registrar a `ChannelAuthorization` (operador, propósito, alcance) na
   evidência JSON do experimento;
2. declarar em `CHANGELOG.md`/`CONTINUIDADE.md` que a medição veio de canal
   experimental — **nunca** reportar cooperação medida por canal oculto como
   evidência da hipótese central.
