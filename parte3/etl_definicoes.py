"""Definições do ETL da Parte 3: as consultas de cada passo dos pipelines.

Este arquivo é a fonte única do SQL e das agregações do MongoDB:
  * gerar_hop.py    -> escreve os .hpl/.hwf do Apache Hop com estes textos;
  * testar_local.py -> executa os mesmos textos direto nos bancos, simulando o Hop.
"""

# =========================================================================
# 0. Limpeza (ação SQL do workflow, conexão "dw")
#    setval em vez de RESTART IDENTITY: este exige ser dono da sequência,
#    e o etl_hop só tem USAGE/SELECT/UPDATE.
# =========================================================================
LIMPAR = """TRUNCATE stg.univ_departamento, stg.univ_professor, stg.univ_disciplina, stg.univ_turma,
         stg.ufs_unidade, stg.ufs_componente, stg.ufs_docente, stg.ufs_turma;
TRUNCATE dw.fato_turma, dw.dim_professor, dw.dim_disciplina, dw.dim_departamento, dw.dim_semestre;
SELECT setval('dw.dim_professor_sk_professor_seq', 1, false);
SELECT setval('dw.dim_disciplina_sk_disciplina_seq', 1, false);
SELECT setval('dw.dim_departamento_sk_departamento_seq', 1, false);
SELECT setval('dw.dim_semestre_sk_semestre_seq', 1, false);
INSERT INTO dw.dim_departamento (sk_departamento, codigo, nome, fonte) VALUES (0, 'N/I', 'Não informado', 'DW');
INSERT INTO dw.dim_professor (sk_professor, id_origem, nome, fonte) VALUES (0, 'N/I', 'Não informado', 'DW');
INSERT INTO dw.dim_disciplina (sk_disciplina, codigo, nome, fonte) VALUES (0, 'N/I', 'Não informado', 'DW')"""

# =========================================================================
# 1. Extração do PostgreSQL (Table input na conexão "origem")
#    chave = tabela de staging de destino
# =========================================================================
EXTRAIR_PG = {
    "univ_departamento": """SELECT cod_depto, nome, 'POSTGRES' AS origem
FROM universidade.departamento""",

    "univ_professor": """SELECT p.mat_professor, u.nome,
       p.tipo_jornada_trabalho::text AS tipo_jornada,
       p.formacao::text AS formacao,
       p.departamento AS cod_depto,
       'POSTGRES' AS origem
FROM universidade.professor p
LEFT JOIN universidade.usuario u ON u.cpf = p.cpf""",

    "univ_disciplina": """SELECT cod_disc, nome, creditos, depto_responsavel, 'POSTGRES' AS origem
FROM universidade.disciplina""",

    # uma linha por (turma, professor); métricas calculadas a partir de cursa
    "univ_turma": """SELECT t.id_turma, t.cod_disc, t.numero, t.ano, t.semestre,
       l.mat_professor,
       COUNT(c.mat_estudante)::int AS num_matriculados,
       SUM(c.nota::numeric) AS soma_notas,
       COUNT(c.nota)::int AS qtd_notas,
       CASE WHEN COUNT(c.nota) > 0 THEN COUNT(*) FILTER (WHERE c.nota >= 5) END::int AS num_aprovados,
       CASE WHEN COUNT(c.nota) > 0 THEN COUNT(*) FILTER (WHERE c.nota <  5) END::int AS num_reprovados,
       'POSTGRES' AS origem
FROM universidade.turma t
LEFT JOIN universidade.leciona l ON l.id_turma = t.id_turma
LEFT JOIN universidade.cursa   c ON c.id_turma = t.id_turma
GROUP BY t.id_turma, t.cod_disc, t.numero, t.ano, t.semestre, l.mat_professor""",
}

# =========================================================================
# 2. Extração do MongoDB (MongoDB input com pipeline de agregação)
#    chave = tabela de staging; valor = (coleção, pipeline, [(campo, tipo Hop)])
# =========================================================================
_ORIGEM = {"$literal": "MONGO"}

