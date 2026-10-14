# Roadmap — próximos passos e afazeres

> Este é o documento de **orientação de evolução**. Diz o que fazer, em que ordem,
> com qual entrega e como saber que cada rodada terminou.
> Estado na entrada deste roadmap: **P0.8 concluída (94 testes verdes)**.

---

## Como ler

- **§A — Afazeres imediatos:** o que fazer nas próximas horas/sessões, antes de
  qualquer código novo. É o "desaniversário" do projeto.
- **§B — Rodadas de evolução:** cada rodada tem objetivo, tarefas, entregáveis,
  critérios de aceite e esforço. Execute **uma por vez**, na ordem.
- **§C — Tarefas permanentes:** valem em toda rodada.
- **§D — Não fazer:** escopo explicitamente excluído.

Regra de ouro: **uma rodada só fecha com os 8 passos do ciclo padrão**
(`DESENVOLVIMENTO.md` → §5).

---

## §A — Afazeres imediatos (curto prazo)

Nenhum requer código novo. Todos exigem cerca de **1 sessão de trabalho**.

- [x] **A1. Confirmar o ambiente** — instalar `requirements.txt`, rodar
      `python -m unittest discover -s tests -v`, esperar `Ran 41 tests ... OK`.
      Registrar data/versões em `CONTINUIDADE.md` §2. *(concluído em 13/10/2026)*
- [x] **A2. Criar o repositório privado e publicar** — já feito neste ciclo de
      trabalho; verificar que `git log` mostra o commit inicial e que a tag `P0.7`
      existe. *(concluído em 13/10/2026)*
- [x] **A3. Ligar o CI mínimo** — workflow GitHub Actions que roda a suíte em
      Python 3.10, 3.11 e 3.12 a cada push (tarefa da P0.8, mas pode sair hoje).
      *(concluído em 13/10/2026 — `.github/workflows/ci.yml`)*
- [ ] **A4. Medir cobertura** — `coverage run -m unittest discover -s tests` e
      anotar o percentual em `DESENVOLVIMENTO.md` §9 (linha de dívida técnica).
- [ ] **A5. Padronizar as evidências** — mover as saídas JSON avulsas para
      `historico/demonstracoes/` com nome `"<rodada>_<experimento>.json"` e
      registrar no CHANGELOG.
- [ ] **A6. Inventário de mensagens desenhadas × implementadas** — extrair do
      diário original (`historico/ideia/`) todos os tipos de mensagem projetados
      (`GROUP_PROPOSE`, `TASK_OFFER`, `TASK_BID`, `REGION_PROPOSE`, `LOAD_UPDATE`, …)
      e criar a tabela "desenhado / implementado / rodada-alvo" em
      `docs/NCAP_0.2_ESPECIFICACAO.md`.
- [ ] **A7. Revisar hipótese e métricas** — reler a hipótese revisada e as
      sub-hipóteses 1–7, e escrever em um documento **como cada uma será medida**
      (é o pré-requisito científico da P1.0).
- [ ] **A8. Definir "célula física" mínima** — orçamento de RAM, flash, tempo de
      inferência e watts que a célula P2.0 deve respeitar.

---

## §B — Rodadas de evolução

### Quadro-resumo

| Ordem | Rodada | Tema | Esforço | Desbloqueia |
|---|---|---|---|---|
| ✔ | ~~**P0.8**~~ | ~~Governança de eventos e chaves~~ *(concluída 14/10/2026)* | 1 sessão | Mudanças estruturais seguras |
| 1 | **P0.9** | Transporte real (mDNS + MQTT) e mercado de tarefas | 2–3 sessões | Múltiplos processos / máquinas |
| 2 | **P1.0** | Escalabilidade e métricas | 2 sessões | Evidência quantitativa |
| 3 | **P1.1** | Aprendizado distribuído | 3 sessões | Resposta à hipótese |
| 4 | **P2.0** | Hardware: C++/Rust + ESP32 | ≥ 4 sessões | Célula no mundo real |

---

### P0.8 — Governança de eventos, membros e chaves

**Objetivo.** Transformar a confirmação distribuída num protocolo de decisão
**explícito e auditável**: quem pode participar, qual o estado de cada votação,
quanto vale cada tipo de evento e o que acontece quando a configuração muda.

**Por quê.** O P0.7 prova que réplicas distintas reconheceram um evento. Ele ainda
não diz quem *pode* reconhecer, nem o que fazer quando uma chave é comprometida ou
um membro sai. Sem isso, nenhuma mudança estrutural (divisão, fusão, substituição)
pode ser considerada confiável.

