// Motor de Arte Procedural SVG e Gerador de Card 9:16 para Stories

export const FONT_OPTIONS = [
  { id: 'serif', label: 'Serifada clássica', css: "'Cormorant Garamond', Georgia, serif" },
  { id: 'typewriter', label: 'Máquina de escrever', css: "'Courier Prime', 'Courier New', monospace" },
  { id: 'modern', label: 'Moderna limpa', css: "'Plus Jakarta Sans', system-ui, sans-serif" },
  { id: 'handwritten', label: 'Manuscrita elegante', css: "'Caveat', cursive" },
];

export const DEFAULT_STYLE = {
  customColors: false,
  poemColor: '#2A231B',
  authorColor: '#6E6254',
  cardBg: '#FFFDF7',
  accentColor: '#8C5A3C',
  fontFamily: 'serif',
};

export function getFontCss(fontId) {
  const found = FONT_OPTIONS.find((f) => f.id === fontId);
  return found ? found.css : FONT_OPTIONS[0].css;
}

export function normalizeTextToken(str) {
  return String(str || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .trim();
}

// PRNG determinístico (Mulberry32) para gerar variações reproduzíveis via seed
function mulberry32(seedInput) {
  let a = (Number(seedInput) || 1) >>> 0;
  if (a === 0) a = 1337;
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function randRange(rng, min, max) {
  return min + rng() * (max - min);
}

function fmt(num) {
  return Number(num).toFixed(2);
}

const THEME_KEYWORDS = {
  butterfly: ['borboleta', 'borboletas', 'asas', 'asa', 'voo', 'voar', 'metamorfose', 'casulo', 'mariposa', 'butterfly'],
  love: ['amor', 'coracao', 'coracoes', 'paixao', 'afeto', 'beijo', 'saudade', 'abraco', 'romance', 'amar', 'love', 'heart'],
  night: ['noite', 'lua', 'luar', 'estrelas', 'estrela', 'ceu', 'universo', 'cosmos', 'sonho', 'sonhos', 'madrugada', 'escuro', 'night', 'moon', 'stars'],
  sea: ['mar', 'agua', 'oceano', 'rio', 'chuva', 'onda', 'ondas', 'lagrima', 'lagrimas', 'barco', 'navio', 'mare', 'sea', 'water', 'rain'],
  flower: ['flor', 'flores', 'natureza', 'arvore', 'arvores', 'folha', 'folhas', 'jardim', 'rosa', 'raiz', 'primavera', 'vento', 'semente', 'flower', 'nature'],
  time: ['tempo', 'relogio', 'hora', 'horas', 'memoria', 'memorias', 'passado', 'futuro', 'ampulheta', 'instante', 'eternidade', 'time', 'clock'],
  city: ['cidade', 'rua', 'ruas', 'urbano', 'urbana', 'predio', 'predios', 'poste', 'esquina', 'asfalto', 'janela', 'trem', 'metro', 'city', 'street'],
};

function detectThemes(tagsInput) {
  const list = Array.isArray(tagsInput)
    ? tagsInput
    : String(tagsInput || '').split(/[,;|]+/);

  const normalizedTags = list.map(normalizeTextToken).filter(Boolean);
  const scores = {};

  for (const tag of normalizedTags) {
    for (const [theme, words] of Object.entries(THEME_KEYWORDS)) {
      for (const word of words) {
        if (tag === word || tag.includes(word) || word.includes(tag)) {
          scores[theme] = (scores[theme] || 0) + (tag === word ? 2 : 1);
        }
      }
    }
  }

  return Object.entries(scores)
    .sort((a, b) => b[1] - a[1])
    .map((entry) => entry[0]);
}

function drawParticles(rng, color, count, xMin, xMax, yMin, yMax) {
  let out = '';
  for (let i = 0; i < count; i++) {
    const cx = randRange(rng, xMin, xMax);
    const cy = randRange(rng, yMin, yMax);
    const r = randRange(rng, 0.9, 2.6);
    const op = randRange(rng, 0.2, 0.65);
    out += `<circle cx="${fmt(cx)}" cy="${fmt(cy)}" r="${fmt(r)}" fill="${color}" opacity="${fmt(op)}" />`;
  }
  return out;
}

function renderButterfly(rng, primary, secondary) {
  const cx = 200 + randRange(rng, -10, 10);
  const cy = 102 + randRange(rng, -6, 6);
  const span = randRange(rng, 58, 76);
  const upperH = randRange(rng, 44, 58);
  const lowerH = randRange(rng, 32, 44);
  const tilt = randRange(rng, -8, 8);

  const buildWingSide = (dir) => {
    const sx = dir;
    const ux1 = cx + sx * span * 0.45;
    const uy1 = cy - upperH * 1.15;
    const ux2 = cx + sx * span * 1.08;
    const uy2 = cy - upperH * 0.65;
    const uxEnd = cx + sx * span * 0.72;
    const uyEnd = cy + 6;

    const lx1 = cx + sx * span * 0.78;
    const ly1 = cy + 12;
    const lx2 = cx + sx * span * 0.64;
    const ly2 = cy + lowerH * 1.12;
    const lxEnd = cx + sx * 6;
    const lyEnd = cy + lowerH * 0.45;

    const veinX = cx + sx * span * 0.56;
    const veinY = cy - upperH * 0.42;

    return `
      <path d="M ${fmt(cx)} ${fmt(cy - 6)} C ${fmt(ux1)} ${fmt(uy1)}, ${fmt(ux2)} ${fmt(uy2)}, ${fmt(uxEnd)} ${fmt(uyEnd)} Q ${fmt(cx + sx * span * 0.3)} ${fmt(cy + 10)} ${fmt(cx)} ${fmt(cy + 2)} Z"
            fill="${primary}" fill-opacity="0.14" stroke="${primary}" stroke-width="1.6" />
      <path d="M ${fmt(cx)} ${fmt(cy + 4)} C ${fmt(lx1)} ${fmt(ly1)}, ${fmt(lx2)} ${fmt(ly2)}, ${fmt(lxEnd)} ${fmt(lyEnd)} Z"
            fill="${secondary}" fill-opacity="0.12" stroke="${primary}" stroke-width="1.4" />
      <path d="M ${fmt(cx)} ${fmt(cy - 2)} Q ${fmt(cx + sx * span * 0.3)} ${fmt(cy - upperH * 0.35)} ${fmt(veinX)} ${fmt(veinY)}"
            fill="none" stroke="${secondary}" stroke-width="1" opacity="0.65" />
      <circle cx="${fmt(cx + sx * span * 0.62)}" cy="${fmt(cy - upperH * 0.34)}" r="${fmt(randRange(rng, 2.5, 4.5))}"
              fill="none" stroke="${primary}" stroke-width="1.1" opacity="0.7" />
    `;
  };

  const antSpread = randRange(rng, 14, 24);
  return `
    <g transform="rotate(${fmt(tilt)} ${fmt(cx)} ${fmt(cy)})">
      <path d="M ${fmt(cx - 110)} ${fmt(cy + 36)} Q ${fmt(cx - 45)} ${fmt(cy + 48)} ${fmt(cx)} ${fmt(cy + 22)}"
            fill="none" stroke="${secondary}" stroke-width="1" stroke-dasharray="3 4" opacity="0.55" />
      ${buildWingSide(-1)}
      ${buildWingSide(1)}
      <line x1="${fmt(cx)}" y1="${fmt(cy - 18)}" x2="${fmt(cx)}" y2="${fmt(cy + 24)}"
            stroke="${primary}" stroke-width="2.2" stroke-linecap="round" />
      <path d="M ${fmt(cx)} ${fmt(cy - 18)} Q ${fmt(cx - antSpread * 0.5)} ${fmt(cy - 38)} ${fmt(cx - antSpread)} ${fmt(cy - 40)}"
            fill="none" stroke="${primary}" stroke-width="1.2" stroke-linecap="round" />
      <path d="M ${fmt(cx)} ${fmt(cy - 18)} Q ${fmt(cx + antSpread * 0.5)} ${fmt(cy - 38)} ${fmt(cx + antSpread)} ${fmt(cy - 40)}"
            fill="none" stroke="${primary}" stroke-width="1.2" stroke-linecap="round" />
      <circle cx="${fmt(cx - antSpread)}" cy="${fmt(cy - 40)}" r="1.8" fill="${primary}" />
      <circle cx="${fmt(cx + antSpread)}" cy="${fmt(cy - 40)}" r="1.8" fill="${primary}" />
    </g>
    ${drawParticles(rng, secondary, 10, 45, 355, 22, 178)}
  `;
}

function renderLove(rng, primary, secondary) {
  const cx = 200 + randRange(rng, -8, 8);
  const cy = 100;
  const s = randRange(rng, 0.88, 1.12);
  const offset = randRange(rng, 6, 13);

  const heartPath = (x, y, scale) => {
    const w = 44 * scale;
    const h = 42 * scale;
    return `M ${fmt(x)} ${fmt(y + h * 0.65)}
            C ${fmt(x - w * 1.15)} ${fmt(y + h * 0.05)}, ${fmt(x - w * 0.85)} ${fmt(y - h * 0.85)}, ${fmt(x)} ${fmt(y - h * 0.28)}
            C ${fmt(x + w * 0.85)} ${fmt(y - h * 0.85)}, ${fmt(x + w * 1.15)} ${fmt(y + h * 0.05)}, ${fmt(x)} ${fmt(y + h * 0.65)} Z`;
  };

  let ripples = '';
  for (let i = 1; i <= 3; i++) {
    const r = 34 + i * 18;
    ripples += `<circle cx="${fmt(cx)}" cy="${fmt(cy - 2)}" r="${fmt(r)}" fill="none" stroke="${secondary}" stroke-width="0.9" stroke-dasharray="4 5" opacity="${fmt(0.45 - i * 0.09)}" />`;
  }

  return `
    ${ripples}
    <path d="${heartPath(cx - offset * 0.45, cy, s)}" fill="${primary}" fill-opacity="0.12" stroke="${primary}" stroke-width="1.8" />
    <path d="${heartPath(cx + offset * 0.55, cy - 3, s * 0.86)}" fill="none" stroke="${secondary}" stroke-width="1.4" opacity="0.85" />
    <path d="M 70 154 Q 200 ${fmt(126 + randRange(rng, -12, 12))} 330 154" fill="none" stroke="${primary}" stroke-width="1" opacity="0.45" />
    ${drawParticles(rng, primary, 9, 70, 330, 26, 170)}
  `;
}

function renderNight(rng, primary, secondary, minimalBg = false) {
  const mx = minimalBg ? randRange(rng, 290, 335) : randRange(rng, 165, 235);
  const my = minimalBg ? randRange(rng, 38, 62) : randRange(rng, 66, 92);
  const mr = minimalBg ? randRange(rng, 16, 22) : randRange(rng, 26, 36);
  const crescentShift = mr * randRange(rng, 0.42, 0.68);
  const maskId = `moon-mask-${Math.floor(rng() * 1000000)}`;

  let stars = '';
  const points = [];
  const starCount = minimalBg ? 8 : 14;
  for (let i = 0; i < starCount; i++) {
    const sx = randRange(rng, 35, 365);
    const sy = randRange(rng, 22, 168);
    const sr = randRange(rng, 1.0, 2.3);
    points.push([sx, sy]);
    stars += `<circle cx="${fmt(sx)}" cy="${fmt(sy)}" r="${fmt(sr)}" fill="${secondary}" opacity="${fmt(randRange(rng, 0.35, 0.9))}" />`;
    if (i % 4 === 0) {
      stars += `<path d="M ${fmt(sx - 5)} ${fmt(sy)} L ${fmt(sx + 5)} ${fmt(sy)} M ${fmt(sx)} ${fmt(sy - 5)} L ${fmt(sx)} ${fmt(sy + 5)}" stroke="${primary}" stroke-width="0.9" opacity="0.65" />`;
    }
  }

  let constellation = '';
  if (!minimalBg && points.length >= 5) {
    constellation = `<polyline points="${points.slice(0, 5).map((p) => `${fmt(p[0])},${fmt(p[1])}`).join(' ')}" fill="none" stroke="${secondary}" stroke-width="0.8" stroke-dasharray="2 3" opacity="0.45" />`;
  }

  const horizon = minimalBg
    ? ''
    : `<path d="M 40 165 Q 200 ${fmt(146 + randRange(rng, -8, 8))} 360 165" fill="none" stroke="${primary}" stroke-width="1.2" opacity="0.4" />`;

  return `
    <defs>
      <mask id="${maskId}">
        <rect x="0" y="0" width="400" height="200" fill="white" />
        <circle cx="${fmt(mx + crescentShift)}" cy="${fmt(my - crescentShift * 0.25)}" r="${fmt(mr * 0.92)}" fill="black" />
      </mask>
    </defs>
    ${constellation}
    ${stars}
    <circle cx="${fmt(mx)}" cy="${fmt(my)}" r="${fmt(mr)}" fill="${primary}" fill-opacity="0.22" stroke="${primary}" stroke-width="1.6" mask="url(#${maskId})" />
    ${horizon}
  `;
}

function renderSea(rng, primary, secondary) {
  let waves = '';
  const waveCount = 5;
  for (let i = 0; i < waveCount; i++) {
    const baseY = 74 + i * 21;
    const amp = randRange(rng, 10, 20);
    const phase = randRange(rng, 0, 50);
    const stroke = i % 2 === 0 ? primary : secondary;
    const opacity = 0.85 - i * 0.11;
    waves += `
      <path d="M 28 ${fmt(baseY)}
               C ${fmt(95 + phase)} ${fmt(baseY - amp)}, ${fmt(145 + phase)} ${fmt(baseY + amp)}, 200 ${fmt(baseY)}
               C ${fmt(255 - phase * 0.5)} ${fmt(baseY - amp)}, ${fmt(310 - phase * 0.5)} ${fmt(baseY + amp)}, 372 ${fmt(baseY)}"
            fill="none" stroke="${stroke}" stroke-width="${fmt(2.0 - i * 0.22)}" stroke-linecap="round" opacity="${fmt(opacity)}" />
    `;
  }

  const sunX = randRange(rng, 130, 270);
  const sunY = randRange(rng, 44, 58);
  const sun = `<circle cx="${fmt(sunX)}" cy="${fmt(sunY)}" r="${fmt(randRange(rng, 15, 22))}" fill="${secondary}" fill-opacity="0.16" stroke="${secondary}" stroke-width="1.3" />`;
  return `${sun}${waves}${drawParticles(rng, secondary, 8, 50, 350, 25, 165)}`;
}

function renderFlower(rng, primary, secondary) {
  const cx = 200 + randRange(rng, -12, 12);
  const baseY = 174;
  const topY = randRange(rng, 68, 86);
  const curveX = cx + randRange(rng, -24, 24);
  const petals = Math.floor(randRange(rng, 6, 10));
  const petalLen = randRange(rng, 26, 36);
  const petalW = randRange(rng, 9, 14);

  let petalsSvg = '';
  for (let i = 0; i < petals; i++) {
    const angle = (360 / petals) * i + randRange(rng, -5, 5);
    petalsSvg += `
      <g transform="rotate(${fmt(angle)} ${fmt(cx)} ${fmt(topY)})">
        <path d="M ${fmt(cx)} ${fmt(topY)} C ${fmt(cx - petalW)} ${fmt(topY - petalLen * 0.5)}, ${fmt(cx - petalW * 0.8)} ${fmt(topY - petalLen)}, ${fmt(cx)} ${fmt(topY - petalLen)} C ${fmt(cx + petalW * 0.8)} ${fmt(topY - petalLen)}, ${fmt(cx + petalW)} ${fmt(topY - petalLen * 0.5)}, ${fmt(cx)} ${fmt(topY)} Z"
              fill="${primary}" fill-opacity="0.13" stroke="${primary}" stroke-width="1.35" />
      </g>
    `;
  }

  return `
    <path d="M ${fmt(cx)} ${fmt(baseY)} Q ${fmt(curveX)} ${fmt((baseY + topY) / 2)} ${fmt(cx)} ${fmt(topY)}"
          fill="none" stroke="${secondary}" stroke-width="1.8" stroke-linecap="round" />
    <path d="M ${fmt(cx - 2)} ${fmt(baseY - 34)} Q ${fmt(cx - 34)} ${fmt(baseY - 56)} ${fmt(cx - 42)} ${fmt(baseY - 32)} Q ${fmt(cx - 20)} ${fmt(baseY - 22)} ${fmt(cx - 2)} ${fmt(baseY - 34)} Z"
          fill="${secondary}" fill-opacity="0.15" stroke="${secondary}" stroke-width="1.2" />
    <path d="M ${fmt(cx + 2)} ${fmt(baseY - 50)} Q ${fmt(cx + 34)} ${fmt(baseY - 72)} ${fmt(cx + 42)} ${fmt(baseY - 46)} Q ${fmt(cx + 20)} ${fmt(baseY - 38)} ${fmt(cx + 2)} ${fmt(baseY - 50)} Z"
          fill="${secondary}" fill-opacity="0.15" stroke="${secondary}" stroke-width="1.2" />
    ${petalsSvg}
    <circle cx="${fmt(cx)}" cy="${fmt(topY)}" r="6" fill="${secondary}" fill-opacity="0.45" stroke="${primary}" stroke-width="1.4" />
    ${drawParticles(rng, secondary, 8, 80, 320, 25, 165)}
  `;
}

function renderTime(rng, primary, secondary) {
  const cx = 200;
  const cy = 100;
  const r = randRange(rng, 48, 60);
  const handHour = randRange(rng, 0, Math.PI * 2);
  const handMin = randRange(rng, 0, Math.PI * 2);

  let ticks = '';
  for (let i = 0; i < 12; i++) {
    const ang = (Math.PI * 2 * i) / 12;
    const x1 = cx + Math.cos(ang) * (r - 6);
    const y1 = cy + Math.sin(ang) * (r - 6);
    const x2 = cx + Math.cos(ang) * r;
    const y2 = cy + Math.sin(ang) * r;
    ticks += `<line x1="${fmt(x1)}" y1="${fmt(y1)}" x2="${fmt(x2)}" y2="${fmt(y2)}" stroke="${primary}" stroke-width="${i % 3 === 0 ? '1.8' : '1'}" opacity="0.75" />`;
  }

  const hx = cx + Math.cos(handHour) * (r * 0.52);
  const hy = cy + Math.sin(handHour) * (r * 0.52);
  const mx = cx + Math.cos(handMin) * (r * 0.78);
  const my = cy + Math.sin(handMin) * (r * 0.78);

  return `
    <circle cx="${cx}" cy="${cy}" r="${fmt(r + 16)}" fill="none" stroke="${secondary}" stroke-width="0.9" stroke-dasharray="3 5" opacity="0.55" />
    <circle cx="${cx}" cy="${cy}" r="${fmt(r)}" fill="${primary}" fill-opacity="0.06" stroke="${primary}" stroke-width="1.6" />
    ${ticks}
    <line x1="${cx}" y1="${cy}" x2="${fmt(hx)}" y2="${fmt(hy)}" stroke="${primary}" stroke-width="2.2" stroke-linecap="round" />
    <line x1="${cx}" y1="${cy}" x2="${fmt(mx)}" y2="${fmt(my)}" stroke="${secondary}" stroke-width="1.5" stroke-linecap="round" />
    <circle cx="${cx}" cy="${cy}" r="3.2" fill="${primary}" />
    ${drawParticles(rng, secondary, 9, 60, 340, 20, 180)}
  `;
}

function renderCity(rng, primary, secondary) {
  const baseY = 166;
  let buildings = '';
  let x = 54;
  while (x < 332) {
    const w = randRange(rng, 20, 36);
    const h = randRange(rng, 40, 108);
    const y = baseY - h;
    buildings += `<rect x="${fmt(x)}" y="${fmt(y)}" width="${fmt(w)}" height="${fmt(h)}" fill="${primary}" fill-opacity="0.08" stroke="${primary}" stroke-width="1.3" />`;
    const cols = Math.max(1, Math.floor(w / 10));
    const rows = Math.max(2, Math.floor(h / 18));
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        if (rng() > 0.45) {
          const wx = x + 5 + c * 9;
          const wy = y + 8 + r * 14;
          if (wx + 3 < x + w - 3 && wy + 4 < baseY - 4) {
            buildings += `<rect x="${fmt(wx)}" y="${fmt(wy)}" width="3.5" height="5" fill="${secondary}" opacity="${fmt(randRange(rng, 0.35, 0.85))}" />`;
          }
        }
      }
    }
    x += w + randRange(rng, 2, 7);
  }

  return `
    ${buildings}
    <line x1="34" y1="${baseY}" x2="366" y2="${baseY}" stroke="${primary}" stroke-width="1.5" opacity="0.7" />
    <path d="M 44 176 Q 200 ${fmt(170 + randRange(rng, -5, 8))} 356 176" fill="none" stroke="${secondary}" stroke-width="1" stroke-dasharray="5 4" opacity="0.55" />
    ${drawParticles(rng, secondary, 7, 45, 355, 18, 65)}
  `;
}

