Implementei o **NCAP P0.6**, acrescentando persistência transacional local ao registro do organismo e integrando seus eventos ao envelope autenticado do NCAP. O objetivo foi garantir que estado, auditoria e publicação de eventos permaneçam consistentes mesmo após falhas ou reinicializações.

## **Downloads**

* Projeto NCAP P0.6  
* Resultado da demonstração de persistência

## **1\. Persistência transacional local**

Foi criado o módulo:

Plain Text  
ncap\_p0/organization/persistence.py

A implementação utiliza SQLite pela biblioteca padrão do Python.

### **Configuração aplicada**

SQL  
PRAGMA journal\_mode=WAL;  
PRAGMA synchronous=FULL;  
PRAGMA foreign\_keys=ON;

Cada réplica possui seu próprio banco local. Não há banco central compartilhado.

Plain Text  
Réplica A → registry-a.sqlite3  
Réplica B → registry-b.sqlite3  
Réplica C → registry-c.sqlite3

Isso mantém a característica descentralizada. A sincronização entre réplicas continua ocorrendo pela troca de estado, não pelo compartilhamento de um banco único.

## **2\. Estrutura do armazenamento**

Foram criadas três estruturas persistentes.

### **Estado atual**

SQL  
registry\_state

Armazena:

* identidade do organismo;  
* identidade da réplica;  
* versão do mapa;  
* snapshot completo;  
* instante da confirmação transacional.

### **Histórico de eventos**

SQL  
registry\_events

Armazena:

* índice local crescente;  
* tipo do evento;  
* momento;  
* conteúdo completo do evento.

### **Outbox NCAP**

SQL  
ncap\_outbox

Armazena:

* `message_id`;  
* data de criação;  
* envelope NCAP completo;  
* estado de entrega.

A outbox resolve um problema importante: salvar uma alteração e publicar seu evento são duas operações diferentes. Sem uma transação comum, o processo poderia falhar entre elas.

---

# **3\. Operação atômica**

Cada alteração consolidada grava, em uma única transação:

Plain Text  
snapshot atualizado  
\+  
evento de auditoria  
\+  
envelope NCAP assinado na outbox

Fluxo:

Plain Text  
BEGIN IMMEDIATE  
atualizar registry\_state  
inserir registry\_events  
inserir ncap\_outbox  
COMMIT

Se qualquer operação falhar:

Plain Text  
ROLLBACK

Assim, não podem existir estes estados inconsistentes:

Plain Text  
estado salvo sem evento;  
evento salvo sem estado;  
estado salvo sem item para publicação;  
outbox preenchida para uma alteração não confirmada.

## **Teste de reversão**

Foi criado um teste que introduz um envelope inválido durante a transação.

Resultado esperado e confirmado:

Plain Text  
snapshot: ausente  
eventos: 0  
outbox: 0

Nenhuma parte da operação permanece gravada.

---

# **4\. Recuperação após reinicialização**

Uma réplica pode ser construída com armazenamento persistente:

Python  
from ncap\_p0.organization import (  
OrganismRegistryReplica,  
SQLiteOrganismStore,  
)  
   
store \= SQLiteOrganismStore(  
"data/registry-a.sqlite3"  
)  
   
registry \= OrganismRegistryReplica(  
replica\_id="replica-a",  
organism\_id="organism-lab",  
store=store,  
)

Na inicialização, ela restaura:

* regiões;  
* revisões;  
* observações;  
* histórico recente dos observadores;  
* concessões de substituição;  
* estados das concessões;  
* versão do mapa;  
* eventos anteriores.

A identidade do banco é verificada. Uma réplica não pode abrir silenciosamente o armazenamento de outra identidade ou de outro organismo.

---

# **5\. Integração dos eventos ao NCAP**

Foi criado:

Plain Text  
ncap\_p0/organization/event\_envelope.py

E adicionado um novo tipo de mensagem:

Plain Text  
REGISTRY\_EVENT

Os eventos do registro passam a circular desta forma:

Plain Text  
evento interno  
↓  
payload organizacional  
↓  
envelope NCAP  
↓  
assinatura HMAC-SHA256  
↓  
outbox transacional  
↓  
transporte  
↓  
validação pelo receptor

## **Exemplo lógico**