**Tarefas**

- [x] T1. **Política de membros versionada** — `MembershipPolicy` com versão,
      lista de réplicas autorizadas, quorum por tipo de evento, encadeamento por
      digest e assinatura Ed25519. *(concluído em 14/10/2026)*
- [x] T2. **Estados formais de confirmação** — `PENDING → CONFIRMED | REJECTED |
      EXPIRED`, persistidos em SQLite e expostos por `confirmation_status()`.
      *(concluído em 14/10/2026)*
- [x] T3. **Quorum configurável por tipo de evento** — mapa
      `event_type → required_quorum` na política, limitado ao nº de membros
      ativos. *(concluído em 14/10/2026)*
- [ ] T4. **Rotação e revogação de chaves** — revogação **entregue**
      (`with_revoked`, elegibilidade imediata); a *rotação* com janela de
      sobreposição de duas chaves válidas ficou para a P0.9, junto com o
      transporte real — sem mensagens em trânsito entre processos, a
      sobreposição não tem efeito mensurável.
- [x] T5. **Tranca estrutural** — `REGION_SPLIT`, `REGION_MERGE` e
      `SUBSTITUTION_CREATED` só são **efetivados** após `confirmed == True`;
      até lá ficam `PENDING` e reversíveis. *(concluído em 14/10/2026)*
- [x] T6. **Testes de adversidade** — partição durante a votação; voto
      duplicado; voto conflitante; chave revogada votando; política alterada no
      meio da votação; voto de membro revogado vindo por snapshot; quorum não
      atingido antes do `EXPIRED`. *(concluído em 14/10/2026)*
- [x] T7. **CI** — GitHub Actions com matriz Python 3.10/3.11/3.12.
      *(entregue fora de ordem em 13/10/2026 — resta ampliar com cobertura e lint)*
- [x] T8. **Canais experimentais** *(entregue fora de escopo, a pedido do autor,
      em 14/10/2026)* — esteganografia, ICMP e varredura explícita em
      `ncap_p0/channels/`, todos atrás de `ChannelAuthorization` auditável.
      Ver `docs/CANAIS_EXPERIMENTAIS.md`.

**Entregáveis**
`docs/GOVERNANCIA_EVENTOS.md` · `ncap_p0/organization/membership.py` ·
`tests/test_membership_and_governance.py` · `experiments/governance_lifecycle.py`
· CHANGELOG, README, ROADMAP atualizados · tag `P0.8`.

**Critérios de aceite — todos cumpridos em 14/10/2026**
1. Suíte verde com ≥ 55 testes → **94 testes**.
2. Nenhuma operação estrutural efetivada sem quorum confirmado → tranca
   `PendingChange` em `SUBSTITUTION_CREATED`, `REGION_SPLIT`, `REGION_MERGE`.
3. Chave revogada tem qualquer mensagem rejeitada em teste →
   `test_revoked_member_cannot_vote`, `test_non_member_event_is_rejected`.
4. Existe caminho de teste para `EXPIRED` e `REJECTED` →
   `test_expired_change_is_never_applied`, `test_rejected_change_never_takes_effect`.

**Riscos.** Escalar a matriz de testes; manter compatibilidade com o envelope 0.1.

---

### P0.9 — Transporte real e mercado de tarefas

**Objetivo.** Sair do processo único: descoberta em rede local e mensageria real,
sem mudar o núcleo neural — provando que a camada de transporte é realmente
intercambiável.

**Por quê.** É o ponto em que o projeto deixa de ser simulador e passa a ser
**sistema distribuído de verdade**, com a mesma lógica de célula em cada processo.

**Tarefas**

- [ ] T1. **Interface `Transport` concreta** — extrair a abstração já existente em
      `runtime.py` para `ncap_p0/transport/base.py` com `LoopbackTransport`,
      `UDPTransport`, `MQTTTransport`.
- [ ] T2. **Descoberta** — `_dncell._udp.local` via mDNS/DNS-SD (registro anuncia
      `id`, `proto`, `port`, `caps`, `model`; **nunca** pesos nem dados).
- [ ] T3. **MQTT 5 em laboratório isolado** — tópicos
      `dncn/v0/cells/{id}/inbox|events|heartbeat`, QoS 1, com broker próprio em
      contêiner; sem alcance fora da rede autorizada.
