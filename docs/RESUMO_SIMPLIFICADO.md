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

O trabalho já passou da fase de desenho: existe **código funcionando, com 94 testes
automatizados aprovados** e experimentos reproduzíveis.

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
- Nenhum hardware: nada foi para ESP32 ou outro microcontrolador.
- Nenhum consenso bizantino: a confirmação mostra que réplicas **reconheceram um
  evento**, não que o evento é verdadeiro.

## As próximas etapas (em ordem)

1. **Sair do processo único** — descoberta em rede local (mDNS) e mensageria real
   (MQTT 5) num laboratório controlado, mais rotação de chaves.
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