function renderAbstractGeometric(rng, primary, secondary) {
  const cx = 200 + randRange(rng, -15, 15);
  const cy = 100 + randRange(rng, -8, 8);
  let shapes = '';

  const ringCount = Math.floor(randRange(rng, 2, 5));
  for (let i = 0; i < ringCount; i++) {
    const r = randRange(rng, 22, 74);
    const ox = cx + randRange(rng, -42, 42);
    const oy = cy + randRange(rng, -20, 20);
    const dashed = i % 2 === 1 ? 'stroke-dasharray="4 5"' : '';
    shapes += `<circle cx="${fmt(ox)}" cy="${fmt(oy)}" r="${fmt(r)}" fill="none" stroke="${i % 2 === 0 ? primary : secondary}" stroke-width="1.25" ${dashed} opacity="${fmt(randRange(rng, 0.35, 0.85))}" />`;
  }

  const yWave1 = randRange(rng, 45, 145);
  const yWave2 = randRange(rng, 45, 145);
  shapes += `<path d="M 46 ${fmt(yWave1)} C 130 ${fmt(yWave1 - 45)}, 270 ${fmt(yWave2 + 45)}, 354 ${fmt(yWave2)}" fill="none" stroke="${primary}" stroke-width="1.6" opacity="0.75" />`;

  const polyPts = [];
  const vertices = Math.floor(randRange(rng, 3, 6));
  const polyR = randRange(rng, 34, 58);
  const rot = randRange(rng, 0, Math.PI * 2);
  for (let i = 0; i < vertices; i++) {
    const ang = rot + (Math.PI * 2 * i) / vertices;
    polyPts.push(`${fmt(cx + Math.cos(ang) * polyR)},${fmt(cy + Math.sin(ang) * polyR)}`);
  }
  shapes += `<polygon points="${polyPts.join(' ')}" fill="${secondary}" fill-opacity="0.09" stroke="${secondary}" stroke-width="1.2" />`;

  return `${shapes}${drawParticles(rng, primary, 12, 40, 360, 20, 180)}`;
}