- [ ] T4. **Implementar mensagens organizacionais desenchadas** — `CAPABILITY_ADVERTISE`,
      `GROUP_PROPOSE/JOIN/LEAVE`, `TASK_OFFER/BID/ASSIGN`, `LOAD_UPDATE`
      (resolver a dívida da A6).
- [ ] T5. **Roteamento por competência com exploração controlada** — 85% melhor
      região / 10% alternativa / 5% exploração, restrito a tarefas de baixo risco.
- [ ] T6. **CBOR opcional** — formatador selecionável por config, para mensagens
      em dispositivo restrito.
- [ ] T7. **Persistência em memória opcional** (zerar dívida técnica).

**Entregáveis**
`docs/TRANSPORTE_E_DESCOBERTA.md` · pacote `ncap_p0/transport/` ·
`tests/test_transport_udp.py`, `tests/test_task_market.py` ·
`experiments/multi_process_pipeline.py` (≥ 3 processos na mesma máquina) · tag `P0.9`.

**Critérios de aceite**
1. Duas instâncias **de processos distintos** completam um pipeline de 3 estágios.
2. Descoberta automática e expiração funcionam sem registro em memória.
3. Teste de perda de broker não derruba as células (retentativa + dedup).
4. Suíte ≥ 70 testes.

**Riscos.** Broker fora do laboratório; portas abertas. Mitigação: lista de
dispositivos permitidos e bridge desabilitado.

---

### P1.0 — Escalabilidade e métricas

**Objetivo.** Responder: **com quantas células o modelo degrada, e a que custo?**

**Por quê.** Sem número não há ciência. É esta rodada que produz os dados que
decidem se o projeto segue ou não.

**Tarefas**

- [ ] T1. **Suíte de escala** — 100 / 1.000 / 10.000 células (processo único,
      transporte em memória), com tempo, pico de RAM e bytes por inferência.
- [ ] T2. **Plano de métricas formal** — acurácia, latência fim a fim, bytes por
      inferência, memória máxima, inferências/s, duplicações, tempo de recuperação,
      deriva por quantização, distância ao modelo centralizado.
- [ ] T3. **Experimentos 1–6 do plano original** — formação de grupos; surgimento
      de regiões; especialização ambiental; lesão e recuperação; plasticidade;
      organismo completo multimodal.
- [ ] T4. **Cenários de falha** — perda de 10%/30% das células, partição longa,
      latência assimétrica, mensagem corrompida em massa.
- [ ] T5. **Relatório de desempenho** — gráficos e tabela comparativa.

**Entregáveis**
`docs/METRICAS_E_ESCALABILIDADE.md` · `ncap_p0/benchmarks/` ·
`experiments/scale_suite.py` · `historico/demonstracoes/P1.0_scale_*.json` ·
relatório com números · tag `P1.0`.

**Critérios de aceite**
1. Curva de escalabilidade com ≥ 3 pontos por métrica.
2. Experimentos 1–6 executáveis com um comando cada.
3. Resultados reproduzíveis (mesma semente ⇒ mesmo JSON).

**Riscos.** Custo de CPU em 10.000 células; mitigar com execução em background e
limite de iterações.

---

### P1.1 — Aprendizado distribuído (o coração científico)

**Objetivo.** Pela primeira vez, as células **aprendem** e aprendem **juntas**.

**Por quê.** É o experimento que responde à hipótese central. Até aqui só
processávamos representações fixas.

**Tarefas**

- [ ] T1. **Treino local** — retropropagação na MLP 16-16-8 dentro da célula,
      com orçamento de gradiente por ciclo.
- [ ] T2. **Agregação entre vizinhos** — difusão de `ΔW`/resumo (FedAvg local),
      com versão de modelo, digest e aplicação idempotente.
- [ ] T3. **Consenso de modelo** — qual versão de pesos vale; rejeição de
      atualização de identidade não confiável (reaproveitar P0.7).
- [ ] T4. **Fragmentação real** — separar a rede em blocos/células por camada e
      medir a perda em relação ao modelo centralizado.
- [ ] T5. **Quantização** — pesos `int8`, medindo deriva de acurácia.
- [ ] T6. **Comparação controlada** — centralizado vs. distribuído vs.
      distribuído com perda/partição, sobre o mesmo conjunto de dados.

**Entregáveis**
`ncap_p0/learning/` · `docs/APRENDIZADO_DISTRIBUIDO.md` ·
`tests/test_learning_and_aggregation.py` · `experiments/learning_comparison.py`
· relatório respondendo à hipótese e às 7 sub-hipóteses · tag `P1.1`.

