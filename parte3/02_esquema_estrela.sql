-- Parte 3 - passo 2: esquema estrela (executar conectado a dw_universidade).
--
-- Grão da tabela de fatos: uma linha por (turma, professor). Uma turma com dois
-- professores gera duas linhas; as métricas da turma se repetem nas duas.
-- Dimensões: professor, disciplina, departamento e semestre.
-- Chaves substitutas (sk_*) geradas no DW.
-- Fontes: 'UNIV' = banco universidade (PostgreSQL da Parte 1 + MongoDB da Parte 2,
-- unificados, pois o Mongo é o mesmo esquema migrado) e 'UFS' = CSVs do dados.ufs.br.
-- Departamento, disciplina e semestre são dimensões CONFORMADAS: a chave natural
-- (sigla, código da disciplina, ano/período) é a mesma nas fontes, então DCOMP ou
-- COMP0311 viram UMA linha só. Professor não tem chave comum entre as fontes
-- (matrícula fictícia x nome no CSV), então a chave natural é (fonte, id_origem).

DROP SCHEMA IF EXISTS dw CASCADE;
CREATE SCHEMA dw;

-- ------------------------------------------------------------- dimensões
CREATE TABLE dw.dim_departamento (
    sk_departamento  SERIAL PRIMARY KEY,
    codigo           VARCHAR(30)  NOT NULL,   -- sigla (ex.: DCOMP)
    nome             VARCHAR(255) NOT NULL,
    fonte            VARCHAR(10)  NOT NULL,   -- fonte que prevaleceu: 'UFS' | 'UNIV'
    CONSTRAINT uq_dim_departamento UNIQUE (codigo)
);

CREATE TABLE dw.dim_professor (
    sk_professor        SERIAL PRIMARY KEY,
    id_origem           VARCHAR(255) NOT NULL,  -- mat_professor (UNIV) | nome do docente (UFS; o SIAPE vem mascarado)
    nome                VARCHAR(255) NOT NULL,
    tipo_jornada        VARCHAR(60),            -- 20h, 40h, DE ...
    formacao            VARCHAR(60),            -- Graduação ... Doutorado
    departamento_lotacao VARCHAR(255),          -- atributo desnormalizado (estrela, não floco)
    fonte               VARCHAR(10)  NOT NULL,
    CONSTRAINT uq_dim_professor UNIQUE (fonte, id_origem)
);

CREATE TABLE dw.dim_disciplina (
    sk_disciplina            SERIAL PRIMARY KEY,
    codigo                   VARCHAR(30)  NOT NULL,
    nome                     VARCHAR(255) NOT NULL,
    codigo_departamento      VARCHAR(30),      -- sigla, usada pelo ETL para achar sk_departamento
    departamento_responsavel VARCHAR(255),
    cr_total                 INTEGER,
    fonte                    VARCHAR(10)  NOT NULL,
    CONSTRAINT uq_dim_disciplina UNIQUE (codigo)
);

CREATE TABLE dw.dim_semestre (
    sk_semestre SERIAL PRIMARY KEY,
    ano         SMALLINT NOT NULL,
    periodo     SMALLINT NOT NULL,
    CONSTRAINT uq_dim_semestre UNIQUE (ano, periodo)
);

-- membros "não informado" (sk = 0) para turmas sem professor/departamento
INSERT INTO dw.dim_departamento (sk_departamento, codigo, nome, fonte) VALUES (0, 'N/I', 'Não informado', 'DW');
INSERT INTO dw.dim_professor (sk_professor, id_origem, nome, fonte) VALUES (0, 'N/I', 'Não informado', 'DW');
INSERT INTO dw.dim_disciplina (sk_disciplina, codigo, nome, fonte) VALUES (0, 'N/I', 'Não informado', 'DW');

-- ------------------------------------------------------------- fatos
CREATE TABLE dw.fato_turma (
    sk_professor     INTEGER  NOT NULL REFERENCES dw.dim_professor (sk_professor),
    sk_disciplina    INTEGER  NOT NULL REFERENCES dw.dim_disciplina (sk_disciplina),
    sk_departamento  INTEGER  NOT NULL REFERENCES dw.dim_departamento (sk_departamento),
    sk_semestre      INTEGER  NOT NULL REFERENCES dw.dim_semestre (sk_semestre),
    fonte            VARCHAR(10) NOT NULL,
    id_turma_origem  VARCHAR(40) NOT NULL,      -- id_turma (UNIV) | ano-linha do arquivo (UFS)
    codigo_turma     VARCHAR(20),              -- número da turma / 'TURMA 01'
    situacao_turma   VARCHAR(20),              -- só CSV: CONSOLIDADA, ABERTA, INTERROMPIDA
    num_matriculados INTEGER  NOT NULL DEFAULT 0,
    media_notas      NUMERIC(5,2),             -- NULL quando não há notas
    num_aprovados    INTEGER,                  -- nota >= 5 (NULL quando não disponível)
    num_reprovados   INTEGER,                  -- nota <  5 (NULL quando não disponível)
    CONSTRAINT pk_fato_turma PRIMARY KEY (fonte, id_turma_origem, sk_professor)
);

CREATE INDEX ix_fato_disciplina   ON dw.fato_turma (sk_disciplina);
CREATE INDEX ix_fato_departamento ON dw.fato_turma (sk_departamento);
CREATE INDEX ix_fato_semestre     ON dw.fato_turma (sk_semestre);
