# NCAP P0.3 - Protocolo de adaptação ambiental

## Finalidade

Permitir que células, grupos e regiões ajustem competências gradualmente em resposta a estímulos e recursos persistentes, sem permitir que um evento isolado altere a identidade funcional do organismo.

## Máquina de estados

```text
OBSERVE -> SUMMARIZE -> PROPOSE -> VALIDATE -> COMMIT -> STABILIZE
                                  \-> ROLLBACK -> STABILIZE
```

## Fases

1. **OBSERVE**: coleta estímulos, disponibilidade de sensores, carga, memória, energia, latência e qualidade dos resultados.
2. **SUMMARIZE**: consolida janelas; descarta dados insuficientes ou de baixa confiabilidade.
3. **PROPOSE**: produz mudanças pequenas, reversíveis e limitadas pelo orçamento de plasticidade.
4. **VALIDATE**: executa a configuração candidata em tarefas de avaliação ou modo sombra.
5. **COMMIT**: aplica a mudança se houver ganho e nenhum invariante for violado.
6. **ROLLBACK**: restaura a versão anterior em caso de regressão.
7. **STABILIZE**: impõe período de espera e mede efeitos tardios.

## Invariantes

- Preservar capacidade geral mínima de 20%.
- Alterar no máximo 3 pontos percentuais por ciclo.
- Exigir cinco janelas confiáveis por padrão.
- Nunca adaptar usando uma única observação.
- Não reduzir redundância crítica abaixo de duas células competentes.
- Toda mudança deve ser versionada, autenticada, auditável e reversível.
- Adaptação não concede permissões, transportes ou acesso a novos dispositivos.

## Sinais ambientais

- frequência e tipo de estímulo;
- sensores e interfaces explicitamente disponibilizados;
- uso de CPU, memória, energia e rede;
- latência entre células;
- erro, confiança, utilidade e abandono de tarefas;
- falhas e isolamento de grupos.

## Mensagens organizacionais propostas

- `ENV_OBSERVE`
- `ENV_SUMMARY`
- `ADAPT_PROPOSE`
- `ADAPT_VALIDATE`
- `ADAPT_COMMIT`
- `ADAPT_ROLLBACK`
- `ADAPT_STABILIZE`

Todas devem usar o envelope autenticado do NCAP e incluir escopo, versão base, versão proposta, evidências e limites.

## Decisão

Uma proposta é aceita somente quando a média ponderada das janelas supera o limiar, a validação é aprovada e os invariantes de capacidade geral, redundância e orçamento permanecem verdadeiros.
