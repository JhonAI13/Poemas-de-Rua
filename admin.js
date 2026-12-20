// Painel Administrativo Oculto (100% Online via Firebase Auth + Firestore)
import { db, auth, SITE_CONFIG } from './firebase_config.js';
import {
  signInWithEmailAndPassword,
  signOut,
  onAuthStateChanged,
} from 'https://www.gstatic.com/firebasejs/13.5.1/firebase-auth.js';
import {
  collection,
  doc,
  getDocs,
  getDoc,
  setDoc,
  updateDoc,
  deleteDoc,
  writeBatch,
  serverTimestamp,
} from 'https://www.gstatic.com/firebasejs/13.5.1/firebase-firestore.js';
import {
  FONT_OPTIONS,
  DEFAULT_STYLE,
  generatePoemArtSVG,
  applyPoemCardStyle,
  normalizeTextToken,
} from './art_engine.js';
import {
  PAPER_FORMATS,
  buildPoemQrUrl,
  calculatePdfLayout,
  generateQrStickersPdf,
} from './pdf_generator.js';

let showToast = (msg) => alert(msg);
let isDarkTheme = () => false;

const LS_IGNORE_VIEWS = 'poemas_ignore_views';

let allPoems = [];
let allComments = [];
let allReports = [];
let allReaders = [];
let allDbTemplates = [];

let editingCode = null;
let currentSeed = Math.floor(1 + Math.random() * 999999);
let importRows = [];
let sqliteDbInstance = null;
let pdfSelectionState = new Map(); // code -> { selected: bool, copies: number }
let currentTemplateId = 'default_classic';

const tableSortState = {
  poems: { key: 'status', dir: 'desc' },
  stats: { key: 'views', dir: 'desc' },
  readers: { key: 'found', dir: 'desc' },
};

const CODE_ALPHABET = 'abcdefghjkmnpqrstuvwxyz23456789';

// ============================================================================
// MODELOS INICIAIS DE ETIQUETAS (FALLBACK QUANDO FIRESTORE ESTIVER VAZIO)
// ============================================================================
const DEFAULT_STICKER_TEMPLATES = [
  {
    id: 'default_classic',
    isDefault: true,
    name: 'Clássico Papel',
    widthMm: 55,
    heightMm: 35,
    html: `<div class="sticker classic">
  <div class="qr-box">{{QR_SVG}}</div>
  <div class="info">
    <div class="kicker">{{PROJECT_NAME}}</div>
    <div class="title">{{TITLE}}</div>
    <div class="author">{{AUTHOR}}</div>
    <div class="cta">Aponte a câmera · #{{CODE}}</div>
  </div>
</div>`,
    css: `.sticker.classic {
  width: 100%;
  height: 100%;
  background: #fdf8ec;
  color: #261e16;
  border: 0.4mm solid #8c5a3c;
  padding: 2.5mm;
  display: flex;
  align-items: center;
  gap: 2.8mm;
  font-family: 'Cormorant Garamond', Georgia, serif;
}
.sticker.classic .qr-box {
  width: 24mm;
  height: 24mm;
  flex-shrink: 0;
}
.sticker.classic .info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 0.6mm;
}
.sticker.classic .kicker {
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-size: 5.5pt;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: #8c5a3c;
}
.sticker.classic .title {
  font-size: 8.5pt;
  font-weight: 700;
  line-height: 1.1;
}
.sticker.classic .title:empty { display: none; }
.sticker.classic .author {
  font-size: 7.2pt;
  font-style: italic;
  color: #5a4c3e;
}
.sticker.classic .cta {
  margin-top: auto;
  font-family: 'Courier Prime', monospace;
  font-size: 5.5pt;
  color: #6b5b4b;
}`,
  },
  {
    id: 'default_antiscam',
    isDefault: true,
    name: 'Anti-Golpe (Transparente)',
    widthMm: 60,
    heightMm: 38,
    html: `<div class="sticker antiscam">
  <div class="top-bar">POESIA URBANA · SEM CADASTRO OU APP</div>
  <div class="main-row">
    <div class="qr-box">{{QR_SVG}}</div>
    <div class="copy">
      <div class="headline">Leia um poema encontrado na rua</div>
      <div class="url">{{SHORT_URL}}</div>
      <div class="trust">Link público seguro · {{PROJECT_NAME}} · #{{CODE}}</div>
    </div>
  </div>
</div>`,
    css: `.sticker.antiscam {
  width: 100%;
  height: 100%;
  background: #ffffff;
  color: #141414;
  border: 0.45mm solid #141414;
  display: flex;
  flex-direction: column;
  font-family: 'Plus Jakarta Sans', sans-serif;
}
.sticker.antiscam .top-bar {
  background: #141414;
  color: #ffffff;
  font-size: 5.3pt;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-align: center;
  padding: 1.1mm 2mm;
}
.sticker.antiscam .main-row {
  flex: 1;
  padding: 2.2mm 2.6mm;
  display: flex;
  align-items: center;
  gap: 2.6mm;
}
.sticker.antiscam .qr-box {
  width: 24mm;
  height: 24mm;
  flex-shrink: 0;
  border: 0.25mm solid #d4d4d4;
}
.sticker.antiscam .copy {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1.1mm;
}
.sticker.antiscam .headline {
  font-size: 8pt;
  font-weight: 700;
  line-height: 1.15;
}
.sticker.antiscam .url {
  font-family: 'Courier Prime', monospace;
  font-size: 5.4pt;
  line-height: 1.25;
  word-break: break-all;
  background: #f2f2f2;
  padding: 0.8mm 1.1mm;
  border-radius: 0.8mm;
}
.sticker.antiscam .trust {
  font-size: 5.2pt;
  color: #555555;
}`,
  },
  {
    id: 'default_sincere',
    isDefault: true,
    name: 'Autor Sincero',
    widthMm: 58,
    heightMm: 36,
    html: `<div class="sticker sincere">
  <div class="qr-box">{{QR_SVG}}</div>
  <div class="note">
    <div class="quote">"Fiz este projeto pois eu mesmo não leio poemas, mas acho que as pessoas deveriam ler mais poemas."</div>
    <div class="bottom">
      <span class="brand">{{PROJECT_NAME}}</span>
      <span class="code">#{{CODE}}</span>
    </div>
  </div>
</div>`,
    css: `.sticker.sincere {
  width: 100%;
  height: 100%;
  background: #f6efe0;
  color: #241d15;
  border: 0.35mm dashed #6e5944;
  padding: 2.5mm;
  display: flex;
  align-items: center;
  gap: 2.6mm;
  font-family: 'Courier Prime', monospace;
}
.sticker.sincere .qr-box {
  width: 24mm;
  height: 24mm;
  flex-shrink: 0;
}
.sticker.sincere .note {
  flex: 1;
  min-width: 0;
  height: 100%;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}
.sticker.sincere .quote {
  font-family: 'Caveat', cursive;
  font-size: 9pt;
  line-height: 1.08;
  color: #2d2217;
}
.sticker.sincere .bottom {
  border-top: 0.25mm solid rgba(36, 29, 21, 0.25);
  padding-top: 1mm;
  display: flex;
  justify-content: space-between;
  font-size: 5.2pt;
  color: #6e5944;
}`,
  },
];

const STICKER_AI_PROMPT = `Atue como designer gráfico especialista em impressão térmica e adesivos urbanos para o projeto "Poemas de Rua".

Crie um novo modelo de etiqueta (adesivo com QR Code) em HTML + CSS puro para ser colado em postes, muros e pontos de ônibus.

VARIÁVEIS OBRIGATÓRIAS / DISPONÍVEIS (use exatamente com chaves duplas):
- {{QR_SVG}} -> SVG vetorial do QR Code (coloque dentro de um container com largura e altura quadradas mínimas de 20mm x 20mm para garantir leitura rápida no celular).
- {{CODE}} -> Código curto do poema (ex: fn7mwv).
- {{TITLE}} -> Título do poema (pode vir vazio! Use .classe:empty { display: none; } no CSS).
- {{AUTHOR}} -> Nome do autor.
- {{YEAR}} -> Ano do poema (pode vir vazio!).
- {{NOTES}} -> Local/observação (pode vir vazio!).
- {{URL}} -> URL completa do QR.
- {{SHORT_URL}} -> URL curta sem https:// (ótimo para passar confiança anti-golpe).
- {{PROJECT_NAME}} -> Nome do projeto.

LIMITES FÍSICOS E REGRAS DE CSS PARA IMPRESSÃO:
1. Dimensão física recomendada do adesivo: entre 45mm x 30mm e 65mm x 42mm (informe a largura e altura em mm sugeridas).
2. O elemento raiz do HTML deve ser uma única <div class="sticker meu-estilo"> com width: 100%; height: 100%; box-sizing: border-box;.
3. Use unidades físicas em mm para espaçamentos/tamanhos e pt para fontes (nunca use fontes menores que 5.2pt).
4. Alto contraste para leitura em rua (sol/sombra) e sem position: fixed.
5. Fontes já carregadas na página de impressão: 'Cormorant Garamond', 'Courier Prime', 'Plus Jakarta Sans', 'Caveat'.
6. Não inclua tags <html>, <head> ou <body>.

FORMATO DE RESPOSTA:
Entregue dois blocos separados prontos para colar no painel:
1) Bloco HTML da Etiqueta
2) Bloco CSS da Etiqueta (e informe as medidas sugeridas em mm).`;