EXTRAIR_MONGO = {
    "univ_departamento": ("departamento", [
        {"$project": {"_id": 0, "cod_depto": 1, "nome": 1, "origem": _ORIGEM}},
    ], [("cod_depto", "String"), ("nome", "String"), ("origem", "String")]),

    "univ_professor": ("professor", [
        {"$lookup": {"from": "usuario", "localField": "cpf", "foreignField": "cpf", "as": "u"}},
        {"$project": {"_id": 0, "mat_professor": 1,
                      "nome": {"$arrayElemAt": ["$u.nome", 0]},
                      "tipo_jornada": "$tipo_jornada_trabalho", "formacao": 1,
                      "cod_depto": "$departamento", "origem": _ORIGEM}},
    ], [("mat_professor", "String"), ("nome", "String"), ("tipo_jornada", "String"),
        ("formacao", "String"), ("cod_depto", "String"), ("origem", "String")]),

    "univ_disciplina": ("disciplina", [
        {"$project": {"_id": 0, "cod_disc": 1, "nome": 1, "creditos": 1,
                      "depto_responsavel": 1, "origem": _ORIGEM}},
    ], [("cod_disc", "String"), ("nome", "String"), ("creditos", "Integer"),
        ("depto_responsavel", "String"), ("origem", "String")]),

    "univ_turma": ("turma", [
        {"$lookup": {"from": "leciona", "localField": "id_turma", "foreignField": "id_turma", "as": "l"}},
        {"$lookup": {"from": "cursa", "localField": "id_turma", "foreignField": "id_turma", "as": "c"}},
        {"$unwind": {"path": "$l", "preserveNullAndEmptyArrays": True}},
        {"$project": {"_id": 0, "id_turma": 1, "cod_disc": 1, "numero": 1, "ano": 1, "semestre": 1,
                      "mat_professor": "$l.mat_professor",
                      "num_matriculados": {"$size": "$c"},
                      "notas": {"$filter": {"input": "$c.nota", "cond": {"$ne": ["$$this", None]}}}}},
        {"$project": {"id_turma": 1, "cod_disc": 1, "numero": 1, "ano": 1, "semestre": 1,
                      "mat_professor": 1, "num_matriculados": 1,
                      "soma_notas": {"$sum": "$notas"},
                      "qtd_notas": {"$size": "$notas"},
                      "num_aprovados": {"$cond": [{"$gt": [{"$size": "$notas"}, 0]},
                                                  {"$size": {"$filter": {"input": "$notas",
                                                             "cond": {"$gte": ["$$this", 5]}}}}, None]},
                      "num_reprovados": {"$cond": [{"$gt": [{"$size": "$notas"}, 0]},
                                                   {"$size": {"$filter": {"input": "$notas",
                                                              "cond": {"$lt": ["$$this", 5]}}}}, None]},
                      "origem": _ORIGEM}},
    ], [("id_turma", "Integer"), ("cod_disc", "String"), ("numero", "Integer"), ("ano", "Integer"),
        ("semestre", "Integer"), ("mat_professor", "String"), ("num_matriculados", "Integer"),
        ("soma_notas", "Number"), ("qtd_notas", "Integer"), ("num_aprovados", "Integer"), ("num_reprovados", "Integer"),
        ("origem", "String")]),
}

STG_COLUNAS = {
    "univ_departamento": ["cod_depto", "nome", "origem"],
    "univ_professor": ["mat_professor", "nome", "tipo_jornada", "formacao", "cod_depto", "origem"],
    "univ_disciplina": ["cod_disc", "nome", "creditos", "depto_responsavel", "origem"],
    "univ_turma": ["id_turma", "cod_disc", "numero", "ano", "semestre", "mat_professor",
                   "num_matriculados", "soma_notas", "qtd_notas", "num_aprovados", "num_reprovados", "origem"],
}

# =========================================================================
# 3. Extração dos CSVs (CSV file input, separador vírgula, aspas, UTF-8)
#    chave = tabela de staging; valor = (arquivos, colunas do arquivo, colunas copiadas)
# =========================================================================
COLS_TURMA = ["componente_curricular", "codigo_componente", "codigo_turma", "campus_turma", "local",
              "ano", "periodo", "data_inicio", "data_fim", "docentes", "descricao_horario",
              "total_solicitacoes", "capacidade_aluno", "matriculados", "tipo", "data_consolidacao",
              "situacao_turma", "modalidade_educacao"]