JSON  
{  
"version": "0.1",  
"message\_type": "REGISTRY\_EVENT",  
"source": "cell-replica-a",  
"destination": "\*",  
"payload": {  
"organism\_id": "organism-lab",  
"event": {  
"event\_type": "REGION\_DEGRADED",  
"at": "2026-01-01T00:00:04Z",  
"replica\_id": "replica-a",  
"details": {  
"region\_id": "region-vision",  
"observers": \[  
"replica-a",  
"replica-b"  
\]  
}  
}  
},  
"auth": {  
"algorithm": "HMAC-SHA256",  
"key\_id": "registry-lab-key",  
"signature": "..."  
}  
}  
---

# **6\. Eventos integrados**

Todos os eventos produzidos por uma réplica persistente podem entrar na outbox, incluindo:

Plain Text  
REGION\_PUBLISHED  
REGION\_OBSERVED  
SNAPSHOT\_MERGED  
REGION\_DEGRADED  
REGION\_RECOVERED  
SUBSTITUTION\_CREATED  
SUBSTITUTION\_UNAVAILABLE  
SUBSTITUTION\_REVOKED  
SUBSTITUTION\_EXPIRED

A observação de saúde também passou a gerar:

Plain Text  
REGION\_OBSERVED

Isso permite auditar as evidências que posteriormente levaram a uma degradação ou recuperação.

---

# **7\. Publicação pela outbox**

A réplica consulta os eventos ainda não entregues:

Python  
envelopes \= registry.pending\_event\_envelopes(  
limit=100  
)

Depois de publicar uma mensagem pelo transporte autorizado:

Python  
registry.acknowledge\_event\_envelope(  
envelope\["message\_id"\]  
)

Isso marca a entrada como entregue.

A marcação é feita em uma transação própria:

SQL  
UPDATE ncap\_outbox  
SET delivered \= 1  
WHERE message\_id \= ?;

Se o processo falhar antes da confirmação, a mensagem continua pendente e poderá ser retransmitida após o reinício.

A deduplicação no receptor usa o `message_id`.

---

# **8\. Recepção de eventos**

Uma réplica recebe eventos com:

Python  
event \= registry.ingest\_event\_envelope(  
envelope,  
now=current\_time,  
)

A validação verifica:

1. estrutura do envelope;  
2. versão NCAP;  
3. validade temporal;  
4. tamanho máximo;  
5. tipo `REGISTRY_EVENT`;  
6. assinatura HMAC;  
7. chave confiável;  
8. identidade do organismo;  
9. estrutura do evento;  
10. duplicidade do `message_id`.

Uma mensagem adulterada é rejeitada antes de ser adicionada ao histórico.

## **Separação entre evento e estado**

O evento recebido não substitui diretamente o mapa regional.

Plain Text  
REGISTRY\_EVENT → informação e auditoria  
snapshot versionado → estado convergente

Essa separação evita que um evento isolado ou fora de ordem modifique arbitrariamente o mapa do organismo. A convergência do estado continua baseada nos registros versionados e no gossip.

---

# **9\. Arquivos acrescentados**

Plain Text  
ncap\_p0/  
└── organization/  
├── persistence.py  
├── event\_envelope.py  
└── organism.py  
   
experiments/  
└── persistent\_registry.py  
   
tests/  
└── test\_registry\_persistence.py

Também foram atualizados:

Plain Text  
ncap\_p0/protocol.py  
ncap\_p0/organization/\_\_init\_\_.py  
docs/REGISTRO\_DO\_ORGANISMO.md  
README.md  
---

# **10\. Demonstração**

Execute:

Shell  
python \-m experiments.persistent\_registry

O experimento:

1. cria um banco SQLite temporário;  
2. inicializa uma réplica;  
3. publica uma região;  
4. grava estado, evento e envelope;  
5. fecha completamente o banco;  
6. reabre o banco;  
7. reconstrói a réplica;  
8. compara a versão restaurada;  
9. verifica a outbox.

Resultado validado:

JSON  
{  
"restored": true,  
"regions": \[  
"region-vision"  
\],  
"event\_type": "REGISTRY\_EVENT",  
"outbox\_pending": 1  
}  
---

# **11\. Testes adicionados**

Foram acrescentados cinco testes direcionados:

Plain Text  
test\_restart\_restores\_state\_events\_and\_observations  
test\_state\_event\_and\_outbox\_are\_atomic  
test\_transaction\_rolls\_back\_all\_parts  
test\_signed\_event\_round\_trip\_and\_tamper\_rejection  
test\_duplicate\_event\_is\_rejected

