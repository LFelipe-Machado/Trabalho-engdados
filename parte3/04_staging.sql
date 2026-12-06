-- Parte 3 - passo 4: área de staging (executar conectado a dw_universidade).
--
-- Os pipelines de EXTRAÇÃO do Apache Hop copiam cada fonte para cá, sem
-- transformar. Os pipelines de CARGA leem daqui, integram as fontes e gravam
-- as dimensões e o fato no schema dw. Colunas dos CSVs ficam como TEXT: a
-- conversão de tipos acontece na carga, onde valores ruins viram NULL.

DROP SCHEMA IF EXISTS stg CASCADE;
CREATE SCHEMA stg;

-- ------------------------------------------- fonte "universidade" (Postgres e Mongo)
CREATE TABLE stg.univ_departamento (
    cod_depto VARCHAR(5), nome VARCHAR(50), origem VARCHAR(10));

CREATE TABLE stg.univ_professor (
    mat_professor VARCHAR(7), nome VARCHAR(100), tipo_jornada VARCHAR(20),
    formacao VARCHAR(30), cod_depto VARCHAR(5), origem VARCHAR(10));

CREATE TABLE stg.univ_disciplina (
    cod_disc VARCHAR(8), nome VARCHAR(40), creditos INTEGER,
    depto_responsavel VARCHAR(5), origem VARCHAR(10));

-- já com as métricas por (turma, professor), calculadas na própria fonte
CREATE TABLE stg.univ_turma (
    id_turma INTEGER, cod_disc VARCHAR(8), numero INTEGER, ano INTEGER, semestre INTEGER,
    mat_professor VARCHAR(7), num_matriculados INTEGER,
    soma_notas NUMERIC(12,4), qtd_notas INTEGER,   -- a média é calculada na carga (ver relatório)
    num_aprovados INTEGER, num_reprovados INTEGER, origem VARCHAR(10));

-- ------------------------------------------- fonte dados.ufs.br (CSV)
CREATE TABLE stg.ufs_unidade (
    id_unidade TEXT, nome TEXT, sigla TEXT, tipo_academica TEXT);

CREATE TABLE stg.ufs_componente (
    id_componente TEXT, nivel TEXT, codigo TEXT, nome TEXT, departamento TEXT, cr_total TEXT);

CREATE TABLE stg.ufs_docente (
    nome TEXT, tipo_jornada_trabalho TEXT, formacao TEXT, lotacao TEXT);

CREATE TABLE stg.ufs_turma (
    linha BIGINT,               -- nº da linha no arquivo (as turmas do CSV não têm id)
    ano TEXT, periodo TEXT, codigo_componente TEXT, codigo_turma TEXT,
    docentes TEXT, matriculados TEXT, situacao_turma TEXT);

GRANT USAGE ON SCHEMA stg TO etl_hop;
GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA stg TO etl_hop;

-- ------------------------------------------- visões usadas pelos pipelines de carga

-- Departamentos conformados: a sigla é a chave comum. Prioridade: CSV da UFS
-- (fonte oficial) > PostgreSQL > MongoDB. Siglas só do banco universidade
-- (ex.: DCOM2) continuam com o nome de lá.
CREATE VIEW stg.v_departamento AS
SELECT DISTINCT ON (codigo) codigo, nome, fonte
FROM (
    SELECT trim(sigla) AS codigo, trim(nome) AS nome, 'UFS' AS fonte, 1 AS prioridade
    FROM stg.ufs_unidade WHERE NULLIF(trim(sigla), '') IS NOT NULL
    UNION ALL
    SELECT trim(cod_depto), trim(nome), 'UNIV', CASE origem WHEN 'POSTGRES' THEN 2 ELSE 3 END
    FROM stg.univ_departamento WHERE cod_depto IS NOT NULL
) d
ORDER BY codigo, prioridade, nome;

-- Turmas do CSV que entram no esquema: só GRADUAÇÃO (componente com nivel = 'G'),
-- de 2020 a 2026, sem as EXCLUIDAS/CANCELADAS (não chegaram a acontecer).
CREATE VIEW stg.v_ufs_turma_grad AS
SELECT t.ano::smallint AS ano, t.periodo::smallint AS periodo, t.linha,
       t.ano || '-' || t.linha AS id_turma_origem,
       trim(t.codigo_componente) AS codigo_componente, trim(t.codigo_turma) AS codigo_turma,
       t.docentes, NULLIF(trim(t.matriculados), '')::int AS matriculados, trim(t.situacao_turma) AS situacao_turma
FROM stg.ufs_turma t
WHERE t.ano::int BETWEEN 2020 AND 2026
  AND trim(t.situacao_turma) NOT IN ('EXCLUIDA', 'CANCELADA')
  AND EXISTS (SELECT 1 FROM stg.ufs_componente c
              WHERE c.nivel = 'G' AND trim(c.codigo) = trim(t.codigo_componente));

-- Um professor por linha: a coluna "docentes" do CSV lista os nomes separados por vírgula.
CREATE VIEW stg.v_ufs_turma_docente AS
SELECT DISTINCT t.id_turma_origem, trim(n.nome) AS nome
FROM stg.v_ufs_turma_grad t
CROSS JOIN LATERAL unnest(string_to_array(t.docentes, ',')) AS n(nome)
WHERE trim(n.nome) <> '';

GRANT SELECT ON ALL TABLES IN SCHEMA stg TO etl_hop;   -- inclui as visões
