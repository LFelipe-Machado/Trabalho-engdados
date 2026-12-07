# Relatório: Trabalho Prático de Engenharia de Dados

**Disciplina:** Engenharia de Dados (UFS). **Prof.:** André Britto de Carvalho
**Grupo:** Lívio e Ranieri Pereira
**Código:** este repositório (instruções de execução no `README.md`)

---

## Parte 1: CRUD relacional (PostgreSQL no Amazon RDS)

### Tecnologias
- **Linguagem:** Python 3, com o driver **psycopg2**.
- **SGBD:** PostgreSQL no Amazon RDS. O banco `engdados` foi criado com o script `universidade` completo, com todas as tabelas, *domains*, *enums* e dados da disciplina.

### Organização do código
`parte1/crud.py` define uma classe base `TabelaCRUD` com os métodos `inserir`, `listar`, `buscar`, `atualizar` e `remover`. Para cada tabela pedida há uma subclass, que declara nome, colunas e chave primária e acrescenta consultas próprias:

| Classe | Chave | Métodos extras |
|---|---|---|
| `UsuarioCRUD` | `cpf` | `adicionar_email` (usa `array_append` no atributo multivalorado `email VARCHAR[]`) |
| `ProfessorCRUD` | `mat_professor` | `listar_com_nome` (JOIN com `usuario`) |
| `TurmaCRUD` | `id_turma` (sequência `seq_turma`) | `listar_detalhado` (JOIN com `disciplina` e `leciona`) |
| `LecionaCRUD` | (`id_turma`, `mat_professor`) | `trocar_professor` (UPDATE de parte da chave) |

Decisões de implementação:
- **Parâmetros, nunca concatenação:** os valores vão como `%s` e os nomes de tabela e coluna passam por `psycopg2.sql.Identifier`. Isso evita SQL injection.
- **Uma transação por operação:** se o SGBD recusa o comando, o código faz `rollback` e traduz o código do erro (23505 chave duplicada, 23503 FK, 23502 NOT NULL, 22P02 enum/tipo, 22001 tamanho do domínio) numa mensagem legível.
- **`RETURNING *`:** todo INSERT, UPDATE e DELETE devolve a linha afetada. É assim que mostramos o efeito de cada método.

### Ajuste necessário no script: as sequências
O script insere `turma`, `curso` e `vinculo` com ids explícitos (1, 2, 3...), mas não avança as sequências. Por isso o primeiro `INSERT` que usa o valor padrão gerava `id_turma = 1` e falhava por chave duplicada. O arquivo `sql/ajuste_sequencias.sql` executa um `setval` para o maior id + 1 e deve rodar uma vez, depois da carga.

### Efeito de cada método no banco
Saída completa: `saidas/parte1_demo.txt` (gerada por `python parte1/demo.py`). Trechos principais:

**usuario.inserir** seguido de **atualizar** e **adicionar_email**:
```
| cpf         | nome         | email                                                  | telefone                      | login   | senha     |
| 33333333301 | Prof Ranieri | ['ranieri@ufs.br', 'ranieri.pereira@academico.ufs.br'] | ['79999990000', '7932110000'] | ranieri | novaSenha |
```
**professor.atualizar**(P1600, formacao='Doutorado', tipo_jornada_trabalho='DE', salario=7000):
```
| P1600 | 33333333301 | DCOMP | Doutorado | 2024-03-01 | DE | 7000 |
```
**turma.inserir**: o `id_turma` vem da sequência (28). Depois, **leciona.inserir** de dois professores, **trocar_professor** e **listar_detalhado**:
```
| 28 | COMP0311 | Banco de dados | 3 | 2019 | 1 | P1600, P300 |
```
**Restrições garantidas pelo SGBD** (tentativas recusadas):
```
PK duplicada               -> Key (cpf)=(33333333301) already exists.
login UNIQUE               -> Key (login)=(profa) already exists.
nome NOT NULL              -> violação de NOT NULL
enum tipo_jornada '30h'    -> invalid input value for enum tipo_jornada: "30h"
FK departamento 'XXX'      -> Key (departamento)=(XXX) is not present in table "departamento".
domínio matricula (9 car.) -> value too long for type character varying(7)
FK semestre 2030/1         -> Key (ano, semestre)=(2030, 1) is not present in table "semestre".
UNIQUE da turma            -> Key (cod_disc, numero, semestre, ano)=(COMP0311, 3, 1, 2019) already exists.
```
**Remoção e as ações referenciais do script:**
- `usuario.remover(33333333301)`: o professor P1600 continua existindo, com `cpf = NULL` (**ON DELETE SET NULL**).
- `turma.remover(28)`: as linhas de `leciona` dessa turma somem junto (**ON DELETE CASCADE**).

---

## Parte 2: Modelagem e CRUD NoSQL (MongoDB)

### 2.1 Pesquisa: SGBDs NoSQL e suas representações

| Modelo | Como representa os dados | Exemplos | Quando usar |
|---|---|---|---|
| Chave-valor | Um dicionário: a chave aponta para um valor opaco | Redis, Amazon DynamoDB, Riak | Cache, sessões, acesso só pela chave |
| Documento | Documentos JSON/BSON, com aninhamento e arrays, agrupados em coleções | **MongoDB**, Couchbase, CouchDB | Entidades com estrutura variável e consultas por qualquer campo |
| Família de colunas | Linhas com colunas agrupadas em famílias; tabela projetada por consulta | Apache Cassandra, HBase | Escrita massiva e consultas conhecidas de antemão |
| Grafo | Nós e arestas com propriedades | Neo4j, Amazon Neptune | Relacionamentos são o foco (redes, recomendação) |

**SGBD escolhido: MongoDB** (exigido no enunciado). Ele também é o que mais se aproxima do modelo relacional da disciplina, por três motivos:
1. Coleção ≈ tabela e documento ≈ linha.
2. Aceita consultas *ad hoc* e junções com `$lookup`.
3. Oferece os mecanismos que usamos para reproduzir as restrições: validação de esquema (`$jsonSchema`), índices únicos (inclusive parciais) e transações ACID multi-documento.

### 2.2 Métodos de mapeamento relacional → NoSQL
A literatura propõe duas famílias de estratégia:
- **Orientada a consultas:** o modelo físico é desenhado a partir das consultas da aplicação. É a abordagem típica do Cassandra (metodologia de Chebotko et al., 2015).
- **Orientada à estrutura**, para bancos de documentos: cada relacionamento do modelo conceitual é decidido entre **embutir** (*embedding*) e **referenciar** (*referencing*). A recomendação clássica (documentação de modelagem do MongoDB; Sadalage & Fowler, *NoSQL Distilled*) é esta:
  - **1:1 e 1:N limitado, lidos juntos** → embutir;
  - **1:N sem limite, N:M, ou entidade com vida própria e referenciada de vários lugares** → referenciar, guardando a chave do outro documento;
  - **atributo multivalorado** → array dentro do documento.

### 2.3 Mapeamento escolhido
O trabalho exige que **todas** as tabelas estejam representadas, que o CRUD opere sobre `usuario`, `estudante`, `vinculo` e `curso` e que as **restrições** (chave, integridade referencial, domínio e NOT NULL) sejam garantidas. Por isso adotamos o mapeamento **por referência, uma coleção por tabela**, e embutimos apenas os atributos multivalorados:

| Tabela | Coleção | Chave (índice único) | Observações |
|---|---|---|---|
| usuario | `usuario` | `cpf` | `email` e `telefone` → arrays de string; `login` UNIQUE parcial |
| professor | `professor` | `mat_professor` | `cpf` UNIQUE parcial; FKs → usuario, departamento |
| departamento | `departamento` | `cod_depto` | CHECK `orcamento > 0`; FK `chefe` → professor |
| curso | `curso` | `idcurso` (contador) | UNIQUE(nome, turno, campus, nivel) parcial |
| estudante | `estudante` | `mat_estudante` | `cpf` UNIQUE parcial; FK → usuario |
| vinculo | `vinculo` | `idvinculo` (contador) | FKs → estudante, curso |
| projeto | `projeto` | `id_projeto` | |
| plano | `plano` | (`mat_estudante`, `ano`) | FKs → projeto, professor, estudante |
| disciplina | `disciplina` | `cod_disc` | CHECK 1 ≤ créditos < 12; FK auto-referente `pre_req` |
| semestre | `semestre` | (`ano`, `semestre`) | |
| sala / horario | `sala` / `horario` | `id_sala` / `id_horario` (contadores) | |
| turma | `turma` | `id_turma` (contador) | UNIQUE(cod_disc, numero, semestre, ano); FKs → disciplina, semestre |
| leciona | `leciona` | (`id_turma`, `mat_professor`) | FKs com CASCADE |
| alocacao | `alocacao` | (`id_turma`, `id_horario`) | UNIQUE(id_horario, id_sala); sem FKs, como no script |
| cursa | `cursa` | (`mat_estudante`, `id_turma`) | FKs com CASCADE |

Exemplo de documento da coleção `usuario`:
```json
{ "_id": ObjectId("..."), "cpf": NumberLong(22222222201), "nome": "Steve Jobs",
  "data_nascimento": ISODate("1990-03-05"), "email": ["steve@email.com", "steve@apple.com"],
  "telefone": null, "login": "steve", "senha": "s1" }
```

**Por que não embutir mais.** Avaliamos três alternativas e descartamos todas:
- *Embutir `professor` e `estudante` dentro de `usuario`* (especialização 1:1). Outras coleções referenciam `mat_professor` e `mat_estudante`, e o CRUD de `estudante` é independente do de `usuario`. A unicidade da matrícula ficaria num campo aninhado, e apagar um usuário exigiria "desembutir" o estudante para reproduzir o `ON DELETE SET NULL`.
- *Embutir `leciona` e `cursa` como arrays em `turma`.* Um índice único do MongoDB não impede duplicatas **dentro** do array de um mesmo documento, então a chave (`id_turma`, `mat_estudante`) não poderia ser garantida pelo SGBD. Além disso, o array cresceria sem limite.
- *Usar a chave primária como `_id`.* O `_id` é imutável, então o `ON UPDATE CASCADE` exigiria apagar e reinserir o documento. Por isso usamos o `ObjectId` como `_id` e guardamos a chave relacional em campo(s) com índice único.

### 2.4 Como cada restrição é garantida

| Restrição relacional | Mecanismo no MongoDB | Onde |
|---|---|---|
| **Chave primária** (simples ou composta) | Índice `unique: true` sobre o(s) campo(s) da chave + `required` no validador | `esquema.indices()` |
| **UNIQUE** em coluna que aceita NULL | Índice único **parcial** (`partialFilterExpression: {campo: {$type: ...}}`). Um índice único comum aceitaria só **um** documento com `null`, enquanto o SQL aceita vários NULLs | idem |
| **NOT NULL** | Campo em `required` e `bsonType` sem `"null"` | `esquema.json_schema()` |
| **Domínio / tipo** | `bsonType` (`long`, `int`, `double`, `date`, `string`, `array`), `maxLength` para `VARCHAR(n)` (ex.: `matricula` = 7) e faixa para `NUMERIC(13)` | idem |
| **ENUM** | `enum: [...]` (com `null` quando a coluna aceita NULL) | idem |
| **CHECK** | `minimum`/`maximum`/`exclusiveMinimum` (ex.: `orcamento > 0`, `1 ≤ creditos ≤ 11`) | idem |
| **Colunas fixas** | `additionalProperties: false`: o documento só pode ter os campos da tabela | idem |
| **SERIAL / SEQUENCE** | Coleção `_contadores` com `findOneAndUpdate({$inc: {seq: 1}})` | `crud._proximo_serial()` |
| **Integridade referencial** | O MongoDB **não tem FK**. A camada `integridade.py` lê a lista das 17 FKs do script e, **dentro de uma transação multi-documento**: (1) no insert/update do filho, verifica se o pai existe (*MATCH SIMPLE*: se a FK tem NULL, não verifica); (2) no delete do pai, aplica a ação `ON DELETE` (CASCADE recursivo, SET NULL ou NO ACTION); (3) na mudança da chave do pai, aplica `ON UPDATE CASCADE` | `integridade.py` |

O validador roda com `validationLevel: "strict"` e `validationAction: "error"`, ou seja, é o **servidor** que recusa o documento inválido, não só a aplicação. Como cada operação é uma transação, qualquer violação no meio de uma cascata desfaz tudo. O comportamento é o mesmo de um comando SQL que falha.

**Tipos.** `tipo_cpf NUMERIC(13)` → `long` (Int64) entre 0 e 9.999.999.999.999. `MC DECIMAL(2)` tem precisão 2 e escala 0, então no PostgreSQL ela guarda **inteiros** de −99 a 99 (o 8,3 do script vira 8). Mapeamos para `int` com essa faixa. `DATE` → `date`. `FLOAT`/`REAL` → `double`.

### 2.5 Migração
`parte2/migrar.py` faz três coisas: (1) cria as 16 coleções com validador e índices; (2) copia **todas as linhas** do PostgreSQL, tanto as do script quanto as inseridas pelo CRUD da Parte 1, passando cada uma pelo validador; (3) acerta os contadores e roda uma **auditoria** que procura FKs órfãs.
```
usuario 28 | professor 15 | departamento 6 | curso 5 | estudante 13 | vinculo 13 | projeto 5
plano 6 | disciplina 19 | semestre 2 | sala 0 | horario 0 | turma 27 | leciona 22 | alocacao 0 | cursa 77
Auditoria de integridade referencial: OK, nenhuma FK órfã
```

### 2.6 CRUD NoSQL e o efeito de cada método
Classes em `parte2/crud.py`: `UsuarioCRUD` (+ `adicionar_email`), `EstudanteCRUD` (+ `listar_com_usuario`, com `$lookup`), `VinculoCRUD` (+ `listar_detalhado`, com três `$lookup`) e `CursoCRUD` (+ `listar_com_total_alunos`). A saída completa está em `saidas/parte2_demo.txt`. Trechos:

**curso.inserir**: o `idcurso` é gerado pelo contador.
```
| 6 | Ciência de Dados | Bacharelado | Noturno | São Cristóvão | Graduação |
```
**vinculo.listar_detalhado**: junção de vinculo, curso, estudante e usuario.
```
| idvinculo | mat_estudante | estudante       | curso | nome_curso       | turno      | status |
| 14        | E201          | Ranieri Pereira | 6     | Ciência de Dados | Vespertino | Ativo  |
```
**Restrições** (todas recusadas):
```
PK cpf duplicada            -> violação de chave primária/UNIQUE: {'cpf': 44444444401}
UNIQUE login                -> violação de chave primária/UNIQUE: {'login': 'profa'}
NOT NULL nome               -> violação do validador $jsonSchema: campo 'nome'
domínio tipo_cpf NUMERIC(13)-> campo 'cpf' (maximum)
VARCHAR(100)                -> campo 'nome' (maxLength)
FK cpf -> usuario           -> (cpf=99999999999) não existe em usuario
MC DECIMAL(2) = 150         -> campo 'mc' (maximum)
ENUM tipo_turno 'Integral'  -> campo 'turno' (enum)
UNIQUE(nome,turno,campus,nivel) -> chave duplicada
FK curso 999                -> (curso=999) não existe em curso
```
Também mostramos que **dois estudantes sem cpf** são aceitos, como no SQL, graças ao índice parcial.

**Ações referenciais:**
- `curso.atualizar(6, idcurso=60)`: o `vinculo.curso` passa a ser 60 (**ON UPDATE CASCADE**).
- `curso.remover(60)`: o `vinculo.curso` vira `null` (**ON DELETE SET NULL**).
- `usuario.remover(44444444401)`: o `estudante.cpf` vira `null` (**SET NULL**).
- `estudante.remover('E109')`: a cascata apagaria 9 documentos de `cursa`, mas o `SET NULL` em `plano.mat_estudante` viola o NOT NULL da chave de `plano`. A **transação inteira é desfeita** e `cursa` continua com 9 documentos. O PostgreSQL faz exatamente o mesmo: `null value in column "mat_estudante" of relation "plano" violates not-null constraint`.

---

## Parte 3: Integração de dados (esquema estrela + Apache Hop)

### 3.1 Modelagem do esquema estrela
O banco `dw_universidade` fica no mesmo RDS, com o schema `dw` (`parte3/02_esquema_estrela.sql`).

```
                 dim_professor                     dim_disciplina
          (nome, tipo_jornada, formacao,     (codigo, nome, departamento
           departamento_lotacao)              responsável, cr_total)
                         \                         /
                          \                       /
   dim_departamento ---- fato_turma ---- dim_semestre
   (codigo, nome)     (num_matriculados,   (ano, periodo)
                       media_notas,
                       num_aprovados,
                       num_reprovados)
```

- **Grão do fato:** uma linha por **(turma, professor)**. O enunciado define a turma como uma associação de *professores*. Uma turma com dois docentes gera duas linhas, cada uma com as métricas da turma. Para somar matrículas é preciso primeiro reduzir a uma linha por turma (consulta 4 de `consultas_exemplo.sql`).
- **Métricas:** `num_matriculados`. A média de notas, os aprovados (nota ≥ 5) e os reprovados (nota < 5) ficam **NULL quando não há notas**, o que vale para todos os CSVs e para as turmas do script sem nota lançada.
- **Chaves substitutas** `sk_*`, mais o membro **"Não informado" (sk = 0)** em professor, disciplina e departamento, para turmas sem docente ou sem departamento.
- **Dimensões conformadas:** departamento (pela sigla), disciplina (pelo código) e semestre (ano e período) são a mesma entidade nas duas fontes, então DCOMP ou COMP0311 viram **uma linha só**. Na dúvida, prevalece o CSV, que é o dado oficial da UFS. Professor não tem chave comum entre as fontes (matrícula fictícia de um lado, nome no CSV do outro), então a chave natural dele é (fonte, id_origem).
- **Usuário `etl_hop`:** lê e escreve só nos schemas `dw` e `stg` e tem apenas leitura no banco de origem. Testamos que ele não consegue alterar a origem (`permission denied for table usuario`).

### 3.2 Arquitetura do ETL
O ETL tem três camadas, todas executadas pelo Apache Hop:

| Pipeline | Transforms | O que faz |
|---|---|---|
| `01_extrair_postgres` | Table input → Table output | Lê departamento, professor (com o nome de `usuario`), disciplina e turmas do PostgreSQL. Nas turmas, já calcula por (turma, professor): matriculados, soma e quantidade de notas, aprovados e reprovados |
| `02_extrair_mongo` | MongoDB input → Table output | Extrai as mesmas estruturas do MongoDB com pipelines de agregação (`$lookup` faz o papel do JOIN, `$filter`/`$size`/`$sum` calculam as métricas) |
| `03_extrair_csv` | CSV file input (10 arquivos) → Table output | Carrega unidades, componentes, docentes e as turmas de 2020 a 2026. Como as turmas do CSV não têm id, guardamos o número da linha de cada arquivo |
| `04_carregar_dimensoes` | Table input → Table output | Integra as fontes da staging e preenche as quatro dimensões |
| `05_carregar_fato` | 2 × Table input → Table output | Busca as `sk_*` nas dimensões e grava o fato das duas fontes |
| `00_principal.hwf` | workflow | Limpa a staging e o DW e executa os 5 pipelines em ordem |

Como Postgres e Mongo compartilham o mesmo esquema (o Mongo foi migrado do Postgres), as duas fontes são **unidas e deduplicadas pela chave natural**. Assim entram tanto as linhas originais do script quanto as inseridas pelo CRUD **em qualquer um dos dois bancos**. Exemplo: a turma 28 (BANCO DE DADOS, 2019/1, professores Prof C e Prof Ranieri) foi criada pelo CRUD da Parte 1 e aparece no fato.

### 3.3 Tratamentos de dados feitos no ETL
| Problema encontrado nos dados | Tratamento |
|---|---|
| Os CSVs de turmas têm turmas de pós-graduação e residência (o código do componente não diz o nível) | Junção com `componentes-curriculares`, mantendo só `nivel = 'G'` (graduação) |
| A coluna `docentes` lista vários nomes separados por vírgula | Separação em uma linha por docente (`unnest(string_to_array(...))`), sem repetir o mesmo nome na turma (nos arquivos, 46 turmas listam o mesmo docente duas vezes) |
| O SIAPE vem mascarado (`308****`) e se repete entre docentes | A chave do professor do CSV é o **nome**, que é único no arquivo de docentes |
| Só 55% dos nomes que aparecem nas turmas estão no CSV atual de docentes (aposentados, substitutos, transferidos) | Os outros nomes também entram na dimensão, com jornada e formação NULL, para nenhuma turma perder o professor |
| 189 combinações (ano, período, código, turma) se repetem, porque são turmas diferentes (polos, campi) | O id da turma do CSV é `ano-linha` do arquivo |
| Turmas EXCLUIDAS ou CANCELADAS | Descartadas: a turma não chegou a acontecer |
| Jornada e formação escritas de forma diferente nas duas fontes | Padronização: `DEDICAÇÃO EXCLUSIVA` → `DE`, `40 HORAS SEMANAIS` → `40h`, `DOUTORADO` → `Doutorado`... |
| O Mongo arredonda "metade para o par" e o PostgreSQL "metade para cima", e a nota é REAL (float4): a média dava 5,42 numa fonte e 5,43 na outra | A extração leva **soma e quantidade de notas** (em NUMERIC) e a média é calculada uma única vez, na carga. Assim as duas fontes ficam idênticas |
| `TRUNCATE ... RESTART IDENTITY` exige ser dono da sequência | A limpeza usa `setval`, que só exige o privilégio UPDATE dado ao `etl_hop` |

**Observação sobre os códigos do script:** dos 19 códigos de disciplina do script `universidade`, 16 batem com o nome da disciplina real da UFS. Três diferem: COMP0298 ("Redes de Computadores" × "Redes de Computadores II"), MAT0096 ("Cálculo Numérico" × "Cálculo Numérico I") e **COMP0222**, que é "Inteligência Artificial" no script e "Laboratório de Circuitos Digitais II" na UFS. Como a dimensão é conformada pelo código e o CSV prevalece, as turmas 22 e 27 do script aparecem com o nome da UFS.

### 3.4 Resultado da carga
Saída completa: `saidas/parte3_etl.txt` e `saidas/parte3_consultas.txt`.

| Tabela | Linhas |
|---|---|
| dim_departamento | 234 (232 unidades da UFS + DCOM2 do script + "Não informado") |
| dim_disciplina | 13.003 (componentes de graduação; os 19 códigos do script já estão entre eles) |
| dim_professor | 3.249 (1.810 docentes do CSV + 1.422 nomes que só aparecem nas turmas + 16 do script) |
| dim_semestre | 29 (2017/2 e 2019/1 do script; 2020/1 a 2026/3 do CSV, incluindo os períodos 3 e 4, de férias) |
| fato_turma | 92.501 = 92.472 (UFS: 72.546 turmas) + 29 (UNIV: 28 turmas) |

**Conferência independente:** recalculamos os totais direto dos CSVs com pandas, sem passar pelo ETL. Os resultados batem: 72.546 turmas de graduação válidas, 92.472 pares turma–docente e 1.415.856 matrículas. Também conferimos que as métricas extraídas do PostgreSQL e do MongoDB são idênticas para todas as turmas (0 divergências).

### 3.5 Como os pipelines foram validados
Não havia Apache Hop no ambiente de desenvolvimento. Por isso:
1. o SQL e as agregações de cada passo ficam num único arquivo (`etl_definicoes.py`);
2. `gerar_hop.py` escreve os `.hpl`/`.hwf` seguindo o formato dos pipelines de teste de integração do próprio Apache Hop, e conferimos que as tags XML usadas são as mesmas nas versões 2.10 a 2.20;
3. `testar_local.py` executa **exatamente os mesmos textos** contra os bancos, e uma verificação automática confirma que o SQL dentro dos XMLs é idêntico ao testado.

O workflow `00_principal.hwf` foi executado e validado no Apache Hop, confirmando a carga completa dos 92.501 registros no Data Warehouse.

---

## Referências
- MongoDB Documentation: *Data Modeling*, *Schema Validation*, *Partial Indexes*, *Transactions*.
- SADALAGE, P.; FOWLER, M. *NoSQL Distilled*. Addison-Wesley, 2012.
- CHEBOTKO, A.; KASHLEV, A.; LU, S. A Big Data Modeling Methodology for Apache Cassandra. IEEE BigData Congress, 2015.
- PostgreSQL Documentation: *Constraints*, *Sequence Functions*.

