**Euzébio Soares**

me ajude a entender e desenvolver uma idéia, é uma rede neural fragmentada. Preciso de um recipiente, sandbox ou outra coisa que consiga existir dentro de diversos lugares, de microcontroladores a computadores e redes, entre outros. Certamente será diferente para cada caso, assim seja, mas isso é a capsula. dentro será colocado uma parte de 10 000 de uma (rede neural), ou seja são diversas partes de uma rede maior. essa parte deve ser grande o sufuciente para processar informação e pequena o bastante para ser alojada sem causar peso/volume/lentidão ou atrapalhar. Essas capsulas devem ser lançadas para se alojarem em diversas partes do sistema e formar uma rede neural descentralizada funcional. a comunicação entre as partes se dará por ping, empacotamento quantico, mensagens estenografadas em arquivos comandos e outras idéias que desenvolvi, inclusive com voce, o intuito é criar um sistema que quando acionado ele espalha essas "células pelo sistema, e então ser estudado como isso pode evoluir. organize as idéias, crie um trabalho de pesquisa para o desenvolvimento desse projeto, comece desenvolvendo as"células" (como colocar a pequena rede neural e comunicar com as outras) e elencando o modelo de rede neural de codigo aberto que podemos usar(ele tem que ser pequeno para podermos testar). Desenvolva essa idéia. \==================================

**IA distribuída por fragmentação**. Em vez de um modelo gigantesco rodando em um servidor, você propõe uma "colônia neural" composta por milhares de pequenas células autônomas espalhadas por dispositivos diferentes.

Vou organizar isso como um projeto de pesquisa e engenharia.

# **1\. Reformulação da Ideia**

## **Nome provisório**

**Distributed Neural Cell Network (DNCN)**

ou

**Projeto Hydra**

(uma rede em que cada célula contém apenas uma pequena parte da inteligência total).

---

# **2\. Princípio Fundamental**

Ao invés de possuir:

Plain Text  
\[ Rede Neural Completa \]

temos:

Plain Text  
\[Célula 1\]  
\[Célula 2\]  
\[Célula 3\]  
...  
\[Célula 10.000\]

onde cada célula contém:

Plain Text  
\- Pequena memória  
\- Algumas centenas ou milhares de parâmetros  
\- Capacidade de receber mensagens  
\- Capacidade de enviar mensagens  
\- Regras locais de decisão

Nenhuma célula conhece a rede inteira.

Somente o sistema coletivo produz comportamento inteligente.

Isso aproxima o sistema de:

* colônias de formigas;  
* cérebro biológico;  
* redes P2P;  
* sistemas multiagentes;  
* swarms.

---

# **3\. O Conceito da Cápsula**

Você chamou de cápsula.

Acho correto.

Uma cápsula seria:

Plain Text  
\+------------------+  
| Runtime |  
| Comunicação |  
| Micro Rede |  
| Estado |  
\+------------------+

Ela deve poder existir em:

Plain Text  
ESP32  
Arduino  
Raspberry  
Linux  
Windows  
Android  
Containers Docker  
Servidores  
Rede Local  
IoT  
---

# **4\. Arquitetura da Cápsula**

Proponho:

Rust  
struct Cell {  
id: UUID,  
local\_model: NeuralFragment,  
memory: LocalMemory,  
neighbors: Vec\<NodeId\>,  
communication: Transport,  
}  
---

# **5\. O Fragmento Neural**

Aqui existe uma decisão importante.

Não devemos usar LLMs.

São pesadas.

Precisamos de algo muito menor.

Exemplo:

Plain Text  
16 neurônios  
32 neurônios  
64 neurônios

Talvez:

Plain Text  
MLP

simples.

Plain Text  
Entrada: 32  
   
Oculta: 64  
   
Saída: 32

Total:

\~4000 parâmetros.

Extremamente pequeno.

---

# **6\. Primeira Célula**

Estrutura:

Plain Text  
\+--------+  
| Input |  
\+---+----+  
|  
v  
\+--------+  
| MLP |  
\+---+----+  
|  
v  
\+--------+  
| Output |  
\+--------+

Essa célula pode:

* analisar um pacote;  
* classificar informação;  
* gerar um vetor-resposta.

---

# **7\. Como a Rede Maior Surge**

Imagine:

Plain Text  
10000 células

Cada uma possui:

Plain Text  
1/10000 da inteligência global

Então:

Plain Text  
C1 processa  
   
↓  
   
C54  
   
↓  
   
C83  
   
↓  
   
C100

criando uma cadeia de inferência.

Algo parecido com:

Plain Text  
routing neural  
---

# **8\. Comunicação**

Aqui temos várias ideias.

## **Camada 1**

TCP/IP

Plain Text  
UDP  
TCP  
WebSocket  
MQTT  
---

## **Camada 2**

ICMP

(ping)

A ideia é curiosa.

Pode servir para:

Plain Text  
descoberta  
heartbeat  
sincronização

mas não para tráfego principal.

---

## **Camada 3**

Arquivos

Exemplo:

Plain Text  
input.tmp

ou

Plain Text  
photo.jpg

com esteganografia.

A célula encontra:

Plain Text  
payload oculto

e processa.

---

## **Camada 4**

Banco de dados compartilhado

Plain Text  
Redis  
SQLite  
PostgreSQL  
---

# **9\. O que NÃO fazer**

Evite inicialmente:

Plain Text  
esteganografia  
ICMP  
criptografia avançada

são interessantes mas tornam o experimento impossível de depurar.

Primeiro:

Plain Text  
JSON  
TCP  
MQTT  
---

# **10\. Topologia Neural**

## **A) Malha**

Plain Text  
A--B--C  
|\\ | /|  
| \\|/ |  
D--E--F

Robusta.

---

## **B) Hierárquica**

Plain Text  
Root  
/ | \\  
A B C

Mais eficiente.

---

## **C) Colônia**

Plain Text  
Todos ↔ Todos

Próxima do cérebro.

Mais complexa.

---

# **11\. Aprendizado**

Cada célula aprende localmente.

Plain Text  
ΔW

mudança dos pesos.

Depois envia:

Plain Text  
resumo

para vizinhos.

Similar a:

Plain Text  
Federated Learning

mas muito mais distribuído.

---

# **12\. Modelo Aberto Recomendado**

Não usar Llama.

Não usar Mistral.

Não usar Gemma.

São enormes.

Use:

## **TinyML**

ou

## **TensorFlow Lite Micro**

Projetados para:

Plain Text  
ESP32  
STM32  
Arduino  
---

Outra alternativa:

Plain Text  
MicroMLP

criada especificamente para o projeto.

Por exemplo:

Plain Text  
32 entradas  
64 ocultas  
32 saídas

Menos de:

Plain Text  
10 KB

de pesos.

---

# **13\. Hipótese Científica**

A grande pergunta do projeto:

> Um conjunto suficientemente grande de micro-redes neurais distribuídas pode exibir capacidades emergentes equivalentes às de um modelo centralizado maior?

Essa é uma pergunta legítima de pesquisa.

---

# **14\. P0 (Protótipo Inicial)**

Eu construiria:

Plain Text  
100 células

rodando em:

Plain Text  
Docker

na mesma máquina.

Cada célula:

Plain Text  
1 MLP  
1 Porta TCP  
1 Estado local

Comunicação:

Plain Text  
JSON  
---

Experimento:

Plain Text  
Pergunta  
↓  
Célula 1  
↓  
Célula 14  
↓  
Célula 52  
↓  
Célula 80  
↓  
Resposta

Medir:

* latência;  
* convergência;  
* perda de informação;  
* capacidade emergente.

---

# **15\. Arquitetura Final Vislumbrada**

Plain Text  
\+----------------------+  
| Rede Neural Global |  
\+----------+-----------+  
|  
Fragmentação  
|  
\+----+----+----+----+  
| C1 | C2 | C3 | C4 |  
\+----+----+----+----+  
|  
Implantação  
|  
\+-----+------+------+  
| IoT | PCs | Cloud|  
\+-----+------+------+  
|  
Rede Emergente

# **Minha avaliação**

A ideia é **mais próxima de sistemas multiagentes distribuídos e computação enxame (swarm intelligence)** do que de uma rede neural tradicional. Isso é bom, porque torna o projeto realizável.

Minha recomendação científica é:

1. Esquecer temporariamente "10.000 partes da mesma rede neural".  
2. Criar uma **célula neural autônoma mínima**.  
3. Criar um protocolo de descoberta e comunicação.  
4. Simular 100-1000 células em Docker.  
5. Medir propriedades emergentes.  
6. Só depois portar para ESP32, Raspberry Pi e microcontroladores.

Se desenvolvido corretamente, este projeto pode evoluir para algo semelhante a um "sistema nervoso digital distribuído", onde a inteligência emerge da cooperação entre milhares de células leves em vez de um único modelo gigante.

\====================================================================

Esses dois itens formam corretamente o **núcleo do primeiro protótipo**. A prioridade agora não deve ser espalhar componentes por máquinas reais, mas provar, em um ambiente autorizado e observável, que uma célula pequena consegue **processar informação, descobrir vizinhos e cooperar** sem depender de um coordenador central permanente.

# **Projeto Célula Neural P0**

## **Objetivo do P0**

Construir uma unidade mínima que:

1. execute uma pequena rede neural;  
2. mantenha identidade e estado local;  
3. anuncie sua existência;  
4. descubra células vizinhas;  
5. receba uma tarefa;  
6. processe uma parte da informação;  
7. encaminhe o resultado;  
8. sobreviva temporariamente à perda de vizinhos;  
9. opere somente em dispositivos e redes explicitamente autorizados.

> Nesta fase, “autônoma” significa capaz de operar localmente após ser iniciada por um administrador. Não significa instalar-se, esconder-se, replicar-se ou obter persistência sem autorização.

---

# **1\. Definição formal da célula**

Podemos definir uma célula como a tupla:

Ci=(Ii,Mi,θi,Si,Ni,Pi)C\_i \= (I\_i, M\_i, \\theta\_i, S\_i, N\_i, P\_i)Ci​=(Ii​,Mi​,θi​,Si​,Ni​,Pi​)

onde:

* IiI\_iIi​: identidade criptográfica da célula;  
* MiM\_iMi​: modelo neural local;  
* θi\\theta\_iθi​: parâmetros do modelo;  
* SiS\_iSi​: estado interno;  
* NiN\_iNi​: conjunto de vizinhos conhecidos;  
* PiP\_iPi​: política local de processamento e encaminhamento.

A transformação executada pela célula é:

yi=fθi(xi,si)y\_i \= f\_{\\theta\_i}(x\_i, s\_i)yi​=fθi​​(xi​,si​)

Depois do processamento:

si′=g(si,xi,yi)s\_i' \= g(s\_i, x\_i, y\_i)si′​=g(si​,xi​,yi​)

E a célula decide o destino seguinte:

j=r(yi,Ni,Pi)j \= r(y\_i, N\_i, P\_i)j=r(yi​,Ni​,Pi​)

Aqui:

