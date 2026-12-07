"""Roteiro de demonstração da Parte 2 (MongoDB): executa cada método do CRUD
de usuario, estudante, curso e vinculo e mostra o efeito no banco, incluindo
as restrições (chave, NOT NULL, domínio, integridade referencial).

Uso:
    python parte2/demo.py            # no fim remove o que inseriu
    python parte2/demo.py --manter   # mantém os dados (fonte para a Parte 3)
    python parte2/demo.py --pausar   # para antes de cada passo (para gravar vídeo)
"""
import sys

from conexao import banco, cliente
from crud import CursoCRUD, EstudanteCRUD, UsuarioCRUD, VinculoCRUD
from integridade import ErroBanco
from main import mostrar

CPF = 44444444401
MAT = "E201"


def titulo(t):
    print("\n" + "=" * 78 + f"\n{t}\n" + "=" * 78)


PAUSAR = "--pausar" in sys.argv


def pausa():
    if PAUSAR:
        input("\n   [Enter] para continuar...")


def passo(t):
    pausa()
    print(f"\n--- {t}")


def tentar(descricao, func, *a, **kw):
    try:
        func(*a, **kw)
        print(f"!! {descricao}: aceito (não era esperado)")
    except ErroBanco as e:
        print(f"Recusado ({descricao}) -> {e}")


def limpar(usu, est, cur, vin, db):
    for v in vin.listar(mat_estudante=MAT):
        vin.remover(v["idvinculo"])
    for m in (MAT, "E901", "E902"):
        est.remover(m)
    usu.remover(CPF)
    for c in cur.listar(nome="Ciência de Dados"):
        cur.remover(c["idcurso"])


