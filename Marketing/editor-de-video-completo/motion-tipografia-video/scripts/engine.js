// Motor de tipografia em movimento para HyperFrames: composição tipográfica livre, cartelas de
// fundo texturizado, marcas à mão, camadas de frente e de trás (profundidade).
// Lê window.SPEC (cenas), window.LAYER ('front' | 'back') e window.IDENTITY (paleta, fontes e
// arquivos de marca do cliente). Nada de cor, fonte ou arquivo de marca fica fixo aqui.
// Regras mantidas: entrada palavra por palavra, saída em 4 direções que se alternam, sem easing
// linear, determinístico (timeline pausada e posicionada com seek).
(function () {
  const F = 1 / 30, WSTAG = 3 * F, XSTAG = 2 * F;
  // entrada_q / saida_q (quadros a 30 fps) no SPEC encurtam entrada e saída; padrão 24 e 14.
  const ENTER = ((window.SPEC && window.SPEC.entrada_q) || 24) * F, EXIT = ((window.SPEC && window.SPEC.saida_q) || 14) * F;
  const DIRS = [['up', 'fromBottom'], ['left', 'fromRight'], ['down', 'fromTop'], ['right', 'fromLeft']];
  const OFF = { fromBottom: [0, 60], fromTop: [0, -60], fromRight: [120, 0], fromLeft: [-120, 0] };
  const XOFF = { up: [0, -420], down: [0, 420], left: [-1200, 0], right: [1200, 0] };
  const ID = window.IDENTITY, COL = ID.palette, MK = ID.marks || {}, CARDS = ID.cards || {};
  const S = window.SPEC, LAYER = window.LAYER, root = document.getElementById('root');
  const tl = gsap.timeline({ paused: true });

  S.scenes.forEach((sc, i) => {
    const items = sc.items.filter((it) => (it.layer || 'front') === LAYER);
    const hasCard = sc.card && LAYER === 'front';
    if (!items.length && !hasCard) return;
    const enter = DIRS[(i + 3) % 4][1], exitD = DIRS[i % 4][0];
    const end = sc.end, xs = end - EXIT - 4 * F;
    const el = document.createElement('div');
    el.className = 'clip scene' + (hasCard ? ' card ' + sc.card : '') + (sc.card ? ' oncard' : '');
    el.dataset.start = sc.start.toFixed(3);
    el.dataset.duration = (end - sc.start).toFixed(3);
    root.appendChild(el);
    if (hasCard) {
      const bg = document.createElement('div');
      bg.className = 'bg';
      bg.style.backgroundImage = `url(${sc.card === 'dark' ? CARDS.dark : CARDS.light})`;
      el.appendChild(bg);
      // Fundo de cartela parado. O zoom lento antigo (1.0 -> 1.045) andava menos de 1 px por quadro e o
      // Chrome encaixava a textura no pixel: a cartela inteira trepidava, com cara de travamento.
      // Só ligue com identidade.cards.zoom e confira a cadência no overlay renderizado.
      if (CARDS.zoom) tl.fromTo(bg, { scale: 1.0 }, { scale: CARDS.zoom, duration: end - sc.start, ease: 'sine.inOut' }, sc.start);
    }
    const units = [];
    items.forEach((it) => {
      if (it.t === 'img') {
        const im = document.createElement('img');
        im.src = it.src;
        im.className = 'mark';
        Object.assign(im.style, { left: it.x + 'px', top: it.y + 'px', width: it.w + 'px', zIndex: it.z || 3, transform: `rotate(${it.rot || 0}deg)` });
        el.appendChild(im);
        tl.fromTo(im, { clipPath: 'inset(0% 100% 0% 0%)' }, { clipPath: 'inset(0% 0% 0% 0%)', duration: it.dur || 0.55, ease: 'power2.inOut' }, it.at);
        units.push([im, null]);
        return;
      }
      const line = document.createElement('div');
      line.className = 'line';
      const st = line.style;
      st.top = it.y + 'px';
      st.fontSize = it.size + 'px';
      st.fontWeight = it.wt || 800;
      st.color = COL[it.col || 'w'];
      st.fontFamily = `'${it.mono ? ID.fonts.mono.family : ID.fonts.main.family}'`;
      st.letterSpacing = (it.track !== undefined ? it.track : (it.size > 150 ? -0.045 : -0.025)) + 'em';
      st.zIndex = it.z || 5;
      if (it.al === 'r') { st.right = (1080 - it.x) + 'px'; st.textAlign = 'right'; }
      else if (it.al === 'c') { st.left = '0'; st.width = '1080px'; st.textAlign = 'center'; }
      else { st.left = it.x + 'px'; }
      if (ID.text_shadow && !sc.card) line.classList.add('shadow'); // sombra só se a identidade pedir
      const light = sc.card === 'light';
      // prefixos de palavra: * acento, ~ marca-texto, _ sublinhado, ° círculo
      line.innerHTML = it.text.split(' ').map((w) => {
        let cls = 'w', deco = '';
        while (/^[~_°*]/.test(w)) {
          const c = w[0];
          w = w.slice(1);
          if (c === '*') cls += ' accent';
          if (c === '~' && MK.marker) { cls += ' mk'; deco += `<img class="deco d-mk" src="${MK.marker}">`; }
          if (c === '_' && MK.underline_dark) deco += `<img class="deco d-ul" src="${light ? MK.underline_light : MK.underline_dark}">`;
          if (c === '°' && MK.circle_dark) deco += `<img class="deco d-ci" src="${light ? MK.circle_light : MK.circle_dark}">`;
        }
        return `<span class="${cls}">${deco}${w.replace(/&/g, '&amp;').replace(/</g, '&lt;')}</span>`;
      }).join(' ');
      el.appendChild(line);
      const spans = [...line.querySelectorAll('.w')];
      const when = (k) => (Array.isArray(it.at) ? it.at[Math.min(k, it.at.length - 1)] : it.at + k * WSTAG);
      spans.forEach((w, k) => {
        const t = when(k);
        w.querySelectorAll('.deco').forEach((d) => tl.fromTo(d, { clipPath: 'inset(0% 100% 0% 0%)' }, { clipPath: 'inset(0% 0% 0% 0%)', duration: ENTER * 0.625, ease: 'power2.inOut' }, t + ENTER * 0.375));
        units.push([w, t, it.pop, it.cut]);
      });
    });
    const o = OFF[enter];
    units.forEach(([u, t, pop, cut]) => {
      if (t === null) return;
      // cut: corta seco no quadro da palavra, já nítido e parado (sem desfoque nem assentamento)
      if (cut) { gsap.set(u, { opacity: 0 }); tl.set(u, { opacity: 1, x: 0, y: 0, scale: 1, filter: 'blur(0px)' }, t); return; }
      if (pop) tl.fromTo(u, { opacity: 0, scale: 1.25, filter: 'blur(16px)', x: 0, y: 0 }, { opacity: 1, scale: 1, filter: 'blur(0px)', duration: ENTER, ease: 'power3.out' }, t);
      else tl.fromTo(u, { x: o[0], y: o[1], opacity: 0, scale: 0.96, filter: 'blur(12px)' }, { x: 0, y: 0, opacity: 1, scale: 1, filter: 'blur(0px)', duration: ENTER, ease: 'power3.out' }, t);
    });
    // sai: 'corte' = sem animação de saída; some no corte (ex.: cartela cheia ou b-roll entra por cima)
    if (!sc.hold && sc.sai !== 'corte') {
      const e = XOFF[exitD], us = units.map((u) => u[0]);
      tl.to(us, { x: '+=' + e[0], y: '+=' + e[1], scale: 0.95, filter: 'blur(18px)', duration: EXIT, ease: 'power2.in', stagger: XSTAG }, xs);
      tl.to(us, { opacity: 0, duration: EXIT * 0.55, ease: 'power2.in', stagger: XSTAG }, xs + EXIT * 0.45);
    }
  });
  window.__timelines = window.__timelines || {};
  window.__timelines['main'] = tl;
  tl.seek(0);
})();
