ontinuamos pelo caminho correto: o cursor agora tem tamanho aproximadamente constante, enquanto o inventário completo permanece preservado de forma transacional no SQLite.

## **Downloads**

* Baixar o NCAP P1.9  
  1.zip  
* Baixar o resultado da demonstração  
  2.json

## **Validação**

Plain Text  
Ran 114 tests in 35.269s  
   
OK

SHA-256:

Plain Text  
255f50ab6fd608b36c493c656336781dc18c9cc92b997f4ff441616e8d98f4a8

## **Implementação realizada**

### **Snapshot persistido**

Foram criadas duas tabelas:

SQL  
anti\_entropy\_snapshots  
anti\_entropy\_snapshot\_items

A primeira mantém o cabeçalho:

Plain Text  
snapshot\_id  
request\_message\_id  
correlation\_id  
signer\_id  
snapshot\_digest  
batch\_size  
item\_count  
created\_at  
expires\_at

A segunda contém o inventário ordenado:

Plain Text  
snapshot\_id  
item\_index  
action\_id  
message\_id

A chave:

SQL  
PRIMARY KEY(snapshot\_id, item\_index)

preserva a ordem exata do inventário durante toda a paginação.

### **Cursor curto**

O cursor não contém mais a lista completa de `message_id`. Agora ele transporta somente:

JSON  
{  
"version": 2,  
"snapshot\_id": "snapshot-...",  
"snapshot\_digest": "sha256...",  
"offset": 2,  
"expires\_at": "2026-01-01T00:05:00Z",  
"signer\_id": "replica-right",  
"request\_message\_id": "message-request-...",  
"correlation\_id": "corr-..."  
}

Esse conteúdo é assinado com Ed25519 e codificado como token opaco.

O tamanho do cursor deixa de crescer proporcionalmente ao número de votos:

Plain Text  
Antes:  
cursor ∝ quantidade de message\_id  
   
Agora:  
cursor ≈ tamanho constante

## **Fluxo de paginação**

Plain Text  
JOINT\_SYNC\_REQUEST  
↓  
consulta dos votos solicitados  
↓  
ordenação por action\_id e message\_id  
↓  
persistência transacional do snapshot  
↓  
primeira página  
↓  
cursor curto assinado  
↓  
consulta posterior por snapshot\_id \+ offset  
↓  
próxima página do mesmo snapshot

## **Continuação após reinício**

Como o snapshot reside no SQLite, a sequência pode continuar mesmo após a reinicialização do respondente:

Plain Text  
página 1  
↓  
cursor emitido  
↓  
respondente reinicia  
↓  
SQLite reaberto  
↓  
snapshot recuperado por snapshot\_id  
↓  
página 2

O teste confirmou que:

Plain Text  
restart\_continuation \= true

## **Consistência do snapshot**

O cursor contém o digest do snapshot. Na continuação, o sistema exige:

Plain Text  
cursor.snapshot\_digest  
\=  
SQLite.snapshot\_digest

Também são verificados:

Plain Text  
signer\_id  
request\_message\_id  
correlation\_id  
expires\_at  
batch\_size  
snapshot\_id

Uma divergência produz rejeição imediata.

## **Expiração e limpeza**

Antes de criar ou continuar uma página, o armazenamento executa a remoção dos snapshots expirados:

Python  
store.purge\_expired\_anti\_entropy\_snapshots(  
now\_iso  
)

A exclusão da linha principal remove automaticamente os itens associados por:

SQL  
ON DELETE CASCADE

Se um cursor válido criptograficamente referenciar um snapshot já removido:

Plain Text  
pagination snapshot not found or expired

## **Novas operações persistentes**

Foram adicionadas:

Python  
create\_anti\_entropy\_snapshot  
get\_anti\_entropy\_snapshot  
get\_anti\_entropy\_snapshot\_page  
delete\_anti\_entropy\_snapshot  
purge\_expired\_anti\_entropy\_snapshots

Exemplo de leitura paginada:

Python  
items \= store.get\_anti\_entropy\_snapshot\_page(  
snapshot\_id,  
offset=32,  
limit=16,  
)

A consulta recupera apenas a página necessária, sem carregar o inventário inteiro na memória.

## **Proteções mantidas**

O cursor continua protegido contra:

* adulteração;  
* uso com outro pedido;  
* uso com outra correlação;  
* uso por outro respondente;  
* alteração do tamanho do lote;  
* expiração;  
* snapshot inexistente;  
* digest divergente;  
* repetição de votos;  
* envelope removido durante a sessão.

## **Demonstração validada**

O experimento confirmou:

JSON  
{  
"cursor\_length": 716,  
"snapshot\_id": "snapshot-...",  
"snapshot\_item\_count": 4,  
"snapshot\_persisted": true,  
"restart\_continuation": true,  
"same\_digest": true,  
"final\_has\_more": false  
}

O cursor ficou abaixo de 1 KB e não contém os identificadores individuais dos votos.

## **Testes acrescentados**

Foram incluídos testes para:

Plain Text  
snapshot persistido no SQLite;  
cursor curto;  
continuação após reinício;  
remoção do snapshot;  
invalidação do cursor órfão;  
ausência de message\_id no token;  
digest preservado;  
compatibilidade com paginação anterior.

A suíte avançou de 105 para **114 testes aprovados**.

## **Arquivos modificados**

Plain Text  
ncap\_p0/organization/  
├── anti\_entropy\_ncap.py  
└── governance\_persistence.py  
   
tests/  
└── test\_anti\_entropy\_ncap.py  
   
docs/  
└── RESUMOS\_ANTI\_ENTROPIA\_NCAP.md  
   
README.md

## **Próximo passo recomendado**

A evolução mais adequada agora é implementar **limites de armazenamento e coleta de lixo por pressão**, incluindo:

Plain Text  
máximo de snapshots por réplica;  
máximo de itens por snapshot;  
máximo de bytes persistidos;  
remoção dos snapshots concluídos;  
LRU para snapshots inativos;  
métricas de criação, expiração e descarte;  
proteção contra criação abusiva de snapshots.

Isso fecha o principal risco restante: uma réplica autenticada produzir muitos pedidos válidos e consumir espaço excessivo no SQLite.

## **Forneça seus comentários sobre o BizChat**

##### **You said:**

Implemente limites de armazenamento Crie métricas de snapshots

###### **Copilot said:**

Processamento concluído em 3 etapas  
O arquivo gerado "Relatorio\_Desenvolvimento\_NCAP\_P0\_2 1 1 1.docx" foi salvo no OneDrive.

