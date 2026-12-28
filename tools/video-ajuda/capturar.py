"""Gera as telas do app com dados de demonstração (nada da família real) e as fotografa com o Chrome sem janela."""
import os, sys, json, subprocess, shutil
from pathlib import Path
RAIZ = Path(__file__).resolve().parents[2]
V = Path(__file__).parent
os.environ.update(SESSION_SECRET="s" * 32, COOKIE_SECURE="0", ADMIN_EMAIL="ana@exemplo.com", ADMIN_NAME="Ana Souza",
                  ADMIN_PASSWORD="senha-demo-123", BREVO_API_KEY="", MAIL_FROM="", PUBLIC_URL="",
                  CADASTRO_CODIGO="FAMILIA2026", PBKDF2_ITERACOES="1000")
sys.path.insert(0, str(RAIZ))
from fastapi.testclient import TestClient
from app import db, main, content

dados = V / "dados"
shutil.rmtree(dados, ignore_errors=True)
dev = dados / "devocionais"
db.DB_PATH = dados / "demo.db"
content.DEVOCIONAIS_DIR = dev
main.DEVOCIONAIS_DIR = dev

DEVOS = [
    ("2026-12-07-o-senhor-e-o-meu-pastor", "O Senhor é o meu pastor", "2026-12-07", "Salmo 23:1"),
    ("2026-12-14-luz-para-o-meu-caminho", "Luz para o meu caminho", "2026-12-14", "Salmo 119:105"),
    ("2026-12-21-aquietai-vos", "Aquietai-vos e sabei", "2026-12-21", "Salmo 46:10"),
]
TEXTO = """## Um pastor que conhece cada ovelha

Davi cuidou de ovelhas antes de ser rei. Ele sabia o que era passar a noite acordado para proteger o rebanho. Por isso, quando escreveu *o Senhor é o meu pastor*, falava de algo que conhecia de perto.

Um pastor não cuida do rebanho de longe. Ele anda junto, conhece cada ovelha pelo nome e vai atrás da que se perde.

## Nada me faltará

Isso não quer dizer que teremos tudo o que queremos. Quer dizer que, com Ele, teremos o que precisamos para o caminho de hoje.

Nesta semana, repare nos cuidados pequenos de Deus: a comida na mesa, um abraço, uma conversa que chegou na hora certa.
"""
LICOES = "- Agradecer a Deus por um cuidado diferente a cada dia.\n- Ler o Salmo 23 em voz alta com a família.\n- Cuidar de alguém que precisa de ajuda nesta semana.\n"
QUIZ = [
    {"id": "p1", "pergunta": "O que Davi fazia antes de ser rei?", "opcoes": ["Era pescador", "Cuidava de ovelhas", "Era carpinteiro"], "correta": "Cuidava de ovelhas", "explicacao": "Davi foi pastor de ovelhas, e por isso conhecia bem o cuidado de um pastor."},
    {"id": "p2", "pergunta": "O que significa 'nada me faltará'?", "opcoes": ["Teremos tudo o que queremos", "Teremos o que precisamos para o caminho"], "correta": "Teremos o que precisamos para o caminho", "explicacao": "Deus cuida do que precisamos a cada dia."},
]
for slug, titulo, data, verso in DEVOS:
    p = dev / slug
    p.mkdir(parents=True)
    (p / "meta.json").write_text(json.dumps({"titulo": titulo, "data": data, "versiculo": verso, "colecao_id": 1,
                                             "audio": "audio.m4a", "apresentacao": "apresentacao.pdf"}, ensure_ascii=False), encoding="utf-8")
    (p / "texto.md").write_text(TEXTO, encoding="utf-8")
    (p / "licoes.md").write_text(LICOES, encoding="utf-8")
    (p / "quiz.json").write_text(json.dumps(QUIZ, ensure_ascii=False), encoding="utf-8")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "200", "-c:a", "aac", str(p / "audio.m4a")], check=True)