export function generatePoemArtSVG(tags, seed = 1, options = {}) {
  const rng = mulberry32(seed);
  const primary = options.accentColor || '#8C5A3C';
  const secondary = options.secondaryColor || primary;
  const themes = detectThemes(tags);
  const mainTheme = themes[0] || 'abstract';
  const secondTheme = themes[1] || null;

  let bodySvg = '';
  switch (mainTheme) {
    case 'butterfly':
      bodySvg = renderButterfly(rng, primary, secondary);
      break;
    case 'love':
      bodySvg = renderLove(rng, primary, secondary);
      break;
    case 'night':
      bodySvg = renderNight(rng, primary, secondary, false);
      break;
    case 'sea':
      bodySvg = renderSea(rng, primary, secondary);
      break;
    case 'flower':
      bodySvg = renderFlower(rng, primary, secondary);
      break;
    case 'time':
      bodySvg = renderTime(rng, primary, secondary);
      break;
    case 'city':
      bodySvg = renderCity(rng, primary, secondary);
      break;
    default:
      bodySvg = renderAbstractGeometric(rng, primary, secondary);
      break;
  }

  // Se houver segunda tag compatível (ex: borboleta + noite), adiciona sutil camada celeste
  if (secondTheme === 'night' && mainTheme !== 'night') {
    bodySvg = renderNight(rng, primary, secondary, true) + bodySvg;
  }

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200" width="400" height="200" role="img" aria-hidden="true">${bodySvg}</svg>`;
}

