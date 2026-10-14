# Resumo simplificado

## A ideia em uma frase

Em vez de um único modelo de inteligência artificial gigante dentro de um servidor,
o projeto cria **muitas células muito pequenas**, espalhadas por vários aparelhos,
que conversam entre si e, juntas, produzem um comportamento inteligente.

## Uma analogia

Um cérebro não pensa num único neurônio. Cada neurônio é simples: recebe um sinal,
processa um pouco e passa adiante. O pensamento aparece da **rede**, não da célula.

O projeto faz o mesmo com computação: cada "cápsula" guarda apenas um fragmento
pequeno de inteligência (uma rede neural de poucos milhares de parâmetros, que cabe
em um microcontrolador), e a inteligência útil vem da **conexão entre elas**.

## Por que fragmentar?

| Modelo gigante | Modelo fragmentado |
|---|---|
| Precisa de um servidor forte e caro | Cabe em placas de R$ 30 |
| Se o servidor cai, tudo cai | Se uma célula cai, as outras continuam |
| Um ponto único de controle | Nenhum centro de comando |
| Dados saem do dispositivo | O dado fica onde foi gerado |

## O que já está pronto (hoje)

O trabalho já passou da fase de desenho: existe **código funcionando, com 186 testes
automatizados aprovados** e 14 experimentos reproduzíveis.

1. **Célula mínima** — uma rede neural pequena (16→16→8) escrita em Python puro,
   com pesos previsíveis (mesma semente ⇒ mesmo resultado).
2. **Comunicação** — mensagens com envelope padronizado, validade, limite de saltos
   e proteção contra loops e duplicatas.
3. **Descoberta** — células se anunciam, acham vizinhas e esquecem as que sumiram.
4. **Segurança** — assinaturas digitais (HMAC e depois Ed25519); mensagem adulterada
   é rejeitada antes de ser processada.
5. **Entrega confiável** — confirmação de recebimento, retransmissão limitada e
   recuperação depois de uma "partição" da rede.
6. **Organização espontânea** — as células se agrupam por afinidade, os grupos formam
   **regiões**, e as regiões podem se **dividir** ou **fundir** conforme o ambiente.
7. **Sem centro de comando** — o mapa do organismo é replicado entre várias réplicas
   que se atualizam por *gossip*; se uma some, as outras seguem.
8. **Memória que sobrevive a reinícios** — cada réplica grava estado, auditoria e
   eventos numa transação única (SQLite); se o processo cai no meio, **nada** fica
   pela metade.
9. **Voto distribuído** — eventos críticos (degradação, substituição, divisão, fusão)
   só valem depois que **réplicas distintas e identificadas** confirmam.
10. **Governança** — uma lista de membros **assinada e versionada** decide quem vota e
    com que quorum; cada votação tem estado formal (`PENDENTE`, `CONFIRMADA`,
    `REJEITADA`, `EXPIRADA`). Divisões, fusões e substituições ficam **retidas** até
    o quorum fechar: uma célula sozinha não reorganiza a rede. Quem é revogado perde
    o voto na hora.
11. **Voto tolerante a falhas** — cada região tem um pequeno **comitê** de
    validadores que vota em duas fases e só declara decisão com quorum `2f+1`
    (com 4 validadores, 3 precisam concordar e 1 pode agir de má-fé). Se o
    líder some ou mente, o grupo **troca de líder** e continua.
12. **Prova de má-fé** — quando um líder manda duas versões diferentes da mesma
    decisão, as duas propostas assinadas formam uma **prova** que qualquer um
    pode conferir sozinho. A prova fica gravada em banco de dados e sobrevive a
    reinícios; prova inválida é gravada como **rejeitada**, com o motivo.
13. **Reorganização a quatro mãos** — mudar quem faz parte exige que **tanto o
    conjunto antigo quanto o novo** atinjam quorum. Só um dos dois não muda
    nada. Tudo é gravado numa transação única: ou muda inteiro, ou não muda.
    **A partir de agora cada voto é assinado de verdade**: quem não apresenta
    assinatura é recusado — não existe mais "voto por procuração".
14. **Recuperação entre vizinhos** — se uma réplica reinicia e perde uma
    reconfiguração pendente, ela pode **perguntar às outras o que perdeu** e
    receber só o que falta. A pergunta e a resposta são mensagens do próprio
    protocolo, assinadas, com paginação (nada de mandar tudo de uma vez) e um
    "recibo" de cursor que não pode ser adulterado. Isso acontece **quando
    alguém pede** — nunca em segundo plano.

Também existem **ferramentas de laboratório** para medir transporte alternativo
(esteganografia em PNG, ICMP entre dois hosts declarados, varredura explícita).
Elas funcionam **só** com uma autorização nomeada (operador, propósito e alcance
escritos à mão) e são auditadas a cada uso — nunca são usadas pelo núcleo nem
servem de evidência da hipótese.

## O que ainda NÃO existe

- Nenhum modelo treinado de verdade: as células hoje processam **vetores artificiais**,
  não imagens ou som.
- Nenhuma aprendizagem distribuída: as células ainda **não aprendem juntas**.
- Nenhuma rede real: tudo roda **num único processo**, sem rede, sem MQTT, sem internet.
  O consenso BFT existe, mas **um processo sozinho assina em nome de todos os
  validadores** — ainda não foi testado com atraso, perda ou falha real.
- Nenhum hardware: nada foi para ESP32 ou outro microcontrolador.
- O consenso **não é comprovado**: o código é um protótipo de laboratório, com
  aviso explícito no cabeçalho, sem verificação formal.

## As próximas etapas (em ordem)

1. **Sair do processo único** — descoberta em rede local (mDNS) e mensageria real
   (MQTT 5) num laboratório controlado, levando os votos assinados pela rede.
2. **Medir a escala** — 100, 1.000 e 10.000 células, com métricas de latência,
   memória, bytes e acurácia.
3. **Fazer aprender junto** — treino local + agregação de atualizações, comparado
   contra um modelo centralizado equivalente.
4. **Ir para o hardware** — núcleo de inferência em C++/Rust e a primeira célula
   física em ESP32.

## A pergunta que o projeto quer responder

> A inteligência pode ser **distribuída em partes pequenas, baratas e espalhadas**,
> em vez de concentrada num modelo único e enorme?

Hoje o projeto prova que a **infraestrutura** para testar isso existe e está testada.
O passo seguinte é colocar **aprendizado real** dentro dela.

---

*Documento de leitura rápida. Detalhes técnicos em `DESENVOLVIMENTO.md`;
o que fazer agora, em `ROADMAP.md`; como retomar, em `CONTINUIDADE.md`.*