paginas = {}
with TestClient(main.app, follow_redirects=False) as c:
    paginas["login"] = c.get("/login").text
    paginas["cadastro"] = c.get("/cadastro").text
    assert c.post("/login", data={"email": "ana@exemplo.com", "senha": "senha-demo-123"}).status_code == 303
    c.post("/admin/colecoes", data={"nome": "Salmos para a semana", "descricao": "Um salmo por semana para ler, ouvir e viver em família."})
    c.post("/admin/colecoes", data={"nome": "Quem é Jesus?", "descricao": "Uma série para conhecer quem Jesus é."})
    with db.session() as conn:
        mid = conn.execute("SELECT id FROM members").fetchone()["id"]
        for nome in ("Pedro Souza", "Marta Souza"):
            conn.execute("INSERT INTO members (name, email, password_hash, pin, is_admin, status, created_at) VALUES (?,?,?,'',0,'ativo',?)",
                         (nome, nome.split()[0].lower() + "@exemplo.com", "x", main.agora()))
        ids = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM members")}
        for nome, texto in (("Pedro Souza", "O Salmo 23 me acompanhou a semana toda. Deus cuida mesmo!"),
                            ("Marta Souza", "Lemos juntos no café da manhã. Foi um tempo precioso.")):
            conn.execute("INSERT INTO shares (member_id, text, created_at) VALUES (?,?,?)", (ids[nome], texto, main.agora()))
    antiga, meio, nova = (d[0] for d in DEVOS)
    # a mais antiga concluída; a do meio em andamento (conteúdo feito, 1 resposta do quiz)
    for passo in ("ler",):
        c.post(f"/d/{antiga}/{passo}/concluir")
    for q in QUIZ:
        c.post(f"/d/{antiga}/quiz/responder", data={"question_id": q["id"], "escolha": q["correta"]})
    c.post(f"/d/{antiga}/praticar/concluir", data={"nota": "Deus cuidou de nós nesta semana."})
    paginas["inicio"] = c.get("/").text
    paginas["colecoes"] = c.get("/?aba=colecoes").text
    paginas["trilha"] = c.get(f"/d/{nova}").text
    paginas["ler"] = c.get(f"/d/{nova}/ler").text
    paginas["ouvir"] = c.get(f"/d/{nova}/ouvir").text
    c.post(f"/d/{nova}/ler/concluir")
    c.post(f"/d/{nova}/quiz/responder", data={"question_id": "p1", "escolha": "Cuidava de ovelhas"})
    paginas["quiz"] = c.get(f"/d/{nova}/quiz").text
    c.post(f"/d/{nova}/praticar/licao", data={"indice": "0", "feita": "1"})
    paginas["praticar"] = c.get(f"/d/{nova}/praticar").text
    paginas["trilha2"] = c.get(f"/d/{nova}").text
    paginas["inicio2"] = c.get("/").text

est = "file://" + str(RAIZ / "app" / "static") + "/"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
for nome, html in paginas.items():
    html = html.replace('"/static/', '"' + est).replace("'/static/", "'" + est)
    f = V / "html" / f"{nome}.html"
    f.write_text(html, encoding="utf-8")
    alt = 1240 if nome in ("inicio2",) else 844
    # O Chrome sem janela não aceita largura abaixo de ~500: a página vai num iframe de 390 e a foto é recortada.
    capa = V / "html" / f"_{nome}.html"
    capa.write_text(f'<!doctype html><body style="margin:0;background:#fff"><iframe src="{f.name}" style="border:0;width:390px;height:{alt}px;display:block"></iframe>', encoding="utf-8")
    saida = V / "shots" / (nome + ".png")
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--screenshot={saida}",
                    f"--window-size=600,{alt}", "--force-device-scale-factor=2", "--virtual-time-budget=3000",
                    "--allow-file-access-from-files", capa.as_uri()], check=True, capture_output=True)
    from PIL import Image
    Image.open(saida).crop((0, 0, 780, alt * 2)).save(saida)
    print(nome, "ok")
