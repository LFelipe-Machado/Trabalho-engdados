-- Consultas para mostrar o efeito do ETL no esquema estrela (dw_universidade).

-- 1. Volume carregado por tabela
SELECT 'dim_departamento' AS tabela, count(*) FROM dw.dim_departamento
UNION ALL SELECT 'dim_disciplina', count(*) FROM dw.dim_disciplina
UNION ALL SELECT 'dim_professor',  count(*) FROM dw.dim_professor
UNION ALL SELECT 'dim_semestre',   count(*) FROM dw.dim_semestre
UNION ALL SELECT 'fato_turma',     count(*) FROM dw.fato_turma;

-- 2. Linhas do fato por fonte
SELECT fonte, count(*) AS linhas, count(DISTINCT id_turma_origem) AS turmas
FROM dw.fato_turma GROUP BY fonte;

-- 3. Turmas do banco universidade (Postgres + Mongo), com notas
SELECT f.id_turma_origem AS turma, d.codigo, d.nome AS disciplina, p.nome AS professor,
       s.ano, s.periodo, f.num_matriculados, f.media_notas, f.num_aprovados, f.num_reprovados
FROM dw.fato_turma f
JOIN dw.dim_disciplina d USING (sk_disciplina)
JOIN dw.dim_professor  p USING (sk_professor)
JOIN dw.dim_semestre   s USING (sk_semestre)
WHERE f.fonte = 'UNIV'
ORDER BY f.id_turma_origem::int, p.nome;

-- 4. Turmas e matrículas de graduação por semestre (CSV UFS).
--    O grão do fato é turma x professor: primeiro reduz a uma linha por turma.
SELECT s.ano, s.periodo, count(*) AS turmas, sum(t.num_matriculados) AS matriculados
FROM (SELECT DISTINCT id_turma_origem, sk_semestre, num_matriculados
      FROM dw.fato_turma WHERE fonte = 'UFS') t
JOIN dw.dim_semestre s USING (sk_semestre)
GROUP BY s.ano, s.periodo ORDER BY 1, 2;

-- 5. Departamentos com mais turmas de graduação em 2025
SELECT dep.codigo, dep.nome, count(DISTINCT f.id_turma_origem) AS turmas
FROM dw.fato_turma f
JOIN dw.dim_departamento dep USING (sk_departamento)
JOIN dw.dim_semestre s USING (sk_semestre)
WHERE f.fonte = 'UFS' AND s.ano = 2025
GROUP BY dep.codigo, dep.nome ORDER BY turmas DESC LIMIT 10;

-- 6. Turmas do DCOMP por formação do professor (2020-2026)
SELECT COALESCE(p.formacao, 'não informada (fora do CSV de docentes)') AS formacao,
       count(DISTINCT f.id_turma_origem) AS turmas
FROM dw.fato_turma f
JOIN dw.dim_professor p USING (sk_professor)
JOIN dw.dim_departamento dep USING (sk_departamento)
WHERE dep.codigo = 'DCOMP' AND f.fonte = 'UFS'
GROUP BY 1 ORDER BY 2 DESC;
