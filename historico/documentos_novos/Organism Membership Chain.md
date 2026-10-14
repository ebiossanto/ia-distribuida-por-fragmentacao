A ideia é pertinente e pode dar ao “organismo cibernético” uma noção verificável de unidade, identidade e continuidade. A integração correta, porém, não é colocar uma blockchain completa em cada célula, mas criar uma **cadeia permissionada de configurações e pertencimento**, derivada do consenso já existente.

## **Artefatos**

* Especificação NCAP P2.3  
* Pacote de design P2.3  
* Manifesto da integração

## **Decisão arquitetural**

A proposta foi formalizada como:

# **Organism Membership Chain**

Essa cadeia representa a identidade histórica do organismo:

Plain Text  
Genesis do organismo  
↓  
Configuração 1  
↓  
Configuração 2  
↓  
Configuração 3

Cada configuração compromete criptograficamente:

* quais células pertencem ao organismo;  
* as chaves públicas das células;  
* a política de governança;  
* a configuração anterior;  
* o certificado do quorum que autorizou a mudança;  
* os eventos constitutivos associados.

O ponto essencial é:

> A cadeia registra o resultado do consenso conjunto já executado pelo NCAP. Ela não introduz um segundo protocolo de consenso.

---

## **Como o organismo reconhece uma célula**

Uma célula passa a ser reconhecida quando apresenta uma credencial verificável:

Plain Text  
CellMembershipCredential

Essa credencial contém:

Plain Text  
organism\_id  
configuration\_version  
block\_height  
block\_digest  
cell\_record  
Merkle proof

A propriedade de reconhecimento fica definida como:

Recognized(c,O,T)  ⟺  ValidChain(T)∧ValidCertificate(T)∧VerifyMerkleProof(c,T.membershipRoot)∧Active(c,T.version)∧OwnsKey(c)Recognized(c,O,T) \\iff ValidChain(T) \\land ValidCertificate(T) \\land VerifyMerkleProof(c,T.membershipRoot) \\land Active(c,T.version) \\land OwnsKey(c)Recognized(c,O,T)⟺ValidChain(T)∧ValidCertificate(T)∧VerifyMerkleProof(c,T.membershipRoot)∧Active(c,T.version)∧OwnsKey(c)

Em linguagem simples:

1. a cadeia do organismo é válida;  
2. sua ponta canônica foi autorizada pelo quorum;  
3. a célula aparece no conjunto comprometido pela raiz Merkle;  
4. a célula está ativa na configuração corrente;  
5. a célula prova que controla a chave registrada.

Isso transforma “o organismo conhece suas partes” em uma propriedade técnica verificável.

---

## **Estrutura dos blocos**

Foi especificado o agregado:

Plain Text  
OrganismBlock

Com os campos:

Plain Text  
organism\_id  
height  
previous\_digest  
configuration\_version  
membership\_root  
policy\_digest  
event\_root  
committed\_at  
quorum\_certificate  
block\_digest

O bloco é calculado sobre uma representação canônica:

BlockDigesth=H(OrganismId∥Height∥PreviousDigest∥ConfigurationVersion∥MembershipRoot∥PolicyDigest∥EventRoot∥CommittedAt)BlockDigest\_h \= H( OrganismId \\parallel Height \\parallel PreviousDigest \\parallel ConfigurationVersion \\parallel MembershipRoot \\parallel PolicyDigest \\parallel EventRoot \\parallel CommittedAt )BlockDigesth​=H(OrganismId∥Height∥PreviousDigest∥ConfigurationVersion∥MembershipRoot∥PolicyDigest∥EventRoot∥CommittedAt)

Uma alteração histórica em qualquer configuração modifica seu digest e rompe a continuidade da cadeia.

---

## **Raiz Merkle das células**

As células da configuração são ordenadas por `cell_id`.

Cada folha representa:

JSON  
{  
"cell\_id": "cell-17",  
"public\_key": "...",  
"key\_id": "key-4",  
"region\_id": "region-south",  
"joined\_version": 8,  
"status": "ACTIVE"  
}

A raiz Merkle compromete o conjunto completo:

Plain Text  
membership\_root

Uma célula não precisa carregar toda a lista de membros. Ela carrega apenas:

Plain Text  
seu registro  
\+  
caminho Merkle  
\+  
raiz da configuração  
\+  
cabeçalho certificado

O custo da prova cresce aproximadamente como:

O(log⁡n)O(\\log n)O(logn)

Assim, milhões de células ainda podem usar provas compactas.

---

## **Integração com o consenso conjunto**

O ponto de integração correto é depois de:

Python  
joint.action.state \== "CONFIRMED"

