#!/usr/bin/env python3
"""Gera os 5 materiais de uma devocional a partir de um documento de tema e (opcional) publica no app.

  tema.md  ──Claude──▶ texto.md, licoes.md, quiz.json, meta.json
           └─NotebookLM─▶ audio.m4a + rascunho dos slides
  tema.md + texto.md + slides do NotebookLM ──Claude──▶ apresentacao.pdf (final)

Uso:
  python tools/gerar_devocional.py tema.md --data 2026-12-07 [--colecao "Nome"] [--publicar]
  python tools/gerar_devocional.py tema.md --publicar-pasta saida/<pasta>   # publica uma pasta já conferida

Dentro do tema.md você pode (opcional):
  Coleção: Nome da coleção          (usa a existente com esse nome ou cria uma nova ao publicar)
  Descrição da coleção: texto       (só usada se a coleção for criada)
  Áudio-formato: aprofundado|resumo|critica|debate
  Áudio-duração: curto|padrao|longo
  ## Orientações para o áudio       (o que os apresentadores devem focar; vira o campo
                                     "What should the AI hosts focus on" do NotebookLM)
  ...texto livre até o próximo "##" ou o fim do arquivo

Variáveis de ambiente:
  OPENROUTER_API_KEY                obrigatória (https://openrouter.ai/keys)
  DEVOCIONAL_MODEL                  opcional (padrão: anthropic/claude-sonnet-5.5)
  PUBLICAR_URL / PUBLICAR_EMAIL / PUBLICAR_SENHA   só com --publicar (conta de admin do app)
Primeira vez com o NotebookLM:  notebooklm login   (depois a sessão fica salva)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

MODELO = os.environ.get("DEVOCIONAL_MODEL", "anthropic/claude-sonnet-5.5")   # id do OpenRouter
OPENROUTER_URL = os.environ.get("OPENROUTER_URL", "https://openrouter.ai/api/v1/chat/completions")


def chamar_claude(sistema: str, partes: list[dict], max_tokens: int) -> str:
    """Chama o Claude pelo OpenRouter. `partes`: [{"type":"text","text":...} | {"type":"image","b64":...}]."""
    import httpx

    chave = os.environ.get("OPENROUTER_API_KEY", "")
    if not chave:
        raise SystemExit("Defina OPENROUTER_API_KEY (chave do OpenRouter).")
    conteudo = [{"type": "text", "text": p["text"]} if p["type"] == "text" else
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + p["b64"]}} for p in partes]
    corpo = {"model": MODELO, "max_tokens": max_tokens,
             "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": conteudo}]}
    r = httpx.post(OPENROUTER_URL, json=corpo, timeout=180,
                   headers={"Authorization": f"Bearer {chave}", "X-Title": "Trilha de Fe - gerador"})
    if r.status_code != 200:
        raise SystemExit(f"OpenRouter recusou ({r.status_code}): {r.text[:300]}")
    return r.json()["choices"][0]["message"]["content"] or ""

PROMPT_SISTEMA = """Você escreve devocionais cristãs em português do Brasil para uma família com crianças e adultos.
Tom: acolhedor, simples, fiel ao texto bíblico, sem moralismo. Cite apenas versículos que você tem certeza que existem.

Responda SOMENTE com um objeto JSON (sem texto fora dele, sem cercas de código) com estas chaves:
- "titulo": string curta (até 80 caracteres).
- "versiculo": referência principal, ex.: "João 1:14".
- "texto_md": texto de reflexão em Markdown (350 a 600 palavras), com um título ## e parágrafos curtos.
- "licoes": lista de 5 a 6 strings, atividades de reflexão para a semana, para fazer em família. Siga este estilo:
    "Leiam juntos, em voz alta, João 1:14 e Lucas 19:10."
    "Conversem: qual das três características de Jesus mais chamou a sua atenção? Por quê?"
    "Escolham uma situação desta semana em que vocês precisam pedir coragem a Jesus, e peçam isso em oração."
    "Terminem juntos, agradecendo a Jesus em oração por tudo o que Ele fez e continua fazendo por nós."
  A primeira é uma leitura bíblica e a última, uma oração.
