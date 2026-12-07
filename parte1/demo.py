"""Roteiro de demonstração da Parte 1: executa cada método do CRUD e mostra
o estado das tabelas ANTES e DEPOIS, para provar o efeito no banco.

Uso:
    python parte1/demo.py            # faz tudo e no fim remove o que inseriu
    python parte1/demo.py --manter   # deixa os dados inseridos (úteis na Parte 3)
    python parte1/demo.py --pausar   # para antes de cada passo (para gravar vídeo)

A saída deste script é o que vai no relatório ("efeito de cada método").
"""
import sys

from crud import ErroBanco, LecionaCRUD, ProfessorCRUD, TurmaCRUD, UsuarioCRUD
from db import conectar
from main import mostrar

CPF = 33333333301
MAT = "P1600"


def titulo(txt):
    print("\n" + "=" * 78 + f"\n{txt}\n" + "=" * 78)


PAUSAR = "--pausar" in sys.argv


def pausa():
    if PAUSAR:
        input("\n   [Enter] para continuar...")


def passo(txt):
    pausa()
    print(f"\n--- {txt}")


def tentar(descricao, func, *a, **kw):
    """Executa uma operação que DEVE ser recusada pelo SGBD e mostra o motivo."""
    try:
        func(*a, **kw)
        print(f"!! {descricao}: o banco aceitou (não era esperado)")
    except ErroBanco as e:
        print(f"Recusado pelo SGBD ({descricao}) -> {e}")


def main():
    manter = "--manter" in sys.argv
    conn = conectar()
    usu, prof, tur, lec = UsuarioCRUD(conn), ProfessorCRUD(conn), TurmaCRUD(conn), LecionaCRUD(conn)

    # limpa sobras de uma execução anterior
    for t in tur.listar(cod_disc="COMP0311", ano=2019, semestre=1):
        tur.remover(t["id_turma"])
    prof.remover(MAT)
    usu.remover(CPF)

    # ================================================================ USUARIO
    titulo("1. USUARIO")
    passo("ANTES: buscar(cpf=33333333301)")
    mostrar(usu.buscar(CPF))

    passo("inserir(...)  -> INSERT INTO usuario ... RETURNING *")
    mostrar(usu.inserir(cpf=CPF, nome="Prof Ranieri", data_nascimento="1995-04-10",
                        email=["ranieri@ufs.br"], telefone=["79999990000"],
                        login="ranieri", senha="senha16"))

    passo("listar(nome='Prof Ranieri')  -> SELECT ... WHERE nome = ...")
    mostrar(usu.listar(nome="Prof Ranieri"))

    passo("atualizar(cpf, telefone=[...], senha=...)  -> UPDATE usuario SET ...")
    mostrar(usu.atualizar(CPF, telefone=["79999990000", "7932110000"], senha="novaSenha"))

    passo("adicionar_email(cpf, ...)  -> UPDATE ... array_append(email, ...)")
    mostrar(usu.adicionar_email(CPF, "ranieri.pereira@academico.ufs.br"))

    passo("Restrições garantidas pelo SGBD")
    tentar("PK duplicada", usu.inserir, cpf=CPF, nome="Outro")
    tentar("login UNIQUE", usu.inserir, cpf=33333333399, nome="Outro", login="profa")
    tentar("nome NOT NULL", usu.inserir, cpf=33333333398, nome=None)

    # ============================================================== PROFESSOR
    titulo("2. PROFESSOR")
    passo("inserir(...) ligado ao usuário recém-criado")
    mostrar(prof.inserir(mat_professor=MAT, cpf=CPF, departamento="DCOMP",
                         formacao="Mestrado", data_admissao="2024-03-01",
                         tipo_jornada_trabalho="40h", salario=5000))

    passo("listar_com_nome()  -> professor JOIN usuario (só DCOMP mostrado)")
    mostrar([p for p in prof.listar_com_nome() if p["departamento"] == "DCOMP"])

    passo("atualizar(P1600, formacao='Doutorado', tipo_jornada_trabalho='DE', salario=7000)")
    mostrar(prof.atualizar(MAT, formacao="Doutorado", tipo_jornada_trabalho="DE", salario=7000))

    passo("Restrições garantidas pelo SGBD")
    tentar("enum tipo_jornada", prof.atualizar, MAT, tipo_jornada_trabalho="30h")
    tentar("FK departamento", prof.atualizar, MAT, departamento="XXX")
    tentar("domínio matricula VARCHAR(7)", prof.inserir, mat_professor="P12345678")

    # ================================================================== TURMA
    titulo("3. TURMA")
    passo("inserir(cod_disc='COMP0311', numero=2, ano=2019, semestre=1)  -> id_turma vem da sequência")
    nova = tur.inserir(cod_disc="COMP0311", numero=2, ano=2019, semestre=1)
    mostrar(nova)
    idt = nova["id_turma"]

    passo("atualizar(id_turma, numero=3)")
    mostrar(tur.atualizar(idt, numero=3))

    passo("Restrições garantidas pelo SGBD")
    tentar("FK semestre (2030/1 não existe)", tur.inserir, cod_disc="COMP0311", numero=9, ano=2030, semestre=1)
    tentar("UNIQUE(cod_disc, numero, semestre, ano)", tur.inserir, cod_disc="COMP0311", numero=3, ano=2019, semestre=1)
    tentar("FK disciplina", tur.inserir, cod_disc="XXX0000", numero=1, ano=2019, semestre=1)

    # ================================================================ LECIONA
    titulo("4. LECIONA")
    passo(f"inserir(id_turma={idt}, mat_professor='P1600')")
    mostrar(lec.inserir(id_turma=idt, mat_professor=MAT))
    passo(f"inserir(id_turma={idt}, mat_professor='P100')  (turma com 2 professores)")
    mostrar(lec.inserir(id_turma=idt, mat_professor="P100"))

    passo("listar(id_turma=...)")
    mostrar(lec.listar(id_turma=idt))

    passo("trocar_professor(turma, 'P100' -> 'P300')  -> UPDATE de parte da PK")
    mostrar(lec.trocar_professor(idt, "P100", "P300"))

    passo("TurmaCRUD.listar_detalhado(ano=2019, semestre=1)  -> turma JOIN disciplina JOIN leciona")
    mostrar(tur.listar_detalhado(ano=2019, semestre=1))

    tentar("FK professor inexistente", lec.inserir, id_turma=idt, mat_professor="P9999")

    if manter:
        print("\n--manter: dados de demonstração mantidos no banco.")
        conn.close()
        return

    # ================================================================ REMOÇÃO
    titulo("5. REMOÇÃO (e as ações ON DELETE)")
    passo("leciona.remover(turma, 'P300')")
    mostrar(lec.remover(idt, "P300"))
    mostrar(lec.listar(id_turma=idt))

    passo("usuario.remover(33333333301)  -> professor.cpf vira NULL (ON DELETE SET NULL)")
    mostrar(usu.remover(CPF))
    mostrar(prof.buscar(MAT))

    passo("turma.remover(id)  -> linhas de leciona da turma somem (ON DELETE CASCADE)")
    print("leciona ANTES:"); mostrar(lec.listar(id_turma=idt))
    mostrar(tur.remover(idt))
    print("leciona DEPOIS:"); mostrar(lec.listar(id_turma=idt))

    passo("professor.remover('P1600')")
    mostrar(prof.remover(MAT))
    passo("DEPOIS: buscar(P1600)")
    mostrar(prof.buscar(MAT))

    conn.close()


if __name__ == "__main__":
    main()