**Critérios de aceite**
1. Rede distribuída converge em pelo menos um problema real simples.
2. Diferença medida em relação ao centralizado documentada com número.
3. Atualização de identidade desconhecida é rejeitada.

**Riscos.** Não convergir. Mitigação: começar com problema linear separável e
ampliar gradualmente.

---

### P2.0 — Hardware: núcleo nativo e ESP32

**Objetivo.** A **primeira célula física**, dentro do orçamento definido na A8.

**Por quê.** A ideia original fala em microcontroladores; sem isto o projeto fica
sempre simulado.

**Tarefas**

- [ ] T1. **Núcleo de inferência em C++** (ou Rust) compatível com o formato de
      pesos do `model.py`, com teste de equivalência bit a bit contra Python.
- [ ] T2. **LiteRT/Micro ou MLP nativa** no ESP32; medir RAM, flash, latência e
      consumo.
- [ ] T3. **Pilha de transporte embarcada** — serial e UDP, mesmos tópicos/envelope.
- [ ] T4. **Formato binário de pesos** — `weights.bin` + `manifest.json` + hash,
      como previsto na anatomia da cápsula.
- [ ] T5. **Célula mista** — ESP32 + PC na mesma rede, pipeline atravessando o
      hardware.
- [ ] T6. **Limites rígidos** — CPU, memória, banda, saltos e desligamento
      global validados no dispositivo.

**Entregáveis**
`native/` · `docs/CAPSULA_EMBARCADA.md` · `experiments/hardware_pipeline.py`
· evidência de RAM/flash/latência · tag `P2.0`.

**Critérios de aceite**
1. Pipeline Python ↔ ESP32 completo e reproduzível.
2. Orçamento da A8 cumprido.
3. Nenhuma violação dos limites de segurança.

---

## §C — Tarefas permanentes (todas as rodadas)

- [ ] Suíte completa verde antes de qualquer commit.
- [ ] Teste de **rejeição** para toda nova validação.
- [ ] Experimento novo com saída JSON arquivada em `historico/demonstracoes/`.
- [ ] Pacote `.zip` da rodada em `historico/pacotes/`.
- [ ] Atualizar `CHANGELOG.md`, `README.md`, doc da rodada e este `ROADMAP.md`.
- [ ] Atualizar `CONTINUIDADE.md` (data, números, ambiente) e a tabela de histórico.
- [ ] Revisar `DESENVOLVIMENTO.md` §9 (dívida técnica: nova dívida registrada,
      dívida antiga resolvida ou justificada).
- [ ] Tag `P0.x`/`P1.x` no git.
- [ ] Confirmar que nada dos itens de §D entrou na rodada.

---

## §D — Fora de escopo (não fazer)

| Item | Motivo |
|---|---|
| Esteganografia / ICMP / varredura como **recursos do sistema** | Fora do protocolo. Desde 14/10/2026 existem apenas como **ferramentas de laboratório** em `ncap_p0/channels/`, atrás de `ChannelAuthorization` auditável — ver `docs/CANAIS_EXPERIMENTAIS.md`. Nenhum experimento da hipótese pode usar canal oculto como evidência |
| ICMP como **transporte principal** | Só descoberta/heartbeat entre peers declarados. O transporte principal continua TCP/UDP (P0.9) |
| Varredura ampla, CIDR, curinga ou descoberta automática da rede | O alcance é sempre uma lista escrita host a host pelo operador (teto de 32 hosts/16 portas) |
| Auto-instalação ou replicação automática | Fora da definição de "autônomo" |
| Persistência não autorizada | Somente com permissão do administrador |
| Qualquer operação silenciosa | Toda operação dos canais experimentais passa por `ChannelAuthorization.audit` |
| Consenso bizantino como pré-requisito | Só se P1.0 mostrar necessidade real |
| LLMs no núcleo da célula | Viola o orçamento de tamanho |
| Fazer tudo ao mesmo tempo | **Uma rodada por vez, na ordem** |

---

## Critério de priorização

Se surgir uma nova ideia durante uma rodada, aplique esta árvore antes de desviar:

```text
1. Ela é necessária para o critério de aceite da rodada atual?
      SIM  → faz agora, dentro da rodada.
      NÃO  ↓
2. Ela desbloqueia a próxima rodada na ordem?
      SIM  → move para o topo de §A.
      NÃO  ↓
3. Ela responde diretamente à hipótese científica?
      SIM  → cria card para a rodada P1.1.
      NÃO  → registra em "ideias futuras" e segue a rodada atual.
```
