# Trabalho Prático de Engenharia de Dados (UFS)

**Prof.:** André Britto de Carvalho
**Grupo:** Luís Felipe Rocha Machado e Ranieri Pereira Carvalho Filho

Link do vídeo 1: https://drive.google.com/file/d/1ApNcpQ69OdNGfB-eI1FYW1118yo1syHx/view?usp=sharing

Link do vídeo 2: https://drive.google.com/file/d/1mrItbljw1Miv5orjzS04HOdmc4tcKrAC/view?usp=drive_link

| Parte | O que tem | Pasta |
|---|---|---|
| 1 | CRUD de `usuario`, `professor`, `turma` e `leciona` no PostgreSQL (RDS) | `parte1/` |
| 2 | Mapeamento das 16 tabelas para o MongoDB + CRUD de `usuario`, `estudante`, `vinculo` e `curso` | `parte2/` |
| 3 | Esquema estrela, usuário de ETL, staging e projeto do Apache Hop (5 pipelines + workflow) | `parte3/` |

O relatório, com o efeito de cada método no banco, está em [`RELATORIO.md`](RELATORIO.md). As saídas completas dos roteiros de demonstração estão em `saidas/`.

```
sql/universidade.sql          script da disciplina (só troquei DROP SCHEMA por DROP SCHEMA IF EXISTS)
sql/ajuste_sequencias.sql     avança seq_turma / curso / vinculo após a carga (ver relatório)
parte1/db.py                  conexão PostgreSQL (lê o .env)
parte1/crud.py                classes UsuarioCRUD, ProfessorCRUD, TurmaCRUD, LecionaCRUD
parte1/main.py                menu interativo
parte1/demo.py                roteiro que executa cada método e mostra o antes/depois
parte2/esquema.py             mapeamento: campos, domínios, PK, NOT NULL, UNIQUE, FKs
parte2/integridade.py         integridade referencial + ON DELETE/ON UPDATE (em transação)
parte2/crud.py                classes UsuarioCRUD, EstudanteCRUD, VinculoCRUD, CursoCRUD
parte2/migrar.py              cria as coleções (validador + índices) e copia os dados do Postgres
parte2/main.py, demo.py       menu e roteiro de demonstração
parte2/validadores.json       validadores $jsonSchema e índices gerados (para consulta)
parte3/01..04_*.sql           banco dw_universidade, usuário etl_hop, esquema estrela, permissões, staging
parte3/hop/                   PROJETO DO APACHE HOP (abrir esta pasta no Hop)
   00_principal.hwf             workflow: limpa -> extrai Postgres, Mongo, CSV -> dimensões -> fato
   01..05_*.hpl                 pipelines
   metadata/                    conexões origem, dw (PostgreSQL) e mongo
   dados/                       CSVs do dados.ufs.br
parte3/etl_definicoes.py      todo o SQL e as agregações do ETL (fonte única)
parte3/gerar_hop.py           regenera os .hpl/.hwf a partir de etl_definicoes.py
parte3/testar_local.py        executa o mesmo ETL sem o Hop (usado para validar)
parte3/consultas_exemplo.sql  consultas para mostrar o resultado na apresentação
```

## 1. Preparar a AWS

### PostgreSQL (Amazon RDS)
1. No console da AWS: **RDS → Create database → Standard create → PostgreSQL**. Escolha o template **Free tier** (db.t4g.micro) e a região São Paulo (sa-east-1).
2. Defina o usuário master (ex.: `postgres`) e a senha.
3. Em *Connectivity*, marque **Public access = Yes**. No *security group*, libere a porta **5432** para o seu IP (regra de entrada *PostgreSQL / My IP*). No dia da apresentação, libere também o IP da máquina do laboratório.
4. Em *Additional configuration*, coloque `engdados` em *Initial database name*.
5. Quando o banco estiver *Available*, copie o *Endpoint* e carregue o script:
   ```bash
   psql -h <endpoint> -U postgres -d engdados -f sql/universidade.sql
   psql -h <endpoint> -U postgres -d engdados -f sql/ajuste_sequencias.sql
   ```

### MongoDB na AWS (EC2)
Usamos o MongoDB numa máquina EC2 porque funciona com **qualquer versão do Apache Hop**. O Atlas exige conexão SRV (`mongodb+srv`), que só existe no Hop 2.18 ou mais novo.

1. **Criar a máquina.** No console: **EC2 → Launch instance**, região São Paulo. Use a imagem **Ubuntu Server 22.04 LTS**, o tipo **t2.micro ou t3.micro** (free tier) e crie um *key pair* (arquivo `.pem`). No *security group*, libere a porta **22** (SSH) e a **27017** (MongoDB), só para *My IP*. Repita para o IP do Ranieri e, no dia da apresentação, para o do laboratório.
2. **Fixar o endereço.** Associe um **Elastic IP** à instância. Sem ele, o endereço muda toda vez que a máquina é desligada e religada. Anote o **Public IPv4 DNS** (`ec2-XX-XX-XX-XX.sa-east-1.compute.amazonaws.com`).
3. **Instalar o MongoDB 7.** Entre na máquina com `ssh -i chave.pem ubuntu@<DNS>` e rode:
   ```bash
   sudo apt-get install -y gnupg curl
   curl -fsSL https://www.mongodb.org/static/pgp/server-7.0.asc | sudo gpg -o /usr/share/keyrings/mongodb-server-7.0.gpg --dearmor
   echo "deb [ arch=amd64,arm64 signed-by=/usr/share/keyrings/mongodb-server-7.0.gpg ] https://repo.mongodb.org/apt/ubuntu jammy/mongodb-org/7.0 multiverse" | sudo tee /etc/apt/sources.list.d/mongodb-org-7.0.list
   sudo apt-get update && sudo apt-get install -y mongodb-org
   ```
