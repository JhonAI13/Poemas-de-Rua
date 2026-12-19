// Painel Administrativo Oculto (100% Online via Firebase Auth + Firestore)
import { db, auth, SITE_CONFIG } from './site_poemas/firebase_config.js';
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

let allPoems = [];
let allComments = [];
let allReports = [];
let allReaders = [];

let editingCode = null;
let currentSeed = Math.floor(1 + Math.random() * 999999);
let importRows = [];
let sqliteDbInstance = null;
let pdfSelectionState = new Map(); // code -> { selected: bool, copies: number }

const CODE_ALPHABET = 'abcdefghjkmnpqrstuvwxyz23456789';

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

  root.innerHTML = `
    <div class="admin-shell">
      <div class="admin-topbar">
        <div>
          <p class="eyebrow" style="margin-bottom:0.15rem;">Painel Administrativo</p>
          <p class="muted-small">Conectado como <strong>${escapeHtml(user.email)}</strong></p>
          ${emailWarning ? `<p class="form-msg error" style="margin-top:0.45rem;">${escapeHtml(emailWarning)}</p>` : ''}
        </div>
        <div class="inline-row">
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
                <label for="adm-tags" class="field-label">Tags (ocultas ao leitor — usadas na arte SVG)</label>
                <input type="text" id="adm-tags" class="text-input" placeholder="Ex.: borboleta, noite, amor" />
                <div class="tag-suggestions">
                  <button type="button" class="tag-chip" data-tag="borboleta">borboleta</button>
                  <button type="button" class="tag-chip" data-tag="amor">amor</button>
                  <button type="button" class="tag-chip" data-tag="noite">noite</button>
                  <button type="button" class="tag-chip" data-tag="lua">lua</button>
                  <button type="button" class="tag-chip" data-tag="mar">mar</button>
                  <button type="button" class="tag-chip" data-tag="flor">flor</button>
                  <button type="button" class="tag-chip" data-tag="tempo">tempo</button>
                  <button type="button" class="tag-chip" data-tag="cidade">cidade</button>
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
            <table class="admin-table">
              <thead>
                <tr>
                  <th>Código</th>
                  <th>Poema / Autor</th>
                  <th>Tags (ocultas)</th>
                  <th>Views</th>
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

          <!-- Mapeamento de colunas para SQLite (.db) -->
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

          <!-- Preview da Importação -->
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

      <!-- ABA 3: GERADOR DE PDF QR -->
      <section id="tab-pdf" class="admin-panel hidden">
        <div class="admin-grid-2">
          <div class="admin-card">
            <h2 class="section-subtitle" style="margin-bottom:0.85rem;">Configurações da Folha e Adesivos</h2>
            <div class="admin-form-grid">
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
                  <label for="pdf-qr-size" class="field-label">Tamanho físico do QR (mm)</label>
                  <input type="number" id="pdf-qr-size" class="text-input" min="15" max="100" step="1" value="30" />
                </div>
              </div>

              <div class="admin-form-grid cols-3">
                <div class="form-group">
                  <label for="pdf-padding" class="field-label">Borda interna (mm)</label>
                  <input type="number" id="pdf-padding" class="text-input" min="1" max="15" step="0.5" value="3" />
                </div>
                <div class="form-group">
                  <label for="pdf-gap" class="field-label">Espaçamento (mm)</label>
                  <input type="number" id="pdf-gap" class="text-input" min="0" max="20" step="0.5" value="4" />
                </div>
                <div class="form-group">
                  <label for="pdf-margin" class="field-label">Margem folha (mm)</label>
                  <input type="number" id="pdf-margin" class="text-input" min="4" max="25" step="1" value="10" />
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
            <div class="admin-table-wrap">
              <table class="admin-table">
                <thead>
                  <tr>
                    <th>Código</th>
                    <th>Poema / Autor</th>
                    <th>Views</th>
                    <th>Comentários</th>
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
      </section>
    </div>
  `;

  bindAdminEvents();
}