Bom dia, Euzebio. Implementei o **NCAP P2.0**, acrescentando limites configuráveis de armazenamento, descarte LRU sob pressão e métricas persistentes para os snapshots anti-entropia.

## **Downloads**

* Baixar o NCAP P2.0  
  1.zip  
* Baixar a demonstração de limites e métricas  
  2.json

## **Validação**

Plain Text  
Ran 118 tests in 32.179s  
   
OK

SHA-256 do pacote:

Plain Text  
6d4f51a3d60661dd021821180497e7866c47395e5d53ecd6641dba6f3088737e

## **1\. Política de limites**

Foi criada a configuração:

Python  
SnapshotStorageLimits(  
max\_active\_snapshots=128,  
max\_items\_per\_snapshot=10\_000,  
max\_total\_items=100\_000,  
max\_total\_estimated\_bytes=64 \* 1024 \* 1024,  
)

Ela controla:

* quantidade máxima de snapshots ativos;  
* quantidade máxima de itens em um único snapshot;  
* quantidade total de itens armazenados;  
* estimativa máxima de bytes ocupados pelos snapshots.

Valores nulos, negativos ou de tipo inválido são rejeitados.

## **2\. Aplicação dos limites**

A política pode ser fornecida ao produzir a primeira página:

Python  
limits \= SnapshotStorageLimits(  
max\_active\_snapshots=32,  
max\_items\_per\_snapshot=5\_000,  
max\_total\_items=30\_000,  
max\_total\_estimated\_bytes=16 \* 1024 \* 1024,  
)  
   
response \= create\_response\_from\_request(  
manager=responder,  
request\_envelope=request,  
identity=responder\_identity,  
now=current\_time,  
batch\_size=16,  
storage\_limits=limits,  
)

Antes de persistir o snapshot, o sistema:

1. calcula o número de itens;  
2. estima o espaço necessário;  
3. elimina snapshots expirados;  
4. verifica o limite individual;  
5. verifica os limites globais;  
6. aplica descarte LRU, se necessário;  
7. persiste o novo snapshot.

## **3\. Limite individual estrito**

Se uma solicitação tentar criar um snapshot maior que:

Python  
max\_items\_per\_snapshot

a operação é rejeitada:

Plain Text  
SnapshotLimitExceeded:  
snapshot exceeds per-snapshot item limit

Esse caso não provoca descarte de outros snapshots, pois o novo snapshot nunca seria admissível.

## **4\. Estimativa de armazenamento**

Foi criada:

Python  
estimate\_snapshot\_bytes(items)

A estimativa considera:

* bytes UTF-8 do `action_id`;  
* bytes UTF-8 do `message_id`;  
* sobrecarga conservadora por linha e índice SQLite.

O valor é armazenado em:

Plain Text  
estimated\_bytes

Essa é uma estimativa operacional para aplicação de quotas. Não representa exatamente o tamanho físico final do banco, que também depende de páginas SQLite, WAL, índices e fragmentação.

## **5\. Descarte LRU**

Quando a criação ultrapassaria um limite global, o sistema remove snapshots na seguinte ordem:

Plain Text  
last\_accessed\_at crescente  
created\_at crescente  
snapshot\_id crescente

Portanto, o snapshot menos recentemente utilizado é removido primeiro.

A leitura de uma página atualiza:

Plain Text  
last\_accessed\_at

Isso preserva snapshots que ainda estão sendo usados por sessões ativas.

## **6\. Motivos de exclusão**

As exclusões são classificadas por motivo:

Plain Text  
pressure  
expired  
manual

Exemplos:

Python  
store.delete\_anti\_entropy\_snapshot(  
snapshot\_id,  
reason="manual",  
)  
Python  
store.purge\_expired\_anti\_entropy\_snapshots(  
now\_iso,  
)

Sob pressão de capacidade:

Python  
store.evict\_lru\_snapshots(  
snapshots\_to\_remove=1,  
items\_to\_free=5\_000,  
bytes\_to\_free=2\_000\_000,  
)

## **7\. Métricas persistentes**

Foi criada a tabela:

SQL  
anti\_entropy\_snapshot\_metrics

Ela guarda contadores acumulados no SQLite, permitindo que sobrevivam a reinicializações.

A API é:

Python  
metrics \= store.snapshot\_metrics()

Resultado lógico:

JSON  
{  
"gauges": {  
"active\_snapshots": 1,  
"active\_items": 4,  
"active\_estimated\_bytes": 652  
},  
"counters": {  
"created\_total": 2,  
"items\_created\_total": 8,  
"bytes\_created\_total": 1304,  
"pages\_served\_total": 2,  
"deleted\_pressure\_total": 1,  
"items\_deleted\_total": 4,  
"bytes\_deleted\_total": 652  
}  
}

### **Gauges**

Os gauges refletem o estado atual:

Plain Text  
active\_snapshots  
active\_items  
active\_estimated\_bytes

Eles são calculados diretamente sobre os snapshots ativos.

### **Contadores**

Os contadores são cumulativos:

Plain Text  
created\_total  
items\_created\_total  
bytes\_created\_total  
pages\_served\_total  
items\_deleted\_total  
bytes\_deleted\_total  
deleted\_pressure\_total  
deleted\_expired\_total  
deleted\_manual\_total  
rejected\_item\_limit\_total  
rejected\_snapshot\_limit\_total  
rejected\_total\_item\_limit\_total  
rejected\_byte\_limit\_total

Nem todos aparecem necessariamente no retorno. Um contador surge após o primeiro evento correspondente.

## **8\. Métricas por rejeição**

Quando um limite impede a criação, o evento é contado.

Exemplo:

Plain Text  
rejected\_item\_limit\_total \+= 1

Isso ajuda a diferenciar:

* carga normal;  
* pressão de armazenamento;  
* configuração excessivamente restritiva;  
* pedidos potencialmente abusivos;  
* snapshots excepcionalmente grandes.

## **9\. Métricas de páginas**

Cada leitura efetiva de uma página incrementa:

Plain Text  
pages\_served\_total

Ao mesmo tempo, atualiza:

Plain Text  
last\_accessed\_at

Assim, a mesma operação alimenta:

* a política LRU;  
* a observabilidade da paginação.

## **10\. Uso atual do armazenamento**

A API:

Python  
usage \= store.snapshot\_storage\_usage()

retorna:

