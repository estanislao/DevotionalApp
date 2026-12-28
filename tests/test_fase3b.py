"""R-12 (nada do usuário na URL), recados de uma vez só, aviso de privacidade (A-12), registro de ações (A-15)."""
import time
import pytest
from tests.conftest import entrar, cadastro, cadastrar_e_aprovar, novo_cliente, mensagem, membro_id, CONVITE
from tests.test_upload import publicar

FRASE_FALSA = "Sua conta foi suspensa, ligue para 0800"


# ---------- R-12: nada do usuário viaja na URL ----------
def test_login_com_erro_nao_poe_o_email_na_url_mas_preenche_o_campo(client):
    r = client.post("/login", data={"email": "ana.secreta@teste.com", "senha": "errada-123"})
    assert r.headers["location"] == "/login"                          # sem e-mail, sem texto
    assert "ana.secreta@teste.com" in client.get("/login").text       # e o campo continua preenchido


def test_cadastro_com_erro_nao_poe_nome_nem_email_na_url(client):
    r = cadastro(client, "Maria Silva", "maria@teste.com", senha="123")
    assert r.headers["location"] == "/cadastro"                       # nem o código viaja na URL
    pagina = client.get(r.headers["location"]).text
    assert "Maria Silva" in pagina and "maria@teste.com" in pagina and "pelo menos" in pagina


def test_recuperacao_com_erro_nao_poe_o_email_na_url(app_mod, client, monkeypatch):
    monkeypatch.setattr(app_mod.mailer, "email_habilitado", lambda: True)
    r = client.post("/esqueci", data={"email": "invalido@"})
    assert r.headers["location"] == "/esqueci"
    assert "invalido@" in client.get("/esqueci").text


def test_mensagem_do_mural_e_do_admin_tambem_nao_vao_na_url(app_mod, client):
    entrar(client)
    r = client.post("/partilhas", data={"texto": "a"})
    assert r.headers["location"] == "/#partilhas"
    r = client.post("/admin/colecoes", data={"nome": "x"})
    assert r.headers["location"] == "/admin/colecoes"


# ---------- o recado é de uma vez só ----------
def test_recado_aparece_uma_vez_e_some(client):
    r = client.post("/login", data={"email": "a@teste.com", "senha": "errada-123"})
    primeiro = client.get(r.headers["location"]).text
    assert "incorretos" in primeiro
    assert "incorretos" not in client.get("/login").text            # na segunda visita já não existe
    assert "recado" not in client.cookies                           # e o cookie foi apagado


# ---------- link forjado não consegue mostrar texto na tela de ninguém ----------
@pytest.mark.parametrize("rota", [
    f"/cadastro?c={CONVITE}&erro={FRASE_FALSA}&ok={FRASE_FALSA}",
    f"/login?erro={FRASE_FALSA}&ok={FRASE_FALSA}&email=x@y.com",
    f"/esqueci?erro={FRASE_FALSA}",
    f"/?erro={FRASE_FALSA}&partilha_erro={FRASE_FALSA}",
    f"/admin?erro={FRASE_FALSA}&publicado=1",
    f"/admin/membros?ok={FRASE_FALSA}&erro={FRASE_FALSA}",
    f"/admin/colecoes?ok={FRASE_FALSA}",
])
def test_link_forjado_nao_mostra_mensagem(client, rota):
    entrar(client)
    html = client.get(rota).text
    assert FRASE_FALSA not in html and "suspensa" not in html


def test_recado_adulterado_ou_de_outra_origem_e_ignorado(app_mod, client):
    from app import auth
    client.cookies.set("recado", "lixo-qualquer")
    assert "lixo" not in client.get("/login").text
    forjado = auth.serializer.dumps({"t": "erro", "m": FRASE_FALSA, "d": {}})      # assinado com outro "sal"
    client.cookies.set("recado", forjado)
    assert FRASE_FALSA not in client.get("/login").text


def test_recado_vencido_e_ignorado(app_mod, client, monkeypatch):
    token = app_mod._recados.dumps({"t": "erro", "m": "mensagem antiga", "d": {}})
    client.cookies.set("recado", token)
    assert "mensagem antiga" in client.get("/login").text           # dentro do prazo aparece
    client.cookies.set("recado", token)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 600)         # 10 minutos depois
    assert "mensagem antiga" not in client.get("/login").text


# ---------- A-12: aviso de privacidade ----------
def test_cadastro_tem_aviso_de_privacidade(client):
    html = client.get(f"/cadastro?c={CONVITE}").text
    assert "Como tratamos seus dados" in html and "administrador" in html and "Brevo" in html