EXTRAIR_CSV = {
    "ufs_unidade": (["uni-csv-unidades-academicas-da-ufs.csv"],
                    ["id_unidade", "nome", "sigla", "sigla_academica", "id_unidade_responsavel",
                     "unidade_responsavel", "id_unidade_gestora", "unidade_gestora",
                     "id_gestora_academica", "unidade_gestora_academica", "tipo_organizacional",
                     "tipo_academica"],
                    ["id_unidade", "nome", "sigla", "tipo_academica"]),
    "ufs_componente": (["com-csv-componentes-curriculares-da-ufs.csv"],
                       ["id_componente", "nivel", "tipo_componente", "codigo", "nome", "departamento",
                        "codigo_antigo", "ch_total", "cr_total", "ch_aula", "ch_laboratorio",
                        "ch_estagio", "ch_dedicada_docente", "ch_ead", "equivalencia", "pre_requisito",
                        "co_requisito", "ementa", "bibliografia", "curso", "ativo", "num_unidades",
                        "tem_orientador", "aceita_subturma", "permite_horario_flexivel",
                        "permite_horario_docente_flexivel", "conteudo_variavel", "eminentemente_pratica"],
                       ["id_componente", "nivel", "codigo", "nome", "departamento", "cr_total"]),
    "ufs_docente": (["doc-csv-docentes-da-ufs.csv"],
                    ["siape", "nome", "tipo_jornada_trabalho", "formacao", "vinculo", "categoria",
                     "classe_funcional", "lotacao", "data_admissao"],
                    ["nome", "tipo_jornada_trabalho", "formacao", "lotacao"]),
    "ufs_turma": ([f"tur-csv-turmas-de-{a}.csv" for a in range(2020, 2027)],
                  COLS_TURMA,
                  ["linha", "ano", "periodo", "codigo_componente", "codigo_turma", "docentes",
                   "matriculados", "situacao_turma"]),
}

# =========================================================================
# 4. Carga das dimensões (Table input em "dw" -> Table output em dw.dim_*)
# =========================================================================
CARREGAR_DIM = {
    "dim_departamento": ("""SELECT codigo, nome, fonte
FROM stg.v_departamento
ORDER BY codigo""", ["codigo", "nome", "fonte"]),

    # disciplinas de graduação do CSV + disciplinas do banco universidade;
    # mesmo código nas duas fontes = mesma disciplina (prevalece o CSV)
    "dim_disciplina": ("""SELECT DISTINCT ON (d.codigo)
       d.codigo, d.nome, d.codigo_departamento,
       dep.nome AS departamento_responsavel, d.cr_total, d.fonte
FROM (
    SELECT trim(codigo) AS codigo, trim(nome) AS nome, NULLIF(trim(departamento), '') AS codigo_departamento,
           NULLIF(trim(cr_total), '')::int AS cr_total, 'UFS' AS fonte, 1 AS prioridade
    FROM stg.ufs_componente WHERE nivel = 'G'
    UNION ALL
    SELECT cod_disc, nome, depto_responsavel, creditos, 'UNIV',
           CASE origem WHEN 'POSTGRES' THEN 2 ELSE 3 END
    FROM stg.univ_disciplina
) d
LEFT JOIN stg.v_departamento dep ON dep.codigo = d.codigo_departamento
ORDER BY d.codigo, d.prioridade""",
        ["codigo", "nome", "codigo_departamento", "departamento_responsavel", "cr_total", "fonte"]),

    # UFS: docentes do CSV + nomes que aparecem nas turmas e não estão no CSV de
    # docentes (aposentados, substitutos...). UNIV: professores do Postgres/Mongo.
    "dim_professor": ("""WITH docente AS (
    SELECT DISTINCT ON (trim(nome)) trim(nome) AS nome,
           CASE trim(tipo_jornada_trabalho)
                WHEN 'DEDICAÇÃO EXCLUSIVA' THEN 'DE'
                WHEN '40 HORAS SEMANAIS'   THEN '40h'
                WHEN '20 HORAS SEMANAIS'   THEN '20h'
                ELSE trim(tipo_jornada_trabalho) END AS tipo_jornada,
           CASE trim(formacao)
                WHEN 'DOUTORADO'      THEN 'Doutorado'
                WHEN 'PÓS-DOUTORADO'  THEN 'Pós-Doutorado'
                WHEN 'MESTRADO'       THEN 'Mestrado'
                WHEN 'ESPECIALIZAÇÃO' THEN 'Especialização'
                WHEN 'GRADUAÇÃO'      THEN 'Graduação'
                WHEN 'SEM TITULAÇÃO'  THEN 'Sem titulação'
                ELSE trim(formacao) END AS formacao,
           trim(lotacao) AS lotacao
    FROM stg.ufs_docente
    WHERE NULLIF(trim(nome), '') IS NOT NULL
    ORDER BY trim(nome)
)
SELECT nome AS id_origem, nome, tipo_jornada, formacao, lotacao AS departamento_lotacao, 'UFS' AS fonte
FROM docente
UNION ALL
SELECT DISTINCT td.nome, td.nome, NULL, NULL, NULL, 'UFS'
FROM stg.v_ufs_turma_docente td
WHERE NOT EXISTS (SELECT 1 FROM docente d WHERE d.nome = td.nome)
UNION ALL
SELECT * FROM (
    SELECT DISTINCT ON (p.mat_professor)
           p.mat_professor, COALESCE(p.nome, p.mat_professor), p.tipo_jornada, p.formacao,
           dep.nome, 'UNIV'
    FROM stg.univ_professor p
    LEFT JOIN stg.v_departamento dep ON dep.codigo = p.cod_depto
    WHERE p.mat_professor IS NOT NULL
    ORDER BY p.mat_professor, CASE p.origem WHEN 'POSTGRES' THEN 1 ELSE 2 END
) u""", ["id_origem", "nome", "tipo_jornada", "formacao", "departamento_lotacao", "fonte"]),

    "dim_semestre": ("""SELECT ano, periodo FROM stg.v_ufs_turma_grad
UNION
SELECT ano, semestre FROM stg.univ_turma WHERE ano IS NOT NULL AND semestre IS NOT NULL
ORDER BY 1, 2""", ["ano", "periodo"]),
}