Fluxo:

Plain Text  
proposta de reconfiguração  
↓  
votos OLD  
↓  
votos NEW  
↓  
quoruns satisfeitos  
↓  
estado CONFIRMED  
↓  
política persistida  
↓  
OrganismBlock criado  
↓  
nova ponta canônica

Regra obrigatória:

Plain Text  
PENDING não produz bloco  
CONFIRMED pode produzir bloco

Isso impede que uma proposta ainda não aprovada obtenha aparência de legitimidade por estar registrada na cadeia.

---

## **Certificado de quorum**

Os votos assinados que já existem no projeto formam o:

Plain Text  
QuorumCertificate

Ele deve preservar:

Plain Text  
action\_id  
old\_policy\_digest  
new\_policy\_digest  
configuration\_version  
signer\_id  
key\_id  
electorate  
signature

Para uma reconfiguração conjunta:

ValidCertificate=QuorumOLD∧QuorumNEW∧AllSignaturesValidValidCertificate \= QuorumOLD \\land QuorumNEW \\land AllSignaturesValidValidCertificate=QuorumOLD∧QuorumNEW∧AllSignaturesValid

O certificado permite que uma célula ou réplica verifique que a configuração não foi criada unilateralmente.

---

## **Persistência definida**

A especificação propõe três tabelas principais.

### **Blocos**

SQL  
organism\_blocks

Responsável por:

Plain Text  
organism\_id  
height  
block\_digest  
previous\_digest  
configuration\_version  
membership\_root  
policy\_digest  
event\_root  
committed\_at  
block\_json

### **Registros de pertencimento**

SQL  
organism\_membership\_records

Responsável por:

Plain Text  
organism\_id  
configuration\_version  
cell\_id  
record\_json

### **Conflitos**

SQL  
organism\_chain\_conflicts

Responsável por registrar:

Plain Text  
mesmo organismo;  
mesma altura;  
digest local diferente;  
digest remoto diferente;  
momento de detecção.  
---

## **Tratamento de forks**

A regra de “cadeia mais longa” não é apropriada para o NCAP.

A canonicalidade deve ser determinada por:

Plain Text  
continuidade válida  
\+  
política válida  
\+  
certificado de quorum válido  
\+  
versão esperada

Se forem recebidos:

Plain Text  
height \= 12  
digest \= A

e:

Plain Text  
height \= 12  
digest \= B

isso não inicia uma competição de comprimento. O evento deve produzir:

Plain Text  
CHAIN\_EQUIVOCATION\_EVIDENCE

A réplica entra em estado de segurança degradado ou crítico até que o conflito seja resolvido pelos certificados e pelas políticas aplicáveis.

---

## **Revogação e remoção**

Uma prova Merkle antiga continua demonstrando que a célula pertenceu a uma configuração histórica. Isso não significa que ela ainda pertence ao organismo atual.

Portanto, o reconhecimento operacional exige correspondência com a ponta corrente:

Plain Text  
credential.block\_digest \== canonical\_tip.block\_digest

Quando uma célula é removida:

Plain Text  
configuração 8: cell-17 ACTIVE  
configuração 9: cell-17 ausente ou REVOKED

Sua credencial anterior continua válida como evidência histórica, mas deixa de ser aceita para participação corrente.

---

## **Anti-entropia da cadeia**

O resumo anti-entropia deve ser ampliado com:

JSON  
{  
"organism\_chain": {  
"height": 42,  
"block\_digest": "...",  
"previous\_digest": "...",  
"membership\_root": "...",  
"policy\_digest": "...",  
"certificate\_digest": "..."  
}  
}

Comparações possíveis:

### **Réplicas sincronizadas**

Plain Text  
height igual  
block\_digest igual

### **Réplica atrasada**

Plain Text  
height remoto \> height local

A réplica solicita os cabeçalhos ou blocos faltantes.

### **Fork**

Plain Text  
height igual  
block\_digest diferente

A réplica registra conflito antes de importar qualquer estado.

---

## **Métricas previstas**

A integração acrescenta as seguintes métricas:

Plain Text  
ncap\_organism\_chain\_height  
ncap\_organism\_chain\_blocks\_total  
ncap\_organism\_chain\_conflicts\_total  
ncap\_organism\_membership\_proofs\_issued\_total  
ncap\_organism\_membership\_proofs\_verified\_total  
ncap\_organism\_membership\_proofs\_rejected\_total  
ncap\_organism\_certificate\_verification\_failures\_total

O estado `CRITICAL` pode ser acionado por:

Plain Text  
fork certificado;  
quebra de continuidade;  
digest inválido;  
certificado insuficiente;  
duas configurações confirmadas na mesma altura;  
falha de persistência da ponta canônica.  
   