# ---------- A-15: registro das ações do administrador ----------
def acoes(client):
    from app import db
    with db.session() as c:
        return [(r["acao"], r["detalhe"]) for r in c.execute("SELECT acao, detalhe FROM admin_log ORDER BY id")]


def test_acoes_do_admin_ficam_registradas(app_mod, client):
    admin = entrar(client)
    cadastro(admin, "Bia", "bia@teste.com")
    cadastro(admin, "Caio", "caio@teste.com")
    bia, caio = membro_id("bia@teste.com"), membro_id("caio@teste.com")
    admin.post(f"/admin/membros/{bia}/aprovar")
    admin.post(f"/admin/membros/{bia}/senha", data={"senha": "outra-senha-9x"})
    admin.post(f"/admin/membros/{caio}/excluir")                      # pendente: é uma recusa
    admin.post(f"/admin/membros/{bia}/excluir")                       # ativo: é uma exclusão
    admin.post("/admin/colecoes", data={"nome": "Série A", "descricao": ""})
    admin.post("/admin/colecoes/1/editar", data={"nome": "Série B", "descricao": ""})
    publicar(admin)
    admin.post("/admin/colecoes/1/excluir")
    registro = acoes(admin)
    assert [a for a, _ in registro] == ["aprovou inscrição", "redefiniu a senha de", "recusou inscrição", "excluiu membro",
                                        "criou coleção", "editou coleção", "publicou devocional", "excluiu coleção"]
    assert registro[0][1] == "Bia (bia@teste.com)" and registro[6][1] == "2026-12-06-devocional-nova"
    assert "outra-senha-9x" not in str(registro)                      # a senha nunca vai para o registro


def test_pagina_do_registro_so_para_admin_e_lista_as_acoes(app_mod, client):
    admin = entrar(client)
    admin.post("/admin/colecoes", data={"nome": "Minha série", "descricao": ""})
    html = admin.get("/admin/registro").text
    assert "criou coleção" in html and "Minha série" in html and "Administrador" in html
    ana, _ = cadastrar_e_aprovar(app_mod, admin)
    assert ana.get("/admin/registro").status_code == 403
    assert novo_cliente(app_mod).get("/admin/registro").status_code in (303, 307)


def test_acao_recusada_nao_registra(app_mod, client):
    admin = entrar(client)
    admin.post(f"/admin/membros/{membro_id('admin@teste.com')}/excluir")   # o admin não exclui a si mesmo
    assert acoes(admin) == []


def test_registro_guarda_so_as_ultimas_1000(app_mod, client):
    from app import db
    entrar(client)
    admin = {"id": 1, "name": "Administrador"}
    with db.session() as c:
        for i in range(1005):
            app_mod.registrar_acao(c, admin, "acao", f"n{i}")
    with db.session() as c:
        n, primeiro = c.execute("SELECT COUNT(*), MIN(detalhe) FROM admin_log").fetchone()
        assert n == 1000
        assert c.execute("SELECT COUNT(*) FROM admin_log WHERE detalhe='n0'").fetchone()[0] == 0     # as mais antigas saíram


def test_inicio_tem_tres_abas_e_a_situacao_de_cada_devocional(app_mod, client):
    from app import db
    from tests.conftest import entrar, membro_id
    entrar(client)
    html = client.get("/").text
    assert all(t in html for t in ('data-aba="atual"', 'data-aba="colecoes"', 'data-aba="ultimas"'))
    assert "Começar" in html and "Não iniciada" in client.get("/?aba=ultimas").text
    slug = "2026-11-22-teste"
    with db.session() as conn:
        app_mod.mark_step(conn, membro_id("admin@teste.com"), slug, "quiz")
    assert "Em andamento" in client.get("/?aba=ultimas").text and "Continuar" in client.get("/").text
    with db.session() as conn:
        for passo in ("slides", "quiz", "praticar"):
            app_mod.mark_step(conn, membro_id("admin@teste.com"), slug, passo)
    html = client.get("/").text
    assert "Você concluiu" in html and "Rever esta devocional" in html
    assert "Concluída" in client.get("/?aba=ultimas").text