A suíte completa agora possui:

Plain Text  
Ran 31 tests  
   
OK

Ela verifica:

* restauração após reinício;  
* preservação da versão do mapa;  
* restauração das observações;  
* persistência do histórico;  
* atomicidade entre estado, evento e outbox;  
* rollback integral;  
* criação de envelope assinado;  
* recepção de evento válido;  
* rejeição de mensagem adulterada;  
* rejeição de evento duplicado;  
* marcação de entrega na outbox;  
* compatibilidade com os 26 testes anteriores.

## **Integridade do pacote**

Plain Text  
SHA-256:  
5773c67e456b9eb01aa1196390b162efc37f1230560a7bd90cbbe6e1d1c25797

## **Estado atual**

A arquitetura agora possui:

Plain Text  
células  
↓  
grupos  
↓  
regiões  
↓  
registro replicado do organismo  
↓  
persistência transacional por réplica  
↓  
eventos autenticados NCAP  
↓  
outbox confiável  
↓  
recuperação após reinício

O P0.6 ainda utiliza uma chave HMAC compartilhada de laboratório. A próxima evolução mais importante é introduzir **identidades criptográficas individuais para as réplicas, relógios lógicos e confirmação distribuída dos eventos críticos**, especialmente degradação, substituição, divisão e fusão.

## **\======================================**

Implementei o **NCAP P0.7**, adicionando identidades criptográficas individuais às réplicas, relógios lógicos de Lamport aos eventos e confirmação distribuída para operações críticas.

## **Downloads**

* Baixar o projeto NCAP P0.7  
* Baixar o resultado da demonstração

## **1\. Identidade criptográfica por réplica**

Cada réplica agora possui um par de chaves **Ed25519** exclusivo:

Plain Text  
Réplica A  
├── chave privada A  
├── chave pública A  
└── fingerprint A  
   
Réplica B  
├── chave privada B  
├── chave pública B  
└── fingerprint B

Foi criado o módulo:

Plain Text  
ncap\_p0/organization/identity.py

A entidade principal é:

Python  
ReplicaIdentity

Ela oferece:

Python  
identity \= ReplicaIdentity.generate("replica-a")  
   
public\_key \= identity.public\_key\_bytes  
key\_id \= identity.key\_id  
   
signed\_envelope \= identity.sign\_envelope(message)

O identificador criptográfico segue o formato:

Plain Text  
ed25519:\<replica\_id\>:\<fingerprint\>

Exemplo:

Plain Text  
ed25519:replica-a:d6bc149ec2c4737fc9c12df0

### **Persistência da identidade**

Quando a réplica utiliza SQLite, sua identidade é armazenada na tabela:

SQL  
replica\_identity

Ela contém:

Plain Text  
replica\_id  
private\_key  
public\_key  
key\_id

Depois de uma reinicialização, a réplica recupera o mesmo par de chaves. Ela não gera uma identidade diferente a cada execução.

### **Confiança explícita**

Uma réplica só aceita mensagens assinadas por identidades conhecidas:

Python  
registry\_a.trust\_replica(  
replica\_id="replica-b",  
public\_key=registry\_b.identity.public\_key\_bytes,  
)

Sem esse registro de confiança, o evento é rejeitado.

Isso substitui a chave HMAC compartilhada para eventos organizacionais. O restante do P0 continua compatível com o mecanismo de laboratório anterior.

---

## **2\. Envelopes NCAP assinados por réplica**

Eventos organizacionais agora utilizam:

JSON  
{  
"auth": {  
"algorithm": "Ed25519",  
"replica\_id": "replica-a",  
"key\_id": "ed25519:replica-a:fingerprint",  
"signature": "assinatura em Base64"  
}  
}

A assinatura cobre o envelope canônico inteiro, exceto o próprio campo `auth`.

Qualquer alteração em:

* evento;  
* payload;  
* relógio lógico;  
* origem;  
* destino;  
* organismo;  
* identificador da mensagem;

invalida a assinatura.

O receptor também verifica se:

Plain Text  
replica\_id declarado  
\=  
identidade associada à chave pública  
\=  
replica\_id contido na assinatura  
---

## **3\. Relógios lógicos de Lamport**

Foi criado:

Plain Text  
ncap\_p0/organization/logical\_clock.py