// ============================================================================
// UTILITÁRIOS
// ============================================================================
function escapeHtml(str) {
  return String(str || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function generateShortCode(length = 6, existingSet = null) {
  const existing = existingSet || new Set(allPoems.map((p) => p.code));
  for (let attempt = 0; attempt < 40; attempt++) {
    let code = '';
    for (let i = 0; i < length; i++) {
      code += CODE_ALPHABET[Math.floor(Math.random() * CODE_ALPHABET.length)];
    }
    if (!existing.has(code)) return code;
  }
  return 'p' + Date.now().toString(36).slice(-6);
}

function parseTagsString(raw) {
  if (Array.isArray(raw)) return raw.map((t) => String(t).trim()).filter(Boolean);
  return String(raw || '')
    .split(/[,;|]+/)
    .map((t) => t.trim())
    .filter(Boolean);
}

function toMs(val) {
  if (!val) return 0;
  if (typeof val === 'number') return val;
  if (typeof val.toMillis === 'function') return val.toMillis();
  return 0;
}

function isBrowserViewsIgnored() {
  return localStorage.getItem(LS_IGNORE_VIEWS) === '1';
}

function toggleBrowserViewsIgnored() {
  const next = !isBrowserViewsIgnored();
  if (next) {
    localStorage.setItem(LS_IGNORE_VIEWS, '1');
    showToast('Views deste navegador serão ignoradas nos testes!', 'success');
  } else {
    localStorage.removeItem(LS_IGNORE_VIEWS);
    showToast('Contagem de views deste navegador reativada.', 'info');
  }
  syncIgnoreBrowserButtonsUI();
}

function syncIgnoreBrowserButtonsUI() {
  const ignored = isBrowserViewsIgnored();
  ['btn-topbar-ignore-views', 'btn-readers-ignore-views'].forEach((id) => {
    const btn = document.getElementById(id);
    if (!btn) return;
    btn.classList.toggle('btn-ignore-active', ignored);
    if (id === 'btn-topbar-ignore-views') {
      btn.textContent = ignored
        ? 'Views deste navegador: BLOQUEADAS'
        : 'Não contar views deste navegador';
    } else {
      btn.textContent = ignored
        ? 'Views deste meu navegador: BLOQUEADAS (Clique para reativar)'
        : 'Não contar views deste meu navegador';
    }
  });
}

function toggleSortState(tableKey, sortKey) {
  const cur = tableSortState[tableKey];
  if (cur.key === sortKey) {
    cur.dir = cur.dir === 'asc' ? 'desc' : 'asc';
  } else {
    cur.key = sortKey;
    cur.dir = sortKey === 'views' || sortKey === 'comments' || sortKey === 'found' || sortKey === 'status' ? 'desc' : 'asc';
  }
}

function updateSortIndicators(tableSelector, sortState) {
  const headers = document.querySelectorAll(`${tableSelector} th.sortable`);
  headers.forEach((th) => {
    const ind = th.querySelector('.sort-ind');
    if (!ind) return;
    if (th.dataset.sortKey === sortState.key) {
      th.classList.add('sort-active');
      ind.textContent = sortState.dir === 'asc' ? '▲' : '▼';
    } else {
      th.classList.remove('sort-active');
      ind.textContent = '↕';
    }
  });
}

// ============================================================================
// INICIALIZAÇÃO E AUTENTICAÇÃO
// ============================================================================
export async function initAdminPanel(helpers = {}) {
  if (helpers.showToast) showToast = helpers.showToast;
  if (helpers.isDarkTheme) isDarkTheme = helpers.isDarkTheme;

  const root = document.getElementById('view-admin');
  root.innerHTML = '<div class="state-box"><div class="ink-loader"></div><p class="state-text">Verificando sessão administrativa...</p></div>';

  onAuthStateChanged(auth, async (user) => {
    if (!user) {
      renderLoginView(root);
      return;
    }

    const configuredAdmin = String(SITE_CONFIG.adminEmail || '').trim().toLowerCase();
    const loggedEmail = String(user.email || '').trim().toLowerCase();
    const emailWarning =
      configuredAdmin && configuredAdmin !== 'admin@exemplo.com' && configuredAdmin !== loggedEmail
        ? `Atenção: você entrou com "${user.email}", mas firestore.rules espera "${SITE_CONFIG.adminEmail}".`
        : '';

    renderAdminShell(root, user, emailWarning);
    await refreshAllAdminData();
  });
}

function renderLoginView(root) {
  const defaultEmail =
    SITE_CONFIG.adminEmail && SITE_CONFIG.adminEmail !== 'admin@exemplo.com'
      ? SITE_CONFIG.adminEmail
      : '';

  root.innerHTML = `
    <div class="admin-login-card">
      <p class="eyebrow">Área Restrita</p>
      <h1 class="modal-title" style="margin-bottom:0.6rem;">Painel do Administrador</h1>
      <p class="muted-small" style="margin-bottom:1.1rem;">
        Entre com o e-mail e senha cadastrados no Firebase Authentication.
      </p>
      <form id="admin-login-form" class="stack-form">
        <div class="form-group">
          <label for="admin-login-email" class="field-label">E-mail</label>
          <input type="email" id="admin-login-email" class="text-input" value="${escapeHtml(defaultEmail)}" required />
        </div>
        <div class="form-group">
          <label for="admin-login-pass" class="field-label">Senha</label>
          <input type="password" id="admin-login-pass" class="text-input" required />
        </div>
        <p id="admin-login-err" class="form-msg error hidden"></p>
        <button type="submit" id="btn-admin-login" class="btn-primary" style="margin-top:0.4rem;">
          Entrar no Painel
        </button>
      </form>
    </div>
  `;

  document.getElementById('admin-login-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const email = document.getElementById('admin-login-email').value.trim();
    const pass = document.getElementById('admin-login-pass').value;
    const errEl = document.getElementById('admin-login-err');
    const btn = document.getElementById('btn-admin-login');

    errEl.classList.add('hidden');
    btn.disabled = true;
    try {
      await signInWithEmailAndPassword(auth, email, pass);
      showToast('Sessão iniciada!', 'success');
    } catch (err) {
      console.error(err);
      errEl.textContent = 'Falha no login: verifique e-mail, senha e se o usuário foi criado no Firebase.';
      errEl.classList.remove('hidden');
    } finally {
      btn.disabled = false;
    }
  });
}

function renderAdminShell(root, user, emailWarning) {
  const fontOptionsHtml = FONT_OPTIONS.map(
    (f) => `<option value="${f.id}">${escapeHtml(f.label)}</option>`
  ).join('');

  const paperOptionsHtml = Object.entries(PAPER_FORMATS)
    .map(([key, val]) => `<option value="${key}">${escapeHtml(val.label)}</option>`)
    .join('');

  const defaultBaseUrl =
    SITE_CONFIG.baseUrl && !SITE_CONFIG.baseUrl.includes('SEUUSER.github.io')
      ? SITE_CONFIG.baseUrl
      : `${window.location.origin}${window.location.pathname}`;

  const quickTags = [
    'borboleta', 'amor', 'noite', 'sol', 'estrelas', 'chuva',
    'mar', 'montanha', 'cidade', 'estrada', 'casa', 'farol',
    'arvore', 'flor', 'tempo', 'barco', 'peixe', 'gato',
    'livro', 'cafe', 'musica',
  ];

  root.innerHTML = `
    <div class="admin-shell">
      <div class="admin-topbar">
        <div>
          <p class="eyebrow" style="margin-bottom:0.15rem;">Painel Administrativo</p>
          <p class="muted-small">Conectado como <strong>${escapeHtml(user.email)}</strong></p>
          ${emailWarning ? `<p class="form-msg error" style="margin-top:0.45rem;">${escapeHtml(emailWarning)}</p>` : ''}
        </div>
        <div class="inline-row">
          <button type="button" id="btn-topbar-ignore-views" class="btn-ghost btn-sm"></button>
          <button type="button" id="btn-admin-refresh" class="btn-secondary btn-sm">Atualizar dados</button>
          <button type="button" id="btn-admin-logout" class="btn-ghost btn-sm danger-text">Sair</button>
        </div>
      </div>

      <nav class="admin-tabs" aria-label="Seções do painel">
        <button type="button" class="admin-tab-btn active" data-tab="poems">Poemas</button>
        <button type="button" class="admin-tab-btn" data-tab="import">Importar (.txt / .json / .db)</button>
        <button type="button" class="admin-tab-btn" data-tab="pdf">Gerador de PDF QR</button>
        <button type="button" class="admin-tab-btn" data-tab="moderation">Moderação & Estatísticas</button>
      </nav>

      <!-- ABA 1: POEMAS -->
      <section id="tab-poems" class="admin-panel">
        <div class="admin-grid-2">
          <div class="admin-card">
            <div class="interaction-header">
              <h2 id="poem-form-heading" class="section-subtitle">Cadastrar Novo Poema</h2>
              <button type="button" id="btn-reset-poem-form" class="btn-ghost btn-sm">Limpar / Novo</button>
            </div>

            <form id="admin-poem-form" class="admin-form-grid">
              <div class="admin-form-grid cols-2">
                <div class="form-group">
                  <label for="adm-code" class="field-label">Código curto da URL (?p=)</label>
                  <div class="inline-row">
                    <input type="text" id="adm-code" class="text-input" style="flex:1;" minlength="3" maxlength="20" required />
                    <button type="button" id="btn-gen-code" class="btn-secondary btn-sm">Gerar</button>
                  </div>
                </div>
                <div class="form-group">
                  <label for="adm-year" class="field-label">Ano (opcional)</label>
                  <input type="text" id="adm-year" class="text-input" placeholder="Ex.: 2025" maxlength="20" />
                </div>
              </div>

              <div class="admin-form-grid cols-2">
                <div class="form-group">
                  <label for="adm-title" class="field-label">Título (opcional)</label>
                  <input type="text" id="adm-title" class="text-input" placeholder="Título do poema" maxlength="140" />
                </div>
                <div class="form-group">
                  <label for="adm-author" class="field-label">Autor *</label>
                  <input type="text" id="adm-author" class="text-input" placeholder="Nome do autor" maxlength="120" required />
                </div>
              </div>

              <div class="form-group">
                <label for="adm-body" class="field-label">Poema *</label>
                <textarea id="adm-body" class="comment-textarea" rows="6" placeholder="Digite ou cole os versos..." required></textarea>
              </div>

              <div class="form-group">
                <label for="adm-tags" class="field-label">Tags (ocultas ao leitor — usadas na arte SVG V2)</label>
                <input type="text" id="adm-tags" class="text-input" placeholder="Ex.: mar, montanha, barco, noite" />
                <div class="tag-suggestions">
                  ${quickTags.map((t) => `<button type="button" class="tag-chip" data-tag="${t}">${t}</button>`).join('')}
                </div>
              </div>

              <div class="form-group">
                <label for="adm-notes" class="field-label">Outros / Observações (ex.: local onde foi colado)</label>
                <input type="text" id="adm-notes" class="text-input" placeholder="Ex.: Poste da Praça da República" maxlength="200" />
              </div>

              <div class="admin-form-grid cols-2">
                <div class="form-group">
                  <label for="adm-font" class="field-label">Fonte do Poema</label>
                  <select id="adm-font" class="select-input">${fontOptionsHtml}</select>
                </div>
                <div class="form-group">
                  <label for="adm-seed" class="field-label">Semente da Arte SVG</label>
                  <div class="inline-row">
                    <input type="number" id="adm-seed" class="text-input" style="flex:1;" min="1" value="${currentSeed}" />
                    <button type="button" id="btn-new-art-seed" class="btn-secondary btn-sm">Gerar nova variação</button>
                  </div>
                </div>
              </div>

              <label class="inline-row" style="cursor:pointer; margin:0.25rem 0;">
                <input type="checkbox" id="adm-custom-colors" />
                <span class="field-label">Usar paleta de cores personalizada fixa neste card</span>
              </label>

              <div class="admin-form-grid cols-2">
                <div class="form-group">
                  <label class="field-label">Cor da Arte / Acento</label>
                  <div class="color-picker-wrap">
                    <input type="color" id="adm-accent-color" value="${DEFAULT_STYLE.accentColor}" />
                    <span id="lbl-accent-color" class="muted-small">${DEFAULT_STYLE.accentColor}</span>
                  </div>
                </div>
                <div class="form-group">
                  <label class="field-label">Cor de Fundo do Card</label>
                  <div class="color-picker-wrap">
                    <input type="color" id="adm-card-bg" value="${DEFAULT_STYLE.cardBg}" />
                    <span id="lbl-card-bg" class="muted-small">${DEFAULT_STYLE.cardBg}</span>
                  </div>
                </div>
                <div class="form-group">
                  <label class="field-label">Cor do Título e Poema</label>
                  <div class="color-picker-wrap">
                    <input type="color" id="adm-poem-color" value="${DEFAULT_STYLE.poemColor}" />
                    <span id="lbl-poem-color" class="muted-small">${DEFAULT_STYLE.poemColor}</span>
                  </div>
                </div>
                <div class="form-group">
                  <label class="field-label">Cor do Autor</label>
                  <div class="color-picker-wrap">
                    <input type="color" id="adm-author-color" value="${DEFAULT_STYLE.authorColor}" />
                    <span id="lbl-author-color" class="muted-small">${DEFAULT_STYLE.authorColor}</span>
                  </div>
                </div>
              </div>

              <div class="modal-actions" style="margin-top:0.6rem;">
                <button type="submit" id="btn-save-poem" class="btn-primary">Salvar Poema</button>
              </div>
            </form>
          </div>

          <div class="admin-card">
            <p class="eyebrow">Pré-visualização em tempo real</p>
            <div id="admin-live-preview" class="poem-card font-serif" style="margin-top:0.5rem;">
              <div class="poem-art-container" id="adm-preview-art"></div>
              <header class="poem-card-header">
                <h3 id="adm-preview-title" class="poem-title hidden"></h3>
              </header>
              <div id="adm-preview-body" class="poem-body"></div>
              <footer class="poem-card-footer">
                <p class="poem-author-line">
                  <span id="adm-preview-author">Autor</span>
                  <span id="adm-preview-year" class="poem-year hidden"></span>
                </p>
                <p id="adm-preview-notes" class="poem-notes hidden"></p>
              </footer>
            </div>
          </div>
        </div>

        <div class="admin-card" style="margin-top:1.1rem;">
          <div class="interaction-header">
            <h2 class="section-subtitle">Poemas Cadastrados (<span id="adm-poems-count">0</span>)</h2>
            <input type="search" id="adm-poems-search" class="text-input" style="max-width:260px;" placeholder="Buscar código, título ou tag..." />
          </div>
          <div class="admin-table-wrap">
            <table id="adm-poems-table" class="admin-table">
              <thead>
                <tr>
                  <th class="sortable" data-sort-table="poems" data-sort-key="code">Código <span class="sort-ind">↕</span></th>
                  <th class="sortable" data-sort-table="poems" data-sort-key="title">Poema / Autor <span class="sort-ind">↕</span></th>
                  <th class="sortable" data-sort-table="poems" data-sort-key="tags">Tags (ocultas) <span class="sort-ind">↕</span></th>
                  <th class="sortable" data-sort-table="poems" data-sort-key="status">Status / Data <span class="sort-ind">↕</span></th>
                  <th class="sortable" data-sort-table="poems" data-sort-key="views">Views <span class="sort-ind">↕</span></th>
                  <th>Ações</th>
                </tr>
              </thead>
              <tbody id="adm-poems-tbody"></tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- ABA 2: IMPORTAÇÃO EM MASSA -->
      <section id="tab-import" class="admin-panel hidden">
        <div class="admin-card">
          <h2 class="section-subtitle" style="margin-bottom:0.5rem;">Importação em Massa (.txt, .json, .db)</h2>
          <p class="muted-small" style="margin-bottom:1rem;">
            Envie um arquivo de texto estruturado, JSON ou banco SQLite (.db) para pré-visualizar e salvar vários poemas de uma vez.
          </p>

          <div id="import-dropzone" class="dropzone">
            <p style="margin:0 0 0.4rem; font-weight:600;">Clique ou arraste um arquivo <code>.txt</code>, <code>.json</code> ou <code>.db</code> aqui</p>
            <p class="muted-small">Bancos SQLite (.db) são lidos localmente no navegador via sql.js</p>
            <input type="file" id="import-file-input" class="hidden" accept=".txt,.json,.db,.sqlite,.sqlite3" />
          </div>

          <div class="inline-row" style="margin-top:0.8rem;">
            <button type="button" id="btn-download-txt-sample" class="btn-ghost btn-sm">Baixar modelo .txt</button>
            <button type="button" id="btn-download-json-sample" class="btn-ghost btn-sm">Baixar modelo .json</button>
          </div>

          <div id="sqlite-mapper-box" class="hidden" style="margin-top:1rem; padding:1rem; border-radius:12px; background:var(--bg-surface); border:1px solid var(--border);">
            <h3 class="section-subtitle" style="font-size:1.1rem; margin-bottom:0.65rem;">Mapeamento de Colunas SQLite</h3>
            <div class="admin-form-grid cols-3">
              <div class="form-group">
                <label class="field-label">Tabela</label>
                <select id="sql-table-select" class="select-input"></select>
              </div>
              <div class="form-group">
                <label class="field-label">Coluna Poema *</label>
                <select id="sql-col-body" class="select-input"></select>
              </div>
              <div class="form-group">
                <label class="field-label">Coluna Autor</label>
                <select id="sql-col-author" class="select-input"></select>
              </div>
              <div class="form-group">
                <label class="field-label">Coluna Título</label>
                <select id="sql-col-title" class="select-input"></select>
              </div>
              <div class="form-group">
                <label class="field-label">Coluna Ano</label>
                <select id="sql-col-year" class="select-input"></select>
              </div>
              <div class="form-group">
                <label class="field-label">Coluna Tags</label>
                <select id="sql-col-tags" class="select-input"></select>
              </div>
              <div class="form-group">
                <label class="field-label">Coluna Outros / Obs</label>
                <select id="sql-col-notes" class="select-input"></select>
              </div>
              <div class="form-group">
                <label class="field-label">Coluna Código (opcional)</label>
                <select id="sql-col-code" class="select-input"></select>
              </div>
            </div>
          </div>

          <div id="import-preview-box" class="hidden" style="margin-top:1.1rem;">
            <div class="interaction-header">
              <h3 class="section-subtitle">Pré-visualização (<span id="import-count-label">0</span> poemas encontrados)</h3>
              <div class="inline-row">
                <button type="button" id="btn-import-select-all" class="btn-ghost btn-sm">Marcar todos</button>
                <button type="button" id="btn-import-select-none" class="btn-ghost btn-sm">Desmarcar</button>
              </div>
            </div>

            <div class="admin-form-grid cols-2" style="margin-bottom:0.85rem;">
              <div class="form-group">
                <label class="field-label">Fonte padrão para este lote</label>
                <select id="import-default-font" class="select-input">${fontOptionsHtml}</select>
              </div>
              <div class="form-group">
                <label class="field-label">Acento padrão da arte SVG</label>
                <input type="color" id="import-default-accent" class="text-input" style="height:42px; padding:4px;" value="${DEFAULT_STYLE.accentColor}" />
              </div>
            </div>

            <div class="admin-table-wrap preview-scroll">
              <table class="admin-table">
                <thead>
                  <tr>
                    <th>Usar</th>
                    <th>Código</th>
                    <th>Título / Autor</th>
                    <th>Trecho</th>
                    <th>Tags</th>
                  </tr>
                </thead>
                <tbody id="import-preview-tbody"></tbody>
              </table>
            </div>

            <div id="import-progress-wrap" class="progress-bar-wrap hidden">
              <div id="import-progress-fill" class="progress-bar-fill"></div>
            </div>

            <div class="modal-actions" style="margin-top:0.85rem;">
              <button type="button" id="btn-commit-import" class="btn-primary">Importar Poemas Selecionados</button>
            </div>
          </div>
        </div>
      </section>

      <!-- ABA 3: GERADOR DE PDF QR + ETIQUETAS HTML CUSTOMIZADAS -->
      <section id="tab-pdf" class="admin-panel hidden">
        <div class="admin-grid-2">
          <div class="admin-card">
            <h2 class="section-subtitle" style="margin-bottom:0.85rem;">Configurações da Folha e Adesivos</h2>
            <div class="admin-form-grid">
              <div class="form-group">
                <label for="pdf-render-mode" class="field-label">Modo de Geração</label>
                <select id="pdf-render-mode" class="select-input">
                  <option value="simple">Grade Simples (jsPDF — download direto)</option>
                  <option value="html">Etiqueta HTML Customizada — Imprimir / Salvar PDF</option>
                </select>
              </div>

              <div class="form-group">
                <label for="pdf-base-url" class="field-label">URL base do site (destino dos QR Codes)</label>
                <input type="url" id="pdf-base-url" class="text-input" value="${escapeHtml(defaultBaseUrl)}" />
              </div>

              <div class="admin-form-grid cols-2">
                <div class="form-group">
                  <label for="pdf-paper" class="field-label">Tamanho da folha</label>
                  <select id="pdf-paper" class="select-input">${paperOptionsHtml}</select>
                </div>
                <div class="form-group">
                  <label for="pdf-margin" class="field-label">Margem folha (mm)</label>
                  <input type="number" id="pdf-margin" class="text-input" min="4" max="25" step="1" value="10" />
                </div>
              </div>

              <!-- Opções do modo Grade Simples (jsPDF) -->
              <div id="pdf-simple-options" class="admin-form-grid">
                <div class="admin-form-grid cols-3">
                  <div class="form-group">
                    <label for="pdf-qr-size" class="field-label">Tamanho QR (mm)</label>
                    <input type="number" id="pdf-qr-size" class="text-input" min="15" max="100" step="1" value="30" />
                  </div>
                  <div class="form-group">
                    <label for="pdf-padding" class="field-label">Borda interna (mm)</label>
                    <input type="number" id="pdf-padding" class="text-input" min="1" max="15" step="0.5" value="3" />
                  </div>
                  <div class="form-group">
                    <label for="pdf-gap" class="field-label">Espaçamento (mm)</label>
                    <input type="number" id="pdf-gap" class="text-input" min="0" max="20" step="0.5" value="4" />
                  </div>
                </div>

                <div class="form-group">
                  <label for="pdf-label-mode" class="field-label">Micro-identificação abaixo do QR</label>
                  <select id="pdf-label-mode" class="select-input">
                    <option value="code_title">Código + Título curto (recomendado)</option>
                    <option value="code">Apenas micro-código (#k7m2x9)</option>
                    <option value="title">Apenas título minúsculo</option>
                    <option value="none">Nenhuma (somente o QR Code)</option>
                  </select>
                </div>
              </div>

              <!-- Opções do modo Etiqueta HTML Customizada -->
              <div id="pdf-html-options" class="admin-form-grid hidden">
                <div class="admin-form-grid cols-3">
                  <div class="form-group">
                    <label for="pdf-html-width" class="field-label">Largura etiqueta (mm)</label>
                    <input type="number" id="pdf-html-width" class="text-input" min="20" max="195" step="1" value="55" />
                  </div>
                  <div class="form-group">
                    <label for="pdf-html-height" class="field-label">Altura (mm, 0=auto)</label>
                    <input type="number" id="pdf-html-height" class="text-input" min="0" max="260" step="1" value="35" />
                  </div>
                  <div class="form-group">
                    <label for="pdf-html-gap" class="field-label">Espaçamento (mm)</label>
                    <input type="number" id="pdf-html-gap" class="text-input" min="0" max="20" step="0.5" value="4" />
                  </div>
                </div>

                <div class="tpl-editor-box">
                  <div class="interaction-header" style="margin-bottom:0.5rem;">
                    <label for="tpl-select" class="field-label">Modelo de Etiqueta (Firestore: sticker_templates)</label>
                    <div class="inline-row">
                      <button type="button" id="btn-tpl-new" class="btn-ghost btn-sm">Novo</button>
                      <button type="button" id="btn-tpl-save" class="btn-secondary btn-sm">Salvar no Banco</button>
                      <button type="button" id="btn-tpl-save-copy" class="btn-ghost btn-sm">Salvar Cópia</button>
                      <button type="button" id="btn-tpl-delete" class="btn-ghost btn-sm danger-text">Excluir</button>
                    </div>
                  </div>

                  <div class="admin-form-grid cols-2" style="margin-bottom:0.65rem;">
                    <div class="form-group">
                      <select id="tpl-select" class="select-input"></select>
                    </div>
                    <div class="form-group">
                      <input type="text" id="tpl-name" class="text-input" placeholder="Nome do modelo" maxlength="80" />
                    </div>
                  </div>

                  <p class="muted-small" style="margin-bottom:0.5rem;">
                    Variáveis: <code>{{QR_SVG}}</code> <code>{{CODE}}</code> <code>{{TITLE}}</code> <code>{{AUTHOR}}</code> <code>{{YEAR}}</code> <code>{{NOTES}}</code> <code>{{URL}}</code> <code>{{SHORT_URL}}</code> <code>{{PROJECT_NAME}}</code>
                  </p>

                  <div class="form-group" style="margin-bottom:0.6rem;">
                    <label for="tpl-html" class="field-label">HTML da Etiqueta</label>
                    <textarea id="tpl-html" class="comment-textarea code-textarea" rows="6"></textarea>
                  </div>

                  <div class="form-group" style="margin-bottom:0.7rem;">
                    <label for="tpl-css" class="field-label">CSS da Etiqueta</label>
                    <textarea id="tpl-css" class="comment-textarea code-textarea" rows="7"></textarea>
                  </div>

                  <div class="form-group" style="margin-bottom:0.7rem;">
                    <span class="field-label">Pré-visualização da Etiqueta (escala real aproximada)</span>
                    <iframe id="tpl-live-preview" class="tpl-preview-frame" sandbox="" title="Prévia da etiqueta HTML"></iframe>
                  </div>

                  <div class="prompt-box">
                    <div class="interaction-header" style="margin-bottom:0.35rem;">
                      <span class="field-label">Criar novos estilos com outra IA</span>
                      <button type="button" id="btn-copy-sticker-prompt" class="btn-secondary btn-sm">
                        Copiar Prompt para outra IA criar estilos
                      </button>
                    </div>
                    <details>
                      <summary class="muted-small" style="cursor:pointer;">Visualizar texto do prompt embutido</summary>
                      <textarea class="comment-textarea code-textarea" rows="7" readonly style="margin-top:0.45rem; font-size:0.78rem;">${escapeHtml(STICKER_AI_PROMPT)}</textarea>
                    </details>
                  </div>
                </div>
              </div>

              <label class="inline-row" style="cursor:pointer;">
                <input type="checkbox" id="pdf-cut-lines" checked />
                <span class="field-label">Imprimir linhas de corte pontilhadas ao redor de cada adesivo</span>
              </label>

              <label class="inline-row" style="cursor:pointer;">
                <input type="checkbox" id="pdf-mark-printed" checked />
                <span class="field-label">Marcar poemas gerados como "já impressos" no banco</span>
              </label>

              <div id="pdf-layout-summary" class="pdf-layout-summary">Calculando grade...</div>

              <button type="button" id="btn-generate-pdf" class="btn-primary">
                Gerar e Baixar PDF de QR Codes
              </button>
            </div>
          </div>

          <div class="admin-card">
            <div class="interaction-header">
              <h2 class="section-subtitle">Selecionar Poemas e Cópias</h2>
            </div>
            <div class="inline-row" style="margin-bottom:0.75rem;">
              <button type="button" id="btn-pdf-sel-all" class="btn-secondary btn-sm">Todos</button>
              <button type="button" id="btn-pdf-sel-new" class="btn-secondary btn-sm">Apenas novos</button>
              <button type="button" id="btn-pdf-sel-none" class="btn-ghost btn-sm">Limpar</button>
              <div class="inline-row" style="margin-left:auto;">
                <input type="number" id="pdf-bulk-copies" class="qty-input" min="1" max="200" value="1" />
                <button type="button" id="btn-pdf-apply-copies" class="btn-ghost btn-sm">Aplicar cópias</button>
              </div>
            </div>
            <div id="pdf-poem-list" class="pdf-poem-list"></div>
          </div>
        </div>
      </section>

      <!-- ABA 4: MODERAÇÃO & ESTATÍSTICAS -->
      <section id="tab-moderation" class="admin-panel hidden">
        <div id="adm-kpi-grid" class="kpi-grid"></div>

        <div class="admin-grid-2">
          <div class="admin-card">
            <h2 class="section-subtitle" style="margin-bottom:0.75rem;">Fila de Denúncias (!)</h2>
            <div id="adm-reports-list"></div>
          </div>

          <div class="admin-card">
            <h2 class="section-subtitle" style="margin-bottom:0.75rem;">Comentários Retidos (Shadowban)</h2>
            <div id="adm-shadow-comments-list"></div>
          </div>
        </div>

        <div class="admin-grid-2" style="margin-top:1.1rem;">
          <div class="admin-card">
            <h2 class="section-subtitle" style="margin-bottom:0.75rem;">Visualizações por Poema</h2>
            <div class="admin-table-wrap preview-scroll">
              <table id="adm-stats-table" class="admin-table">
                <thead>
                  <tr>
                    <th class="sortable" data-sort-table="stats" data-sort-key="code">Código <span class="sort-ind">↕</span></th>
                    <th class="sortable" data-sort-table="stats" data-sort-key="title">Poema / Autor <span class="sort-ind">↕</span></th>
                    <th class="sortable" data-sort-table="stats" data-sort-key="views">Views <span class="sort-ind">↕</span></th>
                    <th class="sortable" data-sort-table="stats" data-sort-key="comments">Comentários <span class="sort-ind">↕</span></th>
                  </tr>
                </thead>
                <tbody id="adm-stats-tbody"></tbody>
              </table>
            </div>
          </div>

          <div class="admin-card">
            <h2 class="section-subtitle" style="margin-bottom:0.75rem;">Usuários com Shadowban</h2>
            <div id="adm-shadow-users-list"></div>
          </div>
        </div>

        <!-- LISTA COMPLETA DE TODOS OS USUÁRIOS (readers) + BLOQUEIO DE VIEWS -->
        <div class="admin-card" style="margin-top:1.1rem;">
          <div class="interaction-header">
            <div>
              <h2 class="section-subtitle">Todos os Leitores / Usuários (<span id="adm-readers-count">0</span>)</h2>
              <p class="muted-small">Inclui leitores que nunca comentaram. Marque contas de teste para não inflar as visualizações.</p>
            </div>
            <div class="inline-row">
              <button type="button" id="btn-readers-ignore-views" class="btn-secondary btn-sm"></button>
              <input type="search" id="adm-readers-search" class="text-input" style="max-width:220px;" placeholder="Filtrar nome ou @user..." />
            </div>
          </div>
          <div class="admin-table-wrap preview-scroll">
            <table id="adm-readers-table" class="admin-table">
              <thead>
                <tr>
                  <th class="sortable" data-sort-table="readers" data-sort-key="name">Usuário <span class="sort-ind">↕</span></th>
                  <th class="sortable" data-sort-table="readers" data-sort-key="found">Poemas encontrados <span class="sort-ind">↕</span></th>
                  <th class="sortable" data-sort-table="readers" data-sort-key="shadow">Shadowban <span class="sort-ind">↕</span></th>
                  <th class="sortable" data-sort-table="readers" data-sort-key="ignoreViews">Contagem de Views <span class="sort-ind">↕</span></th>
                  <th>Ações</th>
                </tr>
              </thead>
              <tbody id="adm-readers-tbody"></tbody>
            </table>
          </div>
        </div>
      </section>
    </div>
  `;

  bindAdminEvents();
}

function bindAdminEvents() {
  // Logout / Refresh / Toggle ignorar views do navegador
  document.getElementById('btn-admin-logout').addEventListener('click', () => signOut(auth));
  document.getElementById('btn-admin-refresh').addEventListener('click', refreshAllAdminData);
  document.getElementById('btn-topbar-ignore-views').addEventListener('click', toggleBrowserViewsIgnored);
  document.getElementById('btn-readers-ignore-views').addEventListener('click', toggleBrowserViewsIgnored);
  syncIgnoreBrowserButtonsUI();

  // Tabs
  document.querySelectorAll('.admin-tab-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.admin-tab-btn').forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
      const target = btn.dataset.tab;
      document.querySelectorAll('.admin-panel').forEach((panel) => {
        panel.classList.toggle('hidden', panel.id !== `tab-${target}`);
      });
    });
  });

  // Ordenação clicável das 3 tabelas
  document.querySelectorAll('th.sortable').forEach((th) => {
    th.addEventListener('click', () => {
      const table = th.dataset.sortTable;
      const key = th.dataset.sortKey;
      toggleSortState(table, key);
      if (table === 'poems') renderAdminPoemsTable();
      else if (table === 'stats') renderStatsTable();
      else if (table === 'readers') renderReadersTable();
    });
  });

  // Tab 1: Form Poema + Preview ao vivo
  resetPoemForm();
  document.getElementById('btn-reset-poem-form').addEventListener('click', resetPoemForm);
  document.getElementById('btn-gen-code').addEventListener('click', () => {
    document.getElementById('adm-code').value = generateShortCode(6);
  });
  document.getElementById('btn-new-art-seed').addEventListener('click', () => {
    currentSeed = Math.floor(1 + Math.random() * 999999);
    document.getElementById('adm-seed').value = String(currentSeed);
    updateAdminLivePreview();
  });

  document.querySelectorAll('.tag-chip').forEach((chip) => {
    chip.addEventListener('click', () => {
      const tagsEl = document.getElementById('adm-tags');
      const list = parseTagsString(tagsEl.value);
      const tag = chip.dataset.tag;
      if (!list.includes(tag)) list.push(tag);
      tagsEl.value = list.join(', ');
      updateAdminLivePreview();
    });
  });

  const liveFields = [
    'adm-title', 'adm-author', 'adm-year', 'adm-body', 'adm-tags', 'adm-notes',
    'adm-font', 'adm-seed', 'adm-custom-colors', 'adm-accent-color',
    'adm-card-bg', 'adm-poem-color', 'adm-author-color',
  ];
  liveFields.forEach((id) => {
    const el = document.getElementById(id);
    if (el) {
      el.addEventListener('input', updateAdminLivePreview);
      el.addEventListener('change', updateAdminLivePreview);
    }
  });

  document.getElementById('admin-poem-form').addEventListener('submit', handleSavePoem);
  document.getElementById('adm-poems-search').addEventListener('input', renderAdminPoemsTable);

  // Tab 2: Importação
  const dropzone = document.getElementById('import-dropzone');
  const fileInput = document.getElementById('import-file-input');
  dropzone.addEventListener('click', () => fileInput.click());
  dropzone.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropzone.classList.add('dragover');
  });
  dropzone.addEventListener('dragleave', () => dropzone.classList.remove('dragover'));
  dropzone.addEventListener('drop', (e) => {
    e.preventDefault();
    dropzone.classList.remove('dragover');
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleImportFile(e.dataTransfer.files[0]);
    }
  });
  fileInput.addEventListener('change', () => {
    if (fileInput.files && fileInput.files[0]) {
      handleImportFile(fileInput.files[0]);
    }
  });

  document.getElementById('btn-download-txt-sample').addEventListener('click', () => {
    const txtSample = [
      'Titulo: Vento na Esquina',
      'Autor: Clarice Urbana',
      'Ano: 2025',
      'Tags: borboleta, cidade, noite',
      'Outros: Poste próximo à padaria',
      'Poema:',
      'Entre o cinza do asfalto',
      'pousou leve um verso azul',
      'quem tem pressa não repara',
      'mas o muro guarda a luz.',
      '---',
      'Autor: Poeta Anônimo',
      'Tags: mar, tempo',
      'Poema:',
      'O relógio cansou de contar minutos',
      'e virou maré na palma da mão.',
    ].join('\n');
    triggerTextDownload('modelo-poemas.txt', txtSample, 'text/plain;charset=utf-8');
  });

  document.getElementById('btn-download-json-sample').addEventListener('click', () => {
    const jsonSample = JSON.stringify([
      {
        titulo: 'Chuva de Verão',
        autor: 'Rafael Silva',
        ano: '2025',
        tags: ['mar', 'flor'],
        outros: 'Ponto de ônibus central',
        poema: 'Cai a chuva mansa na calçada quente\nCada gota acorda uma flor dormente.',
      },
    ], null, 2);
    triggerTextDownload('modelo-poemas.json', jsonSample, 'application/json;charset=utf-8');
  });

  document.getElementById('btn-import-select-all').addEventListener('click', () => {
    importRows.forEach((r) => { r._selected = true; });
    renderImportPreviewTable();
  });
  document.getElementById('btn-import-select-none').addEventListener('click', () => {
    importRows.forEach((r) => { r._selected = false; });
    renderImportPreviewTable();
  });
  document.getElementById('btn-commit-import').addEventListener('click', commitBatchImport);

  ['sql-table-select', 'sql-col-body', 'sql-col-author', 'sql-col-title', 'sql-col-year', 'sql-col-tags', 'sql-col-notes', 'sql-col-code'].forEach((id) => {
    document.getElementById(id).addEventListener('change', (e) => {
      if (id === 'sql-table-select') {
        populateSqliteColumnSelectors(e.target.value);
      }
      extractSqliteRowsWithMapping();
    });
  });

  // Tab 3: PDF & Etiquetas HTML
  document.getElementById('pdf-render-mode').addEventListener('change', togglePdfRenderModeUI);
  [
    'pdf-base-url', 'pdf-paper', 'pdf-qr-size', 'pdf-padding', 'pdf-gap',
    'pdf-margin', 'pdf-label-mode', 'pdf-cut-lines',
    'pdf-html-width', 'pdf-html-height', 'pdf-html-gap',
  ].forEach((id) => {
    const el = document.getElementById(id);
    if (el) {
      el.addEventListener('input', () => { updatePdfSummary(); renderStickerLivePreview(); });
      el.addEventListener('change', () => { updatePdfSummary(); renderStickerLivePreview(); });
    }
  });

  document.getElementById('tpl-select').addEventListener('change', (e) => {
    loadTemplateIntoEditor(e.target.value);
  });
  ['tpl-html', 'tpl-css'].forEach((id) => {
    document.getElementById(id).addEventListener('input', renderStickerLivePreview);
  });
  document.getElementById('btn-tpl-new').addEventListener('click', handleNewStickerTemplate);
  document.getElementById('btn-tpl-save').addEventListener('click', () => handleSaveStickerTemplate(false));
  document.getElementById('btn-tpl-save-copy').addEventListener('click', () => handleSaveStickerTemplate(true));
  document.getElementById('btn-tpl-delete').addEventListener('click', handleDeleteStickerTemplate);

  document.getElementById('btn-copy-sticker-prompt').addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(STICKER_AI_PROMPT);
      showToast('Prompt copiado! Cole em outra IA para gerar novos estilos.', 'success');
    } catch (e) {
      prompt('Copie o prompt abaixo:', STICKER_AI_PROMPT);
    }
  });

  document.getElementById('btn-pdf-sel-all').addEventListener('click', () => {
    allPoems.forEach((p) => {
      const cur = pdfSelectionState.get(p.code) || { copies: 1 };
      pdfSelectionState.set(p.code, { selected: true, copies: Math.max(1, cur.copies || 1) });
    });
    renderPdfPoemList();
  });
  document.getElementById('btn-pdf-sel-new').addEventListener('click', () => {
    allPoems.forEach((p) => {
      const isNew = !p.qrPrintedAt && (Number(p.views) || 0) === 0;
      const cur = pdfSelectionState.get(p.code) || { copies: 1 };
      pdfSelectionState.set(p.code, { selected: isNew, copies: Math.max(1, cur.copies || 1) });
    });
    renderPdfPoemList();
  });
  document.getElementById('btn-pdf-sel-none').addEventListener('click', () => {
    allPoems.forEach((p) => {
      const cur = pdfSelectionState.get(p.code) || { copies: 1 };
      pdfSelectionState.set(p.code, { selected: false, copies: cur.copies || 1 });
    });
    renderPdfPoemList();
  });
  document.getElementById('btn-pdf-apply-copies').addEventListener('click', () => {
    const qty = Math.max(1, Math.min(200, parseInt(document.getElementById('pdf-bulk-copies').value, 10) || 1));
    allPoems.forEach((p) => {
      const cur = pdfSelectionState.get(p.code) || { selected: false, copies: 1 };
      if (cur.selected) {
        pdfSelectionState.set(p.code, { selected: true, copies: qty });
      }
    });
    renderPdfPoemList();
  });
  document.getElementById('btn-generate-pdf').addEventListener('click', handleGeneratePdfOrPrint);

  // Tab 4: Filtro de leitores
  document.getElementById('adm-readers-search').addEventListener('input', renderReadersTable);

  populateStickerTemplateSelect();
  loadTemplateIntoEditor(currentTemplateId);
  togglePdfRenderModeUI();
}

