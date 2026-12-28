import subprocess, os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
V = Path(__file__).parent
(V / "quadros").mkdir(exist_ok=True); (V / "partes").mkdir(exist_ok=True)
W, H = 1080, 1920
INDIGO, LARANJA, FUNDO, TEXTO, SUAVE = "#2E2F8F", "#E0935C", "#F3F4F9", "#1B1C3A", "#5D6080"

def fonte(tam, negrito=True):
    for caminho, idx in (("/System/Library/Fonts/Avenir Next.ttc", 0 if negrito else 7), ("/System/Library/Fonts/HelveticaNeue.ttc", 1 if negrito else 0)):
        try:
            return ImageFont.truetype(caminho, tam, index=idx)
        except Exception:
            continue
    return ImageFont.load_default()

def quadro(nome, shot, rotulo, titulo, legenda, recorte=None):
    img = Image.new("RGB", (W, H), FUNDO)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, 14), fill=INDIGO)
    y = 70
    if rotulo:
        f = fonte(34)
        larg = d.textlength(rotulo, font=f)
        d.rounded_rectangle((W/2 - larg/2 - 26, y, W/2 + larg/2 + 26, y + 62), 31, fill=LARANJA)
        d.text((W/2, y + 31), rotulo, font=f, fill="#1B1C3A", anchor="mm")
    d.text((W/2, 190), titulo, font=fonte(68), fill=TEXTO, anchor="mm")
    d.text((W/2, 275), legenda, font=fonte(38, False), fill=SUAVE, anchor="mm")
    tela = Image.open(V / "shots" / f"{shot}.png").convert("RGB")
    if recorte:
        tela = tela.crop(recorte)
    alt = 1500
    larg = round(tela.width * alt / tela.height)
    tela = tela.resize((larg, alt), Image.LANCZOS)
    x, y0 = (W - larg) // 2, 350
    sombra = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sombra).rounded_rectangle((x - 6, y0 + 14, x + larg + 6, y0 + alt + 26), 56, fill=(30, 30, 80, 70))
    img.paste(Image.alpha_composite(img.convert("RGBA"), sombra.filter(ImageFilter.GaussianBlur(22))).convert("RGB"))
    masc = Image.new("L", (larg, alt), 0)
    ImageDraw.Draw(masc).rounded_rectangle((0, 0, larg, alt), 48, fill=255)
    img.paste(tela, (x, y0), masc)
    ImageDraw.Draw(img).rounded_rectangle((x - 3, y0 - 3, x + larg + 3, y0 + alt + 3), 50, outline="#C9CCE6", width=3)
    img.save(V / "quadros" / f"{nome}.png")

# (áudio, [(quadro, fração do tempo)])
quadro("01", "login", "", "Trilha de Fé", "Como funciona")
quadro("02", "cadastro", "Passo 1", "Crie a sua conta", "Com o código de convite que você recebeu")
quadro("03", "inicio", "Passo 2", "Tela inicial", "A devocional da vez e o seu progresso")
quadro("04", "trilha", "Passo 3", "Três atividades", "Conteúdo, quiz e prática")
quadro("05a", "ouvir", "Atividade 1", "Conteúdo", "Slides, áudio ou texto: basta um")
quadro("05b", "ler", "Atividade 1", "Conteúdo", "Ao terminar, toque em Concluído")
quadro("06", "quiz", "Atividade 2", "Quiz", "A explicação aparece a cada resposta")
quadro("07", "praticar", "Atividade 3", "Praticar", "Lições da semana e a sua anotação")
quadro("08", "colecoes", "", "Coleções e Últimas", "As séries e as devocionais mais recentes")
quadro("09", "inicio2", "", "Encorajamento", "Uma palavra para encorajar os demais membros", recorte=(0, 792, 780, 2480))
quadro("10", "login", "", "Trilha de Fé", "Um passo de cada vez, juntos")
ROTEIRO = [("01", [("01", 1)]), ("02", [("02", 1)]), ("03", [("03", 1)]), ("04", [("04", 1)]), ("05", [("05a", .62), ("05b", .38)]),
           ("06", [("06", 1)]), ("07", [("07", 1)]), ("08", [("08", 1)]), ("09", [("09", 1)]), ("10", [("10", 1)])]
ANTES, DEPOIS = 0.45, 0.75
def dur(f):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)]))
lista = []
for audio, quadros in ROTEIRO:
    a = V / "audio" / f"{audio}.mp3"
    total = dur(a) + ANTES + DEPOIS + (1.0 if audio == "10" else 0)
    entradas, filtros, n = [], [], len(quadros)
    for i, (q, fr) in enumerate(quadros):
        entradas += ["-loop", "1", "-t", f"{total * fr:.3f}", "-i", str(V / "quadros" / f"{q}.png")]
    conc = "".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0,fps=25,format=yuv420p[v]"
    saida = V / "partes" / f"{audio}.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *entradas, "-i", str(a), "-filter_complex",
                    f"{conc};[{n}:a]adelay={int(ANTES*1000)}:all=1,apad,aresample=44100[a]", "-map", "[v]", "-map", "[a]",
                    "-t", f"{total:.3f}", "-c:v", "libx264", "-tune", "stillimage", "-crf", "24", "-preset", "slow",
                    "-c:a", "aac", "-b:a", "96k", "-ac", "1", str(saida)], check=True)
    lista.append(f"file '{saida}'")
(V / "lista.txt").write_text("\n".join(lista))
final = V / "como-funciona.mp4"
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(V / "lista.txt"), "-c", "copy",
                "-movflags", "+faststart", str(final)], check=True)
print(final, round(dur(final), 1), "s", round(os.path.getsize(final) / 1e6, 2), "MB")
# capa do vídeo (poster) e quadros para conferir
Image.open(V / "quadros" / "01.png").resize((540, 960), Image.LANCZOS).save(V / "como-funciona.jpg", quality=82)