Python  
{  
"snapshots": 8,  
"items": 320,  
"bytes": 51\_840,  
}

Isso permite implementar alertas como:

Python  
if usage\["bytes"\] \> limit \* 0.80:  
alert("snapshot storage above 80%")

## **11\. Cenário de pressão validado**

A demonstração define:

Python  
SnapshotStorageLimits(  
max\_active\_snapshots=1,  
max\_items\_per\_snapshot=10,  
max\_total\_items=10,  
max\_total\_estimated\_bytes=100\_000,  
)

Depois:

1. cria o primeiro snapshot;  
2. cria um segundo snapshot;  
3. detecta que o limite ativo seria excedido;  
4. remove o primeiro por LRU;  
5. mantém o segundo;  
6. atualiza as métricas.

Resultado:

JSON  
{  
"first\_evicted": true,  
"second\_active": true,  
"metrics": {  
"gauges": {  
"active\_snapshots": 1,  
"active\_items": 4  
},  
"counters": {  
"created\_total": 2,  
"deleted\_pressure\_total": 1  
}  
}  
}

## **12\. Persistência e atomicidade**

A criação grava na mesma transação:

Plain Text  
cabeçalho do snapshot  
\+  
itens ordenados  
\+  
created\_total  
\+  
items\_created\_total  
\+  
bytes\_created\_total

A exclusão também mantém atomicidade entre:

Plain Text  
remoção do snapshot  
\+  
remoção em cascata dos itens  
\+  
contador do motivo  
\+  
items\_deleted\_total  
\+  
bytes\_deleted\_total

Uma falha durante a operação não deixa as métricas parcialmente atualizadas.

## **13\. Novas APIs**

Python  
SnapshotStorageLimits  
SnapshotLimitExceeded  
estimate\_snapshot\_bytes  
reserve\_snapshot\_capacity

No armazenamento:

Python  
snapshot\_storage\_usage  
evict\_lru\_snapshots  
snapshot\_metrics  
increment\_snapshot\_metric  
delete\_anti\_entropy\_snapshot  
purge\_expired\_anti\_entropy\_snapshots

## **14\. Testes adicionados**

Foram incluídos testes para:

Plain Text  
rejeição pelo limite individual;  
incremento da métrica de rejeição;  
descarte LRU por pressão;  
preservação do snapshot mais recente;  
gauges de armazenamento ativo;  
contadores de criação;  
contador de páginas servidas;  
expiração e coleta;  
contador de snapshots expirados.

A suíte passou de 114 para **118 testes aprovados**.

## **15\. Arquivos acrescentados ou modificados**

Plain Text  
ncap\_p0/organization/  
├── snapshot\_limits.py  
├── governance\_persistence.py  
├── anti\_entropy\_ncap.py  
└── \_\_init\_\_.py  
   
tests/  
└── test\_snapshot\_limits\_metrics.py  
   
experiments/  
└── snapshot\_limits\_metrics.py  
   
docs/  
└── RESUMOS\_ANTI\_ENTROPIA\_NCAP.md  
   
README.md

## **Estado atual**

O ciclo de armazenamento agora é:

Plain Text  
novo pedido anti-entropia  
↓  
construção do inventário  
↓  
estimativa de itens e bytes  
↓  
remoção dos expirados  
↓  
verificação da quota individual  
↓  
verificação das quotas globais  
↓  
├── capacidade disponível  
│ ↓  
│ persistência  
│  
└── pressão  
↓  
descarte LRU  
↓  
nova verificação  
↓  
persistência ou rejeição

A próxima evolução técnica indicada é expor essas métricas em um **endpoint operacional**, por exemplo `/metrics` em formato Prometheus e `/health` com níveis `HEALTHY`, `DEGRADED` e `CRITICAL`, calculados a partir da utilização das quotas.

\========================================================================

Implementei o **NCAP P1.7**, adicionando paginação determinística e limites de lote às mensagens `JOINT_SYNC_RESPONSE`. Isso impede que uma réplica concentre todos os votos ausentes em uma única resposta excessivamente grande.

## **Downloads**

* Projeto NCAP P1.7  
* Resultado da demonstração de paginação

## **Validação**

Plain Text  
Ran 104 tests in 13.748s  
   
OK

SHA-256 do pacote:

Plain Text  
084751f35fc32a1614440e5aa78efab24ba6e7b569503d68e3b5bf5d8c062881

# **Estrutura da paginação**

Cada `JOINT_SYNC_RESPONSE` agora transporta:

JSON  
{  
"page": {  
"cursor": 0,  
"batch\_size": 16,  
"item\_count": 16,  
"total\_items": 43,  
"has\_more": true,  
"next\_cursor": 16  
}  
}

Os campos têm os seguintes significados:

* `cursor`: posição inicial da página atual;  
* `batch_size`: limite solicitado para a página;  
* `item_count`: quantidade efetivamente incluída;  
* `total_items`: total de envelopes disponíveis para o pedido;  
* `has_more`: indica se ainda há envelopes;  
* `next_cursor`: cursor da página seguinte, ou `null` na última.

# **Limites implementados**

Foram definidos:

Python  
DEFAULT\_BATCH\_SIZE \= 16  
MAX\_BATCH\_SIZE \= 64

O lote padrão usado pela sessão automática é de 16 envelopes.

O respondente rejeita:

Plain Text  
batch\_size \< 1  
batch\_size \> 64  
cursor \< 0  
cursor que não seja inteiro  
batch\_size que não seja inteiro

Exemplo:

Python  
response \= create\_response\_from\_request(  
manager=responder,  
request\_envelope=request,  
identity=responder\_identity,  
now=current\_time,  
cursor=0,  
batch\_size=16,  
)

# **Ordenação determinística**

Antes de paginar, os votos solicitados são ordenados por:

Plain Text  
action\_id  
message\_id

A ordenação é importante para que o mesmo pedido e cursor produzam a mesma seleção enquanto o inventário solicitado permanecer estável.

Fluxo:

Plain Text  
envelopes solicitados  
↓  
ordenação por action\_id  
↓  
ordenação por message\_id  
↓  
aplicação do cursor  
↓  
aplicação do batch\_size  
↓  
JOINT\_SYNC\_RESPONSE

# **Percurso automático das páginas**

A classe:

Python  
NCAPAntiEntropySession

agora percorre todas as páginas:

Plain Text  
página 0  
↓  
has\_more \= true  
↓  
next\_cursor \= 16  
↓  
página 16  
↓  
has\_more \= true  
↓  
next\_cursor \= 32  
↓  
página 32  
↓  
has\_more \= false

