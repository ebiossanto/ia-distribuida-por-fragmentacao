# NCAP P0.2 - Relatório de arquitetura e desenvolvimento

## 1. Propósito

O NCAP P0.2 é um simulador controlado para pesquisar redes neurais fragmentadas. Cada célula possui identidade lógica, pequeno modelo neural, estado limitado, capacidades declaradas e uma interface de mensagens. O sistema atual permanece em um único processo e não instala nem replica componentes em outros equipamentos.

## 2. Hipótese de trabalho

Uma função neural maior pode ser decomposta em estágios menores conectados por representações intermediárias padronizadas. O P0 testa essa hipótese por um pipeline 16->16, 16->8 e 8->2, sem afirmar que um corte arbitrário de parâmetros produz fragmentos úteis.

## 3. Componentes

- `model.py`: MLP determinística em Python puro.
- `protocol.py`: construção e validação básica do envelope NCAP.
- `security.py`: serialização canônica, assinatura e verificação HMAC-SHA256.
- `runtime.py`: células, descoberta, transporte, ACK, retransmissão, partições e métricas.
- `main.py`: demonstração reproduzível com 16 células.
- `schemas/ncap-0.1.schema.json`: contrato JSON Schema Draft 2020-12.
- `tests/test_p0.py`: testes funcionais, de segurança e recuperação.

## 4. Autenticação

Toda mensagem operacional contém `auth.algorithm`, `auth.key_id` e `auth.signature`. A assinatura cobre o envelope completo, exceto o próprio campo `auth`. A comparação usa função resistente a diferenças de tempo.

Limitação: todas as células de laboratório compartilham a mesma chave. Isso autentica a participação no laboratório, mas não atribui autoria individual forte. A próxima revisão deve utilizar chaves por célula e política explícita de confiança.

## 5. Confirmação de entrega

Mensagens TASK enviadas pelo cliente entram na tabela `_pending`. O receptor autenticado envia ACK com o identificador da mensagem confirmada. Se o prazo expirar, o emissor retransmite a mensagem até o limite configurado. O mesmo `message_id` é preservado, permitindo que a cache de deduplicação evite processamento neural duplicado.

Semântica atual: entrega pelo menos uma vez no transporte, com processamento efetivamente único enquanto o ID permanecer na cache de deduplicação.

## 6. Partição e recuperação

O transporte simulado mantém pares de células particionados. Mensagens entre esses pares são descartadas e contabilizadas. Após `heal`, retransmissões pendentes voltam a atravessar o enlace e o fluxo se recupera sem reiniciar as células.

## 7. Estado atual dos testes

Nove testes automatizados cobrem:

1. envelope válido;
2. rejeição de campo desconhecido;
3. deduplicação;
4. pipeline neural de três estágios;
5. descoberta e expiração;
6. medição de perda;
7. rejeição de mensagem adulterada;
8. remoção de pendência após ACK;
9. recuperação depois de partição.

## 8. Limitações e riscos

- A chave é compartilhada e está em memória.
- ACK confirma recebimento, não correção semântica do resultado.
- A tabela de pendências necessita limite explícito em uma versão embarcada.
- A cache de deduplicação é finita; mensagens muito antigas podem voltar a ser aceitas.
- O simulador não representa consumo real de energia, RAM ou tempo de inferência.
- Não existe consenso distribuído, treinamento federado ou eleição de líderes.
- Não há transporte de rede real no P0.2.

## 9. Próximas etapas recomendadas

1. Separar protocolo NCAP 0.2 do código de simulação.
2. Introduzir chaves individuais por célula e lista de confiança.
3. Adicionar nonce persistente ou contador para reforçar proteção contra replay.
4. Definir ACK de recebimento e ACK de processamento como eventos distintos.
5. Aplicar backoff exponencial com jitter às retransmissões.
6. Testar partições múltiplas, perda assimétrica e recuperação degradada.
7. Medir memória, tráfego e latência em escala de 100, 1.000 e 10.000 células simuladas.
8. Somente depois, criar um adaptador MQTT em laboratório isolado.

## 10. Critério para avançar ao hardware

O projeto deve demonstrar ausência de processamento duplicado nos testes, recuperação previsível depois de partições, limites rígidos de memória e mensagens, identidade individual por célula e desligamento administrativo global antes de ser portado para ESP32 ou outro dispositivo.