// ============================================================================
// CARREGAMENTO GERAL DOS DADOS NO ADMIN
// ============================================================================
async function refreshAllAdminData() {
  try {
    const [poemsSnap, commentsSnap, reportsSnap, readersSnap] = await Promise.all([
      getDocs(collection(db, 'poems')),
      getDocs(collection(db, 'comments')),
      getDocs(collection(db, 'reports')),
      getDocs(collection(db, 'readers')),
    ]);

    // sticker_templates carregado isoladamente para não quebrar antes de republicar firestore.rules
    try {
      const tplSnap = await getDocs(collection(db, 'sticker_templates'));
      allDbTemplates = tplSnap.docs
        .map((d) => ({ id: d.id, isDefault: false, ...d.data() }))
        .sort((a, b) => String(a.name || '').localeCompare(String(b.name || ''), 'pt-BR'));
    } catch (tplErr) {
      console.warn('sticker_templates indisponível (verifique firestore.rules):', tplErr);
      allDbTemplates = [];
    }

    allPoems = poemsSnap.docs
      .map((d) => ({ id: d.id, code: d.id, ...d.data() }))
      .sort((a, b) => toMs(b.createdAt) - toMs(a.createdAt));

    allComments = commentsSnap.docs
      .map((d) => ({ id: d.id, ...d.data() }))
      .sort((a, b) => (b.createdAtMs || toMs(b.createdAt)) - (a.createdAtMs || toMs(a.createdAt)));

    allReports = reportsSnap.docs
      .map((d) => ({ id: d.id, ...d.data() }))
      .sort((a, b) => (b.createdAtMs || toMs(b.createdAt)) - (a.createdAtMs || toMs(a.createdAt)));

    allReaders = readersSnap.docs.map((d) => ({
      id: d.id,
      usernameKey: d.data().usernameKey || d.id,
      ...d.data(),
    }));

    for (const p of allPoems) {
      if (!pdfSelectionState.has(p.code)) {
        pdfSelectionState.set(p.code, { selected: true, copies: 1 });
      }
    }

    if (!editingCode) {
      const codeInput = document.getElementById('adm-code');
      if (codeInput && (!codeInput.value || allPoems.some((p) => p.code === codeInput.value))) {
        codeInput.value = generateShortCode(6);
      }
    }

    populateStickerTemplateSelect();
    renderAdminPoemsTable();
    renderPdfPoemList();
    renderModerationAndStats();
  } catch (err) {
    console.error(err);
    showToast('Erro ao carregar dados do Firestore. Verifique as firestore.rules.', 'error');
  }
}