export function applyPoemCardStyle(cardEl, styleObj = {}, isDarkTheme = false) {
  if (!cardEl) return;
  const style = { ...DEFAULT_STYLE, ...(styleObj || {}) };

  cardEl.classList.remove('font-serif', 'font-typewriter', 'font-modern', 'font-handwritten');
  const validFont = FONT_OPTIONS.some((f) => f.id === style.fontFamily) ? style.fontFamily : 'serif';
  cardEl.classList.add(`font-${validFont}`);

  const bodyEl = cardEl.querySelector('.poem-body');
  const titleEl = cardEl.querySelector('.poem-title');
  const authorEl = cardEl.querySelector('.poem-author-line');
  const notesEl = cardEl.querySelector('.poem-notes');

  if (style.customColors) {
    cardEl.style.backgroundColor = style.cardBg || DEFAULT_STYLE.cardBg;
    cardEl.style.color = style.poemColor || DEFAULT_STYLE.poemColor;
    if (bodyEl) bodyEl.style.color = style.poemColor || DEFAULT_STYLE.poemColor;
    if (titleEl) titleEl.style.color = style.poemColor || DEFAULT_STYLE.poemColor;
    if (authorEl) authorEl.style.color = style.authorColor || DEFAULT_STYLE.authorColor;
    if (notesEl) notesEl.style.color = style.authorColor || DEFAULT_STYLE.authorColor;
  } else {
    cardEl.style.backgroundColor = '';
    cardEl.style.color = '';
    if (bodyEl) bodyEl.style.color = '';
    if (titleEl) titleEl.style.color = '';
    if (authorEl) authorEl.style.color = '';
    if (notesEl) notesEl.style.color = '';
  }

  return {
    accentColor: style.accentColor || (isDarkTheme ? '#D6A16B' : '#8C5A3C'),
    secondaryColor: style.customColors
      ? (style.authorColor || style.accentColor || '#8C5A3C')
      : (isDarkTheme ? '#A99E8E' : '#8C5A3C'),
  };
}

