Implementei o **NCAP P1.8**, substituindo o cursor numérico por um cursor opaco, assinado com Ed25519 e vinculado ao snapshot exato do inventário de votos.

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
\`\`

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

Erro:

Plain Text  
batch size cannot change during snapshot pagination

Isso impede que mudanças no tamanho do lote alterem as fronteiras das páginas.

# **Expiração**

O cursor possui prazo de cinco minutos:

Python  
expires\_at \= now \+ timedelta(minutes=5)  
\`\`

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
   
if not page\["has\_more"\\\]:  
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