A implementação usa:

Python  
LamportClock

### **Evento local**

Quando uma réplica cria um evento:

Python  
clock.tick()

O contador é incrementado:

Plain Text  
0 → 1 → 2 → 3

### **Evento recebido**

Quando a réplica recebe um relógio remoto rrr, aplica:

Lnovo=max⁡(Llocal,Lremoto)+1L\_{\\text{novo}} \= \\max(L\_{\\text{local}},L\_{\\text{remoto}})+1Lnovo​=max(Llocal​,Lremoto​)+1

Exemplo:

Plain Text  
relógio local: 4  
relógio remoto: 9  
   
novo relógio: 10

### **Estrutura dos eventos**

`RegistryEvent` agora contém:

Python  
event\_id  
event\_type  
at  
replica\_id  
details  
logical\_clock  
digest  
critical

Exemplo:

JSON  
{  
"event\_id": "event-...",  
"event\_type": "REGION\_DEGRADED",  
"replica\_id": "replica-a",  
"logical\_clock": 7,  
"critical": true,  
"digest": "sha256..."  
}

O digest inclui:

* identificador;  
* tipo;  
* origem;  
* conteúdo;  
* relógio lógico;  
* criticidade.

O relógio lógico estabelece causalidade, não horário físico. O campo `at` continua indicando tempo de parede, mas não é usado sozinho para ordenar eventos concorrentes.

---

## **4\. Eventos críticos**

Os seguintes eventos foram classificados como críticos:

Plain Text  
REGION\_DEGRADED  
REGION\_RECOVERED  
SUBSTITUTION\_CREATED  
SUBSTITUTION\_REVOKED  
REGION\_SPLIT  
REGION\_MERGE

Eventos como observações comuns não exigem confirmação distribuída:

Plain Text  
REGION\_OBSERVED  
REGION\_PUBLISHED  
SNAPSHOT\_MERGED

Isso reduz mensagens e evita utilizar quorum para operações rotineiras.

---

## **5\. Confirmação distribuída**

Foi adicionado um novo tipo NCAP:

Plain Text  
REGISTRY\_CONFIRMATION

O fluxo é:

Plain Text  
Réplica A cria evento crítico  
↓  
Réplica A assina e publica  
↓  
┌───────┴───────┐  
▼ ▼  
Réplica B Réplica C  
valida A valida A  
│ │  
▼ ▼  
confirma B confirma C  
└───────┬───────┘  
▼  
Réplica A verifica assinaturas  
↓  
quorum atingido

### **Conteúdo da confirmação**

JSON  
{  
"message\_type": "REGISTRY\_CONFIRMATION",  
"payload": {  
"organism\_id": "organism-lab",  
"event\_id": "event-...",  
"event\_digest": "sha256...",  
"confirmer\_id": "replica-b",  
"logical\_clock": 11,  
"decision": "CONFIRM"  
}  
}

A confirmação é assinada pela identidade da réplica confirmadora.

---

## **6\. Quorum de identidades distintas**

A configuração é definida por réplica:

Python  
registry \= OrganismRegistryReplica(  
replica\_id="replica-a",  
organism\_id="organism-lab",  
confirmation\_quorum=3,  
)

A réplica autora conta como primeiro participante.

Com quorum igual a três:

Plain Text  
replica-a → autoria  
replica-b → confirmação  
replica-c → confirmação

Estado intermediário:

JSON  
{  
"count": 2,  
"quorum": 3,  
"confirmed": false  
}

Depois da terceira identidade:

JSON  
{  
"count": 3,  
"quorum": 3,  
"confirmed": true  
}

Consulta:

Python  
status \= registry.confirmation\_status(  
event\_id  
)  
---

## **7\. Proteções implementadas**

A confirmação somente é aceita quando:

1. a assinatura Ed25519 é válida;  
2. a chave pública é confiável;  
3. o organismo é o correto;  
4. a identidade assinante coincide com `confirmer_id`;  
5. o evento existe;  
6. o evento é crítico;  
7. o `event_id` coincide;  
8. o digest coincide;  
9. a réplica ainda não confirmou o evento;  
10. a validade temporal do envelope está ativa.

São rejeitados:

Plain Text  
confirmação duplicada;  
confirmação adulterada;  
confirmação de réplica desconhecida;  
confirmação para evento inexistente;  
confirmação para digest diferente;  
confirmação para evento não crítico;  
assinatura feita por identidade diferente da declarada.  
---

