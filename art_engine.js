// Motor de Arte Procedural SVG V2 (Composição em Camadas) e Gerador de Card 9:16 para Stories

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

let globalSvgCounter = 0;

function singularizePt(word) {
  if (word.length <= 3) return word;
  if (word.endsWith('oes')) return word.slice(0, -3) + 'ao';
  if (word.endsWith('ais')) return word.slice(0, -3) + 'al';
  if (word.endsWith('ois')) return word.slice(0, -3) + 'ol';
  if (word.endsWith('ns')) return word.slice(0, -2) + 'm';
  if (word.endsWith('res') || word.endsWith('zes')) return word.slice(0, -2);
  if (word.endsWith('s') && !word.endsWith('ss')) return word.slice(0, -1);
  return word;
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

function rr(rng, min, max) {
  return min + rng() * (max - min);
}

function f(num) {
  return Number(num).toFixed(2);
}

function particles(rng, color, count, x1, x2, y1, y2) {
  let out = '';
  for (let i = 0; i < count; i++) {
    out += `<circle cx="${f(rr(rng, x1, x2))}" cy="${f(rr(rng, y1, y2))}" r="${f(rr(rng, 0.8, 1.9))}" fill="${color}" opacity="${f(rr(rng, 0.2, 0.55))}" />`;
  }
  return out;
}

const THEMES = {
  // ==================== CÉU ====================
  noite: {
    label: 'Noite / Lua',
    layer: 'sky',
    keywords: ['noite', 'lua', 'luar', 'madrugada', 'escuro', 'eclipse', 'moon', 'night'],
    render: ({ rng, p, s, uid }) => {
      const mx = rr(rng, 295, 344);
      const my = rr(rng, 32, 52);
      const mr = rr(rng, 17, 23);
      const shift = mr * rr(rng, 0.45, 0.66);
      const maskId = `m-moon-${uid}`;
      let stars = '';
      for (let i = 0; i < 8; i++) {
        stars += `<circle cx="${f(rr(rng, 30, 370))}" cy="${f(rr(rng, 14, 68))}" r="${f(rr(rng, 0.8, 1.8))}" fill="${s}" opacity="${f(rr(rng, 0.35, 0.8))}" />`;
      }
      return `
        <defs><mask id="${maskId}"><rect width="400" height="200" fill="white"/><circle cx="${f(mx + shift)}" cy="${f(my - shift * 0.25)}" r="${f(mr * 0.92)}" fill="black"/></mask></defs>
        ${stars}
        <circle cx="${f(mx)}" cy="${f(my)}" r="${f(mr)}" fill="${p}" fill-opacity="0.2" stroke="${p}" stroke-width="1.4" mask="url(#${maskId})" />
      `;
    },
  },

  sol: {
    label: 'Sol / Dia',
    layer: 'sky',
    keywords: ['sol', 'amanhecer', 'dia', 'manha', 'calor', 'entardecer', 'sun'],
    render: ({ rng, p, s }) => {
      const sx = rr(rng, 58, 108);
      const sy = rr(rng, 34, 52);
      const r = rr(rng, 15, 20);
      let rays = '';
      for (let i = 0; i < 10; i++) {
        const ang = (Math.PI * 2 * i) / 10;
        rays += `<line x1="${f(sx + Math.cos(ang) * (r + 4))}" y1="${f(sy + Math.sin(ang) * (r + 4))}" x2="${f(sx + Math.cos(ang) * (r + 11))}" y2="${f(sy + Math.sin(ang) * (r + 11))}" stroke="${s}" stroke-width="1.2" stroke-linecap="round" opacity="0.65" />`;
      }
      return `<circle cx="${f(sx)}" cy="${f(sy)}" r="${f(r)}" fill="${p}" fill-opacity="0.16" stroke="${p}" stroke-width="1.45" />${rays}`;
    },
  },

  estrelas: {
    label: 'Estrelas / Cosmos',
    layer: 'sky',
    keywords: ['estrela', 'cosmos', 'universo', 'ceu', 'galaxia', 'constelacao', 'sonho', 'star'],
    render: ({ rng, p, s }) => {
      const pts = [];
      let out = '';
      for (let i = 0; i < 6; i++) {
        const x = 44 + i * 62 + rr(rng, -15, 15);
        const y = rr(rng, 16, 62);
        pts.push([x, y]);
        out += `<path d="M ${f(x - 4)} ${f(y)} L ${f(x + 4)} ${f(y)} M ${f(x)} ${f(y - 4)} L ${f(x)} ${f(y + 4)}" stroke="${p}" stroke-width="1.1" opacity="0.72" />`;
      }
      return `<polyline points="${pts.map((pt) => `${f(pt[0])},${f(pt[1])}`).join(' ')}" fill="none" stroke="${s}" stroke-width="0.8" stroke-dasharray="2 3" opacity="0.42" />` + out;
    },
  },

  nuvem: {
    label: 'Nuvens',
    layer: 'sky',
    keywords: ['nuvem', 'nuvens', 'algodao', 'cloud'],
    render: ({ rng, p, s }) => {
      const drawCloud = (cx, cy, sc, col) => `
        <g transform="translate(${f(cx)},${f(cy)}) scale(${f(sc)})">
          <path d="M -30 8 Q -38 8 -38 0 Q -38 -9 -28 -10 Q -24 -22 -10 -22 Q 4 -22 9 -11 Q 18 -13 24 -5 Q 32 -4 32 3 Q 32 8 24 8 Z"
                fill="${col}" fill-opacity="0.08" stroke="${col}" stroke-width="1.2" stroke-linejoin="round" />
        </g>`;
      return (
        drawCloud(rr(rng, 75, 130), rr(rng, 28, 44), rr(rng, 0.72, 0.88), s) +
        drawCloud(rr(rng, 255, 315), rr(rng, 24, 42), rr(rng, 0.62, 0.78), p)
      );
    },
  },

  arcoiris: {
    label: 'Arco-íris',
    layer: 'sky',
    keywords: ['arcoiris', 'arco-iris', 'arco', 'cores', 'rainbow'],
    render: ({ p, s }) => {
      let arcs = '';
      const cx = 200;
      for (let i = 0; i < 3; i++) {
        const rx = 148 + i * 10;
        const ry = 88 + i * 7;
        const dash = i === 1 ? ' stroke-dasharray="4 4"' : '';
        arcs += `<path d="M ${f(cx - rx)} 132 A ${rx} ${ry} 0 0 1 ${f(cx + rx)} 132" fill="none" stroke="${i % 2 === 0 ? p : s}" stroke-width="1" opacity="${f(0.36 - i * 0.08)}"${dash} />`;
      }
      return arcs;
    },
  },

  // ==================== ATMOSFERA ====================
  chuva: {
    label: 'Chuva',
    layer: 'atmosphere',
    keywords: ['chuva', 'tempestade', 'garoa', 'pingo', 'gota', 'chover', 'rain'],
    render: ({ rng, p, s, activeSet }) => {
      let out = '';
      const hasUmbrella = activeSet.has('guardachuva');
      for (let i = 0; i < 16; i++) {
        const x = rr(rng, 32, 368);
        const y = rr(rng, 16, 146);
        if (hasUmbrella && x > 165 && x < 235 && y > 68 && y < 138) continue;
        const len = rr(rng, 9, 16);
        out += `<line x1="${f(x)}" y1="${f(y)}" x2="${f(x - 3.5)}" y2="${f(y + len)}" stroke="${i % 2 === 0 ? s : p}" stroke-width="0.95" stroke-linecap="round" opacity="${f(rr(rng, 0.22, 0.45))}" />`;
      }
      return out;
    },
  },

  vento: {
    label: 'Vento / Brisa',
    layer: 'atmosphere',
    keywords: ['vento', 'brisa', 'sopro', 'ar', 'wind'],
    render: ({ rng, p, s }) => {
      let out = '';
      for (let i = 0; i < 3; i++) {
        const y = 38 + i * 38 + rr(rng, -6, 6);
        const curlX = rr(rng, 275, 345);
        out += `<path d="M 35 ${f(y)} Q 130 ${f(y - 14)} 210 ${f(y)} T ${f(curlX)} ${f(y - 5)} C ${f(curlX + 14)} ${f(y - 7)}, ${f(curlX + 14)} ${f(y - 18)}, ${f(curlX + 4)} ${f(y - 17)}" fill="none" stroke="${i % 2 === 0 ? s : p}" stroke-width="1.15" stroke-linecap="round" opacity="0.45" />`;
      }
      return out;
    },
  },

  nevoa: {
    label: 'Névoa / Silêncio',
    layer: 'atmosphere',
    keywords: ['nevoa', 'neblina', 'silencio', 'bruma', 'vazio', 'fumaca'],
    render: ({ rng, s }) => {
      let out = '';
      for (let i = 0; i < 4; i++) {
        const y = 48 + i * 26;
        out += `<line x1="${f(rr(rng, 30, 80))}" y1="${f(y)}" x2="${f(rr(rng, 310, 370))}" y2="${f(y)}" stroke="${s}" stroke-width="1" stroke-dasharray="14 10" opacity="0.22" />`;
      }
      return out;
    },
  },

  // ==================== HORIZONTE (COOPERATIVO) ====================
  montanha: {
    label: 'Montanha / Serra',
    layer: 'horizon_back',
    keywords: ['montanha', 'serra', 'morro', 'pedra', 'vale', 'pico', 'mountain'],
    render: ({ rng, p, s, activeSet }) => {
      const base = activeSet.has('mar') ? 148 : 168;
      const topMin = activeSet.has('mar') ? 106 : 112;
      const hasRoad = activeSet.has('estrada') && !activeSet.has('mar');

      if (hasRoad) {
        return `
          <path d="M 28 ${base} L 92 ${f(topMin + 4)} L 168 ${base} Z" fill="${s}" fill-opacity="0.09" stroke="${p}" stroke-width="1.35" stroke-linejoin="round" />
          <path d="M 232 ${base} L 308 ${f(topMin)} L 372 ${base} Z" fill="${s}" fill-opacity="0.09" stroke="${p}" stroke-width="1.35" stroke-linejoin="round" />
        `;
      }
      const p1 = rr(rng, 98, 138);
      const p2 = rr(rng, 185, 222);
      const p3 = rr(rng, 268, 312);
      return `
        <path d="M 28 ${base} L ${f(p1)} ${f(topMin + 6)} L 172 ${base - 4} L ${f(p2)} ${f(topMin)} L 254 ${base - 6} L ${f(p3)} ${f(topMin + 8)} L 372 ${base} Z"
              fill="${s}" fill-opacity="0.09" stroke="${p}" stroke-width="1.35" stroke-linejoin="round" />
      `;
    },
  },

  cidade: {
    label: 'Cidade / Rua',
    layer: 'horizon_mid',
    keywords: ['cidade', 'rua', 'urbano', 'urbana', 'predio', 'esquina', 'asfalto', 'poste', 'city'],
    render: ({ rng, p, s, activeSet }) => {
      const base = 176;
      const hasTree = activeSet.has('arvore');
      const hasRoad = activeSet.has('estrada');
      const hasHouse = activeSet.has('casa');
      const minX = hasTree || hasHouse ? 84 : 36;
      const maxX = hasTree ? 316 : 364;

      let out = `<line x1="${minX - 6}" y1="${base}" x2="${maxX + 6}" y2="${base}" stroke="${p}" stroke-width="1.2" opacity="0.55" />`;

      const drawBlock = (startX, endX) => {
        let x = startX;
        while (x < endX - 14) {
          const w = rr(rng, 14, 24);
          const h = rr(rng, 22, 42);
          out += `<rect x="${f(x)}" y="${f(base - h)}" width="${f(w)}" height="${f(h)}" fill="${p}" fill-opacity="0.07" stroke="${s}" stroke-width="1.05" />`;
          if (rng() > 0.35) {
            out += `<rect x="${f(x + 4)}" y="${f(base - h + 6)}" width="2.8" height="3.8" fill="${p}" opacity="0.6" />`;
          }
          if (w > 18 && rng() > 0.45) {
            out += `<rect x="${f(x + 11)}" y="${f(base - h + 13)}" width="2.8" height="3.8" fill="${p}" opacity="0.5" />`;
          }
          x += w + rr(rng, 2, 5);
        }
      };

      if (hasRoad) {
        drawBlock(minX, 162);
        drawBlock(238, maxX);
      } else {
        drawBlock(minX, maxX);
      }
      return out;
    },
  },

  mar: {
    label: 'Mar / Água',
    layer: 'horizon_front',
    keywords: ['mar', 'agua', 'oceano', 'rio', 'onda', 'mare', 'lagrima', 'praia', 'sea', 'water'],
    render: ({ rng, p, s, activeSet }) => {
      const hasHouse = activeSet.has('casa');
      const hasLighthouse = activeSet.has('farol');
      const startX = hasHouse || hasLighthouse ? 92 : 28;
      let waves = '';
      for (let i = 0; i < 3; i++) {
        const by = 154 + i * 11;
        const amp = rr(rng, 4.5, 8);
        const ph = rr(rng, 0, 28);
        const mid = (startX + 372) / 2;
        waves += `<path d="M ${startX} ${f(by)} Q ${f((startX + mid) / 2)} ${f(by - amp)} ${f(mid)} ${f(by)} T 372 ${f(by + (ph % 2 === 0 ? 0 : 1))}" fill="none" stroke="${i === 0 ? p : s}" stroke-width="${f(1.65 - i * 0.25)}" stroke-linecap="round" opacity="${f(0.82 - i * 0.16)}" />`;
      }
      return waves;
    },
  },

  estrada: {
    label: 'Estrada / Ponte',
    layer: 'horizon_front',
    keywords: ['estrada', 'caminho', 'trilha', 'destino', 'passo', 'jornada', 'distancia', 'ponte', 'road'],
    render: ({ p, s, activeSet }) => {
      if (activeSet.has('mar')) {
        return `
          <path d="M 142 154 Q 200 124 258 154" fill="none" stroke="${p}" stroke-width="2" />
          <path d="M 148 154 Q 200 132 252 154" fill="none" stroke="${s}" stroke-width="1.1" />
          <line x1="168" y1="140" x2="168" y2="154" stroke="${s}" stroke-width="1.1" />
          <line x1="200" y1="135" x2="200" y2="154" stroke="${s}" stroke-width="1.1" />
          <line x1="232" y1="140" x2="232" y2="154" stroke="${s}" stroke-width="1.1" />
        `;
      }
      return `
        <line x1="34" y1="146" x2="165" y2="146" stroke="${s}" stroke-width="0.9" opacity="0.4" />
        <line x1="235" y1="146" x2="366" y2="146" stroke="${s}" stroke-width="0.9" opacity="0.4" />
        <path d="M 191 146 Q 178 164 128 184" fill="none" stroke="${p}" stroke-width="1.5" />
        <path d="M 209 146 Q 222 164 272 184" fill="none" stroke="${p}" stroke-width="1.5" />
        <path d="M 200 148 L 200 184" fill="none" stroke="${s}" stroke-width="1.2" stroke-dasharray="4 5" />
      `;
    },
  },

  casa: {
    label: 'Casa / Janela',
    layer: 'horizon_anchor',
    keywords: ['casa', 'lar', 'janela', 'porta', 'telhado', 'abrigo', 'quarto', 'home'],
    render: ({ p, s, activeSet }) => {
      const onCliff = activeSet.has('mar');
      const hx = onCliff ? 56 : 58;
      const hy = onCliff ? 148 : 154;
      const ground = onCliff
        ? `<path d="M 26 176 Q 58 158 96 176" fill="${s}" fill-opacity="0.12" stroke="${s}" stroke-width="1.2" />`
        : `<line x1="26" y1="176" x2="90" y2="176" stroke="${s}" stroke-width="1.2" opacity="0.6" />`;
      return `
        ${ground}
        <g transform="translate(${hx},${hy})">
          <polygon points="-20,6 0,-12 20,6" fill="${p}" fill-opacity="0.16" stroke="${p}" stroke-width="1.35" />
          <rect x="-15" y="6" width="30" height="21" fill="${s}" fill-opacity="0.08" stroke="${p}" stroke-width="1.35" />
          <rect x="-4" y="13" width="8" height="14" fill="none" stroke="${s}" stroke-width="1.1" />
          <line x1="10" y1="-4" x2="10" y2="-14" stroke="${p}" stroke-width="2" />
        </g>
      `;
    },
  },

  farol: {
    label: 'Farol / Guia',
    layer: 'horizon_anchor',
    keywords: ['farol', 'guia', 'sinal', 'costa', 'lighthouse'],
    render: ({ p, s }) => `
      <path d="M 28 176 Q 58 156 94 176" fill="${s}" fill-opacity="0.12" stroke="${s}" stroke-width="1.2" />
      <g transform="translate(56,136)">
        <polygon points="-8,32 -4.5,-16 4.5,-16 8,32" fill="${p}" fill-opacity="0.15" stroke="${p}" stroke-width="1.35" />
        <rect x="-5.5" y="-23" width="11" height="7" fill="${s}" fill-opacity="0.25" stroke="${p}" stroke-width="1.2" />
        <polygon points="-6.5,-23 0,-30 6.5,-23" fill="${p}" />
        <polygon points="5.5,-20 140,-48 140,-2" fill="${s}" fill-opacity="0.09" />
      </g>
    `,
  },

  arvore: {
    label: 'Árvore / Floresta',
    layer: 'horizon_anchor',
    keywords: ['arvore', 'floresta', 'bosque', 'raiz', 'mato', 'natureza', 'tree'],
    render: ({ rng, p, s, activeSet }) => {
      const drawTree = (tx, h, col) => `
        <line x1="${f(tx)}" y1="176" x2="${f(tx)}" y2="${f(176 - h)}" stroke="${col}" stroke-width="1.6" />
        <circle cx="${f(tx)}" cy="${f(176 - h - 9)}" r="${f(h * 0.44)}" fill="${col}" fill-opacity="0.12" stroke="${col}" stroke-width="1.25" />
      `;
      const skipLeft = activeSet.has('casa') || activeSet.has('farol');
      let out = skipLeft ? '' : drawTree(rr(rng, 44, 62), rr(rng, 24, 32), s);
      out += drawTree(rr(rng, 338, 356), rr(rng, 24, 32), p);
      return out;
    },
  },

  // ==================== ELEMENTOS CENTRAIS (HEROES & AERIAL) ====================
  flor: {
    label: 'Flor / Jardim',
    layer: 'hero',
    keywords: ['flor', 'jardim', 'rosa', 'primavera', 'semente', 'petala', 'girassol', 'flower'],
    render: ({ rng, p, s }) => {
      const petals = Math.floor(rr(rng, 6, 9));
      const plen = rr(rng, 21, 27);
      let pet = '';
      for (let i = 0; i < petals; i++) {
        const ang = (360 / petals) * i;
        pet += `<g transform="rotate(${f(ang)} 0 -14)"><path d="M 0 -14 C -7.5 -25, -5.5 ${f(-14 - plen)}, 0 ${f(-14 - plen)} C 5.5 ${f(-14 - plen)}, 7.5 -25, 0 -14 Z" fill="${p}" fill-opacity="0.15" stroke="${p}" stroke-width="1.3"/></g>`;
      }
      return `
        <path d="M 0 42 Q ${f(rr(rng, -8, 8))} 14 0 -14" fill="none" stroke="${s}" stroke-width="1.7" stroke-linecap="round" />
        <path d="M -1 20 Q -20 7 -24 20 Q -11 27 -1 20 Z" fill="${s}" fill-opacity="0.17" stroke="${s}" stroke-width="1.15" />
        <path d="M 1 11 Q 20 -2 24 11 Q 11 18 1 11 Z" fill="${s}" fill-opacity="0.17" stroke="${s}" stroke-width="1.15" />
        ${pet}
        <circle cx="0" cy="-14" r="4.8" fill="${s}" fill-opacity="0.48" stroke="${p}" stroke-width="1.25" />
      `;
    },
  },

  amor: {
    label: 'Amor / Coração',
    layer: 'hero',
    keywords: ['amor', 'coracao', 'paixao', 'afeto', 'beijo', 'saudade', 'amar', 'romance', 'carinho', 'love', 'heart'],
    render: ({ p, s }) => {
      const hPath = (x, y, sc) => {
        const w = 30 * sc;
        const h = 28 * sc;
        return `M ${f(x)} ${f(y + h * 0.72)} C ${f(x - w * 1.15)} ${f(y + h * 0.1)}, ${f(x - w * 0.85)} ${f(y - h * 0.82)}, ${f(x)} ${f(y - h * 0.25)} C ${f(x + w * 0.85)} ${f(y - h * 0.82)}, ${f(x + w * 1.15)} ${f(y + h * 0.1)}, ${f(x)} ${f(y + h * 0.72)} Z`;
      };
      return `
        <circle cx="0" cy="0" r="42" fill="none" stroke="${s}" stroke-width="0.9" stroke-dasharray="3 4" opacity="0.45" />
        <path d="${hPath(-5, 2, 1)}" fill="${p}" fill-opacity="0.15" stroke="${p}" stroke-width="1.65" />
        <path d="${hPath(8, -4, 0.82)}" fill="none" stroke="${s}" stroke-width="1.35" />
      `;
    },
  },

  borboleta: {
    label: 'Borboleta / Asas',
    layer: 'aerial',
    keywords: ['borboleta', 'asa', 'voo', 'metamorfose', 'casulo', 'mariposa', 'butterfly'],
    render: ({ rng, p, s }) => {
      const tilt = rr(rng, -12, 12);
      const wing = (d) => `
        <path d="M 0 -4 C ${d * 19} -38, ${d * 46} -22, ${d * 32} 4 Q ${d * 13} 8 0 2 Z" fill="${p}" fill-opacity="0.16" stroke="${p}" stroke-width="1.45" />
        <path d="M 0 3 C ${d * 32} 9, ${d * 26} 35, ${d * 4} 20 Z" fill="${s}" fill-opacity="0.14" stroke="${p}" stroke-width="1.25" />
      `;
      return `
        <g transform="rotate(${f(tilt)})">
          ${wing(-1)}${wing(1)}
          <line x1="0" y1="-11" x2="0" y2="15" stroke="${p}" stroke-width="1.9" stroke-linecap="round" />
          <path d="M 0 -11 Q -8 -24 -13 -25 M 0 -11 Q 8 -24 13 -25" fill="none" stroke="${p}" stroke-width="1.05" stroke-linecap="round" />
        </g>
      `;
    },
  },

  tempo: {
    label: 'Tempo / Relógio',
    layer: 'hero',
    keywords: ['tempo', 'relogio', 'hora', 'instante', 'passado', 'futuro', 'eternidade', 'memoria', 'time', 'clock'],
    render: ({ rng, p, s }) => {
      const r = 34;
      let ticks = '';
      for (let i = 0; i < 12; i++) {
        const a = (Math.PI * 2 * i) / 12;
        ticks += `<line x1="${f(Math.cos(a) * (r - 5))}" y1="${f(Math.sin(a) * (r - 5))}" x2="${f(Math.cos(a) * r)}" y2="${f(Math.sin(a) * r)}" stroke="${p}" stroke-width="${i % 3 === 0 ? 1.6 : 0.9}" />`;
      }
      const a1 = rr(rng, 0, Math.PI * 2);
      const a2 = rr(rng, 0, Math.PI * 2);
      return `
        <circle cx="0" cy="0" r="${r + 8}" fill="none" stroke="${s}" stroke-width="0.9" stroke-dasharray="3 4" opacity="0.5" />
        <circle cx="0" cy="0" r="${r}" fill="${p}" fill-opacity="0.08" stroke="${p}" stroke-width="1.5" />
        ${ticks}
        <line x1="0" y1="0" x2="${f(Math.cos(a1) * 18)}" y2="${f(Math.sin(a1) * 18)}" stroke="${p}" stroke-width="2" stroke-linecap="round" />
        <line x1="0" y1="0" x2="${f(Math.cos(a2) * 26)}" y2="${f(Math.sin(a2) * 26)}" stroke="${s}" stroke-width="1.35" stroke-linecap="round" />
        <circle cx="0" cy="0" r="2.4" fill="${p}" />
      `;
    },
  },

  ampulheta: {
    label: 'Ampulheta',
    layer: 'hero',
    keywords: ['ampulheta', 'areia', 'paciencia', 'espera', 'grao', 'hourglass'],
    render: ({ p, s }) => `
      <line x1="-22" y1="-34" x2="22" y2="-34" stroke="${p}" stroke-width="1.9" stroke-linecap="round" />
      <line x1="-22" y1="34" x2="22" y2="34" stroke="${p}" stroke-width="1.9" stroke-linecap="round" />
      <path d="M -16 -34 C -16 -12, -3 -5, -3 0 C -3 5, -16 12, -16 34 L 16 34 C 16 12, 3 5, 3 0 C 3 -5, 16 -12, 16 -34 Z" fill="${p}" fill-opacity="0.08" stroke="${p}" stroke-width="1.45" />
      <path d="M -12 34 Q 0 20 12 34 Z" fill="${s}" fill-opacity="0.42" />
      <line x1="0" y1="2" x2="0" y2="23" stroke="${s}" stroke-width="1" stroke-dasharray="2 3" />
    `,
  },

  passaro: {
    label: 'Pássaros',
    layer: 'aerial',
    keywords: ['passaro', 'ave', 'gaivota', 'pomba', 'liberdade', 'bando', 'bird'],
    render: ({ p, s }) => {
      const b = (x, y, sc, col) =>
        `<path d="M ${f(x - 13 * sc)} ${f(y + 2)} Q ${f(x - 5 * sc)} ${f(y - 8 * sc)} ${f(x)} ${f(y)} Q ${f(x + 5 * sc)} ${f(y - 8 * sc)} ${f(x + 13 * sc)} ${f(y + 2)}" fill="none" stroke="${col}" stroke-width="1.6" stroke-linecap="round" />`;
      return b(-16, -4, 1.05, p) + b(10, -14, 0.82, s) + b(20, 6, 0.7, p);
    },
  },

  gato: {
    label: 'Gato',
    layer: 'hero',
    keywords: ['gato', 'gata', 'felino', 'miado', 'telhado', 'cat'],
    render: ({ p, s }) => `
      <path d="M -13 34 L -13 6 C -13 -5, -9 -12, -8 -18 L -13 -30 L -3 -24 Q 0 -26 3 -24 L 13 -30 L 8 -18 C 11 -10, 13 2, 15 34 Z"
            fill="${p}" fill-opacity="0.18" stroke="${p}" stroke-width="1.5" stroke-linejoin="round" />
      <path d="M 14 32 Q 33 30 29 8 Q 27 -2 20 3" fill="none" stroke="${p}" stroke-width="1.9" stroke-linecap="round" />
      <circle cx="-3.5" cy="-15" r="1.3" fill="${s}" />
      <circle cx="3.5" cy="-15" r="1.3" fill="${s}" />
    `,
  },

  peixe: {
    label: 'Peixe / Baleia',
    layer: 'hero',
    keywords: ['peixe', 'baleia', 'cardume', 'profundo', 'mergulho', 'fish', 'whale'],
    render: ({ p, s }) => `
      <path d="M -34 0 Q -8 -22 22 -4 Q 34 -14 39 -16 Q 32 0 39 16 Q 34 14 22 4 Q -8 22 -34 0 Z"
            fill="${p}" fill-opacity="0.16" stroke="${p}" stroke-width="1.5" stroke-linejoin="round" />
      <circle cx="-18" cy="-3" r="1.9" fill="${p}" />
      <circle cx="-41" cy="-11" r="2" fill="none" stroke="${s}" stroke-width="1" />
      <circle cx="-45" cy="-20" r="1.3" fill="none" stroke="${s}" stroke-width="1" />
    `,
  },

  barco: {
    label: 'Barco / Vela',
    layer: 'hero',
    keywords: ['barco', 'navio', 'vela', 'navegar', 'porto', 'canoa', 'boat', 'ship'],
    render: ({ p, s }) => `
      <polygon points="-26,14 26,14 17,29 -17,29" fill="${p}" fill-opacity="0.16" stroke="${p}" stroke-width="1.45" stroke-linejoin="round" />
      <line x1="0" y1="14" x2="0" y2="-30" stroke="${p}" stroke-width="1.5" />
      <polygon points="2,-26 26,9 2,9" fill="${s}" fill-opacity="0.16" stroke="${s}" stroke-width="1.25" stroke-linejoin="round" />
      <polygon points="-2,-20 -20,9 -2,9" fill="none" stroke="${p}" stroke-width="1.15" stroke-linejoin="round" />
    `,
  },

  musica: {
    label: 'Música / Canção',
    layer: 'aerial',
    keywords: ['musica', 'cancao', 'melodia', 'violao', 'som', 'nota', 'canto', 'ritmo', 'music'],
    render: ({ p, s }) => `
      <path d="M -42 9 Q -14 -7 9 7 T 42 -5" fill="none" stroke="${s}" stroke-width="0.95" opacity="0.5" />
      <path d="M -42 16 Q -14 0 9 14 T 42 2" fill="none" stroke="${s}" stroke-width="0.95" opacity="0.35" />
      <ellipse cx="-11" cy="12" rx="5" ry="3.6" transform="rotate(-20 -11 12)" fill="${p}" />
      <ellipse cx="13" cy="5" rx="5" ry="3.6" transform="rotate(-20 13 5)" fill="${p}" />
      <path d="M -6.5 12 L -6.5 -15 L 17.5 -22 L 17.5 5" fill="none" stroke="${p}" stroke-width="1.7" stroke-linejoin="round" />
    `,
  },

  livro: {
    label: 'Livro / Poesia',
    layer: 'hero',
    keywords: ['livro', 'poesia', 'poema', 'verso', 'pagina', 'leitura', 'carta', 'book'],
    render: ({ p, s }) => `
      <path d="M 0 -9 C -13 -18, -32 -16, -38 -10 L -38 22 C -28 16, -11 16, 0 24 C 11 16, 28 16, 38 22 L 38 -10 C 32 -16, 13 -18, 0 -9 Z"
            fill="${p}" fill-opacity="0.12" stroke="${p}" stroke-width="1.45" stroke-linejoin="round" />
      <line x1="0" y1="-9" x2="0" y2="24" stroke="${p}" stroke-width="1.35" />
      <line x1="-27" y1="-2" x2="-9" y2="-1" stroke="${s}" stroke-width="1.05" />
      <line x1="-27" y1="6" x2="-9" y2="7" stroke="${s}" stroke-width="1.05" />
      <line x1="9" y1="-1" x2="27" y2="-2" stroke="${s}" stroke-width="1.05" />
      <line x1="9" y1="7" x2="27" y2="6" stroke="${s}" stroke-width="1.05" />
    `,
  },

  cafe: {
    label: 'Café / Xícara',
    layer: 'hero',
    keywords: ['cafe', 'xicara', 'cha', 'pausa', 'tarde', 'coffee'],
    render: ({ p, s }) => `
      <path d="M -22 2 L 22 2 L 16 28 Q 0 35 -16 28 Z" fill="${p}" fill-opacity="0.14" stroke="${p}" stroke-width="1.5" stroke-linejoin="round" />
      <path d="M 21 7 C 32 7, 32 21, 18 21" fill="none" stroke="${p}" stroke-width="1.5" />
      <line x1="-26" y1="33" x2="26" y2="33" stroke="${s}" stroke-width="1.4" stroke-linecap="round" />
      <path d="M -8 -5 Q -13 -16 -5 -26 M 4 -5 Q 0 -18 7 -29" fill="none" stroke="${s}" stroke-width="1.2" stroke-linecap="round" />
    `,
  },

  fogo: {
    label: 'Fogo / Vela',
    layer: 'hero',
    keywords: ['fogo', 'vela', 'chama', 'luz', 'brilho', 'fire', 'candle'],
    render: ({ p, s }) => `
      <circle cx="0" cy="-14" r="22" fill="none" stroke="${s}" stroke-width="0.9" stroke-dasharray="3 4" opacity="0.5" />
      <path d="M 0 -30 C 13 -15, 11 0, 0 0 C -11 0, -13 -15, 0 -30 Z" fill="${p}" fill-opacity="0.22" stroke="${p}" stroke-width="1.45" />
      <path d="M 0 -17 C 4.5 -9, 3.5 -2, 0 -2 C -3.5 -2, -4.5 -9, 0 -17 Z" fill="${s}" fill-opacity="0.45" />
      <rect x="-10" y="4" width="20" height="30" rx="3" fill="${s}" fill-opacity="0.1" stroke="${p}" stroke-width="1.35" />
    `,
  },

  olho: {
    label: 'Olho / Olhar',
    layer: 'hero',
    keywords: ['olho', 'olhar', 'visao', 'espelho', 'alma', 'eye'],
    render: ({ p, s }) => `
      <path d="M -38 0 Q 0 -28 38 0 Q 0 28 -38 0 Z" fill="${p}" fill-opacity="0.08" stroke="${p}" stroke-width="1.5" />
      <circle cx="0" cy="0" r="12.5" fill="${s}" fill-opacity="0.15" stroke="${p}" stroke-width="1.35" />
      <circle cx="0" cy="0" r="4.5" fill="${p}" />
      <line x1="0" y1="-21" x2="0" y2="-28" stroke="${s}" stroke-width="1.15" />
      <line x1="-16" y1="-17" x2="-20" y2="-24" stroke="${s}" stroke-width="1.15" />
      <line x1="16" y1="-17" x2="20" y2="-24" stroke="${s}" stroke-width="1.15" />
    `,
  },

  bicicleta: {
    label: 'Bicicleta',
    layer: 'hero',
    keywords: ['bicicleta', 'bike', 'pedal', 'passeio', 'roda', 'bicycle'],
    render: ({ p, s }) => `
      <circle cx="-22" cy="12" r="14.5" fill="none" stroke="${p}" stroke-width="1.5" />
      <circle cx="22" cy="12" r="14.5" fill="none" stroke="${p}" stroke-width="1.5" />
      <polyline points="-22,12 -5,-9 14,-9 22,12 -2,12 -5,-9" fill="none" stroke="${s}" stroke-width="1.4" stroke-linejoin="round" />
      <line x1="14" y1="-9" x2="10" y2="-18" stroke="${p}" stroke-width="1.4" />
      <line x1="7" y1="-18" x2="18" y2="-18" stroke="${p}" stroke-width="1.5" stroke-linecap="round" />
      <line x1="-10" y1="-13" x2="-1" y2="-13" stroke="${p}" stroke-width="1.8" stroke-linecap="round" />
    `,
  },

  guardachuva: {
    label: 'Guarda-chuva',
    layer: 'hero',
    keywords: ['guarda-chuva', 'guardachuva', 'sombrinha', 'protecao', 'umbrella'],
    render: ({ p, s }) => `
      <g transform="rotate(-8)">
        <path d="M -34 2 A 34 30 0 0 1 34 2 Q 22 -4 11 2 Q 0 -4 -11 2 Q -22 -4 -34 2 Z" fill="${p}" fill-opacity="0.16" stroke="${p}" stroke-width="1.5" />
        <path d="M 0 -28 L 0 26 C 0 33, 11 33, 11 26" fill="none" stroke="${s}" stroke-width="1.6" stroke-linecap="round" />
      </g>
    `,
  },

  pena: {
    label: 'Pena / Escrita',
    layer: 'aerial',
    keywords: ['pena', 'tinta', 'escrever', 'escrita', 'autor', 'rabisco', 'feather'],
    render: ({ p, s }) => `
      <g transform="rotate(24)">
        <path d="M 0 32 L 0 -30 C 12 -22, 14 -2, 4 12 L 0 16 C -11 4, -12 -18, 0 -30" fill="${p}" fill-opacity="0.14" stroke="${p}" stroke-width="1.35" />
        <circle cx="0" cy="38" r="2" fill="${s}" />
      </g>
    `,
  },

  folha: {
    label: 'Folha / Outono',
    layer: 'aerial',
    keywords: ['folha', 'outono', 'verde', 'galho', 'leaf'],
    render: ({ p, s }) => {
      const leaf = (x, y, rot, col) =>
        `<g transform="translate(${x},${y}) rotate(${rot})"><path d="M 0 -15 Q 13 0 0 15 Q -13 0 0 -15 Z" fill="${col}" fill-opacity="0.16" stroke="${col}" stroke-width="1.25" /><line x1="0" y1="-11" x2="0" y2="18" stroke="${col}" stroke-width="1" /></g>`;
      return leaf(-11, -7, -22, p) + leaf(15, 9, 28, s);
    },
  },

  maos: {
    label: 'Encontro / Laço',
    layer: 'hero',
    keywords: ['encontro', 'abraco', 'mao', 'uniao', 'laco', 'juntos', 'conexao'],
    render: ({ p, s }) => `
      <circle cx="-13" cy="0" r="22" fill="${p}" fill-opacity="0.1" stroke="${p}" stroke-width="1.45" />
      <circle cx="13" cy="0" r="22" fill="${s}" fill-opacity="0.1" stroke="${s}" stroke-width="1.45" />
      <circle cx="0" cy="0" r="3.6" fill="${p}" opacity="0.7" />
    `,
  },

  chave: {
    label: 'Chave / Segredo',
    layer: 'hero',
    keywords: ['chave', 'segredo', 'fechadura', 'misterio', 'key'],
    render: ({ p, s }) => `
      <g transform="rotate(-28)">
        <circle cx="-16" cy="0" r="11" fill="${p}" fill-opacity="0.14" stroke="${p}" stroke-width="1.5" />
        <circle cx="-16" cy="0" r="4.5" fill="none" stroke="${s}" stroke-width="1.15" />
        <line x1="-5" y1="0" x2="30" y2="0" stroke="${p}" stroke-width="1.7" stroke-linecap="round" />
        <line x1="19" y1="0" x2="19" y2="9" stroke="${p}" stroke-width="1.6" />
        <line x1="26" y1="0" x2="26" y2="7" stroke="${p}" stroke-width="1.6" />
      </g>
    `,
  },

  balao: {
    label: 'Balão / Leveza',
    layer: 'aerial',
    keywords: ['balao', 'leve', 'leveza', 'subir', 'flutuar', 'sonhar', 'balloon'],
    render: ({ p, s }) => `
      <path d="M 0 11 C -20 4, -20 -26, 0 -32 C 20 -26, 20 4, 0 11 Z" fill="${p}" fill-opacity="0.16" stroke="${p}" stroke-width="1.4" />
      <line x1="0" y1="-32" x2="0" y2="11" stroke="${s}" stroke-width="0.95" opacity="0.55" />
      <path d="M 0 11 Q -4 22 2 33" fill="none" stroke="${s}" stroke-width="1.15" />
      <rect x="-4.5" y="14" width="9" height="6.5" fill="none" stroke="${p}" stroke-width="1.15" />
    `,
  },

  coroa: {
    label: 'Coroa / Brilho',
    layer: 'hero',
    keywords: ['coroa', 'rei', 'rainha', 'nobre', 'realeza', 'crown'],
    render: ({ p, s }) => `
      <polygon points="-25,14 -29,-13 -12,2 0,-18 12,2 29,-13 25,14" fill="${p}" fill-opacity="0.15" stroke="${p}" stroke-width="1.5" stroke-linejoin="round" />
      <line x1="-25" y1="20" x2="25" y2="20" stroke="${s}" stroke-width="1.4" />
      <circle cx="0" cy="-22" r="2" fill="${s}" />
    `,
  },

  ancora: {
    label: 'Âncora / Firmeza',
    layer: 'hero',
    keywords: ['ancora', 'firmeza', 'seguro', 'calma', 'anchor'],
    render: ({ p, s }) => `
      <circle cx="0" cy="-25" r="5.5" fill="none" stroke="${p}" stroke-width="1.5" />
      <line x1="0" y1="-19.5" x2="0" y2="25" stroke="${p}" stroke-width="1.7" />
      <line x1="-13" y1="-9" x2="13" y2="-9" stroke="${s}" stroke-width="1.5" stroke-linecap="round" />
      <path d="M -24 9 C -24 29, 24 29, 24 9" fill="none" stroke="${p}" stroke-width="1.7" stroke-linecap="round" />
    `,
  },
};

function renderAbstractFallback(rng, p, s) {
  let out = '';
  for (let i = 0; i < 3; i++) {
    const dash = i === 1 ? ' stroke-dasharray="4 5"' : '';
    out += `<circle cx="${f(200 + rr(rng, -35, 35))}" cy="${f(100 + rr(rng, -18, 18))}" r="${f(rr(rng, 20, 56))}" fill="none" stroke="${i % 2 === 0 ? p : s}" stroke-width="1.2"${dash} opacity="0.6" />`;
  }
  out += `<path d="M 48 ${f(rr(rng, 60, 140))} C 140 ${f(rr(rng, 30, 100))}, 260 ${f(rr(rng, 100, 170))}, 352 ${f(rr(rng, 60, 140))}" fill="none" stroke="${p}" stroke-width="1.5" />`;
  return out + particles(rng, s, 9, 40, 360, 20, 180);
}

const STOPWORDS = new Set([
  'e', 'ou', 'de', 'da', 'do', 'das', 'dos', 'em', 'na', 'no', 'nas', 'nos', 'com', 'um', 'uma', 'para', 'pra', 'a', 'o',
]);

function detectThemesFromInput(tagsInput) {
  const rawPieces = Array.isArray(tagsInput)
    ? tagsInput
    : String(tagsInput || '').split(/[,;|]+/);

  const words = [];
  for (const piece of rawPieces) {
    const norm = normalizeTextToken(piece);
    if (!norm) continue;
    words.push(norm);
    for (const sub of norm.split(/\s+/)) {
      if (sub && !STOPWORDS.has(sub)) {
        words.push(sub);
        words.push(singularizePt(sub));
      }
    }
  }

  const wordSet = new Set(words);
  const found = [];
  for (const [key, def] of Object.entries(THEMES)) {
    if (wordSet.has(key)) {
      found.push(key);
      continue;
    }
    for (const kw of def.keywords) {
      if (wordSet.has(kw) || wordSet.has(singularizePt(kw))) {
        found.push(key);
        break;
      }
    }
  }
  return found;
}

function generateComposableArt(tagsInput, seed = 1, p = '#D6A16B', s = '#95A39B') {
  const uid = ++globalSvgCounter;
  const rng = mulberry32(seed);
  const detectedKeys = detectThemesFromInput(tagsInput);

  if (detectedKeys.length === 0) {
    return {
      keys: [],
      svg: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200" width="400" height="200" role="img" aria-hidden="true">${renderAbstractFallback(rng, p, s)}</svg>`,
    };
  }

  const activeSet = new Set(detectedKeys);
  const ctx = { rng, p, s, uid, activeSet };

  const byLayer = {
    sky: [],
    atmosphere: [],
    horizon_back: [],
    horizon_mid: [],
    horizon_front: [],
    horizon_anchor: [],
    hero: [],
    aerial: [],
  };
  for (const k of detectedKeys) {
    byLayer[THEMES[k].layer].push(k);
  }

  let svgContent = '';

  // 1. Céu + Atmosfera + Horizonte em ordem exata de profundidade (fundo -> frente)
  for (const layerName of ['sky', 'atmosphere', 'horizon_back', 'horizon_mid', 'horizon_front', 'horizon_anchor']) {
    for (const k of byLayer[layerName]) {
      svgContent += THEMES[k].render(ctx);
    }
  }

  // 2. Separa heróis ancorados na água/casa dos heróis livres no centro
  const heroes = [...byLayer.hero];
  const aerials = [...byLayer.aerial];
  const hasHorizon =
    byLayer.horizon_back.length +
    byLayer.horizon_mid.length +
    byLayer.horizon_front.length +
    byLayer.horizon_anchor.length > 0;

  const anchoredDrawings = [];
  const freeHeroes = [];

  for (const k of heroes) {
    if (k === 'barco' && activeSet.has('mar')) {
      const bx = activeSet.has('estrada') ? 306 : rr(rng, 255, 315);
      anchoredDrawings.push(`<g transform="translate(${f(bx)},132) scale(0.78)">${THEMES.barco.render(ctx)}</g>`);
    } else if (k === 'peixe' && activeSet.has('mar')) {
      const px = rr(rng, 130, 270);
      anchoredDrawings.push(`<g transform="translate(${f(px)},134) rotate(-14) scale(0.72)">${THEMES.peixe.render(ctx)}</g>`);
    } else if (k === 'gato' && activeSet.has('casa')) {
      anchoredDrawings.push(`<g transform="translate(88,150) scale(0.58)">${THEMES.gato.render(ctx)}</g>`);
    } else {
      freeHeroes.push(k);
    }
  }

  svgContent += anchoredDrawings.join('');

  // 3. Distribui os heróis livres e elementos aéreos sem colisão
  if (freeHeroes.length === 0 && aerials.length > 0 && anchoredDrawings.length === 0) {
    const slots =
      aerials.length === 1
        ? [[200, 96, 1.0]]
        : aerials.length === 2
        ? [[142, 94, 0.9], [258, 90, 0.9]]
        : aerials.map((_, i) => [95 + (210 * i) / (aerials.length - 1), i % 2 === 0 ? 84 : 100, 0.78]);
    aerials.forEach((k, idx) => {
      const [cx, cy, sc] = slots[idx];
      svgContent += `<g transform="translate(${f(cx)},${f(cy)}) scale(${f(sc)})">${THEMES[k].render(ctx)}</g>`;
    });
  } else {
    const baseY = hasHorizon ? 78 : 102;
    const baseScale = hasHorizon ? 0.84 : 1.0;

    const slots =
      freeHeroes.length === 1
        ? [[200, baseY, baseScale]]
        : freeHeroes.length === 2
        ? [[140, baseY + 2, baseScale * 0.86], [260, baseY - 2, baseScale * 0.86]]
        : freeHeroes.length === 3
        ? [[106, baseY + 4, baseScale * 0.74], [200, baseY - 4, baseScale * 0.76], [294, baseY + 4, baseScale * 0.74]]
        : freeHeroes.map((_, i) => [
            84 + (232 * i) / Math.max(1, freeHeroes.length - 1),
            baseY + (i % 2 === 0 ? 4 : -4),
            baseScale * 0.66,
          ]);

    freeHeroes.forEach((k, idx) => {
      const [cx, cy, sc] = slots[idx];
      svgContent += `<g transform="translate(${f(cx)},${f(cy)}) scale(${f(sc)})">${THEMES[k].render(ctx)}</g>`;
    });

    const aerialOffsets = [
      [304, 48, 0.72],
      [96, 50, 0.7],
      [200, 36, 0.66],
      [332, 92, 0.64],
    ];
    aerials.forEach((k, idx) => {
      const [cx, cy, sc] = aerialOffsets[idx % aerialOffsets.length];
      svgContent += `<g transform="translate(${f(cx)},${f(cy)}) scale(${f(sc)})">${THEMES[k].render(ctx)}</g>`;
    });
  }

  svgContent += particles(rng, s, 4, 35, 365, 16, 172);
  return {
    keys: detectedKeys,
    svg: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200" width="400" height="200" role="img" aria-hidden="true">${svgContent}</svg>`,
  };
}

export function generatePoemArtSVG(tags, seed = 1, options = {}) {
  const primary = options.accentColor || '#8C5A3C';
  const secondary = options.secondaryColor || primary;
  return generateComposableArt(tags, seed, primary, secondary).svg;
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