- "quiz": lista de 6 perguntas de múltipla escolha, cada uma {"id": "q1", "pergunta": str, "opcoes": [4 strings], "correta": string idêntica a uma das opcoes, "explicacao": str}.
  O quiz deve ser DESAFIADOR, não uma checagem óbvia. Regras:
    * Misture níveis: 2 de detalhe do texto bíblico (quem, o quê, a ordem dos fatos, uma palavra exata), 2 de interpretação (o que o episódio ensina, por que Jesus agiu assim) e 2 de aplicação à vida da família.
    * As 3 opções erradas precisam ser plausíveis: confusões comuns, detalhes de outros episódios ou meias-verdades. Nada de opção absurda ou piada.
    * Opções de tamanho parecido; a correta não pode ser a mais longa nem a mais detalhada.
    * Varie a posição da correta (não a deixe sempre em primeiro ou em último).
    * Não copie a frase do texto como resposta: reformule a pergunta para exigir ter entendido.
    * A "explicacao" diz por que a certa está certa e por que a mais tentadora está errada.
- "roteiro_audio": instruções (3 a 5 frases) para o podcast de dois apresentadores: público, tom, pontos a destacar.
"""


def slugify(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()


def extrair_json(texto: str) -> dict:
    texto = texto.strip()
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto)
    return json.loads(texto)


def extrair_diretivas(tema: str) -> dict:
    """Lê do tema.md: Coleção, Descrição da coleção, Áudio-formato, Áudio-duração e a seção de orientações do áudio."""
    def campo(*nomes: str) -> str:
        for n in nomes:
            m = re.search(rf"^\s*{n}\s*:\s*(.+?)\s*$", tema, re.I | re.M)
            if m:
                return m.group(1).strip()
        return ""

    m = re.search(r"^##\s*Orienta[cç][oõ]es para o [aá]udio\s*$(.*?)(?=^##\s|\Z)", tema, re.I | re.M | re.S)
    return {"colecao": campo("Cole[cç][aã]o"), "colecao_descricao": campo("Descri[cç][aã]o da cole[cç][aã]o"),
            "audio_formato": campo("[AÁ]udio-formato"), "audio_duracao": campo("[AÁ]udio-dura[cç][aã]o"),
            "audio_orientacoes": (m.group(1).strip() if m else "")}


FORMATOS_AUDIO = {"aprofundado": "DEEP_DIVE", "resumo": "BRIEF", "critica": "CRITIQUE", "crítica": "CRITIQUE", "debate": "DEBATE"}
DURACOES_AUDIO = {"curto": "SHORT", "padrao": "DEFAULT", "padrão": "DEFAULT", "longo": "LONG"}


def gerar_conteudo(tema: str) -> dict:
    ultimo_erro = ""
    for tentativa in range(3):
        mensagem = f"Documento do tema:\n\n{tema}"
        if ultimo_erro:
            mensagem += f"\n\nA resposta anterior foi recusada: {ultimo_erro}\nCorrija e responda só com o JSON."
        bruto = chamar_claude(PROMPT_SISTEMA, [{"type": "text", "text": mensagem}], 6000)
        try:
            dados = extrair_json(bruto)
            validar(dados)
            return dados
        except (json.JSONDecodeError, ValueError) as e:
            ultimo_erro = str(e)
            print(f"  tentativa {tentativa + 1}: {ultimo_erro}", file=sys.stderr)
    raise SystemExit(f"Não consegui gerar um conteúdo válido: {ultimo_erro}")


def validar(d: dict) -> None:
    from app.content import validar_quiz   # mesma checagem que o app faz ao publicar

    for chave in ("titulo", "versiculo", "texto_md", "licoes", "quiz", "roteiro_audio"):
        if chave not in d:
            raise ValueError(f"falta a chave '{chave}'")
    if not (isinstance(d["licoes"], list) and 3 <= len(d["licoes"]) <= 8 and all(isinstance(x, str) for x in d["licoes"])):
        raise ValueError("'licoes' deve ser uma lista de 3 a 8 textos")
    validar_quiz(json.dumps(d["quiz"], ensure_ascii=False).encode("utf-8"))


def escrever_textos(pasta: Path, d: dict, data: str, colecao_id: int | None, colecao: str = "", colecao_desc: str = "") -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "texto.md").write_text(d["texto_md"].strip() + "\n", encoding="utf-8")
    licoes = "# Lições para esta semana\n\nMarque cada uma quando colocar em prática.\n\n" + \
             "\n".join(f"- {x.strip()}" for x in d["licoes"]) + "\n"
    (pasta / "licoes.md").write_text(licoes, encoding="utf-8")
    (pasta / "quiz.json").write_text(json.dumps(d["quiz"], ensure_ascii=False, indent=2), encoding="utf-8")
    meta = {"titulo": d["titulo"][:120], "data": data, "versiculo": d["versiculo"][:120], "colecao_id": colecao_id}
    if colecao:   # só o gerador usa: vira colecao_id ao publicar (acha ou cria a coleção)
        meta.update({"colecao_gerador": colecao, "colecao_descricao": colecao_desc})
    (pasta / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


async def gerar_midia_notebooklm(pasta: Path, tema: str, d: dict, dir_: dict) -> None:
    """Cria um notebook, gera áudio (podcast) e apresentação e baixa os arquivos. Biblioteca NÃO oficial."""
    from notebooklm import AudioFormat, AudioLength, NotebookLMClient

    async with NotebookLMClient.from_storage() as client:
        nb = await client.notebooks.create(f"Devocional {d['titulo']}"[:100])
        fonte = f"{tema}\n\n---\n\n{d['texto_md']}"
        await client.sources.add_text(nb.id, d["titulo"], fonte, wait=True)

        # Orientações escritas por você no tema.md têm prioridade sobre as que o Claude sugeriu.
        orientacoes = dir_["audio_orientacoes"] or d["roteiro_audio"]
        formato = getattr(AudioFormat, FORMATOS_AUDIO[dir_["audio_formato"].lower()]) if dir_["audio_formato"] else None
        duracao = getattr(AudioLength, DURACOES_AUDIO[dir_["audio_duracao"].lower()]) if dir_["audio_duracao"] else None
        audio = await client.artifacts.generate_audio(nb.id, instructions=orientacoes, language="pt-BR",
                                                      audio_format=formato, audio_length=duracao)
        slides = await client.artifacts.generate_slide_deck(
            nb.id, instructions="Apresentação em português do Brasil, linguagem simples para família, "
                                "um versículo por slide quando fizer sentido.", language="pt-BR")
        await client.artifacts.wait_for_completion(nb.id, audio.task_id, timeout=900)
        await client.artifacts.download_audio(nb.id, str(pasta / "audio.m4a"))
        await client.artifacts.wait_for_completion(nb.id, slides.task_id, timeout=900)
        await client.artifacts.download_slide_deck(nb.id, str(pasta / "apresentacao-notebooklm.pdf"), output_format="pdf")


PROMPT_SLIDES = """Você cria a apresentação final de uma devocional cristã em família, em português do Brasil.
Insumos: (1) documento de tema, (2) texto de reflexão, (3) rascunho de slides do NotebookLM (imagens, se houver).
Use o rascunho como inspiração de estrutura, mas o resultado é seu: fiel ao tema e ao texto, linguagem simples.
Responda SOMENTE com JSON: {"slides": [...]} com 8 a 12 slides. Cada slide:
  {"tipo": "capa"|"conteudo"|"versiculo"|"pergunta"|"encerramento", "titulo": str (até 60 caracteres),
   "texto": str (opcional, até 220 caracteres; no tipo "versiculo" é o versículo e "titulo" a referência),
   "topicos": [até 4 strings curtas, opcional]}