@pytest.mark.parametrize("passo", ["slides", "ouvir", "ler"])
def test_conteudo_so_conta_quando_aperta_concluido_e_segue_para_o_quiz(app_mod, client, passo):
    from app import db
    slug = "2026-11-22-teste"
    anonimo = novo_cliente(app_mod)
    assert anonimo.post(f"/d/{slug}/{passo}/concluir").status_code in (303, 307, 401)
    entrar(client)

    def feitos():
        with db.session() as conn:
            return {r["step"] for r in conn.execute(
                "SELECT step FROM progress WHERE member_id=? AND devotional_slug=?", (membro_id("admin@teste.com"), slug))}
    assert client.get(f"/d/{slug}/{passo}").status_code == 200
    assert passo not in feitos()                                   # só abrir não conclui
    r = client.post(f"/d/{slug}/{passo}/concluir")
    assert r.status_code == 303 and r.headers["location"] == f"/d/{slug}/quiz"
    assert passo in feitos()


def test_licoes_viram_caixinhas_guardadas_por_pessoa(app_mod, client):
    slug = "2026-11-22-teste"
    (app_mod.content.DEVOCIONAIS_DIR / slug / "licoes.md").write_text("- Primeira\n- Segunda **forte**\n1. Terceira\n", encoding="utf-8")
    assert app_mod.content.get_licoes_lista(slug) == ["Primeira", "Segunda forte", "Terceira"]
    assert client.post(f"/d/{slug}/praticar/licao", data={"indice": 0, "feita": "1"}).status_code in (303, 307, 401)
    entrar(client)
    html = client.get(f"/d/{slug}/praticar").text
    assert html.count('data-licao=') == 3 and "checked" not in html.split("data-licao")[1].split(">")[0]
    assert client.post(f"/d/{slug}/praticar/licao", data={"indice": 1, "feita": "1"}).status_code == 204
    assert client.post(f"/d/{slug}/praticar/licao", data={"indice": 9, "feita": "1"}).status_code == 400
    marcado = client.get(f"/d/{slug}/praticar").text.split('data-licao="1"')[1].split(">")[0]
    assert "checked" in marcado
    assert client.post(f"/d/{slug}/praticar/licao", data={"indice": 1, "feita": "0"}).status_code == 204
    assert "checked" not in client.get(f"/d/{slug}/praticar").text.split('data-licao="1"')[1].split(">")[0]


# ---------- Admin: mover devocional de coleção ----------
def test_admin_move_devocional_entre_colecoes(app_mod, client):
    import json
    from app import content
    entrar(client)
    client.post("/admin/colecoes", data={"nome": "Série A"})
    client.post("/admin/colecoes", data={"nome": "Série B"})
    with app_mod.db.session() as conn:
        ids = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM collections")}
    slug = "2026-11-22-teste"
    assert "Mover para" in client.get("/admin").text

    r = client.post(f"/admin/devocional/{slug}/colecao", data={"colecao_id": str(ids["Série A"])})
    assert r.headers["location"] == "/admin"
    assert "Série A" in mensagem(client, r)
    assert content.get_devotional(slug)["colecao_id"] == ids["Série A"]
    assert len(content.list_by_collection(ids["Série A"])) == 1

    client.post(f"/admin/devocional/{slug}/colecao", data={"colecao_id": str(ids["Série B"])})
    assert content.list_by_collection(ids["Série A"]) == []
    assert len(content.list_by_collection(ids["Série B"])) == 1

    client.post(f"/admin/devocional/{slug}/colecao", data={"colecao_id": ""})   # volta a ser avulsa
    assert content.get_devotional(slug)["colecao_id"] is None
    assert "moveu devocional" in client.get("/admin/registro").text


def test_mover_rejeita_colecao_inexistente_slug_ruim_e_nao_admin(app_mod, client):
    from app import content
    slug = "2026-11-22-teste"
    assert client.post(f"/admin/devocional/{slug}/colecao", data={"colecao_id": ""}).status_code in (303, 401, 403)
    assert content.get_devotional(slug)["colecao_id"] is None
    entrar(client)
    r = client.post(f"/admin/devocional/{slug}/colecao", data={"colecao_id": "999"})
    assert "não existe" in mensagem(client, r)
    assert content.get_devotional(slug)["colecao_id"] is None
    assert client.post("/admin/devocional/nao-existe/colecao", data={"colecao_id": ""}).status_code == 404
    assert client.post("/admin/devocional/..%2Fx/colecao", data={"colecao_id": ""}).status_code == 404


def test_colecao_vazia_pode_ser_excluida_e_a_com_devocional_nao(app_mod, client):
    from app import content
    entrar(client)
    client.post("/admin/colecoes", data={"nome": "Vazia"})
    client.post("/admin/colecoes", data={"nome": "Cheia"})
    with app_mod.db.session() as conn:
        ids = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM collections")}
    client.post("/admin/devocional/2026-11-22-teste/colecao", data={"colecao_id": str(ids["Cheia"])})
    assert "vazia, pode excluir" in client.get("/admin/colecoes").text
    assert "tem devocionais" in mensagem(client, client.post(f"/admin/colecoes/{ids['Cheia']}/excluir")).lower()
    assert "excluída" in mensagem(client, client.post(f"/admin/colecoes/{ids['Vazia']}/excluir"))
    with app_mod.db.session() as conn:
        nomes = [r["name"] for r in conn.execute("SELECT name FROM collections")]
    assert nomes == ["Cheia"]