Implementação lógica:

Python  
cursor \= 0  
   
while True:  
response \= create\_response\_from\_request(  
responder,  
request,  
responder\_identity,  
now,  
cursor=cursor,  
batch\_size=DEFAULT\_BATCH\_SIZE,  
)  
   
page \= response\["payload"\]\["page"\]  
   
ingest\_response(  
requester,  
response,  
now,  
)  
   
if not page\["has\_more"\]:  
break  
   
cursor \= page\["next\_cursor"\]

# **Proteção contra loop de paginação**

A sessão verifica que:

Python  
next\_cursor \> cursor

Se o respondente enviar:

Plain Text  
cursor \= 16  
next\_cursor \= 16  
has\_more \= true

a sessão rejeita a resposta.

Isso impede:

* loops infinitos;  
* repetição intencional da mesma página;  
* consumo indefinido de recursos;  
* bloqueio da sincronização.

# **Vinculação ao pedido original**

Cada página mantém:

Plain Text  
request\_message\_id  
correlation\_id

A sessão verifica que:

Python  
response.payload.request\_message\_id  
\== request.message\_id

Todas as páginas também preservam a mesma correlação:

Plain Text  
JOINT\_SYNC\_SUMMARY  
│  
├── correlation\_id X  
▼  
JOINT\_SYNC\_REQUEST  
│  
├── correlation\_id X  
▼  
JOINT\_SYNC\_RESPONSE página 1  
│  
├── correlation\_id X  
▼  
JOINT\_SYNC\_RESPONSE página 2  
│  
└── correlation\_id X

Uma resposta associada a outro pedido é rejeitada.

# **Agrupamento por ação**

Uma página pode transportar votos de mais de uma reconfiguração.

Os envelopes são agrupados assim:

JSON  
{  
"responses": \[  
{  
"action\_id": "action-001",  
"envelopes": \[  
{}  
\]  
},  
{  
"action\_id": "action-002",  
"envelopes": \[  
{}  
\]  
}  
\]  
}

O limite é aplicado ao total de envelopes da página, não separadamente a cada ação.

Por exemplo:

Plain Text  
batch\_size \= 16  
   
action-001: 10 envelopes  
action-002: 6 envelopes  
   
total da página: 16

# **Importação idempotente entre páginas**

Cada envelope ainda é verificado individualmente e deduplicado pelo `message_id`.

Se um voto já tiver sido recebido por outro caminho:

Plain Text  
página contém o voto  
↓  
message\_id já existe  
↓  
envelope ignorado  
↓  
quorum não é incrementado novamente

Isso torna segura a combinação de:

* retransmissão;  
* paginação;  
* anti-entropia periódica;  
* mensagens fora de ordem;  
* reinicialização;  
* respostas repetidas.

# **Resultado agregado da sessão**

A sessão retorna todas as páginas e um resumo acumulado:

Python  
{  
"summary": summary,  
"request": request,  
"response": first\_response,  
"responses": \[  
page\_1,  
page\_2,  
page\_3,  
\],  
"page\_count": 3,  
"imported": 43,  
"message\_ids": \[  
"...",  
\],  
"conflicts": \[\],  
}

O campo `response` foi mantido apontando para a primeira página por compatibilidade. O novo campo:

Python  
responses

contém a sequência completa.

# **Demonstração**

A demonstração usa:

Plain Text  
4 envelopes pendentes  
batch\_size \= 2

Resultado:

JSON  
{  
"page\_count": 2,  
"pages": \[  
{  
"cursor": 0,  
"batch\_size": 2,  
"item\_count": 2,  
"total\_items": 4,  
"has\_more": true,  
"next\_cursor": 2  
},  
{  
"cursor": 2,  
"batch\_size": 2,  
"item\_count": 2,  
"total\_items": 4,  
"has\_more": false,  
"next\_cursor": null  
}  
\],  
"batch\_size": 2,  
"max\_batch\_size": 64,  
"total\_items": 4  
}

# **Testes acrescentados**

Foram adicionados testes para:

Plain Text  
paginação por limite de lote;  
metadados da primeira página;  
metadados da última página;  
next\_cursor;  
has\_more;  
limite máximo de 64;  
rejeição de cursor negativo;  
importação completa pela sessão;  
compatibilidade com sincronização anterior.

Casos principais:

Plain Text  
test\_response\_is\_paginated\_by\_batch\_limit  
test\_batch\_size\_above\_limit\_rejected  
test\_invalid\_cursor\_rejected  
test\_paginated\_session\_imports\_all\_pages

A suíte passou de 95 para **104 testes aprovados**.

# **Arquivos modificados**

Plain Text  
ncap\_p0/organization/anti\_entropy\_ncap.py  
tests/test\_anti\_entropy\_ncap.py  
docs/RESUMOS\_ANTI\_ENTROPIA\_NCAP.md  
README.md

# **Fluxo consolidado**

Plain Text  
JOINT\_SYNC\_SUMMARY  
↓  
JOINT\_SYNC\_REQUEST  
↓  
inventário solicitado ordenado  
↓  
cursor 0, lote 16  
↓  
JOINT\_SYNC\_RESPONSE página 1  
↓  
verificação e importação  
↓  
next\_cursor  
↓  
JOINT\_SYNC\_RESPONSE página 2  
↓  
verificação e importação  
↓  
has\_more \= false  
↓  
sincronização concluída

A próxima melhoria indicada é substituir o cursor numérico simples por um **cursor opaco, assinado e vinculado ao snapshot do inventário**, evitando que alterações concorrentes nos votos entre duas páginas causem deslocamento ou repetição dos itens.

\===================================================================

mplementei o **NCAP P1.8**, substituindo o cursor numérico por um cursor opaco, assinado com Ed25519 e vinculado ao snapshot exato do inventário de votos.

## **Downloads**

* Baixar o projeto NCAP P1.8  
  1.zip  
* Baixar o resultado da demonstração  
  2.json

## **Validação**

Plain Text  
Ran 105 tests in 14.484s  
   
OK

SHA-256 do pacote:

Plain Text  
e52faa9243067ca64b7761b534caf04b7268d9e438c42aeeb6322a88ee058540

# **Cursor opaco**

O campo:

JSON  
{  
"next\_cursor": 2  
}

foi substituído por um token opaco:

JSON  
{  
"next\_cursor": "ZXlKaWIyUjVJam9pWlhsS2..."  
}