## **8\. Persistência das confirmações**

Foi criada a tabela:

SQL  
event\_confirmations

Estrutura:

SQL  
event\_id  
confirmer\_id  
logical\_clock  
envelope\_json

A chave primária composta é:

Plain Text  
(event\_id, confirmer\_id)

Isso impede que a mesma réplica conte duas vezes para o mesmo evento, inclusive após reinicialização.

As confirmações restauradas também atualizam o relógio lógico local, evitando que a réplica retorne a um contador inferior ao já persistido.

---

## **9\. Novas APIs**

### **Registrar confiança**

Python  
registry\_a.trust\_replica(  
"replica-b",  
registry\_b.identity.public\_key\_bytes,  
)

### **Receber evento assinado**

Python  
event \= registry\_b.ingest\_event\_envelope(  
event\_envelope,  
now=current\_time,  
)

### **Criar confirmação**

Python  
confirmation \= registry\_b.create\_confirmation(  
event,  
destination="replica-a",  
now=current\_time,  
)

### **Receber confirmação**

Python  
quorum\_reached \= registry\_a.ingest\_confirmation(  
confirmation,  
now=current\_time,  
)

### **Consultar estado**

Python  
status \= registry\_a.confirmation\_status(  
event.event\_id  
)  
---

## **10\. Arquivos acrescentados**

Plain Text  
ncap\_p0/organization/  
├── identity.py  
├── logical\_clock.py  
├── event\_envelope.py  
├── organism.py  
└── persistence.py  
   
tests/  
└── test\_distributed\_confirmation.py  
   
experiments/  
└── distributed\_confirmation.py  
   
docs/  
└── IDENTIDADE\_RELOGIOS\_CONFIRMACAO.md

Também foram atualizados:

Plain Text  
ncap\_p0/protocol.py  
ncap\_p0/organization/\_\_init\_\_.py  
pyproject.toml  
README.md

A dependência criptográfica foi declarada:

TOML  
dependencies \= \[  
"cryptography\>=41"  
\]  
---

## **11\. Demonstração**

Execute:

Shell  
python \-m experiments.distributed\_confirmation

A demonstração:

1. cria três réplicas;  
2. gera três identidades Ed25519;  
3. registra confiança mútua;  
4. cria um evento crítico;  
5. publica o evento;  
6. avança os relógios remotos;  
7. recebe confirmações de B e C;  
8. verifica assinaturas;  
9. atinge quorum de três identidades.

O arquivo de resultado mostra:

* fingerprints diferentes;  
* relógios lógicos;  
* identificador do evento;  
* participantes do quorum;  
* estado final confirmado.

---

## **12\. Testes criados**

Foram adicionados dez testes específicos:

Plain Text  
test\_each\_replica\_has\_distinct\_identity\_and\_fingerprint  
test\_persistent\_identity\_survives\_restart  
test\_untrusted\_replica\_event\_is\_rejected  
test\_lamport\_clock\_advances\_on\_local\_and\_remote\_events  
test\_received\_event\_advances\_clock\_beyond\_remote\_stamp  
test\_quorum\_requires\_distinct\_confirmers  
test\_duplicate\_confirmation\_does\_not\_count\_twice  
test\_tampered\_confirmation\_is\_rejected  
test\_confirmation\_for\_wrong\_event\_is\_rejected  
test\_non\_critical\_event\_cannot\_request\_confirmation

Resultado da suíte completa:

Plain Text  
Ran 41 tests in 0.556s  
   
OK

## **Integridade do pacote**

Plain Text  
SHA-256:  
cae2468949dd44e8f8bf4fd80ec597a7360c5e401f5d0e9576695a100e7c4dab

## **Limite atual**

A confirmação distribuída demonstra que identidades independentes reconheceram o mesmo evento e seu conteúdo. Ela ainda não constitui consenso bizantino nem prova que a decisão científica ou operacional é correta.

Para o próximo protótipo, a evolução mais consistente é implementar:

* política versionada de membros;  
* rotação e revogação de chaves;  
* quorum configurável por tipo de evento;  
* estados `PENDING`, `CONFIRMED`, `REJECTED` e `EXPIRED`;  
* confirmação antes da efetivação de divisões, fusões e substituições;  
* testes com partição durante a votação e mudança de membros.

