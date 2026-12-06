-- O script da disciplina insere turma, curso e vinculo com ids explícitos (1, 2, 3...),
-- mas não avança as sequências. Sem este ajuste, o primeiro INSERT que use o valor
-- padrão (nextval) gera id 1 e falha por chave primária duplicada.
-- Rodar UMA vez logo após carregar universidade.sql.

SELECT setval('universidade.seq_turma',
              (SELECT COALESCE(MAX(id_turma), 0) FROM universidade.turma) + 1, false);

SELECT setval(pg_get_serial_sequence('universidade.curso', 'idcurso'),
              (SELECT COALESCE(MAX(idcurso), 0) FROM universidade.curso) + 1, false);

SELECT setval(pg_get_serial_sequence('universidade.vinculo', 'idvinculo'),
              (SELECT COALESCE(MAX(idvinculo), 0) FROM universidade.vinculo) + 1, false);