// ============================================================================
// ABA 1: FORMULÁRIO DE POEMA + PREVIEW + TABELA ORDENÁVEL
// ============================================================================
function resetPoemForm() {
  editingCode = null;
  currentSeed = Math.floor(1 + Math.random() * 999999);
  document.getElementById('poem-form-heading').textContent = 'Cadastrar Novo Poema';
  const codeInput = document.getElementById('adm-code');
  codeInput.disabled = false;
  codeInput.value = generateShortCode(6);
  document.getElementById('adm-title').value = '';
  document.getElementById('adm-author').value = '';
  document.getElementById('adm-year').value = '';
  document.getElementById('adm-body').value = '';
  document.getElementById('adm-tags').value = '';
  document.getElementById('adm-notes').value = '';
  document.getElementById('adm-font').value = 'serif';
  document.getElementById('adm-seed').value = String(currentSeed);
  document.getElementById('adm-custom-colors').checked = false;
  document.getElementById('adm-accent-color').value = DEFAULT_STYLE.accentColor;
  document.getElementById('adm-card-bg').value = DEFAULT_STYLE.cardBg;
  document.getElementById('adm-poem-color').value = DEFAULT_STYLE.poemColor;
  document.getElementById('adm-author-color').value = DEFAULT_STYLE.authorColor;
  updateAdminLivePreview();
}

function readPoemFormValues() {
  const accentColor = document.getElementById('adm-accent-color').value;
  const cardBg = document.getElementById('adm-card-bg').value;
  const poemColor = document.getElementById('adm-poem-color').value;
  const authorColor = document.getElementById('adm-author-color').value;

  document.getElementById('lbl-accent-color').textContent = accentColor;
  document.getElementById('lbl-card-bg').textContent = cardBg;
  document.getElementById('lbl-poem-color').textContent = poemColor;
  document.getElementById('lbl-author-color').textContent = authorColor;

  return {
    code: document.getElementById('adm-code').value.trim().replace(/[^a-zA-Z0-9_-]/g, ''),
    title: document.getElementById('adm-title').value.trim(),
    author: document.getElementById('adm-author').value.trim(),
    year: document.getElementById('adm-year').value.trim(),
    body: document.getElementById('adm-body').value.replace(/\r\n/g, '\n').trim(),
    tags: parseTagsString(document.getElementById('adm-tags').value),
    notes: document.getElementById('adm-notes').value.trim(),
    seed: Number(document.getElementById('adm-seed').value) || 1,
    style: {
      customColors: document.getElementById('adm-custom-colors').checked,
      accentColor,
      cardBg,
      poemColor,
      authorColor,
      fontFamily: document.getElementById('adm-font').value,
    },
  };
}

function updateAdminLivePreview() {
  const data = readPoemFormValues();
  const card = document.getElementById('admin-live-preview');
  const titleEl = document.getElementById('adm-preview-title');
  const bodyEl = document.getElementById('adm-preview-body');
  const authorEl = document.getElementById('adm-preview-author');
  const yearEl = document.getElementById('adm-preview-year');
  const notesEl = document.getElementById('adm-preview-notes');
  const artEl = document.getElementById('adm-preview-art');

  if (data.title) {
    titleEl.textContent = data.title;
    titleEl.classList.remove('hidden');
  } else {
    titleEl.classList.add('hidden');
  }

  bodyEl.textContent = data.body || 'Seus versos aparecerão aqui conforme você digita...';
  authorEl.textContent = data.author || 'Autor do poema';

  if (data.year) {
    yearEl.textContent = `(${data.year})`;
    yearEl.classList.remove('hidden');
  } else {
    yearEl.classList.add('hidden');
  }

  if (data.notes) {
    notesEl.textContent = `📍 ${data.notes}`;
    notesEl.classList.remove('hidden');
  } else {
    notesEl.classList.add('hidden');
  }

  const palette = applyPoemCardStyle(card, data.style, isDarkTheme());
  artEl.innerHTML = generatePoemArtSVG(data.tags, data.seed, palette);
}

async function handleSavePoem(e) {
  e.preventDefault();
  const data = readPoemFormValues();
  if (!data.code || data.code.length < 3) {
    showToast('Informe um código curto válido (mínimo 3 caracteres).', 'error');
    return;
  }
  if (!data.body) {
    showToast('O texto do poema é obrigatório.', 'error');
    return;
  }

  const btn = document.getElementById('btn-save-poem');
  btn.disabled = true;

  try {
    const ref = doc(db, 'poems', data.code);
    if (!editingCode) {
      const existsSnap = await getDoc(ref);
      if (existsSnap.exists()) {
        showToast(`O código "${data.code}" já está em uso. Gere outro código.`, 'error');
        btn.disabled = false;
        return;
      }
      await setDoc(ref, {
        ...data,
        views: 0,
        qrPrintedAt: null,
        createdAt: serverTimestamp(),
        updatedAt: serverTimestamp(),
      });
      showToast('Poema cadastrado com sucesso!', 'success');
    } else {
      await updateDoc(ref, {
        title: data.title,
        author: data.author,
        year: data.year,
        body: data.body,
        tags: data.tags,
        notes: data.notes,
        seed: data.seed,
        style: data.style,
        updatedAt: serverTimestamp(),
      });
      showToast('Poema atualizado!', 'success');
    }

    resetPoemForm();
    await refreshAllAdminData();
  } catch (err) {
    console.error(err);
    showToast('Erro ao salvar poema no Firestore.', 'error');
  } finally {
    btn.disabled = false;
  }
}

