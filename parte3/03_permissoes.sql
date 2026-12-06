-- Parte 3 - passo 3: permissões do usuário de ETL.
-- (a) executar conectado a dw_universidade:
GRANT USAGE ON SCHEMA dw TO etl_hop;
GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA dw TO etl_hop;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA dw TO etl_hop;
ALTER DEFAULT PRIVILEGES IN SCHEMA dw GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON TABLES TO etl_hop;
ALTER DEFAULT PRIVILEGES IN SCHEMA dw GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO etl_hop;

-- (b) executar conectado ao banco da Parte 1 (fonte relacional, só leitura):
-- GRANT USAGE ON SCHEMA universidade TO etl_hop;
-- GRANT SELECT ON ALL TABLES IN SCHEMA universidade TO etl_hop;