function bindAdminEvents() {
  // Logout / Refresh
  document.getElementById('btn-admin-logout').addEventListener('click', () => signOut(auth));
  document.getElementById('btn-admin-refresh').addEventListener('click', refreshAllAdminData);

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

  // Tab 3: PDF
  ['pdf-paper', 'pdf-qr-size', 'pdf-padding', 'pdf-gap', 'pdf-margin', 'pdf-label-mode', 'pdf-cut-lines'].forEach((id) => {
    document.getElementById(id).addEventListener('input', updatePdfSummary);
    document.getElementById(id).addEventListener('change', updatePdfSummary);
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
  document.getElementById('btn-generate-pdf').addEventListener('click', handleGeneratePdf);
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

    allPoems = poemsSnap.docs
      .map((d) => ({ id: d.id, code: d.id, ...d.data() }))
      .sort((a, b) => toMs(b.createdAt) - toMs(a.createdAt));

    allComments = commentsSnap.docs
      .map((d) => ({ id: d.id, ...d.data() }))
      .sort((a, b) => (b.createdAtMs || toMs(b.createdAt)) - (a.createdAtMs || toMs(a.createdAt)));

    allReports = reportsSnap.docs
      .map((d) => ({ id: d.id, ...d.data() }))
      .sort((a, b) => (b.createdAtMs || toMs(b.createdAt)) - (a.createdAtMs || toMs(a.createdAt)));

    allReaders = readersSnap.docs.map((d) => ({ id: d.id, ...d.data() }));

    // Inicializa mapa de seleção do PDF preservando escolhas já feitas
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

    renderAdminPoemsTable();
    renderPdfPoemList();
    renderModerationAndStats();
  } catch (err) {
    console.error(err);
    showToast('Erro ao carregar dados do Firestore. Verifique as firestore.rules.', 'error');
  }
}

// ============================================================================
// ABA 1: FORMULÁRIO DE POEMA + PREVIEW + TABELA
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

  countEl.textContent = String(allPoems.length);

  if (filtered.length === 0) {
    tbody.innerHTML = '<tr><td colspan="5" class="muted-small">Nenhum poema encontrado.</td></tr>';
    return;
  }

  const baseUrl =
    document.getElementById('pdf-base-url')?.value ||
    SITE_CONFIG.baseUrl ||
    `${window.location.origin}${window.location.pathname}`;

  tbody.innerHTML = filtered
    .map((p) => {
      const titleOrFirst = p.title || (p.body || '').split('\n')[0].slice(0, 38) + '…';
      const tagsText = (p.tags || []).join(', ') || '—';
      const qrBadge = p.qrPrintedAt
        ? '<span class="badge-pill badge-ok">Impresso</span>'
        : '<span class="badge-pill badge-muted">Novo</span>';
      return `
        <tr>
          <td><code>${escapeHtml(p.code)}</code><br/>${qrBadge}</td>
          <td><strong>${escapeHtml(titleOrFirst)}</strong><br/><span class="muted-small">${escapeHtml(p.author || 'Anônimo')}</span></td>
          <td><span class="muted-small">${escapeHtml(tagsText)}</span></td>
          <td>${Number(p.views) || 0}</td>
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
// ABA 3: GERADOR DE PDF DE QR CODES
// ============================================================================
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
  const opts = getPdfOptionsFromUi();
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
}

async function handleGeneratePdf() {
  const items = [];
  for (const p of allPoems) {
    const st = pdfSelectionState.get(p.code);
    if (st && st.selected && st.copies > 0) {
      items.push({ poem: p, copies: st.copies });
    }
  }

  if (items.length === 0) {
    showToast('Selecione pelo menos 1 poema para gerar o PDF.', 'error');
    return;
  }

  const btn = document.getElementById('btn-generate-pdf');
  btn.disabled = true;

  try {
    const opts = getPdfOptionsFromUi();
    const res = generateQrStickersPdf(items, opts);
    showToast(`PDF gerado: ${res.totalStickers} adesivos em ${res.pages} página(s)!`, 'success');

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
    showToast(err.message || 'Erro ao gerar PDF.', 'error');
  } finally {
    btn.disabled = false;
  }
}

// ============================================================================
// ABA 4: MODERAÇÃO & ESTATÍSTICAS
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

  // Estatísticas por poema
  const commentsByPoem = new Map();
  for (const c of allComments) {
    commentsByPoem.set(c.poemId, (commentsByPoem.get(c.poemId) || 0) + 1);
  }
  const sortedByViews = [...allPoems].sort((a, b) => (Number(b.views) || 0) - (Number(a.views) || 0));
  document.getElementById('adm-stats-tbody').innerHTML = sortedByViews
    .slice(0, 30)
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

  // Usuários com shadowban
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

  bindModerationActions();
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