function svgToDataUri(svgString) {
  const bytes = new TextEncoder().encode(svgString);
  let binary = '';
  for (let i = 0; i < bytes.length; i++) {
    binary += String.fromCharCode(bytes[i]);
  }
  return 'data:image/svg+xml;base64,' + btoa(binary);
}

function escapeHtml(str) {
  return String(str || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

export async function generateStoriesCardImage(poem, projectName, isDarkTheme) {
  const stage = document.getElementById('story-capture-stage');
  if (!stage) throw new Error('Container de Stories não encontrado.');

  const style = { ...DEFAULT_STYLE, ...(poem.style || {}) };
  const useCustom = Boolean(style.customColors);

  const bg = useCustom ? (style.cardBg || '#FFFDF7') : (isDarkTheme ? '#1F1C18' : '#FFFDF7');
  const poemColor = useCustom ? (style.poemColor || '#2A231B') : (isDarkTheme ? '#EDE4D5' : '#2A231B');
  const authorColor = useCustom ? (style.authorColor || '#6E6254') : (isDarkTheme ? '#A99E8E' : '#6E6254');
  const accentColor = style.accentColor || (isDarkTheme ? '#D6A16B' : '#8C5A3C');
  const fontCss = getFontCss(style.fontFamily);

  const svgStr = generatePoemArtSVG(poem.tags || [], poem.seed || 1, {
    accentColor,
    secondaryColor: authorColor,
  });
  const svgUri = svgToDataUri(svgStr);

  // Ajusta o tamanho da fonte no poster 9:16 conforme extensão do poema
  const bodyText = String(poem.body || '').trim();
  const lineCount = bodyText.split('\n').length;
  const charCount = bodyText.length;
  let bodyFontSize = 16;
  let lineHeight = 1.55;
  if (charCount > 450 || lineCount > 16) {
    bodyFontSize = 11.5;
    lineHeight = 1.42;
  } else if (charCount > 260 || lineCount > 11) {
    bodyFontSize = 13.2;
    lineHeight = 1.48;
  } else if (charCount > 150 || lineCount > 7) {
    bodyFontSize = 14.5;
    lineHeight = 1.52;
  }
  if (style.fontFamily === 'handwritten') {
    bodyFontSize += 2;
  }

  const authorText = [poem.author || 'Anônimo', poem.year ? `(${poem.year})` : '']
    .filter(Boolean)
    .join(' ');

  stage.innerHTML = `
    <div class="story-poster" id="story-poster-render" style="background-color:${bg}; color:${poemColor}; font-family:${fontCss}; border: 1px solid ${accentColor}33;">
      <div class="story-poster-art">
        <img id="story-svg-img" src="${svgUri}" alt="" width="308" height="155" />
      </div>
      <div class="story-poster-content">
        ${poem.title ? `<h2 class="story-poster-title" style="color:${poemColor};">${escapeHtml(poem.title)}</h2>` : ''}
        <p class="story-poster-body" style="color:${poemColor}; font-size:${bodyFontSize}px; line-height:${lineHeight};">${escapeHtml(bodyText)}</p>
      </div>
      <div class="story-poster-footer" style="border-top-color:${authorColor}44; color:${authorColor};">
        <span class="story-poster-author">— ${escapeHtml(authorText)}</span>
        <span class="story-poster-watermark">${escapeHtml(projectName || 'Poemas na Rua')}</span>
      </div>
    </div>
  `;

  const svgImg = document.getElementById('story-svg-img');
  if (svgImg) {
    await new Promise((resolve) => {
      if (svgImg.complete) return resolve();
      svgImg.onload = resolve;
      svgImg.onerror = resolve;
    });
  }

  if (document.fonts && document.fonts.ready) {
    await document.fonts.ready;
  }

  const posterEl = document.getElementById('story-poster-render');
  if (typeof window.html2canvas === 'function') {
    const canvas = await window.html2canvas(posterEl, {
      scale: 3, // 360x640 -> 1080x1920 (Full HD 9:16 Stories)
      useCORS: true,
      backgroundColor: bg,
      logging: false,
    });
    const dataUrl = canvas.toDataURL('image/png');
    stage.innerHTML = '';
    return dataUrl;
  }

  throw new Error('Biblioteca html2canvas indisponível.');
}