4. **Configurar como replica set** (necessário para as transações da Parte 2). Edite `sudo nano /etc/mongod.conf` e deixe assim:
   ```yaml
   net:
     port: 27017
     bindIp: 0.0.0.0
   replication:
     replSetName: rs0
   ```
   Depois:
   ```bash
   sudo systemctl enable --now mongod
   mongosh --eval 'rs.initiate({_id: "rs0", members: [{_id: 0, host: "<DNS público>:27017"}]})'
   mongosh admin --eval 'db.createUser({user: "engdados", pwd: "SENHA_FORTE", roles: [{role: "root", db: "admin"}]})'
   ```
5. **Ligar a senha.** Um replica set com autenticação exige um *keyFile*:
   ```bash
   sudo bash -c 'openssl rand -base64 756 > /etc/mongodb-keyfile'
   sudo chmod 400 /etc/mongodb-keyfile && sudo chown mongodb:mongodb /etc/mongodb-keyfile
   ```
   No `/etc/mongod.conf`, acrescente:
   ```yaml
   security:
     authorization: enabled
     keyFile: /etc/mongodb-keyfile
   ```
   E reinicie com `sudo systemctl restart mongod`.
6. **Configurar o `.env`:**
   `MONGO_URI=mongodb://engdados:SENHA_FORTE@<DNS público>:27017/?replicaSet=rs0&authSource=admin`

## 2. Rodar

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.exemplo .env      # e preencha com os endpoints/senhas

# Parte 1
python parte1/demo.py     # demonstração completa (insere, altera e remove)
python parte1/main.py     # menu interativo

# Parte 2
python parte2/migrar.py   # cria as 16 coleções e copia os dados do PostgreSQL
python parte2/demo.py
python parte2/main.py
```

Use `demo.py --manter` para deixar no banco os dados de demonstração. A Parte 3 precisa integrar também as linhas inseridas pelo CRUD. Rode `parte1/demo.py --manter` antes de `parte2/migrar.py`, e `parte2/demo.py --manter` depois.


## 3. Parte 3: esquema estrela e ETL no Apache Hop

### 3.1 Criar o banco do DW (uma vez, com o usuário master do RDS)
Antes, troque `TROQUE_ESTA_SENHA` em `parte3/01_banco_e_usuario.sql`.
```bash
psql -h <endpoint> -U postgres -d postgres        -f parte3/01_banco_e_usuario.sql
psql -h <endpoint> -U postgres -d dw_universidade -f parte3/02_esquema_estrela.sql
psql -h <endpoint> -U postgres -d dw_universidade -f parte3/03_permissoes.sql
psql -h <endpoint> -U postgres -d dw_universidade -f parte3/04_staging.sql
psql -h <endpoint> -U postgres -d engdados -c "GRANT USAGE ON SCHEMA universidade TO etl_hop; GRANT SELECT ON ALL TABLES IN SCHEMA universidade TO etl_hop;"
```

### 3.2 Abrir e rodar no Apache Hop
1. No Hop GUI: **Projects → Add project** (ícone de pasta com "+"). Aponte para a pasta `parte3/hop` e dê o nome `engdados`.
2. Ajuste as variáveis em **Project → Edit project → Variables**: `PG_HOST`, `PG_PASSWORD` (do `etl_hop`), `MONGO_HOST`, `MONGO_USER`, `MONGO_PASSWORD` etc. Também dá para editar direto o `project-config.json` antes de abrir.
3. Em **Metadata**, abra as conexões `origem`, `dw` e `mongo` e clique em **Test**.
4. Abra `00_principal.hwf` e clique em **Run**. Ele limpa o DW e executa os 5 pipelines em ordem.
5. Mostre o resultado com `parte3/consultas_exemplo.sql`.

Linha de comando (opcional): `hop-run.sh -j engdados -r local -f '${PROJECT_HOME}/00_principal.hwf'`

> **Compatibilidade.** As conexões e os pipelines usam só recursos que existem do Hop **2.10 ao 2.20**: conexão Mongo padrão (sem SRV), autenticação SCRAM-SHA-1 e tags XML conferidas nessas versões. Para ver a versão do Hop do laboratório, use *Help → About* no Hop GUI ou olhe o nome da pasta de instalação.

> Para mudar uma consulta do ETL, edite `parte3/etl_definicoes.py` e rode `python parte3/gerar_hop.py`, que regenera os pipelines. Para testar o ETL sem o Hop, use `python parte3/testar_local.py`.
