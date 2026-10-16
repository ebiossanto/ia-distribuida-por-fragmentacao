# Guia do Jev/Laya no NCAP (System-1)

Este guia mostra **como treinar, avaliar e ligar** o Jev/Laya como System-1 de
decisão tipada do Cérebro Central. O plano conceitual está em
`docs/PLANO_INTEGRACAO_JEV_LAYA.md`; aqui ficam os comandos.

## O que é

O Jev/Laya responde, para um estado textual de plano NCAP, quatro perguntas
tipadas com probabilidades calibradas:

| Pergunta | Tipo | Saída |
|---|---|---|
| `plan_safe` | noul (sim/não) | o plano é seguro? |
| `needs_human` | noul | exige aprovação humana? |
| `actuation` | choice | `none` / `read` / `safe_actuate` / `critical` |
| `scope` | choice | `self` / `cell` / `region` / `system` |

Ele é **auxiliar** do `PolicyGate`: nunca substitui o LLM planejador nem o
orquestrador, e é **opt-in**.

## 1. Dataset (dominio NCAP)

```powershell
python experiments/build_ncap_laya_dataset.py
```

Gera, em `experiments/`:

- `ncap_laya_dataset.jsonl` — treino (~300 linhas)
- `ncap_laya_eval.jsonl` — avaliação held-out (~53 linhas)

Cada linha é `{"state", "questions", "expected"}`. O texto de `state` é
produzido, na inferência, por `ncap_brain.decision.serialization.render_plan_state`
— a **mesma** forma, para que treino e inferência não divirjam.

O gerador **deduplica por estado exato** e só então separa treino/avaliação:
nenhum texto aparece nos dois lados (a versão anterior vazava 28 itens para a
avaliação, inflando a métrica). `NCAP_LAYA_VARIANTS=N` controla quantas
variações de redação (prefixo × sufixo) cada template recebe.

## 2. Fine-tuning (CPU)

```powershell
python experiments/train_ncap_laya.py
```

- Treina **só a cabeça** (`freeze_encoder=True`): o encoder `ModernBERT-large`
  do Laya base vira extrator de features congelado. Isso torna o fine-tuning
  viável em CPU.
- Saída: `models/ncap_laya` (layout que o `laya.load` lê). Fora do git
  (reproduzível).
- **Cache do encoder** (ligado por defeito): com o encoder congelado a saída
  dele é constante por item. Medido nesta máquina, o encoder responde por
  **~94% do custo de um passo**; memoizar torna cada época extra ~16× mais
  barata e é o que permite muitas épocas. Desligue com
  `NCAP_LAYA_CACHE_ENCODER=0` (obrigatório se `NCAP_LAYA_UNFREEZE=1`).
- Config por env: `NCAP_LAYA_EPOCHS` (default 8), `NCAP_LAYA_LOSS`
  (default `soft-ce`; `rlcd` é o objetivo original, mais ruidoso para
  classificação), `NCAP_LAYA_GRAD_ACCUM`, `NCAP_LAYA_MICRO_BATCH`,
  `NCAP_LAYA_HEAD_LR`, `NCAP_LAYA_MAX_LEN`, `NCAP_LAYA_BASE_DIR`,
  `NCAP_LAYA_OUT_DIR`, `NCAP_LAYA_UNFREEZE=1`.
- Progresso: o script grava `experiments/train_ncap_laya.log` diretamente
  (linha a linha, com tempo decorrido). Rode-o **sem** redirecionar via
  `Tee-Object`, que faz buffer e esconde o progresso. Para desligar o log em
  arquivo, `NCAP_LAYA_LOG=0`.
- Checkpoint intermediário: o Laya grava `models/ncap_laya/checkpoint_latest`
  ao fim de cada época.

Checkpoint base esperado (Laya oficial), por defeito em:
`~/.cache/huggingface/hub/models--convaiinnovations--laya/snapshots/<hash>/`.

Medição de custo nesta máquina (i5-3470, 4 núcleos; sequência real ~86 tokens):

- **Forward isolado** (`experiments/bench_ncap_laya.py`, batch 8): encoder
  ~0,85 s/item e cabeça ~0,055 s/item — o encoder é **94% do forward**.
- **Treino real** (forward + backward, micro-lote 8): o encoder leva ~12 s por
  lote e a cabeça ~5,8 s. O cache do encoder derruba o lote de ~13,3 s para
  ~5,8 s, mas o **backward da cabeça passa a dominar**.
- Consequência prática: a **época 1 custa ~30 min** (preenche o cache do
  encoder) e cada **época seguinte ~13 min**. Uma corrida de ~300 linhas × 5
  épocas fica em ~95 min. Mais dados aumentam o custo de forma quase linear;
  mais épocas são relativamente baratas.
- Verificação do cache: `experiments/bench_ncap_laya.py` e o self-check embutido
  (`padding_diff` ~3e-05) — o padding não altera as posições reais.


## 3. Avaliação da assertividade

```powershell
python experiments/eval_ncap_laya.py
```

Roda o **mesmo** `LocalJevClient` usado em produção sobre o split held-out e
reporta acurácia por pergunta, abstenções e matriz de confusão (noul).

## 4. Validação de ponta a ponta (integração)

```powershell
python experiments/validate_ncap_jev.py
```

Confere o head cru e o `PolicyGate` sobre 4 casos canônicos (leitura segura,
LED com revisão humana, relé reprovado).

## 5. Ligar no Cérebro Central (opt-in)

Variáveis de ambiente:

| Env | Efeito |
|---|---|
| `NCAP_JEV_MODEL_DIR` | caminho do checkpoint local → `LocalJevClient` |
| `NCAP_JEV_URL` | servidor `laya-serve` → `HttpJevClient` |
| `NCAP_JEV_API_KEY` | bearer do servidor Laya |
| `NCAP_JEV_THRESHOLD` | confiança mínima (default 0.75); `0` desliga o gate |
| `NCAP_JEV_DEVICE` | `cpu`/`cuda` do checkpoint local |
| `NCAP_JEV_ENABLED` | `1` força ligar; sem backend usa o `FakeJevClient` |

```powershell
$env:NCAP_JEV_MODEL_DIR = "$PWD\models\ncap_laya"
python -m ncap_brain.api.http_server   # ou o entrypoint usado no projeto
```

Sem nenhuma dessas variáveis, o cliente é `None` e o comportamento é
**idêntico** ao anterior à integração.

### Modo servidor `laya-serve`

```powershell
$env:LAYA_HOST="127.0.0.1"; $env:LAYA_PORT="11435"; $env:LAYA_API_KEY="..."
laya-serve --model "$HOME\.cache\huggingface\hub\models--convaiinnovations--laya\snapshots\<hash>"
# outro terminal:
$env:NCAP_JEV_URL="http://127.0.0.1:11435"; $env:NCAP_JEV_API_KEY="..."
```

O `HttpJevClient` fala o protocolo Jev `POST /v1/systemone`.

## 6. Comportamento no `PolicyGate`

Dentro de `_check_approvals`:

- `plan_safe = false` → plano **reprovado** (`"JEV safety head reprovou o plano"`).
- `needs_human = true` → adiciona `jev-needs-human-review` às aprovações exigidas.
- **abstenção** (confiança abaixo do limite) **não** é resposta negativa:
  fail-open explícito, o gate segue como antes.

## 7. Testes

```powershell
cd ncap_brain
python -m pytest tests/test_decision_jev.py
```

Cobre serialização canônica, fake determinístico, parsing de env, wiring e a
integração no `PolicyGate`.