O consumidor não deve interpretar, incrementar ou modificar esse valor. Ele somente o devolve ao respondente para solicitar a próxima página.

Python  
next\_response \= create\_response\_from\_request(  
manager=responder,  
request\_envelope=request,  
identity=responder\_identity,  
now=current\_time,  
cursor=first\_response\["payload"\]\["page"\]\["next\_cursor"\],  
batch\_size=2,  
)

# **Conteúdo protegido pelo cursor**

Internamente, o token vincula:

Plain Text  
versão do formato;  
request\_message\_id;  
correlation\_id;  
identidade do respondente;  
snapshot ordenado;  
digest SHA-256 do snapshot;  
posição da próxima página;  
tamanho fixado do lote;  
data de expiração.

Representação lógica:

JSON  
{  
"version": 1,  
"request\_message\_id": "message-request-123",  
"correlation\_id": "corr-123",  
"snapshot": \[  
{  
"action\_id": "action-1",  
"message\_id": "vote-message-1"  
},  
{  
"action\_id": "action-1",  
"message\_id": "vote-message-2"  
}  
\],  
"snapshot\_digest": "sha256...",  
"offset": 2,  
"batch\_size": 2,  
"expires\_at": "2026-01-01T00:05:00Z",  
"signer\_id": "replica-right"  
}

Esse conteúdo é serializado de forma canônica e assinado com a chave Ed25519 da réplica respondente.

# **Assinatura do cursor**

A emissão segue:

Plain Text  
conteúdo canônico do cursor  
↓  
assinatura Ed25519 do respondente  
↓  
corpo \+ assinatura  
↓  
codificação URL-safe Base64  
↓  
token opaco

A continuação só é aceita quando a assinatura é válida:

Python  
Ed25519PublicKey.from\_public\_bytes(  
responder\_public\_key  
).verify(  
cursor\_signature,  
encoded\_cursor\_body,  
)

Uma alteração em qualquer campo invalida o cursor.

# **Snapshot estável do inventário**

A primeira página congela a lista ordenada de itens solicitados:

Plain Text  
\[  
action-1 / message-1,  
action-1 / message-2,  
action-1 / message-3,  
action-1 / message-4  
\]

O digest é calculado sobre essa lista:

D=SHA256(canonicalJSON⁡(snapshot))D \= SHA256(\\operatorname{canonicalJSON}(snapshot))D=SHA256(canonicalJSON(snapshot))

As páginas posteriores não refazem uma consulta geral ao inventário. Elas usam a lista incorporada e assinada no cursor.

Isso resolve o problema do cursor numérico diante de alterações concorrentes.

## **Antes**

Com cursor numérico:

Plain Text  
Página 1 consulta itens 0..1  
Novo voto entra e muda a ordenação  
Página 2 consulta itens 2..3

O resultado poderia:

* repetir um voto;  
* omitir um voto;  
* deslocar a página;  
* alterar `total_items` durante a sessão.

## **Agora**

Com snapshot:

Plain Text  
Página 1 congela S0  
Novo voto entra no banco  
Página 2 continua usando S0  
Novo voto fica para a próxima sessão

A sequência em andamento não muda.

# **Digest consistente entre páginas**

Todas as páginas incluem:

JSON  
{  
"snapshot\_digest": "sha256..."  
}

A sessão registra o digest da primeira página e verifica as demais:

Python  
if current\_snapshot\_digest \!= initial\_snapshot\_digest:  
raise ValueError(  
"pagination snapshot changed between pages"  
)

Portanto, uma réplica não pode trocar silenciosamente o inventário entre duas respostas.

# **Vinculação ao pedido**

O cursor contém:

Plain Text  
request\_message\_id  
correlation\_id

Ele só pode ser usado com o pedido que originou o snapshot.

Se for reutilizado com outro `JOINT_SYNC_REQUEST`:

Plain Text  
cursor belongs to another request

Isso impede que um cursor seja:

* reaproveitado em outra sessão;  
* aplicado a outra réplica;  
* usado para consultar outro pedido;  
* misturado com outra correlação.

# **Vinculação ao respondente**

O cursor também contém:

Plain Text  
signer\_id

A verificação exige que:

Python  
cursor.signer\_id \== responder\_identity.replica\_id

O token emitido por uma réplica não é aceito como cursor emitido por outra.

# **Tamanho de lote imutável**

O tamanho do lote é fixado quando o snapshot é criado.

Exemplo:

Plain Text  
primeira página:  
batch\_size \= 16

As páginas seguintes devem continuar com 16\.

Esta tentativa é rejeitada:

Python  
create\_response\_from\_request(  
manager,  
request,  
identity,  
now,  
cursor=cursor,  
batch\_size=32,  
)

Erro:

Plain Text  
batch size cannot change during snapshot pagination

Isso impede que mudanças no tamanho do lote alterem as fronteiras das páginas.

# **Expiração**

O cursor possui prazo de cinco minutos:

Python  
expires\_at \= now \+ timedelta(minutes=5)

Quando expirado:

Plain Text  
opaque pagination cursor expired

A sessão deverá iniciar um novo ciclo:

Plain Text  
JOINT\_SYNC\_SUMMARY  
↓  
JOINT\_SYNC\_REQUEST  
↓  
novo snapshot

A expiração limita o tempo de reutilização de um token capturado e evita retenção indefinida de uma visão antiga.

# **Envelope removido durante a sessão**

O cursor referencia os `message_id` do snapshot. Para cada item, o respondente busca o envelope exato:

Python  
store.joint\_vote\_envelopes\_by\_message\_ids(  
action\_id,  
{message\_id},  
)

Se um envelope pertencente ao snapshot deixar de existir:

Plain Text  
snapshot envelope is no longer available

A réplica não substitui esse item por um voto novo. Isso preserva a consistência do snapshot.

# **Metadados da página**

A resposta passa a utilizar:

JSON  
{  
"page": {  
"item\_count": 2,  
"total\_items": 4,  
"has\_more": true,  
"next\_cursor": "token-opaco",  
"snapshot\_digest": "sha256..."  
}  
}

O deslocamento numérico não é mais exposto.

Na última página:

JSON  
{  
"page": {  
"item\_count": 2,  
"total\_items": 4,  
"has\_more": false,  
"next\_cursor": null,  
"snapshot\_digest": "sha256..."  
}  
}

# **Sessão automática**

O `NCAPAntiEntropySession` agora opera com o token:

Python  
cursor \= None  
snapshot\_digest \= None  
   
while True:  
response \= create\_response\_from\_request(  
responder,  
request,  
responder\_identity,  
now,  
cursor=cursor,  
)  
   
page \= response\["payload"\]\["page"\]  
   
if snapshot\_digest is None:  
snapshot\_digest \= page\["snapshot\_digest"\]  
elif page\["snapshot\_digest"\] \!= snapshot\_digest:  
raise ValueError(  
"pagination snapshot changed between pages"  
)  
   
ingest\_response(  
requester,  
response,  
now,  
)  
   
if not page\["has\_more"\]:  
break  
   
cursor \= page\["next\_cursor"\]

# **Demonstração**

A demonstração produziu duas páginas oriundas do mesmo snapshot:

JSON  
{  
"cursor\_type": "str",  
"cursor\_preview": "ZXlKaWIyUjVJam9pWlhsS2...",  
"snapshot\_digest\_page1": "sha256...",  
"snapshot\_digest\_page2": "sha256...",  
"same\_snapshot": true,  
"items": \[  
2,  
2  
\],  
"has\_more\_final": false  
}

O resultado confirma:

* cursor representado por string opaca;  
* duas páginas;  
* mesmo digest;  
* dois itens por página;  
* encerramento correto.

# **Testes adicionados**

Foram adicionados testes para:

Plain Text  
snapshot congelado entre páginas;  
cursor opaco representado como string;  
verificação da assinatura do cursor;  
rejeição de adulteração;  
vinculação ao request\_message\_id;  
vinculação à correlation\_id;  
tamanho de lote imutável;  
rejeição de cursor numérico;  
digest idêntico entre páginas.

Principais casos:

Plain Text  
test\_opaque\_cursor\_pages\_frozen\_snapshot  
test\_tampered\_cursor\_rejected  
test\_cursor\_bound\_to\_request  
test\_batch\_size\_cannot\_change\_mid\_snapshot  
test\_non\_string\_cursor\_rejected

A suíte completa chegou a **105 testes aprovados**.

# **Arquivos modificados**

Plain Text  
ncap\_p0/organization/anti\_entropy\_ncap.py  
tests/test\_anti\_entropy\_ncap.py  
docs/RESUMOS\_ANTI\_ENTROPIA\_NCAP.md  
README.md

## **Fluxo consolidado**

Plain Text  
JOINT\_SYNC\_REQUEST  
↓  
respondente ordena os message\_id  
↓  
congela o snapshot  
↓  
calcula SHA-256  
↓  
gera primeira página  
↓  
cria cursor Ed25519 opaco  
↓  
votos concorrentes podem chegar  
↓  
cursor recupera o snapshot original  
↓  
gera próxima página sem deslocamento  
↓  
has\_more \= false

A próxima evolução indicada é reduzir o tamanho do cursor para inventários muito grandes. Em vez de incorporar toda a lista de `message_id` no token, o sistema pode persistir o snapshot no SQLite e emitir um cursor curto contendo apenas `snapshot_id`, digest, posição, expiração e assinatura.

\================================================================

Continuamos pelo caminho correto: o cursor agora tem tamanho aproximadamente constante, enquanto o inventário completo permanece preservado de forma transacional no SQLite.

## **Downloads**

* Baixar o NCAP P1.9  
  1.zip  
* Baixar o resultado da demonstração  
  2.json

## **Validação**

Plain Text  
Ran 114 tests in 35.269s  
   
OK

SHA-256:

Plain Text  
255f50ab6fd608b36c493c656336781dc18c9cc92b997f4ff441616e8d98f4a8

## **Implementação realizada**

### **Snapshot persistido**

Foram criadas duas tabelas:

SQL  
anti\_entropy\_snapshots  
anti\_entropy\_snapshot\_items

A primeira mantém o cabeçalho:

Plain Text  
snapshot\_id  
request\_message\_id  
correlation\_id  
signer\_id  
snapshot\_digest  
batch\_size  
item\_count  
created\_at  
expires\_at

A segunda contém o inventário ordenado:

Plain Text  
snapshot\_id  
item\_index  
action\_id  
message\_id

A chave:

SQL  
PRIMARY KEY(snapshot\_id, item\_index)

preserva a ordem exata do inventário durante toda a paginação.

### **Cursor curto**

O cursor não contém mais a lista completa de `message_id`. Agora ele transporta somente:

JSON  
{  
"version": 2,  
"snapshot\_id": "snapshot-...",  
"snapshot\_digest": "sha256...",  
"offset": 2,  
"expires\_at": "2026-01-01T00:05:00Z",  
"signer\_id": "replica-right",  
"request\_message\_id": "message-request-...",  
"correlation\_id": "corr-..."  
}

Esse conteúdo é assinado com Ed25519 e codificado como token opaco.

O tamanho do cursor deixa de crescer proporcionalmente ao número de votos:

Plain Text  
Antes:  
cursor ∝ quantidade de message\_id  
   
Agora:  
cursor ≈ tamanho constante

## **Fluxo de paginação**

Plain Text  
JOINT\_SYNC\_REQUEST  
↓  
consulta dos votos solicitados  
↓  
ordenação por action\_id e message\_id  
↓  
persistência transacional do snapshot  
↓  
primeira página  
↓  
cursor curto assinado  
↓  
consulta posterior por snapshot\_id \+ offset  
↓  
próxima página do mesmo snapshot

## **Continuação após reinício**

Como o snapshot reside no SQLite, a sequência pode continuar mesmo após a reinicialização do respondente:

Plain Text  
página 1  
↓  
cursor emitido  
↓  
respondente reinicia  
↓  
SQLite reaberto  
↓  
snapshot recuperado por snapshot\_id  
↓  
página 2

O teste confirmou que:

Plain Text  
restart\_continuation \= true

## **Consistência do snapshot**

O cursor contém o digest do snapshot. Na continuação, o sistema exige:

Plain Text  
cursor.snapshot\_digest  
\=  
SQLite.snapshot\_digest

Também são verificados:

Plain Text  
signer\_id  
request\_message\_id  
correlation\_id  
expires\_at  
batch\_size  
snapshot\_id

Uma divergência produz rejeição imediata.

## **Expiração e limpeza**

Antes de criar ou continuar uma página, o armazenamento executa a remoção dos snapshots expirados:

Python  
store.purge\_expired\_anti\_entropy\_snapshots(  
now\_iso  
)

A exclusão da linha principal remove automaticamente os itens associados por:

SQL  
ON DELETE CASCADE

Se um cursor válido criptograficamente referenciar um snapshot já removido:

Plain Text  
pagination snapshot not found or expired

## **Novas operações persistentes**

Foram adicionadas:

Python  
create\_anti\_entropy\_snapshot  
get\_anti\_entropy\_snapshot  
get\_anti\_entropy\_snapshot\_page  
delete\_anti\_entropy\_snapshot  
purge\_expired\_anti\_entropy\_snapshots

Exemplo de leitura paginada:

Python  
items \= store.get\_anti\_entropy\_snapshot\_page(  
snapshot\_id,  
offset=32,  
limit=16,  
)

A consulta recupera apenas a página necessária, sem carregar o inventário inteiro na memória.

## **Proteções mantidas**

O cursor continua protegido contra:

* adulteração;  
* uso com outro pedido;  
* uso com outra correlação;  
* uso por outro respondente;  
* alteração do tamanho do lote;  
* expiração;  
* snapshot inexistente;  
* digest divergente;  
* repetição de votos;  
* envelope removido durante a sessão.

## **Demonstração validada**

O experimento confirmou:

JSON  
{  
"cursor\_length": 716,  
"snapshot\_id": "snapshot-...",  
"snapshot\_item\_count": 4,  
"snapshot\_persisted": true,  
"restart\_continuation": true,  
"same\_digest": true,  
"final\_has\_more": false  
}

O cursor ficou abaixo de 1 KB e não contém os identificadores individuais dos votos.

## **Testes acrescentados**

Foram incluídos testes para:

Plain Text  
snapshot persistido no SQLite;  
cursor curto;  
continuação após reinício;  
remoção do snapshot;  
invalidação do cursor órfão;  
ausência de message\_id no token;  
digest preservado;  
compatibilidade com paginação anterior.

A suíte avançou de 105 para **114 testes aprovados**.

## **Arquivos modificados**

Plain Text  
ncap\_p0/organization/  
├── anti\_entropy\_ncap.py  
└── governance\_persistence.py  
   
tests/  
└── test\_anti\_entropy\_ncap.py  
   
docs/  
└── RESUMOS\_ANTI\_ENTROPIA\_NCAP.md  
   
README.md

## **Próximo passo recomendado**

A evolução mais adequada agora é implementar **limites de armazenamento e coleta de lixo por pressão**, incluindo:

Plain Text  
máximo de snapshots por réplica;  
máximo de itens por snapshot;  
máximo de bytes persistidos;  
remoção dos snapshots concluídos;  
LRU para snapshots inativos;  
métricas de criação, expiração e descarte;  
proteção contra criação abusiva de snapshots.

Isso fecha o principal risco restante: uma réplica autenticada produzir muitos pedidos válidos e consumir espaço excessivo no SQLite.

\=========================================================================

Implementei o **NCAP P2.0**, acrescentando limites configuráveis de armazenamento, descarte LRU sob pressão e métricas persistentes para os snapshots anti-entropia.

## **Downloads**

* Baixar o NCAP P2.0  
  1.zip  
* Baixar a demonstração de limites e métricas  
  2.json

## **Validação**

Plain Text  
Ran 118 tests in 32.179s  
   
OK

SHA-256 do pacote:

Plain Text  
6d4f51a3d60661dd021821180497e7866c47395e5d53ecd6641dba6f3088737e

## **1\. Política de limites**

Foi criada a configuração:

Python  
SnapshotStorageLimits(  
max\_active\_snapshots=128,  
max\_items\_per\_snapshot=10\_000,  
max\_total\_items=100\_000,  
max\_total\_estimated\_bytes=64 \* 1024 \* 1024,  
)

Ela controla:

* quantidade máxima de snapshots ativos;  
* quantidade máxima de itens em um único snapshot;  
* quantidade total de itens armazenados;  
* estimativa máxima de bytes ocupados pelos snapshots.

Valores nulos, negativos ou de tipo inválido são rejeitados.

## **2\. Aplicação dos limites**

A política pode ser fornecida ao produzir a primeira página:

Python  
limits \= SnapshotStorageLimits(  
max\_active\_snapshots=32,  
max\_items\_per\_snapshot=5\_000,  
max\_total\_items=30\_000,  
max\_total\_estimated\_bytes=16 \* 1024 \* 1024,  
)  
   
response \= create\_response\_from\_request(  
manager=responder,  
request\_envelope=request,  
identity=responder\_identity,  
now=current\_time,  
batch\_size=16,  
storage\_limits=limits,  
)

Antes de persistir o snapshot, o sistema:

1. calcula o número de itens;  
2. estima o espaço necessário;  
3. elimina snapshots expirados;  
4. verifica o limite individual;  
5. verifica os limites globais;  
6. aplica descarte LRU, se necessário;  
7. persiste o novo snapshot.

## **3\. Limite individual estrito**

Se uma solicitação tentar criar um snapshot maior que:

Python  
max\_items\_per\_snapshot

a operação é rejeitada:

Plain Text  
SnapshotLimitExceeded:  
snapshot exceeds per-snapshot item limit

Esse caso não provoca descarte de outros snapshots, pois o novo snapshot nunca seria admissível.

## **4\. Estimativa de armazenamento**

Foi criada:

Python  
estimate\_snapshot\_bytes(items)

A estimativa considera:

* bytes UTF-8 do `action_id`;  
* bytes UTF-8 do `message_id`;  
* sobrecarga conservadora por linha e índice SQLite.

O valor é armazenado em:

Plain Text  
estimated\_bytes

Essa é uma estimativa operacional para aplicação de quotas. Não representa exatamente o tamanho físico final do banco, que também depende de páginas SQLite, WAL, índices e fragmentação.

## **5\. Descarte LRU**

Quando a criação ultrapassaria um limite global, o sistema remove snapshots na seguinte ordem:

Plain Text  
last\_accessed\_at crescente  
created\_at crescente  
snapshot\_id crescente

Portanto, o snapshot menos recentemente utilizado é removido primeiro.

A leitura de uma página atualiza:

Plain Text  
last\_accessed\_at

Isso preserva snapshots que ainda estão sendo usados por sessões ativas.

## **6\. Motivos de exclusão**

As exclusões são classificadas por motivo:

Plain Text  
pressure  
expired  
manual

Exemplos:

Python  
store.delete\_anti\_entropy\_snapshot(  
snapshot\_id,  
reason="manual",  
)  
Python  
store.purge\_expired\_anti\_entropy\_snapshots(  
now\_iso,  
)