# ---------- Admin: ordem das devocionais na coleção ----------
def _tres_na_colecao(app_mod, client):
    import json
    from app import content
    entrar(client)
    client.post("/admin/colecoes", data={"nome": "Série"})
    with app_mod.db.session() as conn:
        cid = conn.execute("SELECT id FROM collections").fetchone()["id"]
    base = content.DEVOCIONAIS_DIR / "2026-11-22-teste"
    for slug, data in (("2026-11-23-b", "2026-11-23"), ("2026-11-24-c", "2026-11-24")):
        pasta = content.DEVOCIONAIS_DIR / slug
        pasta.mkdir()
        (pasta / "meta.json").write_text(json.dumps({"titulo": slug, "data": data, "colecao_id": None}), encoding="utf-8")
    for slug in ("2026-11-22-teste", "2026-11-23-b", "2026-11-24-c"):
        client.post(f"/admin/devocional/{slug}/colecao", data={"colecao_id": str(cid)})
    return cid


def test_ordem_padrao_e_reordenar_com_setas(app_mod, client):
    cid = _tres_na_colecao(app_mod, client)
    ordem = lambda: [d["slug"] for d in _devs(app_mod, cid)]
    assert ordem() == ["2026-11-24-c", "2026-11-23-b", "2026-11-22-teste"]       # mais recente primeiro
    assert "Parte 3" in client.get(f"/admin/colecoes/{cid}/ordenar").text

    r = client.post(f"/admin/colecoes/{cid}/ordenar", data={"slug": "2026-11-22-teste", "direcao": "subir"})
    assert r.headers["location"] == f"/admin/colecoes/{cid}/ordenar"
    assert ordem() == ["2026-11-24-c", "2026-11-22-teste", "2026-11-23-b"]
    client.post(f"/admin/colecoes/{cid}/ordenar", data={"slug": "2026-11-24-c", "direcao": "descer"})
    assert ordem() == ["2026-11-22-teste", "2026-11-24-c", "2026-11-23-b"]
    # os limites não mudam nada
    client.post(f"/admin/colecoes/{cid}/ordenar", data={"slug": "2026-11-22-teste", "direcao": "subir"})
    assert ordem() == ["2026-11-22-teste", "2026-11-24-c", "2026-11-23-b"]

    # a família vê a ordem escolhida, e o "Parte i de N" acompanha (de baixo para cima)
    html = client.get(f"/colecao/{cid}").text
    assert html.index("2026-11-22-teste") < html.index("2026-11-24-c") < html.index("2026-11-23-b")
    assert "Parte 3 de 3" in client.get("/d/2026-11-22-teste").text

    # devocional nova (sem posição) entra no topo
    import json
    from app import content
    pasta = content.DEVOCIONAIS_DIR / "2026-11-25-d"
    pasta.mkdir()
    (pasta / "meta.json").write_text(json.dumps({"titulo": "d", "data": "2026-11-25", "colecao_id": cid}), encoding="utf-8")
    assert ordem()[0] == "2026-11-25-d"


def test_ordenar_exige_admin_e_valida(app_mod, client):
    cid = _tres_na_colecao(app_mod, client)
    assert client.post(f"/admin/colecoes/{cid}/ordenar", data={"slug": "x", "direcao": "cima"}).status_code == 400
    assert client.post(f"/admin/colecoes/{cid}/ordenar", data={"slug": "nao-existe", "direcao": "subir"}).status_code == 404
    assert client.get("/admin/colecoes/999/ordenar").status_code == 404
    anonimo = novo_cliente(app_mod)
    assert anonimo.get(f"/admin/colecoes/{cid}/ordenar").status_code in (303, 401, 403)
    assert anonimo.post(f"/admin/colecoes/{cid}/ordenar", data={"slug": "a", "direcao": "subir"}).status_code in (303, 401, 403)


def _devs(app_mod, cid):
    with app_mod.db.session() as conn:
        return app_mod.devs_da_colecao(conn, cid)