---

## **O que não será incorporado**

A proposta não utiliza:

* mineração;  
* prova de trabalho;  
* criptomoeda;  
* tokens;  
* taxas;  
* contratos inteligentes genéricos;  
* mempool global;  
* consenso permissionless;  
* regra de cadeia mais longa.

Esses elementos não contribuem para o reconhecimento das células e apenas aumentariam a complexidade.

---

## **Estado da integração**

A arquitetura foi incorporada ao plano técnico como **NCAP P2.3**, dividida em cinco etapas:

Plain Text  
P2.3a  
Merkle root, provas e CellMembershipCredential  
   
P2.3b  
Persistência da cadeia de configurações  
   
P2.3c  
Certificado derivado dos votos OLD e NEW  
   
P2.3d  
Anti-entropia de cabeçalhos e detecção de forks  
   
P2.3e  
Formalização dos invariantes de reconhecimento

O pacote entregue nesta etapa contém a especificação de integração. Por segurança, ele não foi apresentado como uma versão executável completa, pois a integração final exige testar o novo módulo diretamente contra as classes concretas de reconfiguração e os envelopes assinados do pacote corrente.

## **Parecer final**

A ideia deve continuar no projeto.

Ela oferece uma definição rigorosa de unidade:

> O organismo tem unidade quando suas réplicas convergem para uma mesma cadeia certificada de configuração.

E uma definição rigorosa de autorreconhecimento:

> O organismo reconhece uma célula quando ela apresenta uma prova de pertencimento à configuração canônica, demonstra posse da chave registrada e não foi removida ou revogada por uma configuração posterior.

A abordagem é pertinente, tecnicamente viável e coerente com o trabalho já construído. O principal cuidado é preservar a distinção entre **consenso** e **registro**: o consenso conjunto decide; a Organism Membership Chain autentica, preserva e torna verificável essa decisão.

## **\==================================================**

mplementei a definição técnica da **P2.3a** e formalizei o esquema de persistência necessário para a futura cadeia de pertencimento. A etapa foi mantida deliberadamente independente do consenso: ela cria provas de pertencimento e reconhecimento, mas não permite que uma prova altere a composição do organismo.

## **Entregáveis**

* Especificação P2.3a e esquema da cadeia  
* Pacote de design P2.3  
* Manifesto da implementação

## **Escopo da P2.3a**

A etapa define quatro componentes:

Plain Text  
CellMembershipRecord  
MembershipSnapshot  
MerkleMembershipProof  
CellMembershipCredential

O objetivo é permitir a seguinte operação:

Plain Text  
célula apresenta credencial  
↓  
organismo identifica a configuração canônica  
↓  
verifica a raiz Merkle  
↓  
verifica a prova de inclusão  
↓  
confere chave, estado e versão  
↓  
RECOGNIZED ou REJECTED

A propriedade central é:

Recognized(c,O,T)  ⟺  CredentialTargets(c,T)∧VerifyMerkleProof(c,T.membershipRoot)∧Active(c,T.version)∧OwnsKey(c)Recognized(c,O,T) \\iff CredentialTargets(c,T) \\land VerifyMerkleProof(c,T.membershipRoot) \\land Active(c,T.version) \\land OwnsKey(c)Recognized(c,O,T)⟺CredentialTargets(c,T)∧VerifyMerkleProof(c,T.membershipRoot)∧Active(c,T.version)∧OwnsKey(c)

A validação do certificado de quorum será aprofundada na P2.3c. Nesta etapa, o modelo já reserva e referencia o certificado que autorizou a configuração.

---

# **1\. Registro canônico da célula**

Cada folha da árvore representa um registro normalizado:

JSON  
{  
"organism\_id": "organism-01",  
"cell\_id": "cell-17",  
"public\_key": "base64-or-hex",  
"key\_id": "key-04",  
"region\_id": "region-south",  
"joined\_version": 8,  
"generation": 2,  
"status": "ACTIVE",  
"capability\_digest": "sha256:...",  
"metadata\_digest": "sha256:..."  
}  
\`\`

O conteúdo da folha deve ser serializado canonicamente antes do hash:

LeafHash=H(0x00∥CanonicalJSON(CellRecord))LeafHash \= H(0x00 \\parallel CanonicalJSON(CellRecord))LeafHash=H(0x00∥CanonicalJSON(CellRecord))

A separação de domínio `0x00` impede que uma folha seja confundida com um nó interno.

Para um nó interno:

ParentHash=H(0x01∥LeftHash∥RightHash)ParentHash \= H(0x01 \\parallel LeftHash \\parallel RightHash)ParentHash=H(0x01∥LeftHash∥RightHash)

Para uma árvore vazia:

EmptyRoot=H(0x02∥"empty-membership")EmptyRoot \= H(0x02 \\parallel \\text{"empty-membership"})EmptyRoot=H(0x02∥"empty-membership")

---

# **2\. Ordenação determinística**

Antes da construção da árvore, os registros são ordenados por:

Plain Text  
organism\_id  
cell\_id  
key\_id  
generation

Não se deve depender:

* da ordem de inserção no banco;  
* da ordem de chegada pela rede;  
* da ordem de um dicionário;  
* da ordem de votação;  
* do relógio local.

Duas réplicas honestas com o mesmo conjunto de registros devem produzir a mesma raiz:

SameMembers(r1,r2)⇒MembershipRoot(r1)=MembershipRoot(r2)SameMembers(r\_1,r\_2) \\Rightarrow MembershipRoot(r\_1)=MembershipRoot(r\_2)SameMembers(r1​,r2​)⇒MembershipRoot(r1​)=MembershipRoot(r2​)

---

# **3\. Prova de pertencimento**

A prova contém:

JSON  
{  
"proof\_version": 1,  
"organism\_id": "organism-01",  
"configuration\_version": 42,  
"cell\_record": {},  
"leaf\_index": 17,  
"tree\_size": 128,  
"path": \[  
{  
"side": "LEFT",  
"hash": "..."  
},  
{  
"side": "RIGHT",  
"hash": "..."  
}  
\],  
"membership\_root": "..."  
}

A verificação começa no hash da folha e percorre o caminho:

Python  
current \= leaf\_hash(cell\_record)  
   
for node in path:  
if node.side \== "LEFT":  
current \= parent(node.hash, current)  
else:  
current \= parent(current, node.hash)  
   
valid \= current \== membership\_root

Além da igualdade da raiz, devem ser verificados:

Plain Text  
proof\_version suportada;  
organism\_id correto;  
configuration\_version correta;  
tree\_size positivo;  
leaf\_index dentro do intervalo;  
hashes com tamanho correto;  
side em LEFT ou RIGHT;  
cell\_id esperado;  
key\_id esperado;  
status ACTIVE.  
---

# **4\. Credencial da célula**

A credencial portátil foi definida como:

JSON  
{  
"credential\_version": 1,  
"organism\_id": "organism-01",  
"cell\_id": "cell-17",  
"configuration\_version": 42,  
"block\_height": 41,  
"block\_digest": "...",  
"membership\_root": "...",  
"membership\_proof": {},  
"issued\_at": "2026-10-14T21:30:00Z",  
"expires\_at": "2026-10-14T21:35:00Z"  
}

O organismo aceita a credencial somente quando:

Plain Text  
credential.organism\_id \== canonical\_tip.organism\_id  
credential.block\_digest \== canonical\_tip.block\_digest  
credential.configuration\_version \== canonical\_tip.configuration\_version  
credential.membership\_root \== canonical\_tip.membership\_root  
credential.cell\_id \== proof.cell\_record.cell\_id  
proof válida  
registro ACTIVE  
chave esperada coincide  
credencial não expirou  
\`\`

A correspondência com a ponta canônica é essencial. Sem ela, uma célula removida poderia reutilizar uma prova histórica válida.

---

# **5\. Resultado do reconhecimento**

Em vez de retornar apenas `true` ou `false`, recomendo um resultado estruturado:

JSON  
{  
"recognized": false,  
"reason": "STALE\_CONFIGURATION",  
"organism\_id": "organism-01",  
"cell\_id": "cell-17",  
"credential\_version": 41,  
"canonical\_version": 42,  
"checked\_at": "2026-10-14T21:35:00Z"  
}

Códigos previstos:

Plain Text  
RECOGNIZED  
UNKNOWN\_ORGANISM  
UNKNOWN\_CELL  
INVALID\_PROOF  
ROOT\_MISMATCH  
STALE\_CONFIGURATION  
FUTURE\_CONFIGURATION  
BLOCK\_MISMATCH  
KEY\_MISMATCH  
KEY\_REVOKED  
CELL\_SUSPENDED  
CELL\_REMOVED  
CREDENTIAL\_EXPIRED  
UNSUPPORTED\_PROOF\_VERSION  
MALFORMED\_CREDENTIAL  
---

# **6\. Esquema SQL completo**

Abaixo está o esquema recomendado para P2.3a e para a continuidade até P2.3d.

SQL  
PRAGMA foreign\_keys \= ON;  
   
CREATE TABLE IF NOT EXISTS organism\_chains (  
organism\_id TEXT PRIMARY KEY,  
   
genesis\_digest TEXT NOT NULL  
CHECK(length(genesis\_digest) \= 64),  
   
canonical\_height INTEGER NOT NULL DEFAULT \-1  
CHECK(canonical\_height \>= \-1),  
   
canonical\_block\_digest TEXT,  
   
canonical\_configuration\_version INTEGER  
CHECK(  
canonical\_configuration\_version IS NULL  
OR canonical\_configuration\_version \>= 0  
),  
   
status TEXT NOT NULL DEFAULT 'ACTIVE'  
CHECK(status IN (  
'ACTIVE',  
'DEGRADED',  
'FORKED',  
'SUSPENDED',  
'RECOVERING'  
)),  
   
created\_at TEXT NOT NULL,  
updated\_at TEXT NOT NULL,  
   
CHECK(  
(canonical\_height \= \-1 AND canonical\_block\_digest IS NULL)  
OR  
(canonical\_height \>= 0 AND canonical\_block\_digest IS NOT NULL)  
)  
);

## **Blocos do organismo**

SQL  
CREATE TABLE IF NOT EXISTS organism\_blocks (  
organism\_id TEXT NOT NULL,  
   
height INTEGER NOT NULL  
CHECK(height \>= 0),  
   
block\_digest TEXT NOT NULL  
CHECK(length(block\_digest) \= 64),  
   
previous\_digest TEXT NOT NULL  
CHECK(length(previous\_digest) \= 64),  
   
configuration\_version INTEGER NOT NULL  
CHECK(configuration\_version \>= 0),  
   
membership\_root TEXT NOT NULL  
CHECK(length(membership\_root) \= 64),  
   
policy\_digest TEXT NOT NULL  
CHECK(length(policy\_digest) \= 64),  
   
event\_root TEXT NOT NULL  
CHECK(length(event\_root) \= 64),  
   
certificate\_digest TEXT  
CHECK(  
certificate\_digest IS NULL  
OR length(certificate\_digest) \= 64  
),  
   
committed\_at TEXT NOT NULL,  
   
canonical INTEGER NOT NULL DEFAULT 0  
CHECK(canonical IN (0, 1)),  
   
block\_json TEXT NOT NULL,  
   
PRIMARY KEY(organism\_id, height, block\_digest),  
   
UNIQUE(block\_digest),  
   
FOREIGN KEY(organism\_id)  
REFERENCES organism\_chains(organism\_id)  
ON DELETE CASCADE  
);

Permitir mais de um digest na mesma altura é intencional. Isso possibilita persistir evidência de fork, sem sobrescrever um dos blocos.

A unicidade da ponta canônica deve ser protegida por índice parcial:

SQL  
CREATE UNIQUE INDEX IF NOT EXISTS  
idx\_organism\_blocks\_single\_canonical\_height  
ON organism\_blocks(organism\_id, height)  
WHERE canonical \= 1;

Índices adicionais:

SQL  
CREATE INDEX IF NOT EXISTS  
idx\_organism\_blocks\_digest  
ON organism\_blocks(block\_digest);  
   
CREATE INDEX IF NOT EXISTS  
idx\_organism\_blocks\_previous  
ON organism\_blocks(organism\_id, previous\_digest);  
   
CREATE INDEX IF NOT EXISTS  
idx\_organism\_blocks\_configuration  
ON organism\_blocks(organism\_id, configuration\_version);  
---

## **Configurações de pertencimento**

SQL  
CREATE TABLE IF NOT EXISTS organism\_membership\_snapshots (  
organism\_id TEXT NOT NULL,  
   
configuration\_version INTEGER NOT NULL  
CHECK(configuration\_version \>= 0),  
   
block\_digest TEXT NOT NULL  
CHECK(length(block\_digest) \= 64),  
   
membership\_root TEXT NOT NULL  
CHECK(length(membership\_root) \= 64),  
   
member\_count INTEGER NOT NULL  
CHECK(member\_count \>= 0),  
   
tree\_height INTEGER NOT NULL  
CHECK(tree\_height \>= 0),  
   
hash\_algorithm TEXT NOT NULL DEFAULT 'SHA-256'  
CHECK(hash\_algorithm IN ('SHA-256')),  
   
canonicalization\_version INTEGER NOT NULL DEFAULT 1  
CHECK(canonicalization\_version \>= 1),  
   
created\_at TEXT NOT NULL,  
   
PRIMARY KEY(organism\_id, configuration\_version),  
   
UNIQUE(organism\_id, membership\_root),  
   
FOREIGN KEY(block\_digest)  
REFERENCES organism\_blocks(block\_digest)  
ON DELETE RESTRICT,  
   
FOREIGN KEY(organism\_id)  
REFERENCES organism\_chains(organism\_id)  
ON DELETE CASCADE  
);  
---

## **Registros das células**

SQL  
CREATE TABLE IF NOT EXISTS organism\_membership\_records (  
organism\_id TEXT NOT NULL,  
   
configuration\_version INTEGER NOT NULL,  
   
cell\_id TEXT NOT NULL,  
   
leaf\_index INTEGER NOT NULL  
CHECK(leaf\_index \>= 0),  
   
leaf\_hash TEXT NOT NULL  
CHECK(length(leaf\_hash) \= 64),  
   
public\_key BLOB NOT NULL,  
   
key\_id TEXT NOT NULL,  
   
region\_id TEXT NOT NULL,  
   
joined\_version INTEGER NOT NULL  
CHECK(joined\_version \>= 0),  
   
generation INTEGER NOT NULL DEFAULT 1  
CHECK(generation \>= 1),  
   
status TEXT NOT NULL  
CHECK(status IN (  
'ACTIVE',  
'SUSPENDED',  
'REVOKED',  
'REMOVED'  
)),  
   
capability\_digest TEXT,  
   
metadata\_digest TEXT,  
   
record\_json TEXT NOT NULL,  
   
PRIMARY KEY(  
organism\_id,  
configuration\_version,  
cell\_id  
),  
   
UNIQUE(  
organism\_id,  
configuration\_version,  
leaf\_index  
),  
   
UNIQUE(  
organism\_id,  
configuration\_version,  
leaf\_hash  
),  
   
FOREIGN KEY(  
organism\_id,  
configuration\_version  
)  
REFERENCES organism\_membership\_snapshots(  
organism\_id,  
configuration\_version  
)  
ON DELETE CASCADE  
);

Índices:

SQL  
CREATE INDEX IF NOT EXISTS  
idx\_membership\_records\_cell  
ON organism\_membership\_records(organism\_id, cell\_id);  
   
CREATE INDEX IF NOT EXISTS  
idx\_membership\_records\_key  
ON organism\_membership\_records(organism\_id, key\_id);  
   
CREATE INDEX IF NOT EXISTS  
idx\_membership\_records\_region  
ON organism\_membership\_records(  
organism\_id,  
configuration\_version,  
region\_id  
);  
   
CREATE INDEX IF NOT EXISTS  
idx\_membership\_records\_status  
ON organism\_membership\_records(  
organism\_id,  
configuration\_version,  
status  
);  
---

## **Nós da árvore Merkle**

Guardar os nós internos é opcional, mas permite emitir provas sem reconstruir a árvore completa.

SQL  
CREATE TABLE IF NOT EXISTS organism\_membership\_merkle\_nodes (  
organism\_id TEXT NOT NULL,  
   
configuration\_version INTEGER NOT NULL,  
   
tree\_level INTEGER NOT NULL  
CHECK(tree\_level \>= 0),  
   
node\_index INTEGER NOT NULL  
CHECK(node\_index \>= 0),  
   
node\_hash TEXT NOT NULL  
CHECK(length(node\_hash) \= 64),  
   
left\_hash TEXT,  
   
right\_hash TEXT,  
   
PRIMARY KEY(  
organism\_id,  
configuration\_version,  
tree\_level,  
node\_index  
),  
   
FOREIGN KEY(  
organism\_id,  
configuration\_version  
)  
REFERENCES organism\_membership\_snapshots(  
organism\_id,  
configuration\_version  
)  
ON DELETE CASCADE  
);

Índice por hash:

SQL  
CREATE INDEX IF NOT EXISTS  
idx\_merkle\_nodes\_hash  
ON organism\_membership\_merkle\_nodes(  
organism\_id,  
configuration\_version,  
node\_hash  
);  
---

## **Credenciais emitidas**

SQL  
CREATE TABLE IF NOT EXISTS organism\_membership\_credentials (  
credential\_id TEXT PRIMARY KEY,  
   
organism\_id TEXT NOT NULL,  
   
cell\_id TEXT NOT NULL,  
   
configuration\_version INTEGER NOT NULL,  
   
block\_digest TEXT NOT NULL  
CHECK(length(block\_digest) \= 64),  
   
membership\_root TEXT NOT NULL  
CHECK(length(membership\_root) \= 64),  
   
proof\_version INTEGER NOT NULL DEFAULT 1  
CHECK(proof\_version \>= 1),  
   
proof\_json TEXT NOT NULL,  
   
issued\_at TEXT NOT NULL,  
expires\_at TEXT NOT NULL,  
   
revoked\_at TEXT,  
revocation\_reason TEXT,  
   
credential\_digest TEXT NOT NULL UNIQUE  
CHECK(length(credential\_digest) \= 64),  
   
FOREIGN KEY(  
organism\_id,  
configuration\_version,  
cell\_id  
)  
REFERENCES organism\_membership\_records(  
organism\_id,  
configuration\_version,  
cell\_id  
)  
ON DELETE RESTRICT,  
   
FOREIGN KEY(block\_digest)  
REFERENCES organism\_blocks(block\_digest)  
ON DELETE RESTRICT  
);

Índices:

SQL  
CREATE INDEX IF NOT EXISTS  
idx\_membership\_credentials\_cell  
ON organism\_membership\_credentials(  
organism\_id,  
cell\_id,  
expires\_at  
);  
   
CREATE INDEX IF NOT EXISTS  
idx\_membership\_credentials\_version  
ON organism\_membership\_credentials(  
organism\_id,  
configuration\_version  
);  
---

## **Certificados de quorum**

Mesmo sendo aprofundados na P2.3c, o esquema precisa reservá-los desde agora.

SQL  
CREATE TABLE IF NOT EXISTS organism\_block\_certificates (  
certificate\_id TEXT PRIMARY KEY,  
   
organism\_id TEXT NOT NULL,  
   
block\_digest TEXT NOT NULL,  
   
action\_id TEXT NOT NULL,  
   
old\_policy\_digest TEXT NOT NULL  
CHECK(length(old\_policy\_digest) \= 64),  
   
new\_policy\_digest TEXT NOT NULL  
CHECK(length(new\_policy\_digest) \= 64),  
   
old\_quorum\_required INTEGER NOT NULL  
CHECK(old\_quorum\_required \>= 1),  
   
new\_quorum\_required INTEGER NOT NULL  
CHECK(new\_quorum\_required \>= 1),  
   
old\_quorum\_observed INTEGER NOT NULL  
CHECK(old\_quorum\_observed \>= 0),  
   
new\_quorum\_observed INTEGER NOT NULL  
CHECK(new\_quorum\_observed \>= 0),  
   
certificate\_digest TEXT NOT NULL UNIQUE  
CHECK(length(certificate\_digest) \= 64),  
   
certificate\_json TEXT NOT NULL,  
   
created\_at TEXT NOT NULL,  
   
FOREIGN KEY(block\_digest)  
REFERENCES organism\_blocks(block\_digest)  
ON DELETE CASCADE  
);

Assinaturas individuais:

SQL  
CREATE TABLE IF NOT EXISTS organism\_block\_certificate\_signatures (  
certificate\_id TEXT NOT NULL,  
   
signer\_id TEXT NOT NULL,  
   
key\_id TEXT NOT NULL,  
   
electorate TEXT NOT NULL  
CHECK(electorate IN ('OLD', 'NEW')),  
   
message\_id TEXT NOT NULL,  
   
signature BLOB NOT NULL,  
   
signed\_digest TEXT NOT NULL  
CHECK(length(signed\_digest) \= 64),  
   
PRIMARY KEY(  
certificate\_id,  
signer\_id,  
electorate  
),  
   
UNIQUE(message\_id),  
   
FOREIGN KEY(certificate\_id)  
REFERENCES organism\_block\_certificates(certificate\_id)  
ON DELETE CASCADE  
);  
---

## **Conflitos e forks**

SQL  
CREATE TABLE IF NOT EXISTS organism\_chain\_conflicts (  
conflict\_id TEXT PRIMARY KEY,  
   
organism\_id TEXT NOT NULL,  
   
height INTEGER NOT NULL  
CHECK(height \>= 0),  
   
local\_digest TEXT NOT NULL  
CHECK(length(local\_digest) \= 64),  
   
remote\_digest TEXT NOT NULL  
CHECK(length(remote\_digest) \= 64),  
   
local\_certificate\_digest TEXT,  
remote\_certificate\_digest TEXT,  
   
state TEXT NOT NULL DEFAULT 'OPEN'  
CHECK(state IN (  
'OPEN',  
'INVESTIGATING',  
'RESOLVED\_LOCAL',  
'RESOLVED\_REMOTE',  
'INVALID\_BOTH'  
)),  
   
detected\_at TEXT NOT NULL,  
resolved\_at TEXT,  
   
resolution\_json TEXT,  
   
CHECK(local\_digest \<\> remote\_digest),  
   
FOREIGN KEY(organism\_id)  
REFERENCES organism\_chains(organism\_id)  
ON DELETE CASCADE  
);

Índice:

SQL  
CREATE INDEX IF NOT EXISTS  
idx\_chain\_conflicts\_open  
ON organism\_chain\_conflicts(organism\_id, height, state);  
---

## **Métricas persistentes**

SQL  
CREATE TABLE IF NOT EXISTS organism\_chain\_metrics (  
metric\_name TEXT PRIMARY KEY,  
metric\_value INTEGER NOT NULL DEFAULT 0  
CHECK(metric\_value \>= 0),  
updated\_at TEXT NOT NULL  
);

Eventos de reconhecimento:

SQL  
CREATE TABLE IF NOT EXISTS organism\_recognition\_audit (  
audit\_id TEXT PRIMARY KEY,  
   
organism\_id TEXT NOT NULL,  
cell\_id TEXT,  
credential\_id TEXT,  
   
result TEXT NOT NULL  
CHECK(result IN (  
'RECOGNIZED',  
'REJECTED'  
)),  
   
reason TEXT NOT NULL,  
   
canonical\_height INTEGER,  
canonical\_configuration\_version INTEGER,  
   
observed\_block\_digest TEXT,  
observed\_membership\_root TEXT,  
   
checked\_at TEXT NOT NULL,  
   
FOREIGN KEY(organism\_id)  
REFERENCES organism\_chains(organism\_id)  
ON DELETE CASCADE  
);

Esse log deve ter retenção limitada, pois tentativas de reconhecimento podem ser numerosas.

---

# **7\. Operações transacionais**

## **Criar snapshot de pertencimento**

A operação deve gravar atomicamente:

Plain Text  
membership snapshot;  
registros das células;  
folhas;  
nós internos;  
raiz;  
métricas.

Se qualquer inserção falhar:

Plain Text  
ROLLBACK

Nenhuma raiz parcial pode tornar-se visível.

## **Emitir credencial**

Em uma única transação:

1. ler a ponta canônica;  
2. verificar que a célula está ativa;  
3. recuperar os nós da prova;  
4. construir a credencial;  
5. calcular `credential_digest`;  
6. persistir a credencial;  
7. incrementar a métrica de emissão.

## **Atualizar ponta canônica**

Em uma única transação:

1. validar continuidade;  
2. validar bloco;  
3. validar certificado;  
4. marcar a ponta anterior como não canônica;  
5. marcar o novo bloco como canônico;  
6. atualizar `organism_chains`;  
7. registrar métricas.

---

# **8\. Invariantes SQL e de aplicação**

O banco protege parte dos invariantes, mas alguns exigem código de domínio.

## **Garantidos pelo SQL**

Plain Text  
um leaf\_index por célula e configuração;  
um cell\_id por configuração;  
digests com tamanho esperado;  
status pertencentes ao domínio;  
credenciais referenciando células existentes;  
assinatura única por eleitorado e signatário;  
conflito com digests necessariamente diferentes.

## **Garantidos pela aplicação**

Plain Text  
membership\_root corresponde aos registros;  
leaf\_hash corresponde ao record\_json;  
block\_digest corresponde ao corpo canônico;  
previous\_digest aponta para o bloco anterior;  
certificado satisfaz OLD e NEW;  
credencial corresponde à ponta corrente;  
public\_key coincide com a chave apresentada;  
não existe revogação posterior;  
canonicalização foi executada corretamente.  
---

# **9\. Critérios de aceitação da P2.3a**

A implementação deve passar pelos seguintes casos:

Plain Text  
célula ativa produz prova válida;  
célula inexistente não produz prova;  
registro adulterado invalida a prova;  
hash intermediário adulterado invalida a prova;  
lado LEFT/RIGHT adulterado invalida a prova;  
raiz de outra configuração é rejeitada;  
credencial antiga é rejeitada contra uma ponta nova;  
chave diferente é rejeitada;  
célula SUSPENDED é rejeitada;  
célula REVOKED é rejeitada;  
célula REMOVED é rejeitada;  
reinício preserva snapshots e credenciais;  
duas réplicas com os mesmos registros produzem a mesma raiz.

## **Estado alcançado**

A P2.3a está agora definida como uma camada própria entre identidade e cadeia:

Plain Text  
Identidade Ed25519  
↓  
CellMembershipRecord  
↓  
Merkle Membership Snapshot  
↓  
CellMembershipCredential  
↓  
Organism Membership Chain  
↓  
Reconhecimento da célula

A próxima implementação direta deve criar os módulos:

Plain Text  
membership\_merkle.py  
membership\_credentials.py  
organism\_chain\_persistence.py

e integrar a geração do snapshot ao commit confirmado da reconfiguração conjunta.

\===================================================================