Sob pressão de capacidade:

Python  
store.evict\_lru\_snapshots(  
snapshots\_to\_remove=1,  
items\_to\_free=5\_000,  
bytes\_to\_free=2\_000\_000,  
)

## **7\. Métricas persistentes**

Foi criada a tabela:

SQL  
anti\_entropy\_snapshot\_metrics

Ela guarda contadores acumulados no SQLite, permitindo que sobrevivam a reinicializações.

A API é:

Python  
metrics \= store.snapshot\_metrics()

Resultado lógico:

JSON  
{  
"gauges": {  
"active\_snapshots": 1,  
"active\_items": 4,  
"active\_estimated\_bytes": 652  
},  
"counters": {  
"created\_total": 2,  
"items\_created\_total": 8,  
"bytes\_created\_total": 1304,  
"pages\_served\_total": 2,  
"deleted\_pressure\_total": 1,  
"items\_deleted\_total": 4,  
"bytes\_deleted\_total": 652  
}  
}

### **Gauges**

Os gauges refletem o estado atual:

Plain Text  
active\_snapshots  
active\_items  
active\_estimated\_bytes

Eles são calculados diretamente sobre os snapshots ativos.

### **Contadores**

Os contadores são cumulativos:

Plain Text  
created\_total  
items\_created\_total  
bytes\_created\_total  
pages\_served\_total  
items\_deleted\_total  
bytes\_deleted\_total  
deleted\_pressure\_total  
deleted\_expired\_total  
deleted\_manual\_total  
rejected\_item\_limit\_total  
rejected\_snapshot\_limit\_total  
rejected\_total\_item\_limit\_total  
rejected\_byte\_limit\_total

Nem todos aparecem necessariamente no retorno. Um contador surge após o primeiro evento correspondente.

## **8\. Métricas por rejeição**

Quando um limite impede a criação, o evento é contado.

Exemplo:

Plain Text  
rejected\_item\_limit\_total \+= 1

Isso ajuda a diferenciar:

* carga normal;  
* pressão de armazenamento;  
* configuração excessivamente restritiva;  
* pedidos potencialmente abusivos;  
* snapshots excepcionalmente grandes.

## **9\. Métricas de páginas**

Cada leitura efetiva de uma página incrementa:

Plain Text  
pages\_served\_total

Ao mesmo tempo, atualiza:

Plain Text  
last\_accessed\_at

Assim, a mesma operação alimenta:

* a política LRU;  
* a observabilidade da paginação.

## **10\. Uso atual do armazenamento**

A API:

Python  
usage \= store.snapshot\_storage\_usage()

retorna:

Python  
{  
"snapshots": 8,  
"items": 320,  
"bytes": 51\_840,  
}

Isso permite implementar alertas como:

Python  
if usage\["bytes"\] \> limit \* 0.80:  
alert("snapshot storage above 80%")

## **11\. Cenário de pressão validado**

A demonstração define:

Python  
SnapshotStorageLimits(  
max\_active\_snapshots=1,  
max\_items\_per\_snapshot=10,  
max\_total\_items=10,  
max\_total\_estimated\_bytes=100\_000,  
)

Depois:

1. cria o primeiro snapshot;  
2. cria um segundo snapshot;  
3. detecta que o limite ativo seria excedido;  
4. remove o primeiro por LRU;  
5. mantém o segundo;  
6. atualiza as métricas.

Resultado:

JSON  
{  
"first\_evicted": true,  
"second\_active": true,  
"metrics": {  
"gauges": {  
"active\_snapshots": 1,  
"active\_items": 4  
},  
"counters": {  
"created\_total": 2,  
"deleted\_pressure\_total": 1  
}  
}  
}

## **12\. Persistência e atomicidade**

A criação grava na mesma transação:

Plain Text  
cabeçalho do snapshot  
\+  
itens ordenados  
\+  
created\_total  
\+  
items\_created\_total  
\+  
bytes\_created\_total

A exclusão também mantém atomicidade entre:

Plain Text  
remoção do snapshot  
\+  
remoção em cascata dos itens  
\+  
contador do motivo  
\+  
items\_deleted\_total  
\+  
bytes\_deleted\_total

Uma falha durante a operação não deixa as métricas parcialmente atualizadas.

## **13\. Novas APIs**

Python  
SnapshotStorageLimits  
SnapshotLimitExceeded  
estimate\_snapshot\_bytes  
reserve\_snapshot\_capacity

No armazenamento:

Python  
snapshot\_storage\_usage  
evict\_lru\_snapshots  
snapshot\_metrics  
increment\_snapshot\_metric  
delete\_anti\_entropy\_snapshot  
purge\_expired\_anti\_entropy\_snapshots

## **14\. Testes adicionados**

Foram incluídos testes para:

Plain Text  
rejeição pelo limite individual;  
incremento da métrica de rejeição;  
descarte LRU por pressão;  
preservação do snapshot mais recente;  
gauges de armazenamento ativo;  
contadores de criação;  
contador de páginas servidas;  
expiração e coleta;  
contador de snapshots expirados.

A suíte passou de 114 para **118 testes aprovados**.

## **15\. Arquivos acrescentados ou modificados**

Plain Text  
ncap\_p0/organization/  
├── snapshot\_limits.py  
├── governance\_persistence.py  
├── anti\_entropy\_ncap.py  
└── \_\_init\_\_.py  
   
tests/  
└── test\_snapshot\_limits\_metrics.py  
   
experiments/  
└── snapshot\_limits\_metrics.py  
   
docs/  
└── RESUMOS\_ANTI\_ENTROPIA\_NCAP.md  
   
README.md

## **Estado atual**

O ciclo de armazenamento agora é:

Plain Text  
novo pedido anti-entropia  
↓  
construção do inventário  
↓  
estimativa de itens e bytes  
↓  
remoção dos expirados  
↓  
verificação da quota individual  
↓  
verificação das quotas globais  
↓  
├── capacidade disponível  
│ ↓  
│ persistência  
│  
└── pressão  
↓  
descarte LRU  
↓  
nova verificação  
↓  
persistência ou rejeição

A próxima evolução técnica indicada é expor essas métricas em um **endpoint operacional**, por exemplo `/metrics` em formato Prometheus e `/health` com níveis `HEALTHY`, `DEGRADED` e `CRITICAL`, calculados a partir da utilização das quotas.

\======================================================================  