# ---------- Admin: excluir devocional ----------
def test_excluir_devocional_apaga_arquivos_e_dados(app_mod, client):
    from app import content
    entrar(client)
    slug = "2026-11-22-teste"
    pasta = content.DEVOCIONAIS_DIR / slug
    (pasta / "audio.m4a").write_bytes(b"x")
    with app_mod.db.session() as conn:
        mid = conn.execute("SELECT id FROM members LIMIT 1").fetchone()["id"]
        conn.execute("INSERT INTO progress (member_id, devotional_slug, step, completed_at) VALUES (?,?,?,?)", (mid, slug, "quiz", "agora"))
        conn.execute("INSERT INTO licoes_feitas (member_id, devotional_slug, indice) VALUES (?,?,0)", (mid, slug))
        conn.execute("INSERT INTO colecao_ordem VALUES (1, ?, 0)", (slug,))
    assert 'data-confirm="Excluir a devocional' in client.get("/admin").text

    r = client.post(f"/admin/devocional/{slug}/excluir")
    assert "excluída" in mensagem(client, r)
    assert not pasta.exists()
    assert [p.name for p in content.DEVOCIONAIS_DIR.iterdir()] == []        # nem pasta oculta sobrou
    assert content.get_devotional(slug) is None
    assert client.get(f"/d/{slug}").status_code == 404
    with app_mod.db.session() as conn:
        for t in ("progress", "licoes_feitas", "colecao_ordem"):
            assert conn.execute(f"SELECT COUNT(*) FROM {t} WHERE devotional_slug=?", (slug,)).fetchone()[0] == 0
    assert "excluiu devocional" in client.get("/admin/registro").text


def test_excluir_devocional_exige_admin_e_slug_valido(app_mod, client):
    from app import content
    slug = "2026-11-22-teste"
    anon = novo_cliente(app_mod)
    assert anon.post(f"/admin/devocional/{slug}/excluir").status_code in (303, 401, 403)
    assert (content.DEVOCIONAIS_DIR / slug).exists()
    entrar(client)
    assert client.post("/admin/devocional/nao-existe/excluir").status_code == 404
    assert client.post("/admin/devocional/..%2F..%2Fetc/excluir").status_code == 404
    assert (content.DEVOCIONAIS_DIR / slug).exists()


# ---------- Ajuda: vídeo "Como funciona" ----------
def test_ajuda_abre_sem_login_e_o_inicio_tem_o_botao(app_mod, client):
    r = client.get("/ajuda")
    assert r.status_code == 200 and "/static/video/como-funciona.mp4" in r.text and 'href="/login"' in r.text
    assert 'href="/ajuda"' in client.get("/login").text
    assert client.get("/static/video/como-funciona.mp4", headers={"Range": "bytes=0-99"}).status_code == 206
    entrar(client)
    assert 'href="/ajuda"' in client.get("/").text and 'aria-label="Como funciona"' in client.get("/").text


# ---------- Início: ordem de "A seguir" e das coleções ----------
def test_a_seguir_e_colecoes_seguem_a_publicacao_mais_recente(app_mod, client):
    import json
    from app import content
    entrar(client)
    for nome in ("Alfa vazia", "Beta antiga", "Zeta recente"):
        client.post("/admin/colecoes", data={"nome": nome})
    with app_mod.db.session() as conn:
        ids = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM collections")}
    for slug, data, col in (("2026-11-23-um", "2026-11-23", "Zeta recente"), ("2026-11-24-dois", "2026-11-24", "Zeta recente"),
                            ("2026-11-25-tres", "2026-11-25", "Zeta recente"), ("2026-11-22-teste", "2026-11-22", "Beta antiga")):
        pasta = content.DEVOCIONAIS_DIR / slug
        pasta.mkdir(exist_ok=True)
        (pasta / "meta.json").write_text(json.dumps({"titulo": "T " + slug, "data": data, "colecao_id": ids[col]}), encoding="utf-8")
    # mesmo com a ordem manual invertida, "A seguir" continua por publicação
    client.post(f"/admin/colecoes/{ids['Zeta recente']}/ordenar", data={"slug": "2026-11-23-um", "direcao": "subir"})
    client.post(f"/admin/colecoes/{ids['Zeta recente']}/ordenar", data={"slug": "2026-11-23-um", "direcao": "subir"})

    html = client.get("/").text
    seguir = html[html.index("A seguir nesta coleção"):html.index('id="aba-colecoes"')]
    assert seguir.index("T 2026-11-24-dois") < seguir.index("T 2026-11-23-um")
    aba = html[html.index('id="aba-colecoes"'):html.index('id="aba-ultimas"')]
    assert aba.index("Zeta recente") < aba.index("Beta antiga") < aba.index("Alfa vazia")