Primeiro slide "capa", último "encerramento" (com uma oração ou convite à prática). Cite só versículos que existam."""


def _paginas_como_imagens(pdf: Path, maximo: int = 14) -> list[str]:
    """Páginas do PDF do NotebookLM em JPEG base64, para o Claude enxergar o rascunho."""
    import base64
    import io

    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(pdf))
    saida = []
    for i in range(min(len(doc), maximo)):
        img = doc[i].render(scale=0.8).to_pil().convert("RGB")
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=70)
        saida.append(base64.b64encode(buf.getvalue()).decode())
    return saida


def planejar_slides(tema: str, texto_md: str, rascunho: Path | None) -> list[dict]:
    conteudo: list[dict] = [{"type": "text", "text": f"## Documento de tema\n{tema}\n\n## Texto de reflexão\n{texto_md}"}]
    if rascunho and rascunho.exists():
        conteudo.append({"type": "text", "text": "## Rascunho de slides do NotebookLM (páginas)"})
        for b64 in _paginas_como_imagens(rascunho):
            conteudo.append({"type": "image", "b64": b64})
    ultimo = ""
    for tentativa in range(3):
        extra = [{"type": "text", "text": f"A resposta anterior falhou: {ultimo}. Responda só o JSON."}] if ultimo else []
        try:
            slides = extrair_json(chamar_claude(PROMPT_SLIDES, conteudo + extra, 4000))["slides"]
            if not (isinstance(slides, list) and 4 <= len(slides) <= 20 and all(isinstance(x, dict) and x.get("titulo") for x in slides)):
                raise ValueError("lista de slides inválida")
            return slides
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            ultimo = str(e)
            print(f"  slides, tentativa {tentativa + 1}: {ultimo}", file=sys.stderr)
    raise SystemExit(f"Não consegui planejar os slides: {ultimo}")


def desenhar_pdf(slides: list[dict], destino: Path) -> None:
    """PDF 16:9 simples e legível no celular (fontes padrão do PDF; cobrem o português)."""
    from reportlab.lib.colors import HexColor
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import simpleSplit

    W, H = 1280, 720
    c = canvas.Canvas(str(destino), pagesize=(W, H))
    fundo, claro, ouro = HexColor("#1f3a5f"), HexColor("#ffffff"), HexColor("#e8c26b")

    def texto(x, y, s, fonte, tam, cor, largura, entre=1.25, centro=False):
        c.setFillColor(cor)
        c.setFont(fonte, tam)
        for linha in simpleSplit(s, fonte, tam, largura):
            c.drawCentredString(W / 2, y, linha) if centro else c.drawString(x, y, linha)
            y -= tam * entre
        return y

    for n, sl in enumerate(slides, 1):
        tipo = sl.get("tipo", "conteudo")
        destaque = tipo in ("capa", "versiculo", "encerramento")
        c.setFillColor(fundo if destaque else claro)
        c.rect(0, 0, W, H, stroke=0, fill=1)
        cor_t = claro if destaque else fundo
        c.setFillColor(ouro)
        c.rect(0, 0, 18, H, stroke=0, fill=1)
        titulo, corpo, topicos = str(sl["titulo"]), str(sl.get("texto") or ""), [str(t) for t in sl.get("topicos") or []][:4]
        if tipo in ("capa", "versiculo", "encerramento"):
            y = H * 0.62
            if tipo == "versiculo" and corpo:
                y = texto(0, y, "\u201c" + corpo.strip("\u201c\u201d\"") + "\u201d", "Times-Italic", 46, cor_t, W - 260, centro=True)
                texto(0, y - 20, titulo, "Helvetica-Bold", 34, ouro, W - 260, centro=True)
            else:
                y = texto(0, y, titulo, "Helvetica-Bold", 60, cor_t, W - 240, centro=True)
                if corpo:
                    texto(0, y - 20, corpo, "Helvetica", 32, ouro, W - 260, centro=True)
        else:
            y = texto(90, H - 120, titulo, "Helvetica-Bold", 48, cor_t, W - 180)
            y -= 20
            if corpo:
                y = texto(90, y, corpo, "Helvetica", 32, HexColor("#333333"), W - 180) - 14
            for t in topicos:
                c.setFillColor(ouro)
                c.circle(100, y + 11, 7, stroke=0, fill=1)
                y = texto(125, y, t, "Helvetica", 32, HexColor("#333333"), W - 240) - 14
        c.setFillColor(ouro if destaque else HexColor("#999999"))
        c.setFont("Helvetica", 16)
        c.drawRightString(W - 40, 30, f"{n}/{len(slides)}")
        c.showPage()
    c.save()


def gerar_apresentacao_final(pasta: Path, tema: str, texto_md: str) -> None:
    slides = planejar_slides(tema, texto_md, pasta / "apresentacao-notebooklm.pdf")
    (pasta / "slides.json").write_text(json.dumps(slides, ensure_ascii=False, indent=2), encoding="utf-8")
    desenhar_pdf(slides, pasta / "apresentacao.pdf")


def resolver_colecao(http, nome: str, descricao: str) -> int:
    """Acha a coleção pelo nome (sem diferenciar maiúsculas) ou cria uma nova. Devolve o id."""
    import html

    def listar() -> dict[str, int]:
        pagina = http.get("/admin").text
        sel = re.search(r'<select id="colecao_id".*?</select>', pagina, re.S)
        achados = re.findall(r'<option value="(\d+)">(.*?)</option>', sel.group(0) if sel else "", re.S)
        return {html.unescape(n).strip().lower(): int(i) for i, n in achados}

    existentes = listar()
    chave = nome.strip().lower()
    if chave in existentes:
        print(f"    coleção existente: {nome} (id {existentes[chave]})")
        return existentes[chave]
    r = http.post("/admin/colecoes", data={"nome": nome.strip(), "descricao": descricao})
    existentes = listar()
    if r.status_code not in (302, 303) or chave not in existentes:
        raise SystemExit(f"Não consegui criar a coleção '{nome}'. Crie em /admin/colecoes e tente de novo.")
    print(f"    coleção criada: {nome} (id {existentes[chave]})")
    return existentes[chave]


def publicar(pasta: Path) -> None:
    import httpx

    url = os.environ.get("PUBLICAR_URL", "").rstrip("/")
    email, senha = os.environ.get("PUBLICAR_EMAIL", ""), os.environ.get("PUBLICAR_SENHA", "")
    if not (url and email and senha):
        raise SystemExit("Defina PUBLICAR_URL, PUBLICAR_EMAIL e PUBLICAR_SENHA para publicar.")
    for nome in ("texto.md", "licoes.md", "quiz.json", "audio.m4a", "apresentacao.pdf", "meta.json"):
        if not (pasta / nome).is_file():
            raise SystemExit(f"Falta {nome} em {pasta}.")
    meta = json.loads((pasta / "meta.json").read_text(encoding="utf-8"))
    with httpx.Client(base_url=url, timeout=300, follow_redirects=False) as http:
        r = http.post("/login", data={"email": email, "senha": senha})
        if r.status_code != 303 or r.headers.get("location") != "/":
            raise SystemExit("Login recusado pelo app (conferir e-mail/senha de admin).")
        colecao_id = meta.get("colecao_id")
        if meta.get("colecao_gerador"):
            colecao_id = resolver_colecao(http, meta["colecao_gerador"], meta.get("colecao_descricao", ""))
        arquivos = {
            "texto": ("texto.md", (pasta / "texto.md").read_bytes()),
            "audio": ("audio.m4a", (pasta / "audio.m4a").read_bytes()),
            "apresentacao": ("apresentacao.pdf", (pasta / "apresentacao.pdf").read_bytes()),
            "quiz": ("quiz.json", (pasta / "quiz.json").read_bytes()),
            "licoes": ("licoes.md", (pasta / "licoes.md").read_bytes()),
        }
        campos = {"titulo": meta["titulo"], "data": meta["data"], "versiculo": meta["versiculo"],
                  "colecao_id": str(colecao_id or "")}
        r = http.post("/admin/publicar", data=campos, files=arquivos)
        if r.status_code == 303:
            print(f"Enviado. Confira em {url}/admin (mensagem de sucesso ou erro) e na página inicial.")
        else:
            print(f"Resposta inesperada do app: {r.status_code}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tema", type=Path, help="documento com tema, versículo e abordagem (.md ou .txt)")
    ap.add_argument("--data", default=date.today().isoformat(), help="AAAA-MM-DD (padrão: hoje)")
    ap.add_argument("--colecao-id", type=int, default=None, help="id de uma coleção existente")
    ap.add_argument("--colecao", default="", help='nome da coleção (usa a existente ou cria); também vale "Coleção:" no tema.md')
    ap.add_argument("--publicar-pasta", type=Path, metavar="PASTA", help="publica uma pasta já gerada e conferida, sem gerar de novo")
    ap.add_argument("--saida", type=Path, default=RAIZ / "saida", help="onde montar a pasta (padrão: ./saida)")
    ap.add_argument("--sem-midia", action="store_true", help="só texto, lições e quiz (pula NotebookLM e slides)")
    ap.add_argument("--so-slides", type=Path, metavar="PASTA", help="refaz só a apresentação final de uma pasta já gerada")
    ap.add_argument("--publicar", action="store_true", help="envia ao app depois de gerar tudo")
    a = ap.parse_args()
    if a.publicar_pasta:
        publicar(a.publicar_pasta)
        return
    if a.so_slides:
        gerar_apresentacao_final(a.so_slides, a.tema.read_text(encoding="utf-8"),
                                 (a.so_slides / "texto.md").read_text(encoding="utf-8"))
        print("Apresentação refeita em", a.so_slides / "apresentacao.pdf")
        return

    datetime.strptime(a.data, "%Y-%m-%d")
    tema = a.tema.read_text(encoding="utf-8")
    dir_ = extrair_diretivas(tema)
    if dir_["audio_formato"] and dir_["audio_formato"].lower() not in FORMATOS_AUDIO:
        raise SystemExit(f"Áudio-formato inválido. Use: {', '.join(sorted(set(FORMATOS_AUDIO)))}")
    if dir_["audio_duracao"] and dir_["audio_duracao"].lower() not in DURACOES_AUDIO:
        raise SystemExit(f"Áudio-duração inválida. Use: {', '.join(sorted(set(DURACOES_AUDIO)))}")
    colecao = a.colecao or dir_["colecao"]
    print("1/3 Gerando texto, lições e quiz com o Claude…")
    d = gerar_conteudo(tema)
    pasta = a.saida / f"{a.data}-{slugify(d['titulo'])}"
    escrever_textos(pasta, d, a.data, a.colecao_id, colecao, dir_["colecao_descricao"])
    print(f"    ok: {d['titulo']} ({d['versiculo']})")

    if not a.sem_midia:
        print("2/3 Gerando áudio e apresentação no NotebookLM (alguns minutos)…")
        asyncio.run(gerar_midia_notebooklm(pasta, tema, d, dir_))
        print("    Claude montando a apresentação final (tema + texto + slides do NotebookLM)…")
        gerar_apresentacao_final(pasta, tema, d["texto_md"])
    print(f"3/3 Pasta pronta em {pasta}")
    if a.publicar:
        if a.sem_midia:
            raise SystemExit("--publicar precisa da mídia: tire o --sem-midia.")
        publicar(pasta)


if __name__ == "__main__":
    main()
