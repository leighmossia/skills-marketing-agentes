// Fotografa cada linha de texto de uma composição do motor, já assentada (depois da entrada,
// antes da saída), sem o fundo, para medir a tinta contra a margem de segurança.
// Uso: node safezone_shots.mjs <pasta_composicao> <pasta_saida>
// Saída: <pasta_saida>/lines.json + s<cena>_l<linha>.png (RGBA). A medida é do safezone_check.py.
import { createRequire } from 'module';
import path from 'path';
import fs from 'fs';
import { execSync } from 'child_process';
// Acha o pacote hyperframes (traz o puppeteer-core): HYPERFRAMES_DIR, instalação local ou global.
const globais = () => { try { return execSync('npm root -g', { encoding: 'utf8' }).trim(); } catch { return ''; } };
const HF = [process.env.HYPERFRAMES_DIR, path.resolve('node_modules/hyperframes'), path.join(globais(), 'hyperframes')]
  .find((d) => d && fs.existsSync(path.join(d, 'package.json')));
if (!HF) { console.error('não achei o HyperFrames; defina HYPERFRAMES_DIR com a pasta do pacote'); process.exit(2); }
const require = createRequire(path.join(HF, 'package.json'));
const puppeteer = require('puppeteer-core');
const CHROME = [process.env.CHROME_BIN, process.env.HYPERFRAMES_BROWSER_PATH, '/opt/google/chrome/chrome', '/usr/bin/google-chrome',
  '/usr/bin/chromium', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find((c) => c && fs.existsSync(c));
if (!CHROME) { console.error('não achei o Chrome; defina CHROME_BIN com o caminho do executável'); process.exit(2); }
const [comp, out] = process.argv.slice(2);
if (!comp || !out) { console.error('uso: node safezone_shots.mjs <pasta_composicao> <pasta_saida>'); process.exit(2); }
fs.mkdirSync(out, { recursive: true });
const F = 1 / 30, ENTER = 24 * F, EXIT = 14 * F;
const br = await puppeteer.launch({ executablePath: CHROME, headless: true, args: ['--no-sandbox', '--allow-file-access-from-files', '--force-device-scale-factor=1'] });
try {
  const pg = await br.newPage();
  await pg.setViewport({ width: 1080, height: 1920, deviceScaleFactor: 1 });
  await pg.goto('file://' + path.resolve(comp, 'index.html'), { waitUntil: 'load' });
  await pg.evaluate(() => document.fonts.ready);
  const spec = await pg.evaluate(() => window.SPEC);
  const nScenes = await pg.evaluate(() => document.querySelectorAll('.scene').length);
  const meta = [];
  // cenas sem item na camada são puladas pelo motor: alinhar por ordem de cenas com itens
  const scenes = spec.scenes.filter((sc) => sc.items.some((it) => (it.layer || 'front') === 'front') || sc.card);
  if (scenes.length !== nScenes) throw new Error(`cenas no DOM (${nScenes}) != spec (${scenes.length})`);
  for (let i = 0; i < nScenes; i++) {
    const sc = scenes[i];
    const xs = sc.end - EXIT - 4 * F;
    const ats = sc.items.flatMap((it) => (Array.isArray(it.at) ? it.at : [it.at]));
    const t = sc.hold ? Math.min(spec.duration - 0.02, Math.max(...ats) + ENTER + 0.05) : Math.max(sc.start + 0.01, Math.min(xs - 0.02, Math.max(...ats) + ENTER + 0.05));
    const nLines = await pg.evaluate((i, t) => {
      const ss = [...document.querySelectorAll('.scene')];
      ss.forEach((s, k) => { s.style.display = k === i ? 'block' : 'none'; s.style.opacity = '1'; s.style.visibility = 'visible'; });
      document.querySelectorAll('.bg').forEach((b) => { b.style.display = 'none'; });
      window.__timelines.main.seek(t, false);
      return ss[i].querySelectorAll('.line').length;
    }, i, t);
    for (let j = 0; j < nLines; j++) {
      const text = await pg.evaluate((i, j) => {
        const ls = [...document.querySelectorAll('.scene')[i].querySelectorAll('.line')];
        ls.forEach((l, k) => { l.style.visibility = k === j ? 'visible' : 'hidden'; });
        return ls[j].textContent.trim();
      }, i, j);
      const f = `s${String(i).padStart(2, '0')}_l${String(j).padStart(2, '0')}.png`;
      await pg.screenshot({ path: path.join(out, f), omitBackground: true });
      meta.push({ scene: i, line: j, t: +t.toFixed(3), text, file: f });
    }
  }
  fs.writeFileSync(path.join(out, 'lines.json'), JSON.stringify(meta, null, 1));
  console.log(`ok ${meta.length} linhas em ${nScenes} cenas`);
} finally { await br.close(); }