* fff é o pequeno modelo neural;  
* ggg atualiza a memória local;  
* rrr escolhe para qual célula encaminhar o resultado.

## **Ponto científico importante**

Não devemos afirmar inicialmente que cada célula contém exatamente “1/10.000 da rede”. Em redes neurais comuns, cortar arbitrariamente os parâmetros não produz automaticamente 10.000 partes funcionais.

A hipótese mais testável é:

> A inteligência global pode ser decomposta em células especializadas, conectadas por representações intermediárias padronizadas.

Isso nos permite começar com:

* uma célula classificadora;  
* uma célula detectora de anomalias;  
* uma célula de roteamento;  
* uma célula de agregação;  
* uma célula de memória;  
* uma célula de decisão.

Posteriormente, investigaremos fragmentação por camada, bloco, especialista ou subgrafo.

---

# **2\. Anatomia da cápsula**

Plain Text

┌──────────────────────────────────────────┐

│ CÁPSULA P0 │

├──────────────────────────────────────────┤

│ Identidade da célula │

│ Manifesto de capacidades │

│ Controle de ciclo de vida │

├──────────────────────────────────────────┤

│ Runtime neural │

│ Modelo local quantizado │

│ Memória de trabalho │

├──────────────────────────────────────────┤

│ Protocolo de mensagens │

│ Descoberta de vizinhos │

│ Adaptador de transporte │

├──────────────────────────────────────────┤

│ Limites de CPU, memória e mensagens │

│ Logs, métricas e auditoria │

│ Política de autorização │

└──────────────────────────────────────────┘

A cápsula não deve depender diretamente de TCP, MQTT ou comunicação serial. Ela usa uma interface abstrata de transporte:

Plain Text

Cell Core

│

├── LoopbackTransport

├── UDPTransport

├── MQTTTransport

├── SerialTransport

└── FileTransport

Assim, a mesma lógica pode funcionar:

* como processo em um computador;  
* dentro de um contêiner;  
* em um ESP32;  
* em uma placa conectada por serial;  
* em uma rede local;  
* em simulação com milhares de instâncias.

---

# **3\. Pequena rede neural da célula P0**

## **Modelo inicial recomendado**

Para o primeiro experimento, recomendo uma MLP:

Plain Text

Entrada: 16 valores

Camada oculta: 16 neurônios, ReLU

Saída latente: 8 valores

Equações:

h=ReLU⁡(W1x+b1)h \= \\operatorname{ReLU}(W\_1x+b\_1)h=ReLU(W1​x+b1​) z=tanh⁡(W2h+b2)z \= \\tanh(W\_2h+b\_2)z=tanh(W2​h+b2​)

Quantidade de parâmetros:

(16×16+16)+(16×8+8)=408(16 \\times 16 \+ 16\) \+ (16 \\times 8 \+ 8\) \= 408(16×16+16)+(16×8+8)=408

Com pesos:

* `float32`: 1.632 bytes;  
* `int8`: 408 bytes;  
* mais buffers, código e metadados.

É pequeno o suficiente para experimentação embarcada e grande o suficiente para aprender transformações simples.

## **Por que começar com uma MLP própria**

Para o simulador P0, uma implementação elementar oferece:

* comportamento completamente observável;  
* formato de pesos controlado pelo projeto;  
* menor número de dependências;  
* facilidade de portar de Python para Rust e C++;  
* possibilidade de comparar `float32`, `int16` e `int8`.