# =========================================================================
# 5. Carga do fato (dois Table input em "dw" -> um Table output em dw.fato_turma)
# =========================================================================
FATO_COLUNAS = ["sk_professor", "sk_disciplina", "sk_departamento", "sk_semestre", "fonte",
                "id_turma_origem", "codigo_turma", "situacao_turma", "num_matriculados",
                "media_notas", "num_aprovados", "num_reprovados"]

CARREGAR_FATO = {
    # turmas do banco universidade: Postgres + Mongo, sem duplicar (prevalece o Postgres)
    "Fato - turmas UNIV": """WITH t AS (
    SELECT DISTINCT ON (id_turma, COALESCE(mat_professor, '')) *
    FROM stg.univ_turma
    ORDER BY id_turma, COALESCE(mat_professor, ''), CASE origem WHEN 'POSTGRES' THEN 1 ELSE 2 END
)
SELECT COALESCE(p.sk_professor, 0)      AS sk_professor,
       COALESCE(d.sk_disciplina, 0)     AS sk_disciplina,
       COALESCE(dep.sk_departamento, 0) AS sk_departamento,
       s.sk_semestre,
       'UNIV'                           AS fonte,
       t.id_turma::text                 AS id_turma_origem,
       t.numero::text                   AS codigo_turma,
       CAST(NULL AS varchar)            AS situacao_turma,
       t.num_matriculados,
       ROUND(t.soma_notas / NULLIF(t.qtd_notas, 0), 2) AS media_notas,
       t.num_aprovados, t.num_reprovados
FROM t
JOIN dw.dim_semestre s           ON s.ano = t.ano AND s.periodo = t.semestre
LEFT JOIN dw.dim_professor p     ON p.fonte = 'UNIV' AND p.id_origem = t.mat_professor
LEFT JOIN dw.dim_disciplina d    ON d.codigo = t.cod_disc
LEFT JOIN dw.dim_departamento dep ON dep.codigo = d.codigo_departamento""",

    # turmas de graduação do CSV (2020-2026): uma linha por professor da turma;
    # o CSV não tem notas, então média/aprovados/reprovados ficam NULL
    "Fato - turmas UFS": """SELECT COALESCE(p.sk_professor, 0)      AS sk_professor,
       COALESCE(d.sk_disciplina, 0)     AS sk_disciplina,
       COALESCE(dep.sk_departamento, 0) AS sk_departamento,
       s.sk_semestre,
       'UFS'                            AS fonte,
       t.id_turma_origem,
       t.codigo_turma,
       t.situacao_turma,
       COALESCE(t.matriculados, 0)      AS num_matriculados,
       CAST(NULL AS numeric)            AS media_notas,
       CAST(NULL AS integer)            AS num_aprovados,
       CAST(NULL AS integer)            AS num_reprovados
FROM stg.v_ufs_turma_grad t
LEFT JOIN stg.v_ufs_turma_docente td ON td.id_turma_origem = t.id_turma_origem
JOIN dw.dim_semestre s           ON s.ano = t.ano AND s.periodo = t.periodo
LEFT JOIN dw.dim_professor p     ON p.fonte = 'UFS' AND p.id_origem = td.nome
LEFT JOIN dw.dim_disciplina d    ON d.codigo = t.codigo_componente
LEFT JOIN dw.dim_departamento dep ON dep.codigo = d.codigo_departamento""",
}