function loadPoemIntoForm(poem) {
  editingCode = poem.code;
  currentSeed = poem.seed || 1;
  document.getElementById('poem-form-heading').textContent = `Editando Poema (#${poem.code})`;
  const codeInput = document.getElementById('adm-code');
  codeInput.value = poem.code;
  codeInput.disabled = true;

  document.getElementById('adm-title').value = poem.title || '';
  document.getElementById('adm-author').value = poem.author || '';
  document.getElementById('adm-year').value = poem.year || '';
  document.getElementById('adm-body').value = poem.body || '';
  document.getElementById('adm-tags').value = Array.isArray(poem.tags) ? poem.tags.join(', ') : '';
  document.getElementById('adm-notes').value = poem.notes || '';

  const st = { ...DEFAULT_STYLE, ...(poem.style || {}) };
  document.getElementById('adm-font').value = st.fontFamily || 'serif';
  document.getElementById('adm-seed').value = String(currentSeed);
  document.getElementById('adm-custom-colors').checked = Boolean(st.customColors);
  document.getElementById('adm-accent-color').value = st.accentColor || DEFAULT_STYLE.accentColor;
  document.getElementById('adm-card-bg').value = st.cardBg || DEFAULT_STYLE.cardBg;
  document.getElementById('adm-poem-color').value = st.poemColor || DEFAULT_STYLE.poemColor;
  document.getElementById('adm-author-color').value = st.authorColor || DEFAULT_STYLE.authorColor;
  updateAdminLivePreview();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function renderAdminPoemsTable() {
  const tbody = document.getElementById('adm-poems-tbody');
  const countEl = document.getElementById('adm-poems-count');
  const search = normalizeTextToken(document.getElementById('adm-poems-search').value);

  const filtered = allPoems.filter((p) => {
    if (!search) return true;
    const hay = normalizeTextToken(
      `${p.code} ${p.title || ''} ${p.author || ''} ${(p.tags || []).join(' ')} ${p.notes || ''}`
    );
    return hay.includes(search);
  });

  const { key, dir } = tableSortState.poems;
  const mult = dir === 'asc' ? 1 : -1;
  const sorted = [...filtered].sort((a, b) => {
    if (key === 'code') {
      return mult * String(a.code || '').localeCompare(String(b.code || ''), 'pt-BR');
    }
    if (key === 'title') {
      const ta = `${a.title || (a.body || '').split('\n')[0]} ${a.author || ''}`;
      const tb = `${b.title || (b.body || '').split('\n')[0]} ${b.author || ''}`;
      return mult * ta.localeCompare(tb, 'pt-BR', { sensitivity: 'base' });
    }
    if (key === 'tags') {
      const ga = (a.tags || []).join(', ');
      const gb = (b.tags || []).join(', ');
      return mult * ga.localeCompare(gb, 'pt-BR', { sensitivity: 'base' });
    }
    if (key === 'views') {
      return mult * ((Number(a.views) || 0) - (Number(b.views) || 0));
    }
    const pa = a.qrPrintedAt ? 1 : 0;
    const pb = b.qrPrintedAt ? 1 : 0;
    if (pa !== pb) return mult * (pa - pb);
    return mult * (toMs(a.createdAt) - toMs(b.createdAt));
  });

  updateSortIndicators('#adm-poems-table', tableSortState.poems);
  countEl.textContent = String(allPoems.length);

  if (sorted.length === 0) {
    tbody.innerHTML = '<tr><td colspan="6" class="muted-small">Nenhum poema encontrado.</td></tr>';
    return;
  }

  const baseUrl =
    document.getElementById('pdf-base-url')?.value ||
    SITE_CONFIG.baseUrl ||
    `${window.location.origin}${window.location.pathname}`;

  tbody.innerHTML = sorted
    .map((p) => {
      const titleOrFirst = p.title || (p.body || '').split('\n')[0].slice(0, 38) + '…';
      const tagsText = (p.tags || []).join(', ') || '—';
      const qrBadge = p.qrPrintedAt
        ? '<span class="badge-pill badge-ok">Impresso</span>'
        : '<span class="badge-pill badge-muted">Novo</span>';
      const createdMs = toMs(p.createdAt);
      const dateStr = createdMs ? new Date(createdMs).toLocaleDateString('pt-BR') : '—';
      return `
        <tr>
          <td><code>${escapeHtml(p.code)}</code></td>
          <td><strong>${escapeHtml(titleOrFirst)}</strong><br/><span class="muted-small">${escapeHtml(p.author || 'Anônimo')}</span></td>
          <td><span class="muted-small">${escapeHtml(tagsText)}</span></td>
          <td>${qrBadge}<br/><span class="muted-small">${escapeHtml(dateStr)}</span></td>
          <td><strong>${Number(p.views) || 0}</strong></td>
          <td>
            <div class="inline-row">
              <button type="button" class="btn-secondary btn-sm adm-edit-poem" data-code="${escapeHtml(p.code)}">Editar</button>
              <button type="button" class="btn-ghost btn-sm adm-copy-url" data-code="${escapeHtml(p.code)}">Link</button>
              <a href="?p=${encodeURIComponent(p.code)}" target="_blank" rel="noopener" class="btn-ghost btn-sm" style="text-decoration:none;">Abrir</a>
              <button type="button" class="btn-ghost btn-sm danger-text adm-del-poem" data-code="${escapeHtml(p.code)}">Excluir</button>
            </div>
          </td>
        </tr>
      `;
    })
    .join('');

  tbody.querySelectorAll('.adm-edit-poem').forEach((btn) => {
    btn.addEventListener('click', () => {
      const poem = allPoems.find((x) => x.code === btn.dataset.code);
      if (poem) loadPoemIntoForm(poem);
    });
  });

  tbody.querySelectorAll('.adm-copy-url').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const url = buildPoemQrUrl(baseUrl, btn.dataset.code);
      try {
        await navigator.clipboard.writeText(url);
        showToast(`URL copiada: ${url}`, 'success');
      } catch (e) {
        prompt('Copie a URL do QR Code:', url);
      }
    });
  });

  tbody.querySelectorAll('.adm-del-poem').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const code = btn.dataset.code;
      if (!confirm(`Excluir definitivamente o poema #${code}?`)) return;
      try {
        await deleteDoc(doc(db, 'poems', code));
        showToast('Poema excluído.', 'success');
        await refreshAllAdminData();
      } catch (err) {
        console.error(err);
        showToast('Erro ao excluir poema.', 'error');
      }
    });
  });
}

// ============================================================================
// ABA 2: IMPORTAÇÃO EM MASSA (.TXT, .JSON, .DB VIA SQL.JS)
// ============================================================================
function triggerTextDownload(filename, content, mime) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

async function handleImportFile(file) {
  const ext = file.name.split('.').pop().toLowerCase();
  document.getElementById('sqlite-mapper-box').classList.add('hidden');
  importRows = [];

  try {
    if (ext === 'txt') {
      const text = await file.text();
      importRows = parseTxtPoems(text);
      showImportPreview();
    } else if (ext === 'json') {
      const text = await file.text();
      importRows = parseJsonPoems(text);
      showImportPreview();
    } else if (ext === 'db' || ext === 'sqlite' || ext === 'sqlite3') {
      const buffer = await file.arrayBuffer();
      await loadSqliteFile(new Uint8Array(buffer));
    } else {
      showToast('Formato não suportado. Use .txt, .json ou .db.', 'error');
    }
  } catch (err) {
    console.error(err);
    showToast(`Erro ao ler arquivo: ${err.message || err}`, 'error');
  }
}

function parseTxtPoems(rawText) {
  const blocks = rawText.replace(/\r\n/g, '\n').split(/^\s*---\s*$/m);
  const results = [];

  for (const block of blocks) {
    const trimmed = block.trim();
    if (!trimmed) continue;

    const lines = trimmed.split('\n');
    const item = {
      code: '',
      title: '',
      author: '',
      year: '',
      tags: [],
      notes: '',
      body: '',
      _selected: true,
    };

    let inPoemBody = false;
    const poemLines = [];
    const fallbackLines = [];

    for (const line of lines) {
      if (inPoemBody) {
        poemLines.push(line);
        continue;
      }

      const match = line.match(/^([^:]{2,20}):(.*)$/);
      if (match) {
        const keyNorm = normalizeTextToken(match[1]);
        const val = match[2].trim();

        if (keyNorm === 'titulo' || keyNorm === 'title') {
          item.title = val;
        } else if (keyNorm === 'autor' || keyNorm === 'author') {
          item.author = val;
        } else if (keyNorm === 'ano' || keyNorm === 'year') {
          item.year = val;
        } else if (keyNorm === 'tags' || keyNorm === 'tag' || keyNorm === 'etiquetas') {
          item.tags = parseTagsString(val);
        } else if (keyNorm === 'outros' || keyNorm === 'observacoes' || keyNorm === 'obs' || keyNorm === 'notes' || keyNorm === 'local') {
          item.notes = val;
        } else if (keyNorm === 'codigo' || keyNorm === 'code') {
          item.code = val.replace(/[^a-zA-Z0-9_-]/g, '');
        } else if (keyNorm === 'poema' || keyNorm === 'texto' || keyNorm === 'body' || keyNorm === 'versos') {
          inPoemBody = true;
          if (val) poemLines.push(val);
        } else {
          fallbackLines.push(line);
        }
      } else {
        fallbackLines.push(line);
      }
    }

    item.body = (poemLines.length > 0 ? poemLines : fallbackLines).join('\n').trim();
    if (!item.author) item.author = 'Anônimo';
    if (item.body) results.push(item);
  }

  return results;
}

function parseJsonPoems(rawText) {
  const parsed = JSON.parse(rawText);
  const arr = Array.isArray(parsed)
    ? parsed
    : Array.isArray(parsed.poems)
    ? parsed.poems
    : Array.isArray(parsed.poemas)
    ? parsed.poemas
    : [];

  return arr
    .map((obj) => {
      const body = String(obj.body || obj.poema || obj.texto || obj.content || '').replace(/\r\n/g, '\n').trim();
      return {
        code: String(obj.code || obj.codigo || '').replace(/[^a-zA-Z0-9_-]/g, ''),
        title: String(obj.title || obj.titulo || obj['título'] || '').trim(),
        author: String(obj.author || obj.autor || 'Anônimo').trim(),
        year: String(obj.year || obj.ano || '').trim(),
        tags: parseTagsString(obj.tags || obj.etiquetas || ''),
        notes: String(obj.notes || obj.outros || obj.observacoes || obj.obs || '').trim(),
        body,
        _selected: true,
      };
    })
    .filter((item) => item.body);
}

async function ensureSqlJsLoaded() {
  if (typeof window.initSqlJs === 'function') {
    return window.initSqlJs({
      locateFile: (file) => `https://cdn.jsdelivr.net/npm/sql.js@1.13.0/dist/${file}`,
    });
  }
  await new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = 'https://cdn.jsdelivr.net/npm/sql.js@1.13.0/dist/sql-wasm.js';
    script.onload = resolve;
    script.onerror = () => reject(new Error('Falha ao carregar sql.js via CDN.'));
    document.head.appendChild(script);
  });
  return window.initSqlJs({
    locateFile: (file) => `https://cdn.jsdelivr.net/npm/sql.js@1.13.0/dist/${file}`,
  });
}

async function loadSqliteFile(uint8Bytes) {
  showToast('Carregando motor SQLite no navegador...');
  const SQL = await ensureSqlJsLoaded();
  if (sqliteDbInstance) {
    sqliteDbInstance.close();
  }
  sqliteDbInstance = new SQL.Database(uint8Bytes);

  const tablesRes = sqliteDbInstance.exec(
    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
  );
  const tables = tablesRes.length > 0 ? tablesRes[0].values.map((r) => String(r[0])) : [];
  if (tables.length === 0) {
    throw new Error('Nenhuma tabela encontrada neste arquivo .db.');
  }

  const tableSelect = document.getElementById('sql-table-select');
  tableSelect.innerHTML = tables.map((t) => `<option value="${escapeHtml(t)}">${escapeHtml(t)}</option>`).join('');
  document.getElementById('sqlite-mapper-box').classList.remove('hidden');

  populateSqliteColumnSelectors(tables[0]);
  extractSqliteRowsWithMapping();
}