def main():
    manter = "--manter" in sys.argv
    cli = cliente()
    db = banco(cli)
    usu, est, cur, vin = UsuarioCRUD(cli, db), EstudanteCRUD(cli, db), CursoCRUD(cli, db), VinculoCRUD(cli, db)
    limpar(usu, est, cur, vin, db)

    # ================================================================ USUARIO
    titulo("1. USUARIO")
    passo("ANTES: buscar(cpf=44444444401)")
    mostrar(usu.buscar(CPF))
    passo("inserir(...)  -> insertOne (validado pelo $jsonSchema)")
    mostrar(usu.inserir(cpf=CPF, nome="Ranieri Pereira", data_nascimento="2003-05-20",
                        email=["ranieri@academico.ufs.br"], login="ranieri.p", senha="s20"))
    passo("atualizar(cpf, telefone=[...])  -> updateOne $set")
    mostrar(usu.atualizar(CPF, telefone=["79988887777"]))
    passo("adicionar_email(cpf, ...)  -> acrescenta ao array email")
    mostrar(usu.adicionar_email(CPF, "ranieri.pereira@gmail.com"))
    passo("listar(login='ranieri.p')  -> find({login: 'ranieri.p'})")
    mostrar(usu.listar(login="ranieri.p"))

    passo("Restrições")
    tentar("PK cpf duplicada (índice único pk_usuario)", usu.inserir, cpf=CPF, nome="Outro")
    tentar("UNIQUE login (índice único parcial)", usu.inserir, cpf=44444444499, nome="X", login="profa")
    tentar("NOT NULL nome (required)", usu.inserir, cpf=44444444498)
    tentar("domínio tipo_cpf NUMERIC(13)", usu.inserir, cpf=12345678901234, nome="X")
    tentar("tamanho nome VARCHAR(100)", usu.inserir, cpf=44444444497, nome="X" * 101)

    # ============================================================== ESTUDANTE
    titulo("2. ESTUDANTE")
    passo("inserir(mat_estudante='E201', cpf=44444444401, mc=9, ano_ingresso=2026)")
    mostrar(est.inserir(mat_estudante=MAT, cpf=CPF, mc=9, ano_ingresso=2026))
    passo("listar_com_usuario(ano_ingresso=2026)  -> aggregate com $lookup em usuario")
    mostrar(est.listar_com_usuario(ano_ingresso=2026))
    passo("atualizar('E201', mc=8)")
    mostrar(est.atualizar(MAT, mc=8))

    passo("Restrições")
    tentar("FK cpf -> usuario (cpf inexistente)", est.inserir, mat_estudante="E202", cpf=99999999999)
    tentar("UNIQUE cpf (outro estudante com o mesmo cpf)", est.inserir, mat_estudante="E203", cpf=CPF)
    tentar("domínio MC DECIMAL(2) (máx. 99)", est.atualizar, MAT, mc=150)
    tentar("domínio matricula VARCHAR(7)", est.inserir, mat_estudante="E12345678")
    passo("UNIQUE em coluna que aceita NULL: dois estudantes SEM cpf são permitidos (como no SQL)")
    mostrar([est.inserir(mat_estudante="E901"), est.inserir(mat_estudante="E902")])

    # ================================================================== CURSO
    titulo("3. CURSO")
    passo("inserir(nome='Ciência de Dados', ...)  -> idcurso gerado pelo contador (SERIAL)")
    curso = cur.inserir(nome="Ciência de Dados", grau="Bacharelado", turno="Noturno",
                        campus="São Cristóvão", nivel="Graduação")
    mostrar(curso)
    idc = curso["idcurso"]
    passo(f"atualizar({idc}, turno='Vespertino')")
    mostrar(cur.atualizar(idc, turno="Vespertino"))

    passo("Restrições")
    tentar("ENUM tipo_turno", cur.inserir, nome="X", turno="Integral")
    tentar("NOT NULL turno", cur.inserir, nome="X")
    tentar("UNIQUE(nome, turno, campus, nivel)", cur.inserir, nome="Ciência da Computação",
           turno="Vespertino", campus="São Cristóvão", nivel="Graduação")

    # ================================================================ VINCULO
    titulo("4. VINCULO")
    passo(f"inserir(mat_estudante='E201', curso={idc}, status='Ativo')  -> idvinculo pelo contador")
    v = vin.inserir(mat_estudante=MAT, curso=idc, data_entrada="2026-03-02", status="Ativo")
    mostrar(v)
    idv = v["idvinculo"]
    passo("listar_detalhado(mat_estudante='E201')  -> $lookup em curso, estudante e usuario")
    mostrar(vin.listar_detalhado(mat_estudante=MAT))
    passo(f"atualizar({idv}, status='Formando')")
    mostrar(vin.atualizar(idv, status="Formando"))
    passo("CursoCRUD.listar_com_total_alunos()  -> vínculos ativos por curso")
    mostrar(cur.listar_com_total_alunos())

    passo("Restrições")
    tentar("FK curso inexistente", vin.inserir, mat_estudante=MAT, curso=999, status="Ativo")
    tentar("FK estudante inexistente", vin.inserir, mat_estudante="E999", curso=idc)
    tentar("ENUM status_estudante", vin.atualizar, idv, status="Trancado")

    if manter:
        print("\n--manter: dados de demonstração mantidos.")
        return

    # ========================================================= ON UPDATE/DELETE
    titulo("5. AÇÕES REFERENCIAIS (ON UPDATE / ON DELETE) E REMOÇÃO")
    passo(f"curso.atualizar({idc}, idcurso=60)  -> ON UPDATE CASCADE em vinculo.curso")
    mostrar(cur.atualizar(idc, idcurso=60))
    mostrar(vin.buscar(idv))

    passo("curso.remover(60)  -> ON DELETE SET NULL em vinculo.curso")
    mostrar(cur.remover(60))
    mostrar(vin.buscar(idv))

    passo("usuario.remover(44444444401)  -> ON DELETE SET NULL em estudante.cpf")
    mostrar(usu.remover(CPF))
    mostrar(est.buscar(MAT))

    passo("estudante.remover('E109'): E109 está em plano, cuja PK (mat_estudante, ano) não aceita NULL.")
    print("SET NULL viola o NOT NULL -> a TRANSAÇÃO INTEIRA é desfeita (igual ao PostgreSQL).")
    antes = (len(list(db.cursa.find({"mat_estudante": "E109"}))), est.buscar("E109") is not None)
    tentar("remover E109", est.remover, "E109")
    depois = (len(list(db.cursa.find({"mat_estudante": "E109"}))), est.buscar("E109") is not None)
    print(f"(linhas em cursa, estudante existe) antes={antes} depois={depois}")

    passo("estudante.remover('E201')  -> ON DELETE SET NULL em vinculo.mat_estudante")
    mostrar(est.remover(MAT))
    mostrar(vin.buscar(idv))

    passo(f"vinculo.remover({idv}) e estudantes E901/E902")
    mostrar(vin.remover(idv))
    est.remover("E901"); est.remover("E902")
    passo("DEPOIS: buscar vinculo / usuario")
    mostrar(vin.buscar(idv)); mostrar(usu.buscar(CPF))


if __name__ == "__main__":
    main()
