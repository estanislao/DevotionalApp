/* Trilha de Fé: comportamento das telas.
 * Nenhuma página tem JavaScript embutido (nem onclick="..."): a política de conteúdo (CSP) só aceita scripts
 * deste arquivo. As telas se ligam aqui por atributos data-*:
 *   data-confirm="texto"  em <form> ou <button>: pede confirmação antes de enviar
 *   data-acao="..."       aba, fonte, slide-anterior, slide-proximo, ampliar, fechar-zoom, quiz-ir
 *   data-selecionar       seleciona o texto do campo ao tocar
 *   data-copiar="#id"     copia o valor do campo indicado
 *   data-ao-terminar      em <audio>: formulário (seletor) a enviar quando o áudio acabar
 */
(function () {
  'use strict';

  // ---------- PWA ----------
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js'));
  }

  // ---------- "Mostrar senha": um botão ao lado do último campo de senha de cada formulário ----------
  document.querySelectorAll('form').forEach((form) => {
    const campos = form.querySelectorAll('input[type=password]');
    if (!campos.length) return;
    const campo = campos[campos.length - 1].closest('.campo');   // fora de um .campo (ex.: linha em flex), vai depois do formulário
    const rotulo = document.createElement('label');
    rotulo.className = 'mostrar-senha';
    const caixa = document.createElement('input');
    caixa.type = 'checkbox';
    rotulo.append(caixa, ' Mostrar senha');
    caixa.addEventListener('change', () => {
      campos.forEach((c) => { c.type = caixa.checked ? 'text' : 'password'; });
    });
    if (campo) campo.after(rotulo); else form.after(rotulo);
  });

  // ---------- Confirmação antes de ações destrutivas ----------
  document.addEventListener('submit', (e) => {
    const msg = e.target.dataset && e.target.dataset.confirm;
    if (msg && !window.confirm(msg)) e.preventDefault();
  });
  document.addEventListener('click', (e) => {
    const botao = e.target.closest('button[data-confirm]');
    if (botao && !window.confirm(botao.dataset.confirm)) e.preventDefault();
    const campo = e.target.closest('[data-selecionar]');
    if (campo) campo.select();
  });

  // ---------- Copiar o texto de um campo (link de convite) ----------
  document.querySelectorAll('[data-copiar]').forEach((botao) => {
    botao.addEventListener('click', async () => {
      const campo = document.querySelector(botao.dataset.copiar), rotulo = botao.textContent;
      try {
        await navigator.clipboard.writeText(campo.value);
        botao.textContent = 'Copiado';
        setTimeout(() => { botao.textContent = rotulo; }, 2000);
      } catch (e) { campo.select(); }   // sem acesso à área de transferência: deixa selecionado para copiar à mão
    });
  });

  // ---------- Início: abas e pontinhos do mural ----------
  function mostrarAba(aba) {
    const abas = ['atual', 'colecoes', 'ultimas'];
    if (!abas.every((n) => document.getElementById('aba-' + n))) return;
    abas.forEach((n) => { document.getElementById('aba-' + n).style.display = n === aba ? '' : 'none'; });
    document.querySelectorAll('.tab').forEach((t) => {
      const ativo = t.dataset.aba === aba;
      t.classList.toggle('ativo', ativo);
      if (ativo) t.setAttribute('aria-current', 'page'); else t.removeAttribute('aria-current');
    });
    try { history.replaceState(null, '', aba === 'atual' ? '/' : '/?aba=' + aba); } catch (e) { /* sem histórico, tudo bem */ }
  }

  const mural = document.getElementById('partilhas-trilho'), pontos = document.getElementById('partilha-pontos');
  if (mural && pontos) {
    mural.addEventListener('scroll', () => {
      const cards = [...mural.children], meio = mural.scrollLeft + mural.clientWidth / 2;
      let i = cards.findIndex((s) => s.offsetLeft - mural.offsetLeft + s.offsetWidth > meio);
      if (i < 0) i = cards.length - 1;
      [...pontos.children].forEach((p, k) => p.classList.toggle('ativo', k === i));
    }, { passive: true });
  }

  // ---------- Ler: tamanho da letra ----------
  function mudarFonte() {
    const el = document.getElementById('texto');
    if (!el) return;
    const atual = parseInt(getComputedStyle(el).fontSize, 10);
    el.style.fontSize = (atual >= 22 ? 18 : atual + 2) + 'px';
  }

  // ---------- Slides: carrossel e ampliação ----------
  const trilho = document.getElementById('slides-trilho');
  let alvo = 1, parou, total = 0, base = '';
  const contador = document.getElementById('slides-contador');
  const zoom = document.getElementById('slide-zoom');

  function slideAtual() { return Math.min(total, Math.max(1, Math.round(trilho.scrollLeft / trilho.clientWidth) + 1)); }
  // "alvo" guarda para onde estamos indo: toques rápidos somam, em vez de ler a posição no meio da animação.
  function irSlide(delta) {
    alvo = Math.min(total, Math.max(1, alvo + delta));
    trilho.scrollTo({ left: (alvo - 1) * trilho.clientWidth, behavior: 'smooth' });
  }
  function ampliar(n) {
    document.getElementById('slide-zoom-img').src = base + n;
    zoom.hidden = false;
    document.body.style.overflow = 'hidden';
  }
  function fecharZoom() {
    if (!zoom) return;
    zoom.hidden = true;
    document.body.style.overflow = '';
  }
  if (trilho) {
    total = parseInt(trilho.dataset.total, 10);
    base = trilho.dataset.base;
    trilho.addEventListener('scroll', () => {
      if (contador) contador.textContent = slideAtual() + ' de ' + total;
      clearTimeout(parou); parou = setTimeout(() => { alvo = slideAtual(); }, 150);   // depois de deslizar com o dedo
    }, { passive: true });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') fecharZoom();
      if (e.key === 'ArrowRight') irSlide(1);
      if (e.key === 'ArrowLeft') irSlide(-1);
    });
  }

  // ---------- Ouvir: ao terminar o áudio, marca o passo e segue (o botão continua como reserva) ----------
  document.querySelectorAll('audio[data-ao-terminar]').forEach((audio) => {
    audio.addEventListener('ended', () => {
      const form = document.querySelector(audio.dataset.aoTerminar);
      if (form) form.submit();
    });
  });

  // ---------- Ouvir: player próprio (tocar/pausar, ±15 s, barra, velocidade) ----------
  document.querySelectorAll('[data-player]').forEach((box) => {
    const audio = box.querySelector('audio'), tocar = box.querySelector('[data-tocar]');
    const barra = box.querySelector('[data-barra]'), cheio = box.querySelector('[data-preenchido]');
    const atual = box.querySelector('[data-atual]'), duracao = box.querySelector('[data-duracao]');
    const velocidade = box.querySelector('[data-velocidade]');
    const hora = (t) => {
      if (!isFinite(t)) return '--:--';
      const m = Math.floor(t / 60), s = Math.floor(t % 60);
      return m + ':' + String(s).padStart(2, '0');
    };
    const atualizar = () => {
      const d = audio.duration, t = audio.currentTime, p = isFinite(d) && d > 0 ? (t / d) * 100 : 0;
      cheio.style.width = p + '%';
      barra.setAttribute('aria-valuenow', String(Math.round(p)));
      atual.textContent = hora(t);
      duracao.textContent = hora(d);
    };
    const mostrarEstado = () => {
      const tocando = !audio.paused;
      tocar.setAttribute('aria-label', tocando ? 'Pausar' : 'Tocar');
      tocar.querySelector('.ico-play').hidden = tocando;
      tocar.querySelector('.ico-pausa').hidden = !tocando;
    };
    tocar.addEventListener('click', () => { if (audio.paused) audio.play(); else audio.pause(); });
    box.querySelectorAll('[data-pulo]').forEach((b) => b.addEventListener('click', () => {
      const d = isFinite(audio.duration) ? audio.duration : Infinity;
      audio.currentTime = Math.max(0, Math.min(d, audio.currentTime + parseInt(b.dataset.pulo, 10)));
    }));
    const VELOCIDADES = [1, 1.25, 1.5, 0.75];
    velocidade.addEventListener('click', () => {
      const i = (VELOCIDADES.indexOf(audio.playbackRate) + 1) % VELOCIDADES.length;
      audio.playbackRate = VELOCIDADES[i];
      velocidade.textContent = 'Velocidade ' + VELOCIDADES[i] + 'x';
    });
    const irPara = (x) => {
      const r = barra.getBoundingClientRect();
      if (isFinite(audio.duration)) audio.currentTime = Math.max(0, Math.min(1, (x - r.left) / r.width)) * audio.duration;
    };
    barra.addEventListener('pointerdown', (e) => {
      barra.setPointerCapture(e.pointerId); irPara(e.clientX);
      const mover = (ev) => irPara(ev.clientX);
      barra.addEventListener('pointermove', mover);
      barra.addEventListener('pointerup', () => barra.removeEventListener('pointermove', mover), { once: true });
    });
    ['timeupdate', 'loadedmetadata', 'durationchange', 'ended'].forEach((n) => audio.addEventListener(n, atualizar));
    ['play', 'pause', 'ended'].forEach((n) => audio.addEventListener(n, mostrarEstado));
    atualizar();
  });

  // ---------- Praticar: cada caixinha é guardada na hora ----------
  document.querySelectorAll('input[data-licao]').forEach((caixa) => {
    caixa.addEventListener('change', () => {
      const dados = new URLSearchParams({ indice: caixa.dataset.licao, feita: caixa.checked ? '1' : '0' });
      fetch(caixa.dataset.url, { method: 'POST', body: dados, credentials: 'same-origin' })
        .then((r) => { if (!r.ok) throw new Error(); })
        .catch(() => { caixa.checked = !caixa.checked; window.alert('Não foi possível guardar agora. Tente de novo.'); });
    });
  });

  // ---------- Ler: barra de leitura acompanha a rolagem do texto ----------
  const leitura = document.getElementById('leitura'), leituraCheia = document.getElementById('leitura-cheia');
  if (leitura && leituraCheia) {
    const barra = leituraCheia.parentElement;
    const medir = () => {
      const total = leitura.scrollHeight - leitura.clientHeight;
      const p = total > 0 ? Math.min(100, Math.round((leitura.scrollTop / total) * 100)) : 100;
      leituraCheia.style.width = p + '%';
      barra.setAttribute('aria-valuenow', String(p));
    };
    leitura.addEventListener('scroll', medir, { passive: true });
    window.addEventListener('resize', medir);
    medir();
  }

  // ---------- Admin: cada arquivo mostra o nome escolhido e o que ainda falta ----------
  const linhasArquivo = document.querySelectorAll('[data-arquivo]'), faltam = document.getElementById('arq-faltam');
  if (linhasArquivo.length && faltam) {
    const contar = () => {
      const n = [...linhasArquivo].filter((l) => !l.querySelector('input').files.length).length;
      faltam.textContent = n === 0 ? 'Tudo pronto para publicar.' : n === 1 ? 'Falta 1 arquivo para publicar.' : 'Faltam ' + n + ' arquivos para publicar.';
    };
    linhasArquivo.forEach((linha) => {
      const entrada = linha.querySelector('input'), sub = linha.querySelector('[data-sub]'), botao = linha.querySelector('.arq-botao');
      entrada.addEventListener('change', () => {
        const f = entrada.files[0];
        sub.textContent = linha.dataset.tipo + ' · ' + (f ? f.name : 'falta enviar');
        botao.classList.toggle('trocar', !!f);
        botao.firstChild.textContent = f ? 'Trocar' : 'Escolher';
        contar();
      });
    });
  }

  // ---------- Quiz: uma pergunta por vez ----------
  function irPara(id) {
    document.querySelectorAll('.main > div[id]').forEach((d) => { d.style.display = 'none'; });
    const pergunta = document.getElementById(id);
    if (pergunta) pergunta.style.display = 'flex';
  }
  if (document.querySelector('.main > div[id]') && location.hash) {
    irPara(location.hash.replace('#', '').replace('-resposta', ''));
  }

  // ---------- Ações por data-acao ----------
  document.addEventListener('click', (e) => {
    const el = e.target.closest('[data-acao]');
    if (!el) return;
    switch (el.dataset.acao) {
      case 'aba': e.preventDefault(); mostrarAba(el.dataset.aba); break;
      case 'fonte': mudarFonte(); break;
      case 'slide-anterior': irSlide(-1); break;
      case 'slide-proximo': irSlide(1); break;
      case 'ampliar': ampliar(parseInt(el.dataset.n, 10)); break;
      case 'fechar-zoom': fecharZoom(); break;
      case 'quiz-ir': irPara(el.dataset.id); break;
      default: break;
    }
  });
})();