No caminho para microcontroladores, o sucessor natural é o LiteRT for Microcontrollers, desenvolvido para executar modelos em dispositivos com poucos kilobytes de memória. A documentação informa que seu runtime principal cabe em aproximadamente 16 KB em um Arm Cortex-M3 e que existem portes para ESP32. [\[tensorflow.org\]](https://www.tensorflow.org/lite/microcontrollers?hl=pt-br), [\[developers...google.com\]](https://developers.google.com/edge/litert/microcontrollers/overview)

---

# **4\. Responsabilidades da célula**

Cada célula P0 terá seis componentes.

## **4.1 Identidade**

JSON

{

"cell\_id": "cell-01HZX8A4",

"generation": 0,

"runtime": "python-p0",

"model\_hash": "sha256:...",

"protocol\_version": "0.1"

}

O identificador não deve ser o endereço IP. Uma célula pode mudar de transporte ou endereço sem perder sua identidade lógica.

## **4.2 Manifesto de capacidades**

JSON

{

"cell\_id": "cell-01HZX8A4",

"capabilities": \[

"vector.transform",

"anomaly.score"

\],

"input\_shape": \[16\],

"output\_shape": \[8\],

"numeric\_format": "float32",

"max\_message\_bytes": 4096,

"ttl\_seconds": 30

}

Isso permite descobrir não apenas **onde** está uma célula, mas **o que ela sabe fazer**.

## **4.3 Modelo local**

O modelo deve ser carregado de um pacote imutável:

Plain Text

model/

├── manifest.json

├── weights.bin

├── calibration.json

└── model.sha256

Antes de ativá-lo, a célula verifica:

* versão;  
* dimensões;  
* tamanho máximo;  
* hash;  
* compatibilidade numérica.

## **4.4 Memória local**

No P0:

Plain Text

últimos 32 vetores recebidos

últimos 32 vetores produzidos

média móvel de erro

contadores de mensagens

vizinhos atualmente ativos

A memória deve ser limitada. Uma célula embarcada não pode manter histórico ilimitado.

## **4.5 Política local**

A política responde:

Plain Text

Aceito esta tarefa?

Consigo processar sua representação?

Qual é meu orçamento disponível?

Devo responder ao remetente?

Devo encaminhar o resultado?

## **4.6 Observabilidade**

Toda mudança relevante gera um evento explícito:

Plain Text

CELL\_STARTED

PEER\_DISCOVERED

TASK\_ACCEPTED

INFERENCE\_COMPLETED

MESSAGE\_FORWARDED

PEER\_EXPIRED

TASK\_REJECTED

CELL\_STOPPED

---

# **5\. Protocolo de descoberta e comunicação**

Nome provisório:

## **NCAP/0.1**

**Neural Cell Awareness Protocol**

O protocolo terá duas funções separadas:

1. **descoberta**, para localizar células;  
2. **mensageria**, para trocar tarefas e resultados.

Essa separação é essencial. Ping apenas demonstra que um endereço responde. Ele não informa identidade, versão, capacidade neural ou compatibilidade de entrada.

---

# **6\. Descoberta**

## **P0-A: registro em memória**

Para a primeira simulação, todas as células usam um registro em memória do próprio simulador:

Plain Text

cell-a ─┐

cell-b ─┼── Registry P0

cell-c ─┘

Vantagens:

* completamente determinístico;  
* fácil de testar;  
* sem tráfego real;  
* permite simular perda, atraso e partição.

## **P0-B: descoberta em rede local**

Depois, usamos mDNS/DNS-SD para redes autorizadas.

O mDNS realiza operações semelhantes a DNS no enlace local, sem exigir servidor DNS convencional, sendo adequado para ambientes pequenos ou sem infraestrutura configurada. [\[rfc-editor.org\]](https://www.rfc-editor.org/rfc/rfc6762.html), [\[rfc-annota....icann.org\]](https://rfc-annotations.research.icann.org/rfc6762.html)

Serviço proposto:

Plain Text

\_dncell.\_udp.local

Registros:

Plain Text

id=cell-01HZX8A4

proto=0.1

port=7700

caps=vector.transform,anomaly.score

model=mlp-16-16-8

O anúncio mDNS jamais deve transportar pesos, dados sensíveis ou tarefas. Ele apenas informa como iniciar uma comunicação autorizada.

## **Expiração dos vizinhos**

Cada entrada contém:

Plain Text

last\_seen

lease\_duration

health

failure\_count

Regra inicial:

Plain Text

heartbeat: 10 segundos

suspeito: após 3 heartbeats ausentes

removido: após 60 segundos

---

# **7\. Transporte de mensagens**

## **Transporte de referência**

Para o P0:

Plain Text

Processo único → fila em memória

Computadores → MQTT

Microcontrolador → MQTT ou serial

O MQTT Version 5.0 é um padrão publish/subscribe leve, criado para dispositivos e ambientes com recursos ou largura de banda limitados. Ele fornece níveis de qualidade de serviço “no máximo uma vez”, “pelo menos uma vez” e “exatamente uma vez”. [\[docs.oasis-open.org\]](https://docs.oasis-open.org/mqtt/mqtt/v5.0/mqtt-v5.0.html), [\[oasis-open.org\]](https://www.oasis-open.org/standard/mqtt-v5-0-os/)

Tópicos propostos:

Plain Text

dncn/v0/cells/{cell\_id}/inbox

dncn/v0/cells/{cell\_id}/events

dncn/v0/cells/{cell\_id}/heartbeat

dncn/v0/tasks/{task\_id}/result

dncn/v0/discovery/announce

---

# **8\. Envelope de mensagem**

Todas as mensagens devem usar o mesmo envelope lógico:

JSON

{

"version": "0.1",

"message\_id": "msg-01J...",

"message\_type": "TASK",

"source": "cell-a",

"destination": "cell-b",

"created\_at": "2026-10-13T23:00:00Z",

"expires\_at": "2026-10-13T23:00:10Z",

"hop\_count": 0,

"max\_hops": 8,

"correlation\_id": "task-123",

"content\_type": "application/vnd.dncn.vector+json",

"payload": {

"operation": "vector.transform",

"shape": \[16\],

"values": \[

0.1, 0.2, 0.3, 0.4,

0.5, 0.6, 0.7, 0.8,

0.9, 1.0, 0.0, \-0.1,

\-0.2, \-0.3, \-0.4, \-0.5

\]

}

}

\`

## **Tipos mínimos**

Plain Text

HELLO anúncio inicial

DESCRIBE solicitação de capacidades

HEARTBEAT prova de atividade

TASK pedido de processamento

RESULT resultado produzido

ERROR falha estruturada

GOODBYE desligamento voluntário

---

# **9\. Regras contra loops e tempestades**

Uma rede descentralizada pode entrar facilmente em ciclo:

Plain Text

A → B → C → A → B ...

Por isso, cada mensagem carrega:

* `message_id`;  
* `hop_count`;  
* `max_hops`;  
* `expires_at`.

Cada célula mantém um cache limitado dos IDs processados:

Plain Text

se message\_id já foi visto:

descartar

 

se hop\_count \>= max\_hops:

descartar

 

se expires\_at já passou:

descartar

No P0, o padrão será:

Plain Text

max\_hops \= 8

validade \= 10 segundos

cache de deduplicação \= 256 mensagens

---

# **10\. Ciclo funcional**

Plain Text

1\. A célula inicia manualmente.

2\. Valida sua configuração e seu modelo.

3\. Registra sua identidade.

4\. Anuncia capacidades.

5\. Descobre células compatíveis.

6\. Recebe uma tarefa.

7\. Valida tamanho, versão e prazo.

8\. Executa inferência local.

9\. Atualiza métricas e memória limitada.

10\. Seleciona o próximo destino.

11\. Envia RESULT ou encaminha TASK.

12\. Entra novamente em espera.

## **Máquina de estados**

Plain Text

CREATED

│

▼

VALIDATING ──────► FAILED

│

▼

DISCOVERING

│

▼

READY ◄──────────► DEGRADED

│

▼

PROCESSING

│

▼

READY

│

▼

STOPPED

---

# **11\. Interface conceitual**

Python

class NeuralCell:

def start(self) \-\> None:

"""Valida o modelo, registra e anuncia a célula."""

 

def describe(self) \-\> dict:

"""Retorna identidade, limites e capacidades."""

 

def infer(self, vector: list\[float\]) \-\> list\[float\\\]:

"""Executa somente o fragmento neural local."""

 

def receive(self, message: dict) \-\> None:

"""Valida e trata uma mensagem NCAP."""

 

def select\_peer(self, capability: str) \-\> str | None:

"""Escolhe um vizinho compatível."""

 

def heartbeat(self) \-\> None:

"""Atualiza a prova de atividade."""

 

def stop(self) \-\> None:

"""Anuncia encerramento e libera recursos."""

O núcleo neural não deve conhecer MQTT, UDP ou serial:

Python

class Transport:

def publish(self, destination: str, payload: bytes) \-\> None:

...

 

def subscribe(self, address: str, handler) \-\> None:

...

 

def close(self) \-\> None:

...

---

# **12\. Primeiro experimento**

## **Problema**

Classificar vetores artificiais em duas categorias:

Plain Text

normal

anomalia

## **Distribuição de funções**

Plain Text

Célula A: normalização 16 → 16

Célula B: transformação 16 → 8

Célula C: detecção 8 → 2

Célula D: agregação e decisão

Isto já testa uma rede fragmentada real por estágios.

## **Controle experimental**

Comparar:

1. modelo centralizado completo;  
2. quatro células ligadas em sequência;  
3. quatro células com perda de mensagens;  
4. células com latência artificial;  
5. remoção de uma célula intermediária;  
6. duplicação de uma célula especializada.

## **Métricas**

* acurácia;  
* latência fim a fim;  
* bytes enviados por inferência;  
* consumo máximo de memória;  
* inferências por segundo;  
* taxa de mensagens duplicadas;  
* recuperação após falha;  
* mudança da saída causada pela quantização;  
* diferença em relação ao modelo centralizado.

---

# **13\. Critérios de conclusão do P0**

O P0 será considerado bem-sucedido se:

* 16 células puderem operar simultaneamente;  
* todas forem identificáveis;  
* descoberta e expiração forem automáticas;  
* mensagens inválidas forem rejeitadas;  
* uma tarefa atravessar pelo menos três células;  
* mensagens duplicadas não forem processadas novamente;  
* loops forem interrompidos por TTL e limite de saltos;  
* a perda de uma célula não derrubar todo o simulador;  
* os resultados forem reproduzíveis com uma semente fixa;  
* todo processamento puder ser auditado.

---

# **14\. Limites de segurança do projeto**

Para manter caráter científico e administrável, a implementação inicial terá:

* nenhuma auto-instalação;  
* nenhuma replicação automática entre máquinas;  
* nenhuma ocultação em arquivos;  
* nenhuma comunicação esteganográfica;  
* nenhuma persistência não autorizada;  
* nenhum uso de ICMP como canal de dados;  
* lista explícita de dispositivos permitidos;  
* limite de CPU, memória, largura de banda e saltos;  
* desligamento global;  
* logs estruturados;  
* pacotes assinados nas fases posteriores.

Esteganografia, “empacotamento quântico” e canais alternativos podem ser estudados separadamente como hipóteses acadêmicas, mas não pertencem ao núcleo P0. Primeiro precisamos demonstrar cooperação mensurável por canais convencionais.

# **Decisão de engenharia**

A primeira implementação deve usar:

Plain Text

Simulador: Python

Rede neural: MLP 16-16-8

Pesos: float32, depois int8

Descoberta inicial: registro em memória

Descoberta LAN: mDNS/DNS-SD

Mensageria seguinte: MQTT 5

Formato inicial: JSON

Formato embarcado: CBOR, em fase posterior

Primeiro hardware: ESP32, não Arduino Uno

O LiteRT for Microcontrollers requer uma plataforma de 32 bits e possui suporte documentado para ESP32; isso torna o ESP32 um alvo consideravelmente mais adequado para a primeira célula física. [\[tensorflow.org\]](https://www.tensorflow.org/lite/microcontrollers?hl=pt-br), [\[developers...google.com\]](https://developers.google.com/edge/litert/microcontrollers/overview)

A mudança principal foi transformar “uma pequena parte da rede” em uma unidade tecnicamente definida: **modelo local \+ identidade \+ capacidades \+ transporte \+ política \+ observabilidade**. Também separei descoberta de comunicação, porque essa divisão permitirá trocar MQTT por serial, UDP ou outro meio sem modificar o núcleo neural.

\=====================================================================

Implementei o **simulador P0 funcional em Python** e defini o **JSON Schema completo do NCAP 0.1**. O protótipo é deliberadamente seguro: funciona em um único processo, sem instalação remota, replicação automática, persistência externa ou varredura de rede.

## **Downloads**

* Baixar o projeto NCAP P0 completo  
* Baixar a saída de uma execução demonstrativa

## **O que está implementado**

### **Simulador**

* células neurais executadas em um único processo;  
* MLP mínima em Python puro;  
* pesos determinísticos por semente;  
* camadas com dimensões configuráveis;  
* registro autorizado em memória;  
* descoberta e expiração de vizinhos;  
* transporte simulado orientado a eventos;  
* latência configurável;  
* perda de mensagens configurável;  
* pipeline neural com múltiplas células;  
* roteamento explícito;  
* retorno do resultado à célula solicitante;  
* deduplicação de mensagens;  
* limite de saltos;  
* validade temporal;  
* limite de tamanho das mensagens;  
* métricas por célula;  
* eventos estruturados;  
* memória local limitada;  
* estados `CREATED`, `VALIDATING`, `READY`, `PROCESSING`, `FAILED` e `STOPPED`.

### **JSON Schema NCAP 0.1**

O esquema utiliza **JSON Schema Draft 2020-12** e cobre:

* envelope comum;  
* identificação da origem e destino;  
* correlação de tarefas;  
* contagem máxima de saltos;  
* expiração temporal;  
* formatos numéricos;  
* descrição do modelo;  
* capacidades;  
* limites operacionais;  
* payloads específicos por tipo de mensagem.

Tipos definidos:

Plain Text  
HELLO  
DESCRIBE  
HEARTBEAT  
TASK  
RESULT  
ERROR  
GOODBYE

## **Estrutura do projeto**

Plain Text  
ncap-p0/  
├── ncap\_p0/  
│ ├── \_\_init\_\_.py  
│ ├── \_\_main\_\_.py  
│ ├── main.py  
│ ├── model.py  
│ ├── protocol.py  
│ └── runtime.py  
├── schemas/  
│ └── ncap-0.1.schema.json  
├── examples/  
│ ├── hello.json  
│ └── task.json  
├── tests/  
│ └── test\_p0.py  
├── pyproject.toml  
└── README.md

## **Pipeline demonstrado**

Plain Text  
cell-client  
│ vetor com 16 valores  
▼  
cell-a  
MLP 16 → 16  
│  
▼  
cell-b  
MLP 16 → 8  
│  
▼  
cell-c  
MLP 8 → 2  
│  
▼  
cell-client  
resultado final

O pipeline já representa uma fragmentação funcional por estágios. Cada célula recebe uma representação intermediária, executa sua transformação e encaminha a saída.

## **Como executar**

Depois de descompactar:

Shell  
cd ncap-p0  
python \-m ncap\_p0

Execução com parâmetros:

Shell  
python \-m ncap\_p0 \\  
\--cells 16 \\  
\--seed 42 \\  
\--latency-ms 5 \\  
\--loss-rate 0

Exemplo com 10% de perda simulada:

Shell  
python \-m ncap\_p0 \\  
\--cells 16 \\  
\--seed 42 \\  
\--latency-ms 20 \\  
\--loss-rate 0.10

A saída é um JSON contendo:

* resultado da inferência;  
* mensagens enviadas;  
* mensagens descartadas;  
* estado de cada célula;  
* número de vizinhos;  
* inferências realizadas;  
* mensagens encaminhadas;  
* eventos de descoberta;  
* eventos de processamento.

## **Testes**

Execute:

Shell  
python \-m unittest discover \-s tests \-v

Foram implementados e executados seis testes:

Plain Text  
test\_valid\_message  
test\_unknown\_field\_rejected  
test\_duplicate\_is\_rejected  
test\_three\_stage\_pipeline  
test\_discovery\_and\_expiry  
test\_loss\_is\_measured

Resultado verificado:

Plain Text  
Ran 6 tests  
   
OK

Também validei:

* a conformidade interna do JSON Schema;  
* os exemplos `HELLO` e `TASK`;  
* a execução com 16 células;  
* o retorno de um vetor final com duas posições;  
* o funcionamento do pipeline com três estágios neurais.

## **Validação completa do NCAP**

A validação básica do envelope não exige dependências externas. Para validar mensagens com o JSON Schema completo:

Shell  
python \-m pip install \-e '.\[validation\]'

Uso:

Python  
import json  
   
from ncap\_p0.protocol import validate\_with\_jsonschema  
   
with open("examples/task.json", encoding="utf-8") as arquivo:  
mensagem \= json.load(arquivo)  
   
validate\_with\_jsonschema(  
mensagem,  
"schemas/ncap-0.1.schema.json",  
)

## **Decisões importantes**

O P0 ainda não implementa descoberta por rede real ou MQTT. Isso é intencional. Primeiro isolamos e testamos as propriedades essenciais:

1. identidade;  
2. descoberta lógica;  
3. compatibilidade dimensional;  
4. inferência local;  
5. encaminhamento;  
6. expiração;  
7. deduplicação;  
8. tolerância à perda.

A próxima etapa adequada é criar o **P0.2 experimental**, acrescentando autenticação das células, confirmação de entrega, tentativas limitadas, roteamento por capacidade e testes de partição, antes de introduzir um transporte real como MQTT.

## **Funcionalidades adicionadas**

### **1\. Autenticação das mensagens**

Foi criado o módulo:

Plain Text  
ncap\_p0/security.py

Ele implementa:

* assinatura `HMAC-SHA256`;  
* serialização JSON canônica;  
* identificação da chave por `key_id`;  
* comparação segura da assinatura;  
* rejeição de mensagens adulteradas;  
* rejeição de mensagens assinadas por chave desconhecida.

O envelope NCAP agora contém:

JSON  
{  
"auth": {  
"algorithm": "HMAC-SHA256",  
"key\_id": "lab-key-1",  
"signature": "assinatura hexadecimal"  
}  
}  
\`

A assinatura cobre todos os elementos da mensagem, exceto o próprio campo `auth`.

A implementação atual utiliza uma chave compartilhada de laboratório. Isso é suficiente para o simulador, mas uma implantação física deverá adotar:

* uma chave diferente para cada célula;  
* lista de identidades autorizadas;  
* rotação de chaves;  
* armazenamento seguro;  
* proteção contra replay baseada em contador ou nonce.

### **2\. Confirmação de entrega**

Foi adicionado o tipo de mensagem:

Plain Text  
ACK

Exemplo:

JSON  
{  
"message\_type": "ACK",  
"payload": {  
"acknowledged\_message\_id": "msg-...",  
"status": "RECEIVED"  
}  
}  
\`\`

O funcionamento é:

Plain Text  
1\. A célula envia uma TASK.  
2\. A TASK entra na tabela de pendências.  
3\. O receptor valida a assinatura.  
4\. O receptor envia um ACK autenticado.  
5\. O emissor valida o ACK.  
6\. A mensagem é removida das pendências.

Um ACK inválido, adulterado ou assinado por chave desconhecida não remove a pendência.

### **3\. Retransmissão**

Configuração padrão do P0.2:

Plain Text  
ack\_timeout\_ms \= 50  
max\_retries \= 3

Se o ACK não chegar:

Plain Text  
TASK  
↓  
timeout  
↓  
retransmissão 1  
↓  
timeout  
↓  
retransmissão 2  
↓  
timeout  
↓  
retransmissão 3  
↓  
DELIVERY\_FAILED

A retransmissão preserva:

Plain Text  
message\_id  
correlation\_id

Isso permite que a cache de deduplicação reconheça a retransmissão e não execute novamente a mesma inferência.

A semântica atual é:

> Entrega pelo menos uma vez no transporte, com processamento efetivamente único enquanto o identificador permanecer na cache de deduplicação.

### **4\. Partições simuladas**

O transporte agora pode interromper seletivamente a comunicação entre duas células:

Python  
sim.transport.partition("cell-a", "cell-b")

Para restabelecer a comunicação:

Python  
sim.transport.heal("cell-a", "cell-b")

Durante a partição:

* as mensagens são descartadas;  
* os descartes são contabilizados;  
* as tarefas permanecem pendentes;  
* as tentativas ocorrem segundo o timeout.

Depois da recuperação:

* uma retransmissão pendente atravessa o enlace;  
* o receptor processa a tarefa;  
* envia o ACK;  
* o fluxo volta a funcionar sem reiniciar as células.

## **Testes implementados**

A suíte agora possui nove testes automatizados:

Plain Text  
test\_valid\_message  
test\_unknown\_field\_rejected  
test\_duplicate\_is\_rejected  
test\_three\_stage\_pipeline  
test\_discovery\_and\_expiry  
test\_loss\_is\_measured  
test\_tampered\_message\_is\_rejected  
test\_ack\_clears\_pending\_delivery  
test\_partition\_then\_recovery\_by\_retry

Resultado da execução:

Plain Text  
Ran 9 tests in 0.009s  
   
OK

Os novos testes verificam especificamente:

* rejeição de conteúdo alterado após a assinatura;  
* impossibilidade de executar inferência com mensagem adulterada;  
* remoção da pendência quando chega um ACK válido;  
* indisponibilidade durante uma partição;  
* retransmissão após restauração do enlace;  
* recebimento do resultado sem reiniciar as células.

## **Documentação criada**

O ZIP contém os seguintes documentos:

Plain Text  
README.md  
docs/ARQUITETURA\_E\_DESENVOLVIMENTO.md  
docs/NCAP\_0.2\_ESPECIFICACAO.md  
schemas/ncap-0.1.schema.json  
examples/hello.json  
examples/task.json

Também gerei um relatório Word independente, com:

* resumo executivo;  
* hipótese científica;  
* arquitetura implementada;  
* fluxo neural;  
* mecanismo de autenticação;  
* protocolo de confirmação;  
* estratégia de recuperação;  
* resultados dos testes;  
* limitações;  
* riscos;  
* roteiro de evolução;  
* critérios para avançar ao hardware.

O documento foi renderizado e inspecionado visualmente em suas quatro páginas.

## **Como executar**

Shell  
cd ncap-p0.2  
   
python \-m unittest discover \-s tests \-v

Para executar a demonstração:

Shell  
python \-m ncap\_p0 \\  
\--cells 16 \\  
\--seed 42 \\  
\--latency-ms 5 \\  
\--loss-rate 0

Para introduzir perda:

Shell  
python \-m ncap\_p0 \\  
\--cells 16 \\  
\--seed 42 \\  
\--latency-ms 20 \\  
\--loss-rate 0.10

## **Estado científico atual**

O projeto já demonstra um ciclo experimental coerente:

Plain Text  
fragmentação neural  
↓  
mensagem autenticada  
↓  
processamento local  
↓  
confirmação de recebimento  
↓  
retransmissão limitada  
↓  
deduplicação  
↓  
recuperação após partição

O próximo passo mais adequado é criar o **NCAP P0.3**, com identidades criptográficas individuais, proteção contra replay, dois níveis de confirmação, backoff exponencial e ensaios de escalabilidade com 100, 1.000 e 10.000 células.

\===================================================================

mudança

\==========================================================

Isso muda o projeto de uma simples cadeia de fragmentos para uma **arquitetura neural ecológica e hierárquica**. A especialização não deve ser fixada apenas pelo código: ela deve emergir da combinação entre capacidade inicial, vizinhança, recursos disponíveis, estímulos recebidos e histórico de desempenho.

# **Nova arquitetura conceitual**

Proponho organizar o sistema em quatro níveis:

Plain Text  
Célula  
↓  
Grupo local  
↓  
Região funcional  
↓  
Organismo descentralizado

Uma divisão adicional pode representar vários organismos:

Plain Text  
Célula  
↓  
Grupo  
↓  
Região  
↓  
Organismo  
↓  
Ecossistema autorizado

O termo “proximidade” não deve significar somente distância física. Duas células podem ser próximas em diferentes sentidos:

* mesma máquina;  
* mesmo microcontrolador;  
* mesma rede local;  
* baixa latência de comunicação;  
* alta compatibilidade neural;  
* capacidades complementares;  
* histórico de cooperação;  
* mesma fonte de dados;  
* mesmo domínio funcional.

---

# **1\. Célula adaptativa**

A célula deixa de ter apenas uma capacidade e passa a ter um **perfil funcional graduado**.

Exemplo:

JSON  
{  
"cell\_id": "cell-vision-014",  
"primary\_capability": "vision.edges",  
"capabilities": {  
"vision.edges": 0.86,  
"vision.motion": 0.54,  
"spatial.orientation": 0.41,  
"anomaly.score": 0.27,  
"logic.classify": 0.12  
},  
"resources": {  
"memory\_free": 32768,  
"compute\_score": 0.43,  
"energy\_score": 0.61,  
"network\_score": 0.72  
}  
}

A diferença importante é que a célula não declara simplesmente:

Plain Text  
sou uma célula visual

Ela declara:

Plain Text  
sou muito competente em bordas;  
razoavelmente competente em movimento;  
posso ajudar em orientação espacial;  
tenho capacidade limitada de classificação.

## **Estado funcional da célula**

Podemos representar a célula como:

Ci=(Mi,Ki,Ri,Ei,Ni,Hi)C\_i \= (M\_i, K\_i, R\_i, E\_i, N\_i, H\_i)Ci​=(Mi​,Ki​,Ri​,Ei​,Ni​,Hi​)

onde:

* MiM\_iMi​: modelo neural local;  
* KiK\_iKi​: vetor de competências;  
* RiR\_iRi​: recursos disponíveis;  
* EiE\_iEi​: descrição local do ambiente;  
* NiN\_iNi​: vizinhos;  
* HiH\_iHi​: histórico de experiência.

A aptidão de uma célula para uma tarefa ttt pode ser:

A(i,t)=αKi,t+βRi+γPi,t+δQi−λLiA(i,t) \= \\alpha K\_{i,t} \+\\beta R\_i \+\\gamma P\_{i,t} \+\\delta Q\_i \-\\lambda L\_iA(i,t)=αKi,t​+βRi​+γPi,t​+δQi​−λLi​

Onde:

* Ki,tK\_{i,t}Ki,t​: competência estimada;  
* RiR\_iRi​: disponibilidade de recursos;  
* Pi,tP\_{i,t}Pi,t​: desempenho histórico;  
* QiQ\_iQi​: qualidade da comunicação;  
* LiL\_iLi​: carga atual.

Essa pontuação serviria para decidir quem processa cada tarefa.

---

# **2\. Formação de grupos locais**

Um grupo é um conjunto pequeno de células que cooperam frequentemente.

Plain Text  
Grupo  
├── 4 a 32 células  
├── memória coletiva limitada  
├── catálogo de capacidades  
├── agregador temporário  
└── protocolo de redistribuição

O grupo não precisa ter um líder permanente. Pode eleger um **coordenador temporário por tarefa**.

## **Política de agrupamento**

Uma célula calcula afinidade com outra:

F(i,j)=w1Pfıˊsica+w2Prede+w3Cfuncional+w4Ccomplementar+w5Hcooperac¸a˜o−w6Ccomunicac¸a˜oF(i,j) \= w\_1 P\_{\\text{física}} \+w\_2 P\_{\\text{rede}} \+w\_3 C\_{\\text{funcional}} \+w\_4 C\_{\\text{complementar}} \+w\_5 H\_{\\text{cooperação}} \-w\_6 C\_{\\text{comunicação}}F(i,j)=w1​Pfıˊsica​+w2​Prede​+w3​Cfuncional​+w4​Ccomplementar​+w5​Hcooperac¸​a˜o​−w6​Ccomunicac¸​a˜o​

Os componentes representam:

* proximidade física;  
* proximidade de rede;  
* semelhança de função;  
* complementaridade;  
* sucesso anterior de cooperação;  
* custo de mensagens.

## **Similaridade versus complementaridade**

Um grupo não deve ser formado apenas por células idênticas.

Um grupo visual, por exemplo, pode conter:

Plain Text  
célula de bordas  
célula de contraste  
célula de movimento  
célula de compressão  
célula de detecção de anomalias  
célula de memória temporal

Elas são relacionadas, mas não iguais.

## **Formação inicial**

Cada célula anuncia:

Plain Text  
recursos  
competências  
latência  
carga  
entrada aceita  
saída produzida  
confiança estimada

Depois:

Plain Text  
1\. Descobre vizinhos.  
2\. Calcula afinidade.  
3\. Propõe cooperação.  
4\. Executa tarefas experimentais.  
5\. Mede o resultado.  
6\. Mantém ou abandona a associaçã

O grupo surge progressivamente, em vez de ser definido por um servidor central.

---

# **3\. Regiões funcionais**

Uma região é formada por grupos com especialidades relacionadas.

Plain Text  
Região visual  
├── grupo de contraste  
├── grupo de bordas  
├── grupo de movimento  
├── grupo de formas  
└── grupo de integração espacial

Outras regiões possíveis:

Plain Text  
Região auditiva  
Região espacial  
Região de memória  
Região lógica  
Região motora  
Região de linguagem  
Região de planejamento  
Região de segurança  
Região de integração

## **Especialização não exclusiva**

Cada região possui:

1. **especialidade primária**;  
2. **habilidades secundárias**;  
3. **capacidade residual geral**;  
4. **plasticidade limitada**.

Exemplo:

JSON  
{  
"region\_id": "region-vision-01",  
"primary\_domain": "vision",  
"competence": {  
"vision": 0.91,  
"spatial": 0.66,  
"memory": 0.31,  
"logic": 0.24,  
"audio": 0.08  
}  
}

Uma região visual pode ajudar na orientação espacial porque reconhecimento visual e espaço se relacionam. Entretanto, ela não deve ser automaticamente escolhida para uma tarefa auditiva se existir uma região auditiva saudável.

---

# **4\. Especialização determinada pelo ambiente**

A região não deve receber uma identidade definitiva ao nascer.

Ela começa com uma predisposição e observa:

* sensores disponíveis;  
* frequência dos estímulos;  
* tipos de tarefa;  
* capacidade de processamento;  
* memória;  
* energia;  
* dispositivos vizinhos;  
* qualidade da rede;  
* resultados produzidos.

## **Exemplo em uma câmera**

Um grupo que se estabeleça próximo a uma câmera receberá muitos vetores visuais:

Plain Text  
imagens  
movimento  
luminosidade  
contraste  
formas

Com o tempo:

Plain Text  
grupo genérico  
↓  
grupo sensorial  
↓  
grupo visual  
↓  
região visual

## **Exemplo em um microfone**

Plain Text  
grupo genérico  
↓  
grupo de séries temporais  
↓  
grupo auditivo  
↓  
região de eventos sonoros

## **Exemplo em um roteador**

Nesse ambiente não há câmera ou microfone, mas existe tráfego:

Plain Text  
pacotes  
latência  
fluxos  
falhas  
congestionamento

A região pode especializar-se em:

Plain Text  
detecção de anomalias  
previsão de carga  
classificação de fluxos  
monitoramento temporal

## **Exemplo em um microcontrolador restrito**

Uma célula com pouca memória não deve tentar manter um modelo amplo. Ela pode assumir uma função reflexa:

Plain Text  
detectar limiar  
filtrar ruído  
comprimir vetor  
identificar evento  
encaminhar representação

As tarefas mais complexas seriam entregues a grupos com mais recursos.

---

# **5\. Plasticidade funcional**

A adaptação precisa ser controlada para evitar instabilidade.

Se todas as células modificarem continuamente suas funções, a rede pode perder competências já adquiridas.

Proponho três velocidades de adaptação.

## **Adaptação rápida**

Ocorre em segundos ou minutos:

* escolha do vizinho;  
* ajuste de rota;  
* redistribuição de carga;  
* substituição temporária de uma célula;  
* aumento ou redução da prioridade.

## **Adaptação intermediária**

Ocorre após várias tarefas:

* atualização da pontuação de competência;  
* mudança de participação em grupos;  
* criação de uma habilidade secundária;  
* redução de uma função pouco utilizada.

## **Adaptação lenta**

Ocorre após evidência consistente:

* mudança da especialidade principal;  
* divisão de uma região;  
* fusão de regiões;  
* substituição do modelo local;  
* alteração estrutural das conexões.

Essa separação evita que um único evento transforme completamente a organização.

---

# **6\. Preservação de habilidades secundárias**

Uma região especializada não deve perder toda sua capacidade geral.

Podemos reservar o modelo local desta forma:

Plain Text  
60% capacidade especializada  
25% capacidade compartilhada  
15% capacidade adaptativa

Esses valores são experimentais, não regras definitivas.

## **Fragmento especializado**

Aprende o domínio principal:

Plain Text  
visão  
áudio  
espaço  
lógica

## **Fragmento compartilhado**

Mantém funções comuns:

Plain Text  
normalização  
classificação simples  
detecção de anomalias  
roteamento  
compressão  
avaliação de confiança

## **Fragmento adaptativo**

Pode ser ajustado conforme o ambiente.

Uma célula pode manter parâmetros separados:

θi=(θibase,θispecialized,θiadaptive)\\theta\_i \= (\\theta\_i^{base}, \\theta\_i^{specialized}, \\theta\_i^{adaptive})θi​=(θibase​,θispecialized​,θiadaptive​)

Isso reduz o risco de esquecimento catastrófico, porque a adaptação local não precisa alterar todo o modelo.

---

# **7\. Metacélulas e representação dos grupos**

Para evitar que todas as células conversem com todas as outras, cada grupo mantém uma representação resumida.

JSON  
{  
"group\_id": "group-visual-edge-03",  
"members": 12,  
"primary\_capability": "vision.edges",  
"secondary\_capabilities": \[  
"vision.motion",  
"spatial.orientation"  
\],  
"input\_shapes": \[\[16\], \[32\]\],  
"output\_shapes": \[\[8\]\],  
"capacity": 0.74,  
"load": 0.31,  
"confidence": 0.82  
}

Essa representação é uma **metacélula lógica**.

Ela não precisa ser um processo separado. Pode ser um estado reproduzido por várias células do grupo.

Se uma célula desaparecer, as outras ainda conhecem:

* identidade do grupo;  
* especialidade;  
* membros;  
* tarefas pendentes;  
* resumo de competência.

---

# **8\. Organização das regiões**

Uma região surge quando vários grupos apresentam:

* capacidades relacionadas;  
* fluxo frequente de mensagens;  
* ganho mensurável de desempenho;  
* representações compatíveis;  
* proximidade de rede ou de dispositivo.

## **Formação**

Plain Text  
Grupos candidatos  
↓  
período de observação  
↓  
tarefas cooperativas  
↓  
avaliação de desempenho  
↓  
proposta de região  
↓  
aceitação distribuída

## **Critérios para formar uma região**

Uma região somente deveria ser criada quando:

Plain Text  
há pelo menos 3 grupos compatíveis;  
a cooperação melhora o resultado;  
o custo de comunicação é aceitável;  
existe redundância mínima;  
a região mantém uma função

## **Divisão de uma região**

Uma região pode se dividir quando:

* fica grande demais;  
* a latência cresce;  
* surgem duas especialidades distintas;  
* partes operam em ambientes diferentes;  
* a comunicação interna se torna cara.

Exemplo:

Plain Text  
Região visual  
↓  
┌─────────────────┬──────────────────┐  
│ visão estática │ visão temporal │  
│ formas e bordas │ movimento │  
└─────────────────┴──────────────────┘

## **Fusão**

Duas regiões podem se fundir quando:

* possuem poucos recursos;  
* executam tarefas semelhantes;  
* dependem constantemente uma da outra;  
* a fusão reduz custo sem perder robustez.

---

# **9\. O organismo descentralizado**

O organismo é a composição das regiões, não um controlador central.

Plain Text  
┌─────────────────────────────────────────────┐  
│ ORGANISMO DESCENTRALIZADO │  
│ │  
│ Visual ←→ Espacial ←→ Planejamento │  
│ ↕ ↕ ↕ │  
│ Memória ←→ Integração ←→ Lógica │  
│ ↕ ↕ ↕ │  
│ Auditiva ←→ Temporal ←→ Ação │  
└──────────────────────────────────────────

O organismo existe quando a rede apresenta:

* identidade coletiva;  
* catálogo de regiões;  
* circulação de tarefas;  
* memória distribuída;  
* mecanismos de recuperação;  
* objetivos ou tarefas compartilhadas;  
* capacidade de integrar resultados;  
* continuidade apesar da perda de células.

## **Não deve existir um “cérebro do cérebro”**

Um coordenador central criaria:

* ponto único de falha;  
* gargalo;  
* dependência hierárquica;  
* perda da característica descentralizada.

Em vez disso, usamos:

* coordenação temporária;  
* eleição por tarefa;  
* agregação replicada;  
* roteamento por capacidades;  
* consenso apenas para alterações estruturais importantes.

---

# **10\. Protocolo hierárquico NCAP**

O NCAP precisa ganhar mensagens organizacionais.

## **Novos tipos propostos**

Plain Text  
CAPABILITY\_ADVERTISE  
GROUP\_PROPOSE  
GROUP\_JOIN  
GROUP\_LEAVE  
GROUP\_STATE  
REGION\_PROPOSE  
REGION\_JOIN  
REGION\_STATE  
TASK\_OFFER  
TASK\_BID  
TASK\_ASSIGN  
CAPABILITY\_UPDATE  
LOAD\_UPDATE  
REGION\_SPLIT  
REGION\_MERGE

## **Oferta de tarefa**

JSON  
{  
"message\_type": "TASK\_OFFER",  
"payload": {  
"task\_id": "task-203",  
"required\_capabilities": {  
"vision.motion": 0.7,  
"spatial.orientation": 0.4  
},  
"input\_shape": \[16\],  
"deadline\_ms": 250,  
"resource\_budget": {  
"max\_hops": 6,  
"max\_bytes": 8192  
}  
}  
}  
\`\`

## **Resposta de uma região**

JSON  
{  
"message\_type": "TASK\_BID",  
"payload": {  
"task\_id": "task-203",  
"region\_id": "region-vision-01",  
"estimated\_confidence": 0.83,  
"estimated\_latency\_ms": 41,  
"estimated\_cost": 0.27,  
"available\_redundancy": 2  
}  
}

A tarefa não vai simplesmente para a célula mais próxima. Ela vai para a combinação com melhor equilíbrio entre:

* competência;  
* confiança;  
* latência;  
* custo;  
* carga;  
* redundância.

---

# **11\. Roteamento entre regiões**

A seleção pode usar uma função:

S(r,t)=aC(r,t)+bQ(r)+cA(r)+dX(r,t)−eL(r)−fD(r,t)S(r,t) \= aC(r,t) \+bQ(r) \+cA(r) \+dX(r,t) \-eL(r) \-fD(r,t)S(r,t)=aC(r,t)+bQ(r)+cA(r)+dX(r,t)−eL(r)−fD(r,t)

onde:

* C(r,t)C(r,t)C(r,t): competência da região;  
* Q(r)Q(r)Q(r): confiança histórica;  
* A(r)A(r)A(r): disponibilidade;  
* X(r,t)X(r,t)X(r,t): afinidade contextual;  
* L(r)L(r)L(r): carga;  
* D(r,t)D(r,t)D(r,t): custo de comunicação.

Além da pontuação, devemos manter exploração controlada. Caso contrário, a melhor região sempre receberá tudo e as outras nunca aprenderão.

Uma política possível:

Plain Text  
85% das tarefas → melhor região conhecida  
10% das tarefas → região alternativa competente  
5% das tarefas → exploração controlada

Essa exploração só deve ocorrer em tarefas de baixo risco e dentro do simulador.

---

# **12\. Homeostase do organismo**

O organismo precisa manter equilíbrio interno.

Cada região publica periodicamente:

Plain Text  
carga  
capacidade  
nível de confiança  
taxa de erro  
memória disponível  
energia disponível  
latência  
número de células  
redundância

O sistema procura manter:

* nenhuma região permanentemente sobrecarregada;  
* pelo menos duas rotas para tarefas importantes;  
* reserva de células genéricas;  
* diversidade funcional;  
* disponibilidade de memória;  
* comunicação dentro de limites definidos.

## **Sinais homeostáticos**

Plain Text  
OVERLOADED  
UNDERUTILIZED  
LOW\_REDUNDANCY  
HIGH\_ERROR  
RESOURCE\_PRESSURE  
REGION\_ISOLATED  
SPECIALIZATION\_DRIFT  
RECOVERY\_REQUIRED

Esses sinais não executam mudanças diretamente. Eles iniciam propostas que precisam ser avaliadas por várias células ou grupos.

---

# **13\. Memória em diferentes escalas**

O sistema deve ter memória hierárquica.

## **Memória da célula**

* tarefas recentes;  
* confiança local;  
* vizinhos recentes;  
* cache de deduplicação.

## **Memória do grupo**

* desempenho cooperativo;  
* padrões frequentes;  
* distribuição interna de tarefas;  
* estado replicado mínimo.

## **Memória da região**

* modelos de domínio;  
* histórico de especialização;  
* representação dos grupos;  
* padrões do ambiente.

## **Memória do organismo**

* mapa de regiões;  
* tarefas globais;  
* resultados integrados;  
* estado de saúde;  
* histórico resumido de reorganizações.

A memória global não deve guardar tudo. Ela deve armazenar resumos, referências e representações compactas.

---

# **14\. Adaptação a falhas**

Se uma região desaparece, o organismo entra em modo degradado.

Exemplo:

Plain Text  
Região visual indisponível  
↓  
região espacial assume parte das tarefas  
↓  
células genéricas recebem adaptação temporária  
↓  
precisão diminui, mas função permanece  
↓  
nova região visual começa a se formar

Isso exige documentar a diferença entre:

Plain Text  
função normal  
função degradada  
função emergencial  
função indisponível

Uma região secundária não deve fingir que possui a mesma competência. Ela deve devolver uma confiança menor:

JSON  
{  
"result": \[...\],  
"confidence": 0.38,  
"operating\_mode": "DEGRADED",  
"substituted\_region": "region-vision-01"  
}  
---

# **15\. Novo plano experimental**

## **Experimento 1: formação de grupos**

Criar 64 células com competências parcialmente diferentes.

Objetivo:

* verificar se formam grupos coerentes;  
* medir estabilidade;  
* medir mensagens necessárias;  
* impedir um único grupo dominante.

## **Experimento 2: surgimento de regiões**

Criar estímulos de quatro domínios:

Plain Text  
visual  
auditivo  
espacial  
lógico

Avaliar se grupos submetidos a estímulos parecidos formam regiões identificáveis.

## **Experimento 3: especialização ambiental**

Distribuir recursos desigualmente:

Plain Text  
ambiente A: entrada visual e memória alta  
ambiente B: entrada temporal e pouca memória  
ambiente C: processamento alto e rede lenta  
ambiente D: apenas sensores simples

Verificar se as especializações correspondem aos recursos e estímulos.

## **Experimento 4: habilidade secundária**

Remover temporariamente a região principal e medir:

* qualidade da substituição;  
* tempo para reorganização;  
* confiança declarada;  
* recuperação depois do retorno.

## **Experimento 5: plasticidade**

Alterar o ambiente:

Plain Text  
fase 1: 80% visão, 20% áudio  
fase 2: 30% visão, 70% áudio

Medir:

* velocidade de adaptação;  
* retenção da habilidade anterior;  
* instabilidade dos grupos;  
* esquecimento catastrófico.

## **Experimento 6: organismo completo**

Executar uma tarefa multimodal:

Plain Text  
identificar evento visual  
\+  
interpretar som  
\+  
localizar no espaço  
\+  
consultar memória  
\+  
produzir decisão lógica

Esse experimento demonstrará integração entre regiões, não apenas passagem sequencial de vetores.

---

# **16\. Evolução recomendada do código**

O próximo P0 deve acrescentar:

Plain Text  
ncap\_p0/  
├── organization/  
│ ├── affinity.py  
│ ├── group.py  
│ ├── region.py  
│ ├── organism.py  
│ └── homeostasis.py  
├── adaptation/  
│ ├── competence.py  
│ ├── specialization.py  
│ └── plasticity.py  
├── routing/  
│ ├── task\_market.py  
│ ├── scoring.py  
│ └── exploration.py  
└── experiments/  
├── group\_formation.py  
├── region\_emergence.py  
├── environmental\_adaptation.py  
└── lesion\_recovery.py

## **Novas entidades**

Python  
CellProfile  
Group  
Region  
Organism  
Environment  
TaskOffer  
TaskBid  
CompetenceVector  
ResourceProfile  
HealthSignal  
---

# **17\. Hipótese científica revisada**

A hipótese central pode ser formalizada assim:

> Uma população distribuída de células neurais leves, dotadas de competências sobrepostas, adaptação local e mecanismos de agrupamento por afinidade, pode auto-organizar-se em regiões funcionalmente especializadas e formar um organismo computacional descentralizado capaz de manter operação degradada, redistribuir funções e adaptar sua estrutura ao ambiente disponível.

## **Sub-hipóteses**

1. A proximidade e a compatibilidade funcional são suficientes para produzir grupos estáveis.  
2. Estímulos ambientais persistentes induzem especialização regional.  
3. Competências sobrepostas aumentam tolerância a falhas.  
4. Plasticidade limitada permite adaptação sem destruir funções anteriores.  
5. A organização hierárquica reduz o custo de comunicação em comparação com uma malha completa.  
6. Regiões secundárias conseguem substituir parcialmente regiões indisponíveis.  
7. O comportamento integrado pode surgir sem um coordenador global permanente.

# **Decisão de arquitetura**

A organização mais apropriada para o projeto passa a ser:

Plain Text  
células generalistas leves  
\+  
especialização gradual  
\+  
grupos por afinidade e proximidade  
\+  
regiões com competências sobrepostas  
\+  
coordenação temporária por tarefa  
\+  
memória hierárquica  
\+  
homeostase  
\+  
plasticidade controlada  
\=  
organismo neural descentralizado

A principal mudança é conceitual: a especialidade não será apenas uma propriedade instalada previamente. Ela será uma **propriedade adquirida e continuamente avaliada**, determinada pelo encontro entre predisposição, ambiente, recursos, tarefas e relações locais.

Para manter o trabalho cientificamente controlável, essa auto-organização deve primeiro existir apenas no simulador, com limites rígidos de células, mensagens, adaptação e duração. O próximo protótipo adequado é o **P0.3 Organizacional**, começando pela formação automática de grupos e pela representação explícita de competências, antes de implementar regiões completas.

\===================================================================

Transformei a proposta em um **P0.3 Organizacional executável**. A nova versão introduz perfis de células, formação automática de grupos, modelo formal de regiões e um protocolo controlado de adaptação ambiental.

## **Downloads**

* Projeto NCAP P0.3 completo  
* Resultado da simulação de formação de grupos

## **1\. Modelo de dados das regiões**

A hierarquia implementada é:

Plain Text  
CellProfile  
↓  
Group  
↓  
Region  
↓  
Organism

### **`CellProfile`**

Representa o estado organizacional de uma célula:

Python  
CellProfile(  
cell\_id="cell-001",  
location="camera-front",  
competences=CompetenceVector(...),  
resources=ResourceProfile(...),  
inputs={"vision", "telemetry"},  
neighbors={"cell-002": 0.08},  
adaptation\_budget=0.15,  
)  
\`\`

Contém:

* identidade;  
* localização lógica;  
* vetor de competências;  
* confiança por competência;  
* recursos normalizados;  
* entradas disponíveis;  
* custo de acesso aos vizinhos;  
* grupo atual;  
* orçamento de adaptação.

### **`Group`**

Um grupo registra:

Plain Text  
group\_id  
member\_ids  
primary\_domain  
competence  
redundancy  
locations  
cohesion  
resource\_capacity  
state

Exemplo conceitual:

JSON  
{  
"group\_id": "group-001",  
"member\_ids": \[  
"cell-001",  
"cell-002",  
"cell-004"  
\],  
"primary\_domain": "vision",  
"competence": {  
"vision": 0.81,  
"spatial": 0.42,  
"logic": 0.18  
},  
"redundancy": {  
"vision": 3,  
"spatial": 1,  
"logic": 0  
},  
"locations": \[  
"camera-front"  
\],  
"cohesion": 0.76,  
"resource\_capacity": 0.64,  
"state": "ACTIVE"  
}

A redundância é separada da competência. Uma pontuação visual alta não garante tolerância a falhas se apenas uma célula sustenta essa habilidade.

### **`Region`**

A região foi definida como um agregado versionado de grupos:

Python  
Region(  
region\_id="region-vision",  
organism\_id="organism-lab",  
group\_ids=\["group-001", "group-002", "group-003"\],  
primary\_domain="vision",  
secondary\_domains=\["spatial", "memory"\],  
competence={  
"vision": 0.88,  
"spatial": 0.61,  
"memory": 0.32,  
},  
resource\_capacity={  
"compute": 0.72,  
"memory": 0.64,  
"energy": 0.59,  
"network": 0.81,  
},  
environmental\_context={  
"camera": 0.94,  
"microphone": 0.08,  
},  
plasticity={  
"budget": 0.20,  
"stability": 0.83,  
},  
health={  
"availability": 0.91,  
"redundancy": 0.75,  
"error\_rate\_inverse": 0.87,  
},  
topology={  
"coordinators": \["group-001"\],  
"gateway\_groups": \["group-002"\],  
"replication\_factor": 3,  
},  
state="ACTIVE",  
version=1,  
)

### **Estados possíveis**

Plain Text  
CANDIDATE  
ACTIVE  
DEGRADED  
ADAPTING  
SPLITTING  
MERGING  
RETIRED  
 

### **Separação importante**

O modelo distingue cinco aspectos:

* **competência**: aquilo que a região sabe fazer;  
* **recursos**: capacidade disponível para trabalhar;  
* **contexto ambiental**: estímulos e interfaces presentes;  
* **plasticidade**: quanto ela pode mudar com segurança;  
* **saúde**: disponibilidade, redundância e estabilidade.

Isso evita confundir, por exemplo, uma região visual muito competente com uma região saudável. Ela pode apresentar boa competência visual, mas estar sobrecarregada ou sem redundância.

### **JSON Schema**

Foi criado:

Plain Text  
schemas/region-0.3.schema.json

Ele utiliza JSON Schema Draft 2020-12 e valida:

* identidade da região;  
* organismo;  
* grupos associados;  
* especialidade;  
* competências normalizadas;  
* recursos;  
* contexto;  
* plasticidade;  
* saúde;  
* topologia;  
* estado;  
* versão.

---

## **2\. Protótipo de formação de grupos**

O algoritmo foi implementado em:

Plain Text  
ncap\_p0/organization/grouping.py

A formação considera cinco fatores:

F(i,j)=0,30S+0,20C+0,25P+0,15R+0,10IF(i,j)= 0{,}30S+ 0{,}20C+ 0{,}25P+ 0{,}15R+ 0{,}10IF(i,j)=0,30S+0,20C+0,25P+0,15R+0,10I

Onde:

* SSS: similaridade das competências;  
* CCC: complementaridade;  
* PPP: proximidade física ou lógica;  
* RRR: compatibilidade dos recursos;  
* III: sobreposição das entradas e estímulos.

### **Similaridade**

É calculada por cosseno entre os vetores de competências:

S(i,j)=Ki⋅Kj∥Ki∥∥Kj∥S(i,j)= \\frac{K\_i \\cdot K\_j} {\\|K\_i\\|\\|K\_j\\|}S(i,j)=∥Ki​∥∥Kj​∥Ki​⋅Kj​​

Células visuais tendem a ter alta similaridade, mas não precisam possuir exatamente as mesmas habilidades.

### **Complementaridade**

Mede diferenças úteis entre competências:

Plain Text  
célula A: visão de bordas  
célula B: visão de movimento  
célula C: localização espacial

Isso impede que todos os grupos sejam formados apenas por cópias funcionais.

### **Proximidade**

A proximidade recebe valor máximo quando duas células estão na mesma localização lógica:

Plain Text  
camera-front  
microphone-room-1  
node-edge-2

Quando estão em locais distintos, pode ser inferida pelo custo normalizado do enlace.

### **Formação**

O algoritmo:

Plain Text  
1\. Seleciona a célula disponível com maior capacidade.  
2\. Usa essa célula como semente.  
3\. Calcula a afinidade dos candidatos com todos os membros.  
4\. Adiciona o melhor candidato acima do limiar.  
5\. Repete até atingir o tamanho máximo.  
6\. Calcula competência, redundância e coesão.  
7\. Classifica o grupo como FORMING ou ACTIVE.  
8\. Continua com as células restantes.

Configuração padrão:

Python  
GroupFormationConfig(  
min\_size=3,  
max\_size=12,  
affinity\_threshold=0.48,  
similarity\_weight=0.30,  
complementarity\_weight=0.20,  
proximity\_weight=0.25,  
resource\_weight=0.15,  
input\_weight=0.10,  
)

### **Células isoladas**

Células que não alcançam o limiar não são forçadas artificialmente a entrar em um grupo. Elas permanecem em:

Plain Text  
FORMING

Posteriormente podem:

* descobrir novos vizinhos;  
* receber estímulos;  
* desenvolver competências;  
* ingressar em um grupo existente;  
* participar da formação de outro grupo.

### **Experimento incluído**

O arquivo:

Plain Text  
experiments/group\_formation.py

gera 32 células distribuídas entre:

Plain Text  
vision  
audio  
spatial  
logic

Também cria quatro localizações lógicas e recursos heterogêneos.

Execução:

Shell  
python \-m experiments.group\_formation  
---

## **3\. Protocolo de adaptação ambiental**

O protocolo segue esta máquina de estados:

Plain Text  
OBSERVE  
↓  
SUMMARIZE  
↓  
PROPOSE  
↓  
VALIDATE  
├── aprovado → COMMIT → STABILIZE  
└── reprovado → ROLLBACK → STABILIZE

### **`OBSERVE`**

Coleta janelas de observação:

Python  
EnvironmentObservation(  
window\_id="window-005",  
stimuli={  
"vision": 0.90,  
"audio": 0.12,  
"spatial": 0.53,  
},  
resources={  
"compute": 0.72,  
"memory": 0.64,  
"energy": 0.81,  
},  
reliability=0.88,  
sample\_count=200,  
)

Os sinais possíveis incluem:

* tipo e frequência dos estímulos;  
* sensores explicitamente disponibilizados;  
* memória;  
* CPU;  
* energia;  
* qualidade da rede;  
* latência;  
* taxa de erro;  
* confiança;  
* sucesso das tarefas;  
* isolamento;  
* falhas locais.

### **`SUMMARIZE`**

Agrupa várias janelas para evitar reação excessiva a ruído.

Padrões implementados:

Plain Text  
janelas exigidas: 5  
confiabilidade mínima: 0,65

Se existir apenas uma observação, o controlador retorna:

JSON  
{  
"decision": "HOLD",  
"reason": "insufficient\_evidence",  
"changes": \[\]  
}

### **`PROPOSE`**

Quando existem evidências persistentes, o controlador cria pequenas alterações candidatas.

Exemplo:

JSON  
{  
"decision": "PROPOSE",  
"target\_domain": "vision",  
"changes": \[  
{  
"cell\_id": "cell-001",  
"domain": "vision",  
"from": 0.41,  
"to": 0.44,  
"delta": 0.03  
}  
\],  
"requires\_validation": true  
}

A proposta não altera imediatamente a célula.

### **`VALIDATE`**

A configuração candidata deve ser avaliada:

* em tarefas de teste;  
* em dados reservados;  
* em modo sombra;  
* sem substituir inicialmente a configuração ativa.

A validação compara:

Plain Text  
acurácia  
latência  
consumo  
estabilidade  
redundância  
retenção das competências anteriores

### **`COMMIT`**

A mudança é aplicada somente quando:

* existem cinco janelas confiáveis;  
* o estímulo supera o limiar;  
* a validação é aprovada;  
* o orçamento de plasticidade permite;  
* nenhum invariante é violado.

### **`ROLLBACK`**

Se houver regressão:

JSON  
{  
"decision": "ROLLBACK",  
"reason": "validation\_failed"  
}

A versão anterior permanece ativa.

### **`STABILIZE`**

Depois de uma mudança, a região entra em um período sem novas alterações estruturais. Isso reduz oscilações como:

Plain Text  
visual → auditiva → visual → auditiva  
---

## **4\. Invariantes de adaptação**

O protocolo estabelece inicialmente:

Plain Text  
capacidade geral reservada: 20%  
mudança máxima por ciclo: 3%  
janelas confiáveis exigidas: 5  
redundância crítica mínima: 2 células

Regras adicionais:

1. nenhuma adaptação ocorre por uma única observação;  
2. toda alteração deve ser versionada;  
3. toda alteração deve ser autenticada;  
4. toda alteração deve ser auditável;  
5. toda alteração deve poder ser revertida;  
6. adaptação funcional não concede permissões;  
7. adaptação não habilita novos transportes;  
8. adaptação não autoriza acesso automático a dispositivos;  
9. o orçamento diminui a cada alteração;  
10. mudanças maiores exigirão mais de um ciclo.

A última separação é essencial: **aprender a interpretar visão não significa adquirir permissão para acessar uma câmera**. Recursos e sensores continuam dependendo de autorização explícita do ambiente.

---

## **5\. Mensagens organizacionais desenhadas**

O protocolo propõe:

Plain Text  
ENV\_OBSERVE  
ENV\_SUMMARY  
ADAPT\_PROPOSE  
ADAPT\_VALIDATE  
ADAPT\_COMMIT  
ADAPT\_ROLLBACK  
ADAPT\_STABILIZE

Todas serão transportadas pelo envelope autenticado já existente no NCAP.

Um processo de adaptação deverá incluir:

JSON  
{  
"adaptation\_id": "adapt-vision-004",  
"phase": "PROPOSE",  
"scope\_id": "region-vision-01",  
"previous\_version": 6,  
"proposed\_version": 7,  
"evidence": {  
"windows": 5,  
"dominant\_stimulus": "vision",  
"weighted\_pressure": 0.84  
},  
"policy": {  
"maximum\_delta": 0.03,  
"general\_reserve": 0.20  
},  
"changes": \[  
{  
"cell\_id": "cell-014",  
"domain": "vision.motion",  
"from": 0.54,  
"to": 0.57  
}  
\]  
}

Foi criado o esquema:

Plain Text  
schemas/environment-adaptation-0.3.schema.json  
---

## **6\. Estrutura adicionada**

Plain Text  
ncap\_p0/  
├── organization/  
│ ├── \_\_init\_\_.py  
│ ├── models.py  
│ └── grouping.py  
├── adaptation/  
│ ├── \_\_init\_\_.py  
│ └── environment.py  
experiments/  
└── group\_formation.py  
schemas/  
├── region-0.3.schema.json  
└── environment-adaptation-0.3.schema.json  
docs/  
├── MODELO\_DADOS\_REGIOES.md  
└── PROTOCOLO\_ADAPTACAO\_AMBIENTAL.md  
tests/  
└── test\_organization.py

## **7\. Validação executada**

A suíte completa agora possui **14 testes aprovados**:

Plain Text  
Ran 14 tests  
   
OK

Os cinco testes organizacionais verificam:

* agrupamento por domínio e localização;  
* separação entre grupos visuais e auditivos;  
* permanência de células isoladas em formação;  
* validação do modelo regional;  
* exigência de evidências persistentes;  
* limite máximo de adaptação de três pontos percentuais.

Os dois novos esquemas JSON também foram verificados estruturalmente.

## **Decisão científica incorporada**

O P0.3 não considera o agrupamento inicial como definitivo. Ele produz uma primeira organização baseada em:

Plain Text  
proximidade  
\+  
competência  
\+  
complementaridade  
\+  
recursos  
\+  
estímulos compartilhados

Depois, o protocolo ambiental pode modificar competências gradualmente. A formação de grupos e a adaptação permanecem separadas para que seja possível medir:

* quando uma célula mudou de habilidade;  
* quando mudou de grupo;  
* se a mudança melhorou o desempenho;  
* se a organização permaneceu estável;  
* se houve perda de diversidade.

A etapa seguinte tecnicamente adequada é implementar a **formação de regiões a partir dos grupos**, incluindo especialidades secundárias, ativação por quorum, divisão, fusão e substituição temporária de uma região degradada.

\=============================================================

Implementei o **P0.4**, que transforma os grupos locais em regiões funcionais e adiciona mecanismos controlados de divisão e fusão. As transformações preservam os grupos, incrementam versões e geram eventos auditáveis.

## **Downloads**

* Baixar projeto NCAP P0.4  
* Baixar resultado da simulação regional

## **1\. Formação de regiões**

Foi criado o módulo:

Plain Text  
ncap\_p0/organization/regions.py

O fluxo organizacional passa a ser:

Plain Text  
Células  
↓  
Grupos locais  
↓  
Regiões candidatas  
↓  
Regiões ativas  
↓  
Organismo descentralizado

### **Afinidade entre grupos**

A formação considera:

A(gi,gj)=0,55D+0,20L+0,15R+0,10CA(g\_i,g\_j)= 0{,}55D+ 0{,}20L+ 0{,}15R+ 0{,}10CA(gi​,gj​)=0,55D+0,20L+0,15R+0,10C

Onde:

* DDD: similaridade entre competências;  
* LLL: proximidade ou localização compartilhada;  
* RRR: compatibilidade de recursos;  
* CCC: coesão interna dos grupos.

Configuração padrão:

Python  
RegionFormationConfig(  
min\_groups=2,  
max\_groups=8,  
affinity\_threshold=0.52,  
domain\_weight=0.55,  
location\_weight=0.20,  
resource\_weight=0.15,  
cohesion\_weight=0.10,  
secondary\_threshold=0.35,  
active\_health\_threshold=0.55,  
replication\_factor=2,  
)

A competência funcional tem peso maior que a localização. Isso impede, por exemplo, que um grupo auditivo seja agregado automaticamente a uma região visual apenas porque ambos estão no mesmo computador.

## **2\. Processo de formação**

O algoritmo:

Plain Text  
1\. Seleciona o grupo mais estável e com mais recursos.  
2\. Inicia uma região candidata.  
3\. Avalia os grupos restantes.  
4\. Calcula a afinidade média com os membros atuais.  
5\. Adiciona o candidato acima do limiar.  
6\. Repete até atingir o limite da região.  
7\. Agrega competências, saúde e recursos.  
8\. Define especialidade primária e secundárias.  
9\. Seleciona coordenadores temporários.  
10\. Classifica a região como CANDIDATE ou ACTIVE.

Uma região torna-se ativa quando:

Plain Text  
número de grupos \>= min\_groups  
e  
disponibilidade \>= active\_health\_threshold

Caso contrário, permanece:

Plain Text  
CANDIDATE

Isso permite que uma região incompleta aguarde outros grupos sem assumir prematuramente uma função estável.

## **3\. Agregação das competências**

As competências regionais não são uma média simples. Cada grupo recebe peso proporcional a:

Plain Text  
capacidade de recursos × coesão

Assim, um grupo instável ou sem recursos não domina a identidade regional apenas por declarar uma competência alta.

A especialidade é determinada por:

Python  
primary\_domain \= max(region.competence)

Competências não primárias acima do limiar tornam-se especialidades secundárias:

Python  
secondary\_threshold \= 0.35

Exemplo:

JSON  
{  
"primary\_domain": "vision",  
"secondary\_domains": \[  
"spatial",  
"logic"  
\],  
"competence": {  
"vision": 0.84,  
"spatial": 0.51,  
"logic": 0.37,  
"audio": 0.08  
}  
}

## **4\. Saúde regional**

A saúde é calculada separadamente da competência:

JSON  
{  
"health": {  
"availability": 0.76,  
"redundancy": 0.81,  
"stability": 0.79  
}  
}

### **Disponibilidade**

Média da capacidade operacional dos grupos.

### **Redundância**

Quantidade de suporte distribuído para as competências regionais.

### **Estabilidade**

Média da coesão dos grupos que compõem a região.

Uma região pode, portanto, ser competente em visão, mas permanecer degradada por baixa disponibilidade ou redundância.

## **5\. Coordenadores regionais**

A implementação seleciona coordenadores temporários com base em:

Plain Text  
coesão × recursos

O número de coordenadores é limitado pelo fator de replicação:

Python  
replication\_factor \= 2

Eles aparecem em:

JSON  
{  
"topology": {  
"coordinators": \[  
"group-003",  
"group-007"  
\],  
"gateway\_groups": \[  
"group-003",  
"group-007"  
\],  
"replication\_factor": 2  
}  
}

Esses coordenadores não são controladores centrais. Eles representam pontos temporários e replicados de coordenação e comunicação externa da região.

---

# **6\. Divisão de regiões**

Foi implementada a operação:

Python  
split\_region(  
region,  
group\_index,  
formation\_config,  
evolution\_config,  
)

## **Critérios de divisão**

Configuração padrão:

Python  
RegionEvolutionConfig(  
split\_min\_groups=4,  
split\_domain\_threshold=0.55,  
split\_separation\_threshold=0.30,  
minimum\_result\_groups=2,  
)

A divisão somente ocorre quando:

1. a região possui pelo menos quatro grupos;  
2. existem dois domínios regionais relevantes;  
3. cada domínio é sustentado por pelo menos dois grupos;  
4. ambos superam o limiar de competência;  
5. existe separação funcional suficiente;  
6. nenhuma região resultante fica pequena demais.

## **Exemplo**

Antes:

Plain Text  
Região sensorial mista  
├── grupo visual 1  
├── grupo visual 2  
├── grupo auditivo 1  
└── grupo auditivo 2

Depois:

Plain Text  
Região visual  
├── grupo visual 1  
└── grupo visual 2  
   
Região auditiva  
├── grupo auditivo 1  
└── grupo auditivo 2

## **Métrica de separação**

Para cada grupo, calcula-se a diferença entre as duas competências dominantes:

S=1n∑g=1n∣Kg,d1−Kg,d2∣S= \\frac{1}{n} \\sum\_{g=1}^{n} |K\_{g,d\_1}-K\_{g,d\_2}|S=n1​g=1∑n​∣Kg,d1​​−Kg,d2​​∣

Se os grupos forem fortemente mistos, a separação será baixa e a divisão será rejeitada.

## **Evento gerado**

JSON  
{  
"event\_type": "REGION\_SPLIT",  
"source\_region\_ids": \[  
"region-sensory-001"  
\],  
"result\_region\_ids": \[  
"region-sensory-001-a",  
"region-sensory-001-b"  
\],  
"reason": "persistent\_domain\_bimodality",  
"metrics": {  
"separation": 0.78,  
"left\_strength": 0.86,  
"right\_strength": 0.86  
}  
}

As regiões resultantes:

* preservam todos os grupos;  
* recebem nova versão;  
* recalculam suas competências;  
* recalculam a saúde;  
* escolhem novos coordenadores;  
* recebem identidades distintas.

Uma região coesa e predominantemente visual não é dividida apenas por possuir habilidades espaciais secundárias.

---

# **7\. Fusão de regiões**

Foi implementada a operação:

Python  
merge\_regions(  
regions,  
group\_index,  
formation\_config,  
evolution\_config,  
)

## **Critérios de fusão**

Configuração padrão:

Python  
RegionEvolutionConfig(  
merge\_affinity\_threshold=0.72,  
merge\_max\_groups=10,  
)

A afinidade regional considera:

A(ri,rj)=0,60D+0,15E+0,15R+0,10HA(r\_i,r\_j)= 0{,}60D+ 0{,}15E+ 0{,}15R+ 0{,}10HA(ri​,rj​)=0,60D+0,15E+0,15R+0,10H

Onde:

* DDD: similaridade funcional;  
* EEE: contexto ambiental;  
* RRR: compatibilidade de recursos;  
* HHH: saúde combinada.

A fusão somente ocorre quando:

* as regiões pertencem ao mesmo organismo;  
* a afinidade supera o limiar;  
* o total de grupos não excede o limite;  
* nenhum grupo é perdido;  
* a região resultante mantém uma estrutura válida.

## **Exemplo**

Antes:

Plain Text  
Região visual A  
├── grupo de bordas  
└── grupo de contraste  
   
Região visual B  
├── grupo de movimento  
└── grupo de formas

Depois:

Plain Text  
Região visual integrada  
├── grupo de bordas  
├── grupo de contraste  
├── grupo de movimento  
└── grupo de formas

## **Evento gerado**

JSON  
{  
"event\_type": "REGION\_MERGE",  
"source\_region\_ids": \[  
"region-vision-a",  
"region-vision-b"  
\],  
"result\_region\_ids": \[  
"region-merged-001"  
\],  
"reason": "high\_functional\_affinity",  
"metrics": {  
"affinity": 0.91  
}  
}

Regiões funcionalmente distintas, como visão e audição, não são fundidas apenas por proximidade física.

---

# **8\. Novas estruturas públicas**

As seguintes classes e funções passaram a ser exportadas por `ncap_p0.organization`:

Python  
RegionFormationConfig  
RegionEvolutionConfig  
RegionEvent  
   
build\_region  
form\_regions  
   
group\_affinity  
region\_affinity  
   
split\_region  
merge\_regions

Exemplo de uso:

Python  
from ncap\_p0.organization import (  
RegionFormationConfig,  
RegionEvolutionConfig,  
form\_regions,  
split\_region,  
merge\_regions,  
)  
   
formation \= RegionFormationConfig(  
min\_groups=2,  
max\_groups=6,  
affinity\_threshold=0.56,  
)  
   
evolution \= RegionEvolutionConfig(  
split\_min\_groups=4,  
merge\_affinity\_threshold=0.75,  
)  
   
regions \= form\_regions(  
groups,  
organism\_id="organism-lab",  
cfg=formation,  
)  
   
group\_index \= {  
group.group\_id: group  
for group in groups  
}  
   
after\_split \= \[\]  
events \= \[\]  
   
for region in regions:  
results, event \= split\_region(  
region,  
group\_index,  
formation,  
evolution,  
)  
   
after\_split.extend(results)  
   
if event:  
events.append(event)  
   
final\_regions, merge\_events \= merge\_regions(  
after\_split,  
group\_index,  
formation,  
evolution,  
)  
---

# **9\. Experimento incluído**

Foi criado:

Plain Text  
experiments/region\_formation.py

Execução:

Shell  
python \-m experiments.region\_formation

O experimento produz:

JSON  
{  
"group\_count": 4,  
"initial\_regions": \[\],  
"split\_events": \[\],  
"merge\_events": \[\],  
"final\_regions": \[\]  
}

As listas contêm os objetos regionais completos. A execução atual gerou quatro grupos, uma região inicial e uma região final. Os testes específicos provocam separadamente os cenários de divisão e fusão.

---

# **10\. Testes adicionados**

Foram acrescentados seis testes de ciclo regional:

Plain Text  
test\_regions\_form\_from\_related\_groups  
test\_single\_group\_region\_is\_candidate  
test\_bimodal\_region\_splits  
test\_cohesive\_region\_does\_not\_split  
test\_similar\_regions\_merge  
test\_dissimilar\_regions\_do\_not\_merge

A suíte completa agora possui:

Plain Text  
Ran 20 tests  
   
OK

Foram verificados:

* grupos visuais formando uma região visual;  
* grupos auditivos formando uma região auditiva;  
* região com apenas um grupo permanecendo candidata;  
* região bimodal dividindo-se corretamente;  
* região funcionalmente coesa não sendo dividida;  
* regiões semelhantes sendo fundidas;  
* regiões diferentes permanecendo separadas;  
* preservação dos identificadores de todos os grupos;  
* incremento de versão;  
* geração dos eventos de transformação.

## **Estado atual da arquitetura**

Plain Text  
Células adaptativas  
↓  
Formação de grupos  
↓  
Formação de regiões  
↓  
Especialização regional  
↓  
Divisão por diferenciação funcional  
↓  
Fusão por convergência funcional  
↓  
Estrutura dinâmica do organismo

O próximo avanço recomendado é implementar o **registro do organismo**, responsável por manter o mapa versionado das regiões, detectar regiões degradadas e realizar substituição funcional temporária sem criar um controlador central permanente.

\=======================================================================