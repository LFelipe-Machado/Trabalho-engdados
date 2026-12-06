-- Parte 3 - passo 1: banco do esquema estrela + usuário das rotinas de ETL.
-- Executar conectado ao banco "postgres" do RDS com o usuário master.
-- Troque a senha antes de rodar (e use a mesma na conexão do Apache Hop).

CREATE DATABASE dw_universidade;

CREATE ROLE etl_hop WITH LOGIN PASSWORD 'TROQUE_ESTA_SENHA';

-- o usuário do ETL só se conecta ao DW e ao banco de origem (leitura)
REVOKE ALL ON DATABASE dw_universidade FROM PUBLIC;
GRANT CONNECT ON DATABASE dw_universidade TO etl_hop;
GRANT CONNECT ON DATABASE engdados TO etl_hop;   -- banco da Parte 1 (ajuste o nome)