function populateSqliteColumnSelectors(tableName) {
  if (!sqliteDbInstance) return;
  const safeTable = tableName.replace(/"/g, '""');
  const pragmaRes = sqliteDbInstance.exec(`PRAGMA table_info("${safeTable}");`);
  const cols = pragmaRes.length > 0 ? pragmaRes[0].values.map((r) => String(r[1])) : [];

  const guessColumn = (candidates) => {
    for (const c of cols) {
      const norm = normalizeTextToken(c);
      if (candidates.some((cand) => norm === cand || norm.includes(cand))) return c;
    }
    return '';
  };

  const fillSelect = (selectId, guessed) => {
    const sel = document.getElementById(selectId);
    sel.innerHTML =
      '<option value="">(Ignorar)</option>' +
      cols.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join('');
    if (guessed) sel.value = guessed;
  };

  fillSelect('sql-col-body', guessColumn(['poema', 'body', 'texto', 'content', 'versos']));
  fillSelect('sql-col-author', guessColumn(['autor', 'author', 'poeta']));
  fillSelect('sql-col-title', guessColumn(['titulo', 'title', 'nome']));
  fillSelect('sql-col-year', guessColumn(['ano', 'year', 'data']));
  fillSelect('sql-col-tags', guessColumn(['tags', 'tag', 'tema', 'categoria']));
  fillSelect('sql-col-notes', guessColumn(['outros', 'notes', 'obs', 'observacao', 'local']));
  fillSelect('sql-col-code', guessColumn(['codigo', 'code', 'slug']));
}

function extractSqliteRowsWithMapping() {
  if (!sqliteDbInstance) return;
  const table = document.getElementById('sql-table-select').value;
  const safeTable = table.replace(/"/g, '""');
  const res = sqliteDbInstance.exec(`SELECT * FROM "${safeTable}";`);

  if (res.length === 0) {
    importRows = [];
    showImportPreview();
    return;
  }

  const columns = res[0].columns;
  const idx = (selectId) => {
    const colName = document.getElementById(selectId).value;
    return colName ? columns.indexOf(colName) : -1;
  };

  const iBody = idx('sql-col-body');
  const iAuthor = idx('sql-col-author');
  const iTitle = idx('sql-col-title');
  const iYear = idx('sql-col-year');
  const iTags = idx('sql-col-tags');
  const iNotes = idx('sql-col-notes');
  const iCode = idx('sql-col-code');

  importRows = res[0].values
    .map((row) => {
      const body = iBody >= 0 && row[iBody] != null ? String(row[iBody]).replace(/\r\n/g, '\n').trim() : '';
      return {
        code: iCode >= 0 && row[iCode] != null ? String(row[iCode]).replace(/[^a-zA-Z0-9_-]/g, '') : '',
        title: iTitle >= 0 && row[iTitle] != null ? String(row[iTitle]).trim() : '',
        author: iAuthor >= 0 && row[iAuthor] != null ? String(row[iAuthor]).trim() : 'Anônimo',
        year: iYear >= 0 && row[iYear] != null ? String(row[iYear]).trim() : '',
        tags: iTags >= 0 && row[iTags] != null ? parseTagsString(String(row[iTags])) : [],
        notes: iNotes >= 0 && row[iNotes] != null ? String(row[iNotes]).trim() : '',
        body,
        _selected: true,
      };
    })
    .filter((item) => item.body);

  showImportPreview();
}

function showImportPreview() {
  const existingSet = new Set(allPoems.map((p) => p.code));
  for (const row of importRows) {
    if (!row.code) {
      row.code = generateShortCode(6, existingSet);
    }
    existingSet.add(row.code);
  }
  document.getElementById('import-preview-box').classList.remove('hidden');
  renderImportPreviewTable();
}

function renderImportPreviewTable() {
  const tbody = document.getElementById('import-preview-tbody');
  document.getElementById('import-count-label').textContent = String(importRows.length);

  if (importRows.length === 0) {
    tbody.innerHTML = '<tr><td colspan="5" class="muted-small">Nenhum poema válido identificado.</td></tr>';
    return;
  }

  tbody.innerHTML = importRows
    .map((r, i) => `
      <tr>
        <td><input type="checkbox" class="imp-row-chk" data-idx="${i}" ${r._selected ? 'checked' : ''} /></td>
        <td><code>${escapeHtml(r.code)}</code></td>
        <td><strong>${escapeHtml(r.title || '(Sem título)')}</strong><br/><span class="muted-small">${escapeHtml(r.author)}</span></td>
        <td><span class="muted-small">${escapeHtml(r.body.slice(0, 75))}${r.body.length > 75 ? '…' : ''}</span></td>
        <td><span class="muted-small">${escapeHtml(r.tags.join(', '))}</span></td>
      </tr>
    `)
    .join('');

  tbody.querySelectorAll('.imp-row-chk').forEach((chk) => {
    chk.addEventListener('change', () => {
      importRows[Number(chk.dataset.idx)]._selected = chk.checked;
    });
  });
}

async function commitBatchImport() {
  const selected = importRows.filter((r) => r._selected && r.body);
  if (selected.length === 0) {
    showToast('Marque pelo menos 1 poema para importar.', 'error');
    return;
  }

  const btn = document.getElementById('btn-commit-import');
  const progWrap = document.getElementById('import-progress-wrap');
  const progFill = document.getElementById('import-progress-fill');
  const defaultFont = document.getElementById('import-default-font').value;
  const defaultAccent = document.getElementById('import-default-accent').value;

  btn.disabled = true;
  progWrap.classList.remove('hidden');
  progFill.style.width = '0%';

  try {
    const chunkSize = 350;
    for (let i = 0; i < selected.length; i += chunkSize) {
      const chunk = selected.slice(i, i + chunkSize);
      const batch = writeBatch(db);
      for (const item of chunk) {
        const ref = doc(db, 'poems', item.code);
        batch.set(ref, {
          code: item.code,
          title: item.title,
          author: item.author || 'Anônimo',
          year: item.year,
          body: item.body,
          tags: item.tags,
          notes: item.notes,
          seed: Math.floor(1 + Math.random() * 999999),
          style: {
            ...DEFAULT_STYLE,
            customColors: false,
            accentColor: defaultAccent,
            fontFamily: defaultFont,
          },
          views: 0,
          qrPrintedAt: null,
          createdAt: serverTimestamp(),
          updatedAt: serverTimestamp(),
        });
      }
      await batch.commit();
      const pct = Math.min(100, Math.round(((i + chunk.length) / selected.length) * 100));
      progFill.style.width = `${pct}%`;
    }

    showToast(`${selected.length} poemas importados com sucesso!`, 'success');
    importRows = [];
    document.getElementById('import-preview-box').classList.add('hidden');
    await refreshAllAdminData();
  } catch (err) {
    console.error(err);
    showToast('Erro durante a importação em massa.', 'error');
  } finally {
    btn.disabled = false;
  }
}

// ============================================================================
// ABA 3: GERADOR DE PDF QR + ETIQUETAS HTML CUSTOMIZÁVEIS (FIRESTORE)
// ============================================================================
function generateQrSvgString(url) {
  if (typeof window.qrcode !== 'function') {
    throw new Error('Biblioteca qrcode-generator não carregada.');
  }
  const qr = window.qrcode(0, 'M');
  qr.addData(url);
  qr.make();
  const count = qr.getModuleCount();
  const total = count + 2; // 1 módulo de quiet zone branca em cada lado
  let d = '';
  for (let r = 0; r < count; r++) {
    for (let c = 0; c < count; c++) {
      if (qr.isDark(r, c)) {
        d += `M${c + 1},${r + 1}h1v1h-1z`;
      }
    }
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${total} ${total}" width="100%" height="100%" shape-rendering="crispEdges" class="qr-svg"><rect width="${total}" height="${total}" fill="#ffffff"/><path d="${d}" fill="#111111"/></svg>`;
}

function getAllAvailableTemplates() {
  return [...allDbTemplates, ...DEFAULT_STICKER_TEMPLATES];
}

function togglePdfRenderModeUI() {
  const mode = document.getElementById('pdf-render-mode').value;
  const isHtml = mode === 'html';
  document.getElementById('pdf-simple-options').classList.toggle('hidden', isHtml);
  document.getElementById('pdf-html-options').classList.toggle('hidden', !isHtml);
  document.getElementById('btn-generate-pdf').textContent = isHtml
    ? 'Abrir Folha de Impressão / Salvar PDF'
    : 'Gerar e Baixar PDF de QR Codes';
  updatePdfSummary();
  if (isHtml) renderStickerLivePreview();
}

function populateStickerTemplateSelect() {
  const sel = document.getElementById('tpl-select');
  if (!sel) return;

  let html = '';
  if (allDbTemplates.length > 0) {
    html += `<optgroup label="Salvos no Firestore">`;
    html += allDbTemplates
      .map((t) => `<option value="${escapeHtml(t.id)}">${escapeHtml(t.name || t.id)}</option>`)
      .join('');
    html += `</optgroup>`;
    html += `<optgroup label="Modelos Iniciais (Base)">`;
    html += DEFAULT_STICKER_TEMPLATES.map(
      (t) => `<option value="${escapeHtml(t.id)}">${escapeHtml(t.name)} (Base)</option>`
    ).join('');
    html += `</optgroup>`;
  } else {
    html += `<optgroup label="Modelos Iniciais (Fallback)">`;
    html += DEFAULT_STICKER_TEMPLATES.map(
      (t) => `<option value="${escapeHtml(t.id)}">${escapeHtml(t.name)}</option>`
    ).join('');
    html += `</optgroup>`;
  }

  sel.innerHTML = html;

  const available = getAllAvailableTemplates();
  const exists = currentTemplateId && available.some((t) => t.id === currentTemplateId);
  if (!exists) {
    currentTemplateId = available[0]?.id || DEFAULT_STICKER_TEMPLATES[0].id;
  }
  sel.value = currentTemplateId;
}

function loadTemplateIntoEditor(templateId) {
  const tpl = getAllAvailableTemplates().find((t) => t.id === templateId);
  if (!tpl) return;

  currentTemplateId = tpl.id;
  document.getElementById('tpl-select').value = tpl.id;
  document.getElementById('tpl-name').value = tpl.name || '';
  document.getElementById('tpl-html').value = tpl.html || '';
  document.getElementById('tpl-css').value = tpl.css || '';
  if (tpl.widthMm) document.getElementById('pdf-html-width').value = String(tpl.widthMm);
  if (tpl.heightMm !== undefined) document.getElementById('pdf-html-height').value = String(tpl.heightMm);

  document.getElementById('btn-tpl-delete').disabled = Boolean(tpl.isDefault);
  updatePdfSummary();
  renderStickerLivePreview();
}

function handleNewStickerTemplate() {
  currentTemplateId = null;
  document.getElementById('tpl-name').value = 'Novo Modelo de Etiqueta';
  document.getElementById('tpl-html').value = `<div class="sticker custom">
  <div class="qr-box">{{QR_SVG}}</div>
  <div class="text">
    <div class="brand">{{PROJECT_NAME}}</div>
    <div class="title">{{TITLE}}</div>
    <div class="url">{{SHORT_URL}}</div>
  </div>
</div>`;
  document.getElementById('tpl-css').value = `.sticker.custom {
  width: 100%;
  height: 100%;
  background: #ffffff;
  color: #1a1a1a;
  border: 0.4mm solid #1a1a1a;
  padding: 2.5mm;
  display: flex;
  align-items: center;
  gap: 2.5mm;
  font-family: 'Plus Jakarta Sans', sans-serif;
}
.sticker.custom .qr-box { width: 22mm; height: 22mm; flex-shrink: 0; }
.sticker.custom .text { flex: 1; min-width: 0; }
.sticker.custom .brand { font-size: 6pt; font-weight: 700; text-transform: uppercase; }
.sticker.custom .title { font-size: 8pt; font-weight: 700; margin: 1mm 0; }
.sticker.custom .title:empty { display: none; }
.sticker.custom .url { font-size: 5.2pt; word-break: break-all; color: #555; }`;
  document.getElementById('btn-tpl-delete').disabled = true;
  renderStickerLivePreview();
}

async function handleSaveStickerTemplate(asCopy = false) {
  const name = document.getElementById('tpl-name').value.trim();
  const html = document.getElementById('tpl-html').value;
  const css = document.getElementById('tpl-css').value;
  const widthMm = Number(document.getElementById('pdf-html-width').value) || 55;
  const heightMm = Number(document.getElementById('pdf-html-height').value) || 0;

  if (!name) {
    showToast('Informe um nome para o modelo.', 'error');
    return;
  }
  if (!html.trim()) {
    showToast('O HTML da etiqueta não pode ficar vazio.', 'error');
    return;
  }

  const isExistingDbDoc =
    !asCopy && currentTemplateId && allDbTemplates.some((t) => t.id === currentTemplateId);

  const slug =
    normalizeTextToken(name)
      .replace(/[^a-z0-9]+/g, '_')
      .replace(/^_+|_+$/g, '')
      .slice(0, 28) || 'modelo';
  const docId = isExistingDbDoc ? currentTemplateId : `${slug}_${Date.now().toString(36)}`;

  try {
    await setDoc(
      doc(db, 'sticker_templates', docId),
      {
        name,
        html,
        css,
        widthMm,
        heightMm,
        updatedAt: serverTimestamp(),
      },
      { merge: true }
    );
    currentTemplateId = docId;
    showToast(isExistingDbDoc ? 'Modelo atualizado no Firestore!' : 'Novo modelo salvo no Firestore!', 'success');
    await refreshAllAdminData();
    loadTemplateIntoEditor(docId);
  } catch (err) {
    console.error(err);
    showToast('Erro ao salvar modelo. Verifique se publicou as firestore.rules.', 'error');
  }
}

async function handleDeleteStickerTemplate() {
  if (!currentTemplateId || !allDbTemplates.some((t) => t.id === currentTemplateId)) {
    showToast('Modelos base não podem ser excluídos.', 'error');
    return;
  }
  if (!confirm('Excluir este modelo de etiqueta do Firestore?')) return;

  try {
    await deleteDoc(doc(db, 'sticker_templates', currentTemplateId));
    showToast('Modelo excluído.', 'success');
    currentTemplateId = null;
    await refreshAllAdminData();
    const first = getAllAvailableTemplates()[0];
    if (first) loadTemplateIntoEditor(first.id);
  } catch (err) {
    console.error(err);
    showToast('Erro ao excluir modelo.', 'error');
  }
}

function renderStickerHtmlForPoem(htmlTemplate, poem, baseUrl, qrCache = null) {
  const code = poem.code || poem.id || '';
  const fullUrl = buildPoemQrUrl(baseUrl, code);
  const shortUrl = fullUrl.replace(/^https?:\/\//i, '');

  let qrSvg = '';
  if (qrCache && qrCache.has(code)) {
    qrSvg = qrCache.get(code);
  } else {
    try {
      qrSvg = generateQrSvgString(fullUrl);
    } catch (e) {
      qrSvg = '<div style="width:100%;height:100%;border:1px solid #111;display:flex;align-items:center;justify-content:center;font-size:8px;">QR</div>';
    }
    if (qrCache) qrCache.set(code, qrSvg);
  }

  const tokens = {
    QR_SVG: qrSvg,
    CODE: escapeHtml(code),
    TITLE: escapeHtml(poem.title || ''),
    AUTHOR: escapeHtml(poem.author || 'Anônimo'),
    YEAR: escapeHtml(poem.year || ''),
    NOTES: escapeHtml(poem.notes || ''),
    URL: escapeHtml(fullUrl),
    SHORT_URL: escapeHtml(shortUrl),
    PROJECT_NAME: escapeHtml(SITE_CONFIG.projectName || 'Poemas de Rua'),
  };

  return String(htmlTemplate || '').replace(/\{\{([A-Z0-9_]+)\}\}/g, (_, k) =>
    Object.prototype.hasOwnProperty.call(tokens, k) ? tokens[k] : ''
  );
}

function renderStickerLivePreview() {
  const frame = document.getElementById('tpl-live-preview');
  if (!frame) return;

  const htmlTpl = document.getElementById('tpl-html').value;
  const cssTpl = document.getElementById('tpl-css').value;
  const baseUrl = document.getElementById('pdf-base-url').value.trim();
  const widthMm = Math.max(20, Math.min(195, Number(document.getElementById('pdf-html-width').value) || 55));
  const heightMm = Math.max(0, Math.min(260, Number(document.getElementById('pdf-html-height').value) || 0));
  const showCut = document.getElementById('pdf-cut-lines').checked;

  let samplePoem = allPoems.find((p) => pdfSelectionState.get(p.code)?.selected) || allPoems[0];
  if (!samplePoem) {
    samplePoem = {
      code: 'fn7mwv',
      title: 'Vento na Esquina',
      author: 'Clarice Urbana',
      year: '2025',
      notes: 'Praça da República',
    };
  }

  const renderedInner = renderStickerHtmlForPoem(htmlTpl, samplePoem, baseUrl);
  frame.srcdoc = `<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Caveat:wght@500;700&family=Cormorant+Garamond:ital,wght@0,500;0,600;0,700;1,400;1,600&family=Courier+Prime:ital,wght@0,400;0,700;1,400&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet" />
  <style>
    * { box-sizing: border-box; }
    html, body {
      margin: 0;
      padding: 10px;
      min-height: 100%;
      display: flex;
      align-items: center;
      justify-content: center;
      background: radial-gradient(rgba(120,120,120,0.22) 1px, transparent 0) 0 0 / 12px 12px #ece8df;
    }
    .sticker-slot {
      width: ${widthMm}mm;
      ${heightMm > 0 ? `height: ${heightMm}mm;` : ''}
      overflow: hidden;
      background: #fff;
      box-shadow: 0 4px 14px rgba(0,0,0,0.12);
      ${showCut ? 'outline: 0.25mm dashed #888;' : ''}
    }
    ${cssTpl}
  </style>
</head>
<body>
  <div class="sticker-slot">${renderedInner}</div>
</body>
</html>`;
}

function getPdfOptionsFromUi() {
  return {
    baseUrl: document.getElementById('pdf-base-url').value.trim(),
    paperSize: document.getElementById('pdf-paper').value,
    qrSizeMm: Number(document.getElementById('pdf-qr-size').value) || 30,
    paddingMm: Number(document.getElementById('pdf-padding').value) || 3,
    gapMm: Number(document.getElementById('pdf-gap').value) || 4,
    marginMm: Number(document.getElementById('pdf-margin').value) || 10,
    labelMode: document.getElementById('pdf-label-mode').value,
    showCutLines: document.getElementById('pdf-cut-lines').checked,
  };
}

function updatePdfSummary() {
  let totalStickers = 0;
  for (const p of allPoems) {
    const st = pdfSelectionState.get(p.code);
    if (st && st.selected) totalStickers += Math.max(0, Number(st.copies) || 0);
  }

  const mode = document.getElementById('pdf-render-mode').value;
  const opts = getPdfOptionsFromUi();

  if (mode === 'html') {
    const paper = PAPER_FORMATS[opts.paperSize] || PAPER_FORMATS.a4;
    const wMm = Math.max(20, Math.min(195, Number(document.getElementById('pdf-html-width').value) || 55));
    const hMmRaw = Math.max(0, Math.min(260, Number(document.getElementById('pdf-html-height').value) || 0));
    const hMm = hMmRaw > 0 ? hMmRaw : 35;
    const gapMm = Math.max(0, Math.min(20, Number(document.getElementById('pdf-html-gap').value) || 4));
    const usableW = paper.widthMm - opts.marginMm * 2;
    const usableH = paper.heightMm - opts.marginMm * 2;
    const cols = Math.max(1, Math.floor((usableW + gapMm) / (wMm + gapMm)));
    const rows = Math.max(1, Math.floor((usableH + gapMm) / (hMm + gapMm)));
    const perPage = cols * rows;
    const pages = totalStickers > 0 ? Math.ceil(totalStickers / perPage) : 0;
    const hLabel = hMmRaw > 0 ? `${hMmRaw} mm` : 'auto';

    document.getElementById('pdf-layout-summary').textContent =
      `Etiqueta HTML ${wMm} × ${hLabel} • ~${cols} colunas × ${rows} linhas (~${perPage}/folha) • Total: ${totalStickers} etiquetas (~${pages} página(s)).`;
    return;
  }

  const layout = calculatePdfLayout(opts, totalStickers);
  const cmStr = (layout.qrSizeMm / 10).toFixed(1).replace('.', ',');
  document.getElementById('pdf-layout-summary').textContent =
    `QR de ${layout.qrSizeMm} mm (${cmStr} cm) • Célula total: ${layout.cellWidthMm.toFixed(1)} × ${layout.cellHeightMm.toFixed(1)} mm • Cabem ${layout.cols} colunas × ${layout.rows} linhas (${layout.perPage}/folha) • Total: ${totalStickers} adesivos em ${layout.pages} página(s).`;
}

function renderPdfPoemList() {
  const listEl = document.getElementById('pdf-poem-list');
  if (allPoems.length === 0) {
    listEl.innerHTML = '<p class="muted-small" style="padding:0.5rem;">Nenhum poema cadastrado ainda.</p>';
    updatePdfSummary();
    return;
  }

  listEl.innerHTML = allPoems
    .map((p) => {
      const state = pdfSelectionState.get(p.code) || { selected: false, copies: 1 };
      const label = p.title || (p.body || '').split('\n')[0].slice(0, 32) + '…';
      return `
        <div class="pdf-poem-row">
          <label>
            <input type="checkbox" class="pdf-chk" data-code="${escapeHtml(p.code)}" ${state.selected ? 'checked' : ''} />
            <span>
              <code>${escapeHtml(p.code)}</code> — ${escapeHtml(label)}
              ${!p.qrPrintedAt ? '<span class="badge-pill badge-ok">Novo</span>' : ''}
            </span>
          </label>
          <input type="number" class="qty-input pdf-qty" data-code="${escapeHtml(p.code)}" min="1" max="500" value="${state.copies || 1}" title="Cópias" />
        </div>
      `;
    })
    .join('');

  listEl.querySelectorAll('.pdf-chk').forEach((chk) => {
    chk.addEventListener('change', () => {
      const cur = pdfSelectionState.get(chk.dataset.code) || { copies: 1 };
      pdfSelectionState.set(chk.dataset.code, { selected: chk.checked, copies: cur.copies || 1 });
      updatePdfSummary();
      renderStickerLivePreview();
    });
  });

  listEl.querySelectorAll('.pdf-qty').forEach((inp) => {
    inp.addEventListener('input', () => {
      const cur = pdfSelectionState.get(inp.dataset.code) || { selected: true };
      const copies = Math.max(1, Math.min(500, parseInt(inp.value, 10) || 1));
      pdfSelectionState.set(inp.dataset.code, { selected: cur.selected, copies });
      updatePdfSummary();
    });
  });

  updatePdfSummary();
  renderStickerLivePreview();
}

function openHtmlStickersPrintWindow(items) {
  const expanded = [];
  for (const it of items) {
    const qty = Math.max(0, Math.min(500, parseInt(it.copies, 10) || 0));
    for (let i = 0; i < qty; i++) expanded.push(it.poem);
  }
  if (expanded.length === 0) {
    throw new Error('Selecione pelo menos 1 poema.');
  }

  const baseUrl = document.getElementById('pdf-base-url').value.trim();
  const paperSize = document.getElementById('pdf-paper').value === 'letter' ? 'letter' : 'A4';
  const marginMm = Math.max(4, Math.min(25, Number(document.getElementById('pdf-margin').value) || 10));
  const widthMm = Math.max(20, Math.min(195, Number(document.getElementById('pdf-html-width').value) || 55));
  const heightMm = Math.max(0, Math.min(260, Number(document.getElementById('pdf-html-height').value) || 0));
  const gapMm = Math.max(0, Math.min(20, Number(document.getElementById('pdf-html-gap').value) || 4));
  const showCutLines = document.getElementById('pdf-cut-lines').checked;
  const htmlTpl = document.getElementById('tpl-html').value;
  const cssTpl = document.getElementById('tpl-css').value;

  const qrCache = new Map();
  const slotsHtml = expanded
    .map((poem) => `<div class="sticker-slot">${renderStickerHtmlForPoem(htmlTpl, poem, baseUrl, qrCache)}</div>`)
    .join('\n');

  const win = window.open('', '_blank');
  if (!win) {
    throw new Error('Pop-up bloqueado pelo navegador. Permita pop-ups para imprimir ou salvar PDF.');
  }

  win.document.open();
  win.document.write(`<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <title>Etiquetas QR — ${escapeHtml(SITE_CONFIG.projectName || 'Poemas de Rua')}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Caveat:wght@500;700&family=Cormorant+Garamond:ital,wght@0,500;0,600;0,700;1,400;1,600&family=Courier+Prime:ital,wght@0,400;0,700;1,400&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet" />
  <style>
    @page {
      size: ${paperSize} portrait;
      margin: ${marginMm}mm;
    }
    * {
      box-sizing: border-box;
      -webkit-print-color-adjust: exact !important;
      print-color-adjust: exact !important;
    }
    body {
      margin: 0;
      padding: 12px;
      background: #ece8df;
      font-family: 'Plus Jakarta Sans', system-ui, sans-serif;
    }
    .print-toolbar {
      position: sticky;
      top: 8px;
      z-index: 10;
      margin: 0 auto 14px;
      max-width: 780px;
      padding: 10px 14px;
      border-radius: 10px;
      background: #261e16;
      color: #fffaf3;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      font-size: 13px;
    }
    .print-toolbar button {
      padding: 7px 14px;
      border: none;
      border-radius: 999px;
      background: #d6a16b;
      color: #1f1912;
      font-weight: 700;
      cursor: pointer;
    }
    .print-sheet {
      display: flex;
      flex-wrap: wrap;
      gap: ${gapMm}mm;
      align-content: flex-start;
      background: #fff;
      padding: 6mm;
      box-shadow: 0 6px 24px rgba(0,0,0,0.12);
    }
    .sticker-slot {
      width: ${widthMm}mm;
      ${heightMm > 0 ? `height: ${heightMm}mm;` : ''}
      overflow: hidden;
      break-inside: avoid;
      page-break-inside: avoid;
      ${showCutLines ? 'outline: 0.25mm dashed #9e9e9e;' : ''}
    }
    @media print {
      .no-print { display: none !important; }
      body { background: #fff; padding: 0; }
      .print-sheet { padding: 0; box-shadow: none; background: transparent; }
    }
    ${cssTpl}
  </style>
</head>
<body>
  <div class="print-toolbar no-print">
    <span><strong>${expanded.length} etiquetas prontas.</strong> Na janela de impressão, escolha "Salvar como PDF" e habilite "Gráficos de segundo plano".</span>
    <button type="button" onclick="window.print()">Imprimir / Salvar PDF</button>
  </div>
  <main class="print-sheet">
    ${slotsHtml}
  </main>
</body>
</html>`);
  win.document.close();
  win.focus();

  const triggerPrint = () => {
    setTimeout(() => {
      try {
        win.print();
      } catch (e) {}
    }, 350);
  };
  if (win.document.fonts && win.document.fonts.ready) {
    win.document.fonts.ready.then(triggerPrint).catch(triggerPrint);
  } else {
    triggerPrint();
  }

  return expanded.length;
}

async function handleGeneratePdfOrPrint() {
  const items = [];
  for (const p of allPoems) {
    const st = pdfSelectionState.get(p.code);
    if (st && st.selected && st.copies > 0) {
      items.push({ poem: p, copies: st.copies });
    }
  }

  if (items.length === 0) {
    showToast('Selecione pelo menos 1 poema.', 'error');
    return;
  }

  const btn = document.getElementById('btn-generate-pdf');
  const mode = document.getElementById('pdf-render-mode').value;
  btn.disabled = true;

  try {
    if (mode === 'html') {
      const totalPrinted = openHtmlStickersPrintWindow(items);
      showToast(`Folha de impressão aberta (${totalPrinted} etiquetas)!`, 'success');
    } else {
      const opts = getPdfOptionsFromUi();
      const res = generateQrStickersPdf(items, opts);
      showToast(`PDF gerado: ${res.totalStickers} adesivos em ${res.pages} página(s)!`, 'success');
    }

    if (document.getElementById('pdf-mark-printed').checked) {
      const batch = writeBatch(db);
      for (const it of items) {
        batch.update(doc(db, 'poems', it.poem.code), { qrPrintedAt: serverTimestamp() });
      }
      await batch.commit();
      await refreshAllAdminData();
    }
  } catch (err) {
    console.error(err);
    showToast(err.message || 'Erro ao gerar saída para impressão.', 'error');
  } finally {
    btn.disabled = false;
  }
}

// ============================================================================
// ABA 4: MODERAÇÃO, ESTATÍSTICAS ORDENÁVEIS & LISTA COMPLETA DE USUÁRIOS
// ============================================================================
function shadowReasonLabel(reason) {
  const map = {
    auto_link: 'Link detectado',
    auto_profanity: 'Palavrão / ofensa',
    auto_flood: 'Flood / repetição',
    user_shadowbanned: 'Usuário em shadowban',
    admin: 'Bloqueio manual',
  };
  return map[reason] || reason || 'Shadowban';
}

function renderModerationAndStats() {
  const totalViews = allPoems.reduce((acc, p) => acc + (Number(p.views) || 0), 0);
  const pendingReports = allReports.filter((r) => r.status === 'pending');
  const shadowComments = allComments.filter((c) => c.shadowbanned === true);
  const shadowUsers = allReaders.filter((u) => u.shadowbanned === true);

  document.getElementById('adm-kpi-grid').innerHTML = `
    <div class="kpi-card"><div class="kpi-value">${allPoems.length}</div><div class="kpi-label">Poemas cadastrados</div></div>
    <div class="kpi-card"><div class="kpi-value">${totalViews}</div><div class="kpi-label">Leituras / Scans totais</div></div>
    <div class="kpi-card"><div class="kpi-value">${allReaders.length}</div><div class="kpi-label">Leitores registrados</div></div>
    <div class="kpi-card"><div class="kpi-value">${allComments.length}</div><div class="kpi-label">Comentários totais</div></div>
    <div class="kpi-card"><div class="kpi-value">${pendingReports.length}</div><div class="kpi-label">Denúncias pendentes</div></div>
    <div class="kpi-card"><div class="kpi-value">${shadowComments.length}</div><div class="kpi-label">Comentários em shadowban</div></div>
  `;

  // Fila de Denúncias
  const reportsEl = document.getElementById('adm-reports-list');
  if (allReports.length === 0) {
    reportsEl.innerHTML = '<p class="muted-small">Nenhuma denúncia recebida.</p>';
  } else {
    reportsEl.innerHTML = allReports
      .slice(0, 40)
      .map((r) => {
        const badge =
          r.status === 'pending'
            ? '<span class="badge-pill badge-warn">Pendente</span>'
            : '<span class="badge-pill badge-muted">' + escapeHtml(r.status) + '</span>';
        return `
          <div class="mod-item">
            <div class="mod-meta">
              <span><strong>${escapeHtml(r.commentAuthor || 'Leitor')}</strong> • Poema <code>${escapeHtml(r.poemCode || r.poemId)}</code></span>
              ${badge}
            </div>
            <p class="muted-small"><strong>Motivo:</strong> ${escapeHtml(r.reason)}</p>
            <blockquote class="mod-quote">${escapeHtml(r.commentText || '(Texto indisponível)')}</blockquote>
            <div class="mod-actions">
              <button type="button" class="btn-danger btn-sm mod-del-comment" data-cid="${escapeHtml(r.commentId)}" data-rid="${escapeHtml(r.id)}">Apagar comentário</button>
              <button type="button" class="btn-secondary btn-sm mod-shadow-comment" data-cid="${escapeHtml(r.commentId)}" data-rid="${escapeHtml(r.id)}">Shadowban comentário</button>
              ${r.commentAuthorKey ? `<button type="button" class="btn-secondary btn-sm mod-shadow-user" data-ukey="${escapeHtml(r.commentAuthorKey)}" data-rid="${escapeHtml(r.id)}">Shadowban usuário</button>` : ''}
              ${r.status === 'pending' ? `<button type="button" class="btn-ghost btn-sm mod-dismiss-report" data-rid="${escapeHtml(r.id)}">Dispensar</button>` : ''}
            </div>
          </div>
        `;
      })
      .join('');
  }

  // Comentários retidos em shadowban
  const shadowCommentsEl = document.getElementById('adm-shadow-comments-list');
  if (shadowComments.length === 0) {
    shadowCommentsEl.innerHTML = '<p class="muted-small">Nenhum comentário retido no momento.</p>';
  } else {
    shadowCommentsEl.innerHTML = shadowComments
      .map((c) => `
        <div class="mod-item">
          <div class="mod-meta">
            <span><strong>${escapeHtml(c.displayName || 'Leitor')}</strong> • Poema <code>${escapeHtml(c.poemCode || c.poemId)}</code></span>
            <span class="badge-pill badge-warn">${escapeHtml(shadowReasonLabel(c.shadowbanReason))}</span>
          </div>
          <blockquote class="mod-quote">${escapeHtml(c.text || '')}</blockquote>
          <div class="mod-actions">
            <button type="button" class="btn-primary btn-sm mod-release-comment" data-cid="${escapeHtml(c.id)}">Liberar (Falso Positivo)</button>
            <button type="button" class="btn-danger btn-sm mod-del-comment" data-cid="${escapeHtml(c.id)}">Apagar</button>
            ${c.usernameKey ? `<button type="button" class="btn-secondary btn-sm mod-shadow-user" data-ukey="${escapeHtml(c.usernameKey)}">Shadowban usuário</button>` : ''}
          </div>
        </div>
      `)
      .join('');
  }

  // Usuários com shadowban (resumo rápido)
  const shadowUsersEl = document.getElementById('adm-shadow-users-list');
  if (shadowUsers.length === 0) {
    shadowUsersEl.innerHTML = '<p class="muted-small">Nenhum usuário em shadowban.</p>';
  } else {
    shadowUsersEl.innerHTML = shadowUsers
      .map((u) => `
        <div class="mod-item">
          <div class="mod-meta">
            <strong>${escapeHtml(u.displayName || u.usernameKey)}</strong>
            <code>@${escapeHtml(u.usernameKey)}</code>
          </div>
          <div class="mod-actions">
            <button type="button" class="btn-secondary btn-sm mod-unshadow-user" data-ukey="${escapeHtml(u.usernameKey)}">Remover shadowban</button>
          </div>
        </div>
      `)
      .join('');
  }

  renderStatsTable();
  renderReadersTable();
  bindModerationActions();
}

function renderStatsTable() {
  const commentsByPoem = new Map();
  for (const c of allComments) {
    commentsByPoem.set(c.poemId, (commentsByPoem.get(c.poemId) || 0) + 1);
  }

  const { key, dir } = tableSortState.stats;
  const mult = dir === 'asc' ? 1 : -1;
  const sorted = [...allPoems].sort((a, b) => {
    if (key === 'code') {
      return mult * String(a.code || '').localeCompare(String(b.code || ''), 'pt-BR');
    }
    if (key === 'title') {
      const ta = `${a.title || (a.body || '').split('\n')[0]} ${a.author || ''}`;
      const tb = `${b.title || (b.body || '').split('\n')[0]} ${b.author || ''}`;
      return mult * ta.localeCompare(tb, 'pt-BR', { sensitivity: 'base' });
    }
    if (key === 'comments') {
      return mult * ((commentsByPoem.get(a.code) || 0) - (commentsByPoem.get(b.code) || 0));
    }
    return mult * ((Number(a.views) || 0) - (Number(b.views) || 0));
  });

  updateSortIndicators('#adm-stats-table', tableSortState.stats);

  const tbody = document.getElementById('adm-stats-tbody');
  if (sorted.length === 0) {
    tbody.innerHTML = '<tr><td colspan="4" class="muted-small">Nenhum poema cadastrado.</td></tr>';
    return;
  }

  tbody.innerHTML = sorted
    .map((p) => {
      const label = p.title || (p.body || '').split('\n')[0].slice(0, 28) + '…';
      return `
        <tr>
          <td><code>${escapeHtml(p.code)}</code></td>
          <td><strong>${escapeHtml(label)}</strong><br/><span class="muted-small">${escapeHtml(p.author || 'Anônimo')}</span></td>
          <td><strong>${Number(p.views) || 0}</strong></td>
          <td>${commentsByPoem.get(p.code) || 0}</td>
        </tr>
      `;
    })
    .join('');
}

function renderReadersTable() {
  const tbody = document.getElementById('adm-readers-tbody');
  const countEl = document.getElementById('adm-readers-count');
  const search = normalizeTextToken(document.getElementById('adm-readers-search').value);

  const filtered = allReaders.filter((u) => {
    if (!search) return true;
    const hay = normalizeTextToken(`${u.displayName || ''} ${u.usernameKey || ''}`);
    return hay.includes(search);
  });

  const { key, dir } = tableSortState.readers;
  const mult = dir === 'asc' ? 1 : -1;
  const sorted = [...filtered].sort((a, b) => {
    if (key === 'name') {
      return mult * String(a.displayName || a.usernameKey || '').localeCompare(
        String(b.displayName || b.usernameKey || ''),
        'pt-BR',
        { sensitivity: 'base' }
      );
    }
    if (key === 'shadow') {
      return mult * ((a.shadowbanned ? 1 : 0) - (b.shadowbanned ? 1 : 0));
    }
    if (key === 'ignoreViews') {
      return mult * ((a.ignoreViews ? 1 : 0) - (b.ignoreViews ? 1 : 0));
    }
    const fa = Array.isArray(a.foundPoems) ? a.foundPoems.length : 0;
    const fb = Array.isArray(b.foundPoems) ? b.foundPoems.length : 0;
    return mult * (fa - fb);
  });

  updateSortIndicators('#adm-readers-table', tableSortState.readers);
  countEl.textContent = String(allReaders.length);
  syncIgnoreBrowserButtonsUI();

  if (sorted.length === 0) {
    tbody.innerHTML = '<tr><td colspan="5" class="muted-small">Nenhum leitor encontrado.</td></tr>';
    return;
  }

  tbody.innerHTML = sorted
    .map((u) => {
      const ukey = u.usernameKey || u.id;
      const foundCount = Array.isArray(u.foundPoems) ? u.foundPoems.length : 0;
      const isShadow = u.shadowbanned === true;
      const isIgnore = u.ignoreViews === true;

      const shadowBadge = isShadow
        ? '<span class="badge-pill badge-warn">Shadowban</span>'
        : '<span class="badge-pill badge-muted">Normal</span>';

      const viewsBadge = isIgnore
        ? '<span class="badge-pill badge-warn">Views bloqueadas (Teste)</span>'
        : '<span class="badge-pill badge-ok">Contando views</span>';

      const ignoreBtnLabel = isIgnore
        ? 'Views bloqueadas (Teste) — Reativar'
        : 'Ignorar views deste usuário';

      return `
        <tr>
          <td>
            <strong>${escapeHtml(u.displayName || ukey)}</strong><br/>
            <code>@${escapeHtml(ukey)}</code>
          </td>
          <td><strong>${foundCount}</strong></td>
          <td>${shadowBadge}</td>
          <td>${viewsBadge}</td>
          <td>
            <div class="inline-row">
              <button
                type="button"
                class="btn-secondary btn-sm rdr-toggle-ignore ${isIgnore ? 'btn-ignore-active' : ''}"
                data-ukey="${escapeHtml(ukey)}"
              >${ignoreBtnLabel}</button>
              <button
                type="button"
                class="btn-ghost btn-sm rdr-toggle-shadow ${isShadow ? '' : 'danger-text'}"
                data-ukey="${escapeHtml(ukey)}"
              >${isShadow ? 'Remover shadowban' : 'Shadowban'}</button>
            </div>
          </td>
        </tr>
      `;
    })
    .join('');

  tbody.querySelectorAll('.rdr-toggle-ignore').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const ukey = btn.dataset.ukey;
      const userObj = allReaders.find((r) => (r.usernameKey || r.id) === ukey);
      if (!userObj) return;
      const nextVal = !(userObj.ignoreViews === true);
      btn.disabled = true;
      try {
        await updateDoc(doc(db, 'readers', ukey), { ignoreViews: nextVal });
        userObj.ignoreViews = nextVal;
        showToast(
          nextVal
            ? `Views de @${ukey} serão ignoradas (modo teste).`
            : `Views de @${ukey} voltaram a ser contadas.`,
          'success'
        );
        renderReadersTable();
      } catch (err) {
        console.error(err);
        showToast('Erro ao atualizar bloqueio de views do usuário.', 'error');
        btn.disabled = false;
      }
    });
  });

  tbody.querySelectorAll('.rdr-toggle-shadow').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const ukey = btn.dataset.ukey;
      const userObj = allReaders.find((r) => (r.usernameKey || r.id) === ukey);
      if (!userObj) return;
      const nextVal = !(userObj.shadowbanned === true);
      if (nextVal && !confirm(`Aplicar shadowban silencioso em @${ukey}?`)) return;
      btn.disabled = true;
      try {
        await updateDoc(doc(db, 'readers', ukey), { shadowbanned: nextVal });
        if (nextVal) {
          const userComments = allComments.filter((c) => c.usernameKey === ukey && !c.shadowbanned);
          for (const c of userComments) {
            await updateDoc(doc(db, 'comments', c.id), {
              shadowbanned: true,
              shadowbanReason: 'user_shadowbanned',
            });
          }
        }
        showToast(nextVal ? `Shadowban aplicado a @${ukey}.` : `Shadowban removido de @${ukey}.`, 'success');
        await refreshAllAdminData();
      } catch (err) {
        console.error(err);
        showToast('Erro ao alterar shadowban do usuário.', 'error');
        btn.disabled = false;
      }
    });
  });
}

function bindModerationActions() {
  document.querySelectorAll('.mod-del-comment').forEach((btn) => {
    btn.addEventListener('click', async () => {
      if (!confirm('Apagar definitivamente este comentário?')) return;
      try {
        if (btn.dataset.cid) {
          await deleteDoc(doc(db, 'comments', btn.dataset.cid)).catch(() => {});
        }
        if (btn.dataset.rid) {
          await updateDoc(doc(db, 'reports', btn.dataset.rid), { status: 'resolved' });
        }
        showToast('Comentário apagado.', 'success');
        await refreshAllAdminData();
      } catch (err) {
        console.error(err);
        showToast('Erro ao apagar comentário.', 'error');
      }
    });
  });

  document.querySelectorAll('.mod-shadow-comment').forEach((btn) => {
    btn.addEventListener('click', async () => {
      try {
        await updateDoc(doc(db, 'comments', btn.dataset.cid), {
          shadowbanned: true,
          shadowbanReason: 'admin',
        });
        if (btn.dataset.rid) {
          await updateDoc(doc(db, 'reports', btn.dataset.rid), { status: 'resolved' });
        }
        showToast('Comentário colocado em shadowban.', 'success');
        await refreshAllAdminData();
      } catch (err) {
        console.error(err);
        showToast('Erro ao atualizar comentário.', 'error');
      }
    });
  });

  document.querySelectorAll('.mod-release-comment').forEach((btn) => {
    btn.addEventListener('click', async () => {
      try {
        await updateDoc(doc(db, 'comments', btn.dataset.cid), {
          shadowbanned: false,
          shadowbanReason: '',
        });
        showToast('Comentário liberado para o público!', 'success');
        await refreshAllAdminData();
      } catch (err) {
        console.error(err);
        showToast('Erro ao liberar comentário.', 'error');
      }
    });
  });

  document.querySelectorAll('.mod-shadow-user').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const ukey = btn.dataset.ukey;
      if (!confirm(`Aplicar shadowban silencioso no usuário @${ukey} e ocultar todos os comentários dele?`)) return;
      try {
        await updateDoc(doc(db, 'readers', ukey), { shadowbanned: true });
        const userComments = allComments.filter((c) => c.usernameKey === ukey && !c.shadowbanned);
        for (const c of userComments) {
          await updateDoc(doc(db, 'comments', c.id), {
            shadowbanned: true,
            shadowbanReason: 'user_shadowbanned',
          });
        }
        if (btn.dataset.rid) {
          await updateDoc(doc(db, 'reports', btn.dataset.rid), { status: 'resolved' });
        }
        showToast(`Usuário @${ukey} marcado com shadowban.`, 'success');
        await refreshAllAdminData();
      } catch (err) {
        console.error(err);
        showToast('Erro ao aplicar shadowban no usuário.', 'error');
      }
    });
  });

  document.querySelectorAll('.mod-unshadow-user').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const ukey = btn.dataset.ukey;
      try {
        await updateDoc(doc(db, 'readers', ukey), { shadowbanned: false });
        showToast(`Shadowban removido de @${ukey}.`, 'success');
        await refreshAllAdminData();
      } catch (err) {
        console.error(err);
        showToast('Erro ao remover shadowban.', 'error');
      }
    });
  });

  document.querySelectorAll('.mod-dismiss-report').forEach((btn) => {
    btn.addEventListener('click', async () => {
      try {
        await updateDoc(doc(db, 'reports', btn.dataset.rid), { status: 'dismissed' });
        showToast('Denúncia dispensada.', 'info');
        await refreshAllAdminData();
      } catch (err) {
        console.error(err);
        showToast('Erro ao dispensar denúncia.', 'error');
      }
    });
  });
}
