// Aplicação Pública - Poemas Urbanos via QR Code
import { db, SITE_CONFIG } from './site_poemas/firebase_config.js';
import {
  doc,
  getDoc,
  setDoc,
  updateDoc,
  addDoc,
  collection,
  query,
  where,
  getDocs,
  increment,
  serverTimestamp,
  arrayUnion,
} from 'https://www.gstatic.com/firebasejs/13.5.1/firebase-firestore.js';
import {
  generatePoemArtSVG,
  applyPoemCardStyle,
  generateStoriesCardImage,
  normalizeTextToken,
} from './art_engine.js';

// ============================================================================
// CONFIGURAÇÃO DO FILTRO ANTI-SPAM (EDITÁVEL)
// ============================================================================
const SPAM_CONFIG = {
  maxCommentsInWindow: 2,
  floodWindowMs: 30 * 1000,
  duplicateWindowMs: 10 * 60 * 1000,
  // Lista configurável de palavrões, xingamentos e ofensas em português (sem acentos)
  profanityList: [
    'arrombado', 'arrombada', 'babaca', 'bicha', 'boceta', 'bosta', 'buceta',
    'cagao', 'caralho', 'chupa', 'corno', 'crl', 'cu', 'cuzão', 'cuzao',
    'desgracado', 'desgracada', 'escroto', 'escrota', 'fdp', 'foda', 'fodase',
    'foder', 'fudido', 'fudida', 'idiota', 'imbecil', 'macaco', 'merda',
    'otario', 'otaria', 'pau no cu', 'piranha', 'pnc', 'porra', 'prostituta',
    'puta', 'putaria', 'puto', 'retardado', 'retardada', 'siririca', 'toma no cu',
    'troxa', 'trouxa', 'vadia', 'vagabunda', 'vagabundo', 'viado', 'vsf', 'xota',
  ],
};

// Chaves de armazenamento local
const LS_THEME = 'poemas_theme';
const LS_DEVICE_TOKEN = 'poemas_device_token';
const LS_COLLECTION = 'poemas_colecao';
const LS_READER = 'poemas_reader';
const LS_FLOOD_HISTORY = 'poemas_comment_history';

// Estado em memória
let currentPoem = null;
let currentStoryDataUrl = null;
let pendingReaderAction = null;
let pendingVerifyUsername = null;
let pendingVerifySnapData = null;
let pendingReportComment = null;

// ============================================================================
// UTILITÁRIOS DE SEGURANÇA, TOKEN E HASH SHA-256
// ============================================================================
function escapeHtml(str) {
  return String(str || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function getDeviceToken() {
  let token = localStorage.getItem(LS_DEVICE_TOKEN);
  if (!token || token.length < 12) {
    if (window.crypto && typeof window.crypto.randomUUID === 'function') {
      token = window.crypto.randomUUID();
    } else {
      token = 'dev-' + Math.random().toString(36).slice(2) + Date.now().toString(36) + Math.random().toString(36).slice(2);
    }
    localStorage.setItem(LS_DEVICE_TOKEN, token);
  }
  return token;
}

// SHA-256 com fallback puro JS para funcionar tanto em HTTPS/localhost quanto em HTTP local
async function sha256Hex(message) {
  const text = String(message || '');
  if (window.crypto && window.crypto.subtle) {
    const data = new TextEncoder().encode(text);
    const hashBuffer = await window.crypto.subtle.digest('SHA-256', data);
    const hashArray = Array.from(new Uint8Array(hashBuffer));
    return hashArray.map((b) => b.toString(16).padStart(2, '0')).join('');
  }
  return pureJsSha256(text);
}

function pureJsSha256(ascii) {
  const rightRotate = (value, amount) => (value >>> amount) | (value << (32 - amount));
  const mathPow = Math.pow;
  const maxWord = mathPow(2, 32);
  let result = '';
  const words = [];
  const asciiBitLength = ascii.length * 8;
  let hash = [];
  const k = [];
  let primeCounter = 0;
  const isComposite = {};

  for (let candidate = 2; primeCounter < 64; candidate++) {
    if (!isComposite[candidate]) {
      for (let i = 0; i < 313; i += candidate) isComposite[i] = candidate;
      hash[primeCounter] = (mathPow(candidate, 0.5) * maxWord) | 0;
      k[primeCounter++] = (mathPow(candidate, 1 / 3) * maxWord) | 0;
    }
  }

  ascii += '\x80';
  while ((ascii.length % 64) - 56) ascii += '\x00';
  for (let i = 0; i < ascii.length; i++) {
    const j = ascii.charCodeAt(i);
    if (j >> 8) return '';
    words[i >> 2] |= j << (((3 - i) % 4) * 8);
  }
  words[words.length] = (asciiBitLength / maxWord) | 0;
  words[words.length] = asciiBitLength;

  for (let j = 0; j < words.length;) {
    const w = words.slice(j, (j += 16));
    const oldHash = hash.slice(0);
    hash = hash.slice(0, 8);
    for (let i = 0; i < 64; i++) {
      const w15 = w[i - 15];
      const w2 = w[i - 2];
      const a = hash[0];
      const e = hash[4];
      const temp1 =
        hash[7] +
        (rightRotate(e, 6) ^ rightRotate(e, 11) ^ rightRotate(e, 25)) +
        ((e & hash[5]) ^ (~e & hash[6])) +
        k[i] +
        (w[i] =
          i < 16
            ? w[i]
            : (w[i - 16] +
                (rightRotate(w15, 7) ^ rightRotate(w15, 18) ^ (w15 >>> 3)) +
                w[i - 7] +
                (rightRotate(w2, 17) ^ rightRotate(w2, 19) ^ (w2 >>> 10))) |
              0);
      const temp2 =
        (rightRotate(a, 2) ^ rightRotate(a, 13) ^ rightRotate(a, 22)) +
        ((a & hash[1]) ^ (a & hash[2]) ^ (hash[1] & hash[2]));
      hash = [(temp1 + temp2) | 0].concat(hash);
      hash[4] = (hash[4] + temp1) | 0;
    }
    for (let i = 0; i < 8; i++) hash[i] = (hash[i] + oldHash[i]) | 0;
  }

  for (let i = 0; i < 8; i++) {
    for (let j = 3; j + 1; j--) {
      const b = (hash[i] >> (j * 8)) & 255;
      result += (b < 16 ? '0' : '') + b.toString(16);
    }
  }
  return result;
}

function showToast(message, type = 'info') {
  const container = document.getElementById('toast-container');
  if (!container) return;
  const el = document.createElement('div');
  el.className = `toast toast-${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 3400);
}

// ============================================================================
// TEMA ADAPTATIVO (HORÁRIO LOCAL + ALTERNÂNCIA MANUAL)
// ============================================================================
function getCurrentTheme() {
  return document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
}

function isDarkTheme() {
  return getCurrentTheme() === 'dark';
}

function applyTheme(theme, persist = false) {
  const resolved = theme === 'dark' ? 'dark' : 'light';
  document.documentElement.setAttribute('data-theme', resolved);
  const icon = document.getElementById('theme-icon');
  const meta = document.getElementById('meta-theme-color');
  if (icon) icon.textContent = resolved === 'dark' ? '☀️' : '🌙';
  if (meta) meta.setAttribute('content', resolved === 'dark' ? '#151311' : '#F7F1E3');
  if (persist) {
    localStorage.setItem(LS_THEME, resolved);
  }
  if (currentPoem) {
    renderPoemCard(currentPoem);
  } else {
    renderHomeAmbientArt();
  }
}

function initTheme() {
  const saved = localStorage.getItem(LS_THEME);
  const hour = new Date().getHours();
  const autoTheme = hour >= 18 || hour < 6 ? 'dark' : 'light';
  applyTheme(saved === 'light' || saved === 'dark' ? saved : autoTheme, false);

  const btn = document.getElementById('btn-theme-toggle');
  if (btn) {
    btn.addEventListener('click', () => {
      const next = isDarkTheme() ? 'light' : 'dark';
      applyTheme(next, true);
    });
  }
}

// ============================================================================
// PERFIL DO LEITOR (NOME ÚNICO + DEVICE TOKEN + PIN DE 4 DÍGITOS)
// ============================================================================
function getActiveReader() {
  try {
    const raw = localStorage.getItem(LS_READER);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed && parsed.usernameKey && parsed.displayName) return parsed;
  } catch (e) {}
  return null;
}

function setActiveReader(readerObj) {
  if (!readerObj) {
    localStorage.removeItem(LS_READER);
  } else {
    localStorage.setItem(LS_READER, JSON.stringify(readerObj));
  }
  updateReaderHeaderUI();
}

function normalizeUsernameKey(name) {
  return normalizeTextToken(name)
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 30);
}

function generatePin4() {
  return String(Math.floor(1000 + Math.random() * 9000));
}

function updateReaderHeaderUI() {
  const reader = getActiveReader();
  const badgeLabel = document.getElementById('user-badge-label');
  const identityText = document.getElementById('reader-identity-text');
  const manageBtn = document.getElementById('btn-manage-reader');
  const syncStatus = document.getElementById('collection-sync-status');

  if (badgeLabel) {
    badgeLabel.textContent = reader ? reader.displayName : 'Entrar';
  }
  if (identityText && manageBtn) {
    if (reader) {
      identityText.innerHTML = `Comentando como <strong>${escapeHtml(reader.displayName)}</strong>`;
      manageBtn.textContent = 'Ver PIN / Trocar';
    } else {
      identityText.textContent = 'Escolha um nome único para comentar ou avaliar';
      manageBtn.textContent = 'Definir nome';
    }
  }
  if (syncStatus) {
    syncStatus.textContent = reader
      ? `Sincronizado com o perfil "${reader.displayName}"`
      : 'Salvo apenas neste navegador. Entre com seu nome para sincronizar.';
  }
}

function openModal(modalId) {
  const el = document.getElementById(modalId);
  if (el) el.classList.remove('hidden');
}

function closeModal(modalId) {
  const el = document.getElementById(modalId);
  if (el) el.classList.add('hidden');
}

function openUserModal(forceChooseStep = false) {
  const reader = getActiveReader();
  const stepChoose = document.getElementById('user-step-choose');
  const stepPin = document.getElementById('user-step-pin-verify');
  const stepCreated = document.getElementById('user-step-created');
  const msgEl = document.getElementById('user-modal-msg');
  const pinMsgEl = document.getElementById('pin-verify-msg');

  if (msgEl) msgEl.classList.add('hidden');
  if (pinMsgEl) pinMsgEl.classList.add('hidden');

  if (reader && !forceChooseStep) {
    stepChoose.classList.add('hidden');
    stepPin.classList.add('hidden');
    stepCreated.classList.remove('hidden');
    document.getElementById('active-profile-name').textContent = reader.displayName;
    document.getElementById('created-pin-display').textContent = reader.pin || '••••';
  } else {
    stepChoose.classList.remove('hidden');
    stepPin.classList.add('hidden');
    stepCreated.classList.add('hidden');
    const input = document.getElementById('username-input');
    if (input) {
      input.value = '';
      setTimeout(() => input.focus(), 60);
    }
  }
  openModal('modal-user');
}

function showFormMsg(el, text, isError = true) {
  if (!el) return;
  el.textContent = text;
  el.classList.remove('hidden', 'error', 'success');
  el.classList.add(isError ? 'error' : 'success');
}

async function executePendingReaderAction() {
  if (!pendingReaderAction) return;
  const action = pendingReaderAction;
  pendingReaderAction = null;

  if (action.type === 'rate' && currentPoem) {
    await submitStarRating(action.stars);
  } else if (action.type === 'comment' && currentPoem) {
    await submitCommentText(action.text);
  } else if (action.type === 'collection') {
    await openCollectionModal();
  }
}

async function handleUsernameSubmit(e) {
  e.preventDefault();
  if (!SITE_CONFIG.isConfigured) {
    showToast('Configure o Firebase antes de continuar.', 'error');
    return;
  }

  const input = document.getElementById('username-input');
  const msgEl = document.getElementById('user-modal-msg');
  const btn = document.getElementById('btn-register-username');
  const displayName = String(input.value || '').trim();
  const usernameKey = normalizeUsernameKey(displayName);

  if (displayName.length < 2 || usernameKey.length < 2) {
    showFormMsg(msgEl, 'Use pelo menos 2 letras ou números no seu nome.');
    return;
  }
  if (displayName.length > 30) {
    showFormMsg(msgEl, 'O nome pode ter no máximo 30 caracteres.');
    return;
  }

  btn.disabled = true;
  msgEl.classList.add('hidden');

  try {
    const readerRef = doc(db, 'readers', usernameKey);
    const snap = await getDoc(readerRef);
    const deviceToken = getDeviceToken();

    if (!snap.exists()) {
      // Nome disponível -> cria perfil vinculado a este aparelho + PIN de 4 dígitos
      const pin = generatePin4();
      const pinHash = await sha256Hex(`${usernameKey}:${pin}`);
      const localCodes = getLocalCollection().map((item) => item.code);

      await setDoc(readerRef, {
        usernameKey,
        displayName,
        pinHash,
        authorizedTokens: [deviceToken],
        foundPoems: localCodes,
        shadowbanned: false,
        createdAt: serverTimestamp(),
        updatedAt: serverTimestamp(),
      });

      setActiveReader({ usernameKey, displayName, pin });

      document.getElementById('user-step-choose').classList.add('hidden');
      document.getElementById('user-step-pin-verify').classList.add('hidden');
      document.getElementById('user-step-created').classList.remove('hidden');
      document.getElementById('active-profile-name').textContent = displayName;
      document.getElementById('created-pin-display').textContent = pin;
      showToast('Nome registrado com sucesso!', 'success');
    } else {
      const data = snap.data();
      const tokens = Array.isArray(data.authorizedTokens) ? data.authorizedTokens : [];

      if (tokens.includes(deviceToken)) {
        // Este mesmo aparelho já estava autorizado para este nome!
        const existingLocal = getActiveReader();
        const savedPin = existingLocal && existingLocal.usernameKey === usernameKey ? existingLocal.pin : '';
        setActiveReader({ usernameKey, displayName: data.displayName || displayName, pin: savedPin });
        await mergeCloudAndLocalCollection(data.foundPoems || []);
        closeModal('modal-user');
        showToast(`Bem-vindo de volta, ${data.displayName || displayName}!`, 'success');
        await executePendingReaderAction();
      } else {
        // Nome já existe em outro aparelho -> solicita PIN de 4 dígitos
        pendingVerifyUsername = usernameKey;
        pendingVerifySnapData = data;
        document.getElementById('pin-verify-username').textContent = data.displayName || displayName;
        document.getElementById('pin-verify-input').value = '';
        document.getElementById('user-step-choose').classList.add('hidden');
        document.getElementById('user-step-pin-verify').classList.remove('hidden');
        setTimeout(() => document.getElementById('pin-verify-input').focus(), 60);
      }
    }
  } catch (err) {
    console.error(err);
    showFormMsg(msgEl, 'Não foi possível verificar esse nome. Tente novamente.');
  } finally {
    btn.disabled = false;
  }
}

async function handleVerifyPinSubmit(e) {
  e.preventDefault();
  const pinInput = document.getElementById('pin-verify-input');
  const pinMsg = document.getElementById('pin-verify-msg');
  const btn = document.getElementById('btn-verify-pin');
  const pin = String(pinInput.value || '').trim();

  if (!/^\d{4}$/.test(pin)) {
    showFormMsg(pinMsg, 'Digite os 4 números do seu PIN.');
    return;
  }

  btn.disabled = true;
  pinMsg.classList.add('hidden');

  try {
    const usernameKey = pendingVerifyUsername;
    const data = pendingVerifySnapData;
    const pinProofHash = await sha256Hex(`${usernameKey}:${pin}`);

    if (pinProofHash !== data.pinHash) {
      showFormMsg(pinMsg, 'PIN incorreto. Tente novamente ou escolha outro nome.');
      return;
    }

    const deviceToken = getDeviceToken();
    const localCodes = getLocalCollection().map((item) => item.code);
    const mergedCodes = Array.from(new Set([...(data.foundPoems || []), ...localCodes]));

    await updateDoc(doc(db, 'readers', usernameKey), {
      authorizedTokens: arrayUnion(deviceToken),
      foundPoems: mergedCodes,
      lastActiveToken: deviceToken,
      pinProofHash,
      updatedAt: serverTimestamp(),
    });

    setActiveReader({
      usernameKey,
      displayName: data.displayName || usernameKey,
      pin,
    });

    saveMergedLocalCollection(mergedCodes);
    closeModal('modal-user');
    showToast(`Aparelho vinculado a ${data.displayName || usernameKey}!`, 'success');
    await executePendingReaderAction();
  } catch (err) {
    console.error(err);
    showFormMsg(pinMsg, 'Erro ao validar o PIN. Tente novamente.');
  } finally {
    btn.disabled = false;
  }
}

// ============================================================================
// MINHA COLEÇÃO (LOCALSTORAGE + SINCRONIZAÇÃO COM PERFIL)
// ============================================================================
function getLocalCollection() {
  try {
    const raw = localStorage.getItem(LS_COLLECTION);
    const parsed = JSON.parse(raw || '[]');
    if (Array.isArray(parsed)) {
      return parsed.filter((x) => x && x.code);
    }
  } catch (e) {}
  return [];
}

function saveMergedLocalCollection(codes) {
  const existing = getLocalCollection();
  const map = new Map(existing.map((item) => [item.code, item]));
  for (const code of codes) {
    if (code && !map.has(code)) {
      map.set(code, { code, foundAt: Date.now() });
    }
  }
  const merged = Array.from(map.values()).sort((a, b) => (b.foundAt || 0) - (a.foundAt || 0));
  localStorage.setItem(LS_COLLECTION, JSON.stringify(merged));
  updateCollectionBadges();
  return merged;
}

function updateCollectionBadges() {
  const count = getLocalCollection().length;
  const headerBadge = document.getElementById('collection-count');
  const homeBadge = document.getElementById('home-collection-count');
  if (headerBadge) headerBadge.textContent = String(count);
  if (homeBadge) homeBadge.textContent = String(count);
}

async function mergeCloudAndLocalCollection(cloudCodes = []) {
  const merged = saveMergedLocalCollection(cloudCodes);
  const reader = getActiveReader();
  if (!reader || !SITE_CONFIG.isConfigured) return;

  try {
    const deviceToken = getDeviceToken();
    const codesOnly = merged.map((m) => m.code);
    await updateDoc(doc(db, 'readers', reader.usernameKey), {
      foundPoems: codesOnly,
      lastActiveToken: deviceToken,
      updatedAt: serverTimestamp(),
    });
  } catch (e) {
    // Falha silenciosa caso o leitor ainda não esteja sincronizado
  }
}

async function recordFoundPoem(code) {
  if (!code) return;
  const existing = getLocalCollection();
  if (!existing.some((x) => x.code === code)) {
    existing.unshift({ code, foundAt: Date.now() });
    localStorage.setItem(LS_COLLECTION, JSON.stringify(existing));
    updateCollectionBadges();
  }
  await mergeCloudAndLocalCollection([]);
}

async function openCollectionModal() {
  updateReaderHeaderUI();
  const listEl = document.getElementById('collection-list');
  listEl.innerHTML = '<p class="muted-small">Carregando seus poemas encontrados...</p>';
  openModal('modal-collection');

  try {
    const reader = getActiveReader();
    if (reader && SITE_CONFIG.isConfigured) {
      const snap = await getDoc(doc(db, 'readers', reader.usernameKey));
      if (snap.exists()) {
        saveMergedLocalCollection(snap.data().foundPoems || []);
      }
    }
  } catch (e) {}

  const entries = getLocalCollection();
  if (entries.length === 0) {
    listEl.innerHTML = `
      <div class="collection-empty">
        <p>Você ainda não desbloqueou nenhum poema.</p>
        <p class="muted-small">Escaneie um QR Code encontrado pela cidade para guardá-lo aqui.</p>
      </div>
    `;
    return;
  }

  if (!SITE_CONFIG.isConfigured) {
    listEl.innerHTML = entries
      .map((item) => `<div class="collection-item"><span>Poema #${escapeHtml(item.code)}</span></div>`)
      .join('');
    return;
  }

  const results = await Promise.all(
    entries.map(async (item) => {
      try {
        const snap = await getDoc(doc(db, 'poems', item.code));
        if (!snap.exists()) return null;
        return { ...snap.data(), code: snap.id, foundAt: item.foundAt };
      } catch (e) {
        return null;
      }
    })
  );

  const validPoems = results.filter(Boolean);
  if (validPoems.length === 0) {
    listEl.innerHTML = '<div class="collection-empty"><p>Nenhum poema disponível na coleção.</p></div>';
    return;
  }

  listEl.innerHTML = validPoems
    .map((p) => {
      const title = p.title || (p.body || '').split('\n')[0].slice(0, 42) + '…';
      const author = p.author || 'Anônimo';
      const dateStr = p.foundAt ? new Date(p.foundAt).toLocaleDateString('pt-BR') : '';
      return `
        <a href="?p=${encodeURIComponent(p.code)}" class="collection-item">
          <div>
            <p class="collection-item-title">${escapeHtml(title)}</p>
            <p class="collection-item-meta">${escapeHtml(author)}${dateStr ? ' • Encontrado em ' + dateStr : ''}</p>
          </div>
          <span aria-hidden="true">→</span>
        </a>
      `;
    })
    .join('');
}

// ============================================================================
// EXIBIÇÃO DO POEMA, ARTE PROCEDURAL SVG E CARD PARA STORIES
// ============================================================================
function showOnlyView(viewId) {
  const ids = ['view-loading', 'view-home', 'view-not-found', 'view-poem', 'view-admin'];
  for (const id of ids) {
    const el = document.getElementById(id);
    if (el) el.classList.toggle('hidden', id !== viewId);
  }
}

function renderHomeAmbientArt() {
  const container = document.getElementById('home-art-preview');
  if (!container) return;
  container.innerHTML = generatePoemArtSVG(['noite', 'borboleta'], 42, {
    accentColor: isDarkTheme() ? '#D6A16B' : '#8C5A3C',
    secondaryColor: isDarkTheme() ? '#A99E8E' : '#6E6254',
  });
}

function renderPoemCard(poem) {
  const card = document.getElementById('poem-card');
  const artContainer = document.getElementById('poem-art-container');
  const titleEl = document.getElementById('poem-title');
  const bodyEl = document.getElementById('poem-body');
  const authorEl = document.getElementById('poem-author');
  const yearEl = document.getElementById('poem-year');
  const notesEl = document.getElementById('poem-notes');

  if (poem.title && poem.title.trim()) {
    titleEl.textContent = poem.title.trim();
    titleEl.classList.remove('hidden');
  } else {
    titleEl.textContent = '';
    titleEl.classList.add('hidden');
  }

  bodyEl.textContent = poem.body || '';
  authorEl.textContent = poem.author || 'Anônimo';

  if (poem.year && String(poem.year).trim()) {
    yearEl.textContent = `(${String(poem.year).trim()})`;
    yearEl.classList.remove('hidden');
  } else {
    yearEl.textContent = '';
    yearEl.classList.add('hidden');
  }

  if (poem.notes && poem.notes.trim()) {
    notesEl.textContent = `📍 ${poem.notes.trim()}`;
    notesEl.classList.remove('hidden');
  } else {
    notesEl.textContent = '';
    notesEl.classList.add('hidden');
  }

  // Tags NÃO são renderizadas em lugar nenhum da página pública;
  // são passadas exclusivamente ao motor de arte procedural SVG.
  const resolvedPalette = applyPoemCardStyle(card, poem.style || {}, isDarkTheme());
  artContainer.innerHTML = generatePoemArtSVG(poem.tags || [], poem.seed || 1, resolvedPalette);
}

async function handleSaveStoryCard() {
  if (!currentPoem) return;
  const btn = document.getElementById('btn-save-story');
  const originalText = btn.innerHTML;
  btn.disabled = true;
  btn.textContent = 'Gerando imagem 9:16...';

  try {
    const dataUrl = await generateStoriesCardImage(
      currentPoem,
      SITE_CONFIG.projectName || 'Poemas na Rua',
      isDarkTheme()
    );
    currentStoryDataUrl = dataUrl;
    const img = document.getElementById('story-preview-img');
    img.src = dataUrl;

    const shareBtn = document.getElementById('btn-share-story');
    if (navigator.share && typeof File === 'function') {
      shareBtn.classList.remove('hidden');
    } else {
      shareBtn.classList.add('hidden');
    }

    openModal('modal-story-preview');
  } catch (err) {
    console.error(err);
    showToast('Erro ao gerar o card para Stories.', 'error');
  } finally {
    btn.disabled = false;
    btn.innerHTML = originalText;
  }
}

function downloadStoryDataUrl() {
  if (!currentStoryDataUrl || !currentPoem) return;
  const link = document.createElement('a');
  link.href = currentStoryDataUrl;
  link.download = `card-poema-${currentPoem.code || 'urbano'}.png`;
  document.body.appendChild(link);
  link.click();
  link.remove();
}

async function shareStoryCard() {
  if (!currentStoryDataUrl || !currentPoem || !navigator.share) return;
  try {
    const res = await fetch(currentStoryDataUrl);
    const blob = await res.blob();
    const file = new File([blob], `card-poema-${currentPoem.code}.png`, { type: 'image/png' });
    if (navigator.canShare && navigator.canShare({ files: [file] })) {
      await navigator.share({
        title: currentPoem.title || 'Poema encontrado na rua',
        text: `${currentPoem.author || 'Poema'} — ${SITE_CONFIG.projectName}`,
        files: [file],
      });
    } else {
      downloadStoryDataUrl();
    }
  } catch (e) {}
}

// ============================================================================
// NOTAS (1 A 5 ESTRELAS)
// ============================================================================
async function loadRatings(poemId) {
  const summaryEl = document.getElementById('rating-summary');
  const noteEl = document.getElementById('user-rating-note');
  const reader = getActiveReader();

  try {
    const snap = await getDocs(collection(db, 'poems', poemId, 'ratings'));
    let sum = 0;
    let count = 0;
    let myStars = 0;

    snap.forEach((docSnap) => {
      const d = docSnap.data();
      const s = Number(d.stars) || 0;
      if (s >= 1 && s <= 5) {
        sum += s;
        count += 1;
        if (reader && docSnap.id === reader.usernameKey) {
          myStars = s;
        }
      }
    });

    if (count === 0) {
      summaryEl.textContent = 'Seja o primeiro a avaliar';
    } else {
      const avg = (sum / count).toFixed(1).replace('.', ',');
      summaryEl.textContent = `★ ${avg} (${count} ${count === 1 ? 'voto' : 'votos'})`;
    }

    paintStars(myStars);
    if (myStars > 0) {
      noteEl.textContent = `Sua nota: ${myStars} ${myStars === 1 ? 'estrela' : 'estrelas'} (toque em outra para alterar)`;
    } else {
      noteEl.textContent = 'Toque em uma estrela para registrar sua nota.';
    }
  } catch (err) {
    console.error(err);
    summaryEl.textContent = 'Avaliações indisponíveis';
  }
}

function paintStars(activeCount) {
  const stars = document.querySelectorAll('#rating-stars .star-btn');
  stars.forEach((btn) => {
    const val = Number(btn.dataset.star);
    btn.classList.toggle('active', val <= activeCount);
  });
}

async function submitStarRating(stars) {
  if (!currentPoem) return;
  const reader = getActiveReader();
  if (!reader) {
    pendingReaderAction = { type: 'rate', stars };
    openUserModal(false);
    return;
  }

  try {
    const deviceToken = getDeviceToken();
    const ratingRef = doc(db, 'poems', currentPoem.code, 'ratings', reader.usernameKey);
    await setDoc(ratingRef, {
      usernameKey: reader.usernameKey,
      displayName: reader.displayName,
      deviceToken,
      stars: Number(stars),
      updatedAt: serverTimestamp(),
    });
    showToast(`Nota ${stars}★ salva!`, 'success');
    await loadRatings(currentPoem.code);
  } catch (err) {
    console.error(err);
    showToast('Não foi possível salvar sua nota.', 'error');
  }
}

// ============================================================================
// FILTRO ANTI-SPAM + SHADOWBAN SILENCIOSO + COMENTÁRIOS + DENÚNCIAS (!)
// ============================================================================
function evaluateCommentSpam(text) {
  const raw = String(text || '').trim();
  const normalized = normalizeTextToken(raw);

  // 1. Filtro contra links (http, www, .com, encurtadores, etc.)
  const linkPatterns = [
    /https?:\/\//i,
    /www\./i,
    /\b[a-z0-9-]+\.(com|com\.br|net|org|io|xyz|info|bet|shop|app|click|link|me)\b/i,
    /\b(t\.me|wa\.me|bit\.ly|linktr\.ee)\//i,
    /h\s*t\s*t\s*p/i,
    /\[\s*\.\s*\]\s*(com|br|net|org)/i,
  ];
  for (const rx of linkPatterns) {
    if (rx.test(raw) || rx.test(normalized)) {
      return { blocked: true, reason: 'auto_link' };
    }
  }

  // 2. Filtro contra flood e mensagens repetidas rápidas
  const now = Date.now();
  let history = [];
  try {
    history = JSON.parse(localStorage.getItem(LS_FLOOD_HISTORY) || '[]');
    if (!Array.isArray(history)) history = [];
  } catch (e) {
    history = [];
  }
  history = history.filter((item) => now - item.ts < SPAM_CONFIG.duplicateWindowMs);

  const recentCount = history.filter((item) => now - item.ts < SPAM_CONFIG.floodWindowMs).length;
  if (recentCount >= SPAM_CONFIG.maxCommentsInWindow) {
    return { blocked: true, reason: 'auto_flood' };
  }

  const compactText = normalized.replace(/\s+/g, ' ');
  if (history.some((item) => item.text === compactText)) {
    return { blocked: true, reason: 'auto_flood' };
  }

  // 3. Filtro contra lista configurável de palavrões/ofensas em português
  const padded = ` ${normalized.replace(/[^a-z0-9]+/g, ' ')} `;
  for (const badWord of SPAM_CONFIG.profanityList) {
    const cleanBad = normalizeTextToken(badWord);
    if (!cleanBad) continue;
    if (padded.includes(` ${cleanBad} `)) {
      return { blocked: true, reason: 'auto_profanity' };
    }
  }

  return { blocked: false, reason: '' };
}

function recordFloodHistory(text) {
  const now = Date.now();
  let history = [];
  try {
    history = JSON.parse(localStorage.getItem(LS_FLOOD_HISTORY) || '[]');
    if (!Array.isArray(history)) history = [];
  } catch (e) {
    history = [];
  }
  const compactText = normalizeTextToken(text).replace(/\s+/g, ' ');
  history.push({ text: compactText, ts: now });
  history = history.filter((item) => now - item.ts < SPAM_CONFIG.duplicateWindowMs).slice(-12);
  localStorage.setItem(LS_FLOOD_HISTORY, JSON.stringify(history));
}

async function loadComments(poemId) {
  const listEl = document.getElementById('comments-list');
  const countEl = document.getElementById('comments-count-label');
  const reader = getActiveReader();
  const deviceToken = getDeviceToken();

  try {
    const q = query(collection(db, 'comments'), where('poemId', '==', poemId));
    const snap = await getDocs(q);
    const items = [];
    snap.forEach((docSnap) => {
      items.push({ id: docSnap.id, ...docSnap.data() });
    });

    items.sort((a, b) => {
      const ta = a.createdAtMs || (a.createdAt && a.createdAt.toMillis ? a.createdAt.toMillis() : 0);
      const tb = b.createdAtMs || (b.createdAt && b.createdAt.toMillis ? b.createdAt.toMillis() : 0);
      return tb - ta;
    });

    // Shadowban silencioso: oculta comentários bloqueados para terceiros,
    // mas mantém normalmente visível para o aparelho/perfil do autor.
    const visibleItems = items.filter((c) => {
      if (!c.shadowbanned) return true;
      const sameUser = reader && c.usernameKey === reader.usernameKey;
      const sameDevice = c.deviceToken && c.deviceToken === deviceToken;
      return sameUser || sameDevice;
    });

    countEl.textContent = `${visibleItems.length} ${visibleItems.length === 1 ? 'comentário' : 'comentários'}`;

    if (visibleItems.length === 0) {
      listEl.innerHTML = '<p class="muted-small">Ainda não há comentários. Deixe o primeiro eco abaixo.</p>';
      return;
    }

    listEl.innerHTML = visibleItems
      .map((c) => {
        const ms = c.createdAtMs || (c.createdAt && c.createdAt.toMillis ? c.createdAt.toMillis() : Date.now());
        const dateLabel = new Date(ms).toLocaleDateString('pt-BR', {
          day: '2-digit',
          month: 'short',
        });
        return `
          <div class="comment-item" data-comment-id="${escapeHtml(c.id)}">
            <div class="comment-header">
              <div class="comment-author-wrap">
                <span class="comment-author">${escapeHtml(c.displayName || 'Leitor')}</span>
                <span class="comment-date">${escapeHtml(dateLabel)}</span>
              </div>
              <button
                type="button"
                class="btn-report-comment"
                title="Denunciar comentário"
                aria-label="Denunciar comentário"
                data-report-id="${escapeHtml(c.id)}"
                data-report-author="${escapeHtml(c.displayName || 'Leitor')}"
                data-report-key="${escapeHtml(c.usernameKey || '')}"
              >!</button>
            </div>
            <p class="comment-text">${escapeHtml(c.text || '')}</p>
          </div>
        `;
      })
      .join('');

    listEl.querySelectorAll('.btn-report-comment').forEach((btn) => {
      btn.addEventListener('click', () => {
        const commentId = btn.dataset.reportId;
        const found = visibleItems.find((item) => item.id === commentId);
        openReportModal(found || {
          id: commentId,
          displayName: btn.dataset.reportAuthor,
          usernameKey: btn.dataset.reportKey,
          text: '',
        });
      });
    });
  } catch (err) {
    console.error(err);
    listEl.innerHTML = '<p class="muted-small">Não foi possível carregar os comentários.</p>';
  }
}

async function submitCommentText(rawText) {
  if (!currentPoem) return;
  const text = String(rawText || '').trim();
  if (!text) return;

  const reader = getActiveReader();
  if (!reader) {
    pendingReaderAction = { type: 'comment', text };
    openUserModal(false);
    return;
  }

  const btn = document.getElementById('btn-submit-comment');
  const input = document.getElementById('comment-input');
  btn.disabled = true;

  try {
    const deviceToken = getDeviceToken();
    const spamResult = evaluateCommentSpam(text);
    let shadowbanned = spamResult.blocked;
    let shadowbanReason = spamResult.reason;

    // Checa também se o usuário já foi marcado com shadowban pelo administrador
    try {
      const readerSnap = await getDoc(doc(db, 'readers', reader.usernameKey));
      if (readerSnap.exists() && readerSnap.data().shadowbanned === true) {
        shadowbanned = true;
        if (!shadowbanReason) shadowbanReason = 'user_shadowbanned';
      }
    } catch (e) {}

    await addDoc(collection(db, 'comments'), {
      poemId: currentPoem.code,
      poemCode: currentPoem.code,
      poemTitle: currentPoem.title || '',
      usernameKey: reader.usernameKey,
      displayName: reader.displayName,
      deviceToken,
      text,
      shadowbanned,
      shadowbanReason,
      createdAt: serverTimestamp(),
      createdAtMs: Date.now(),
    });

    recordFloodHistory(text);
    input.value = '';
    document.getElementById('comment-char-count').textContent = '0 / 600';
    // Sem avisar o usuário caso tenha caído no shadowban
    showToast('Comentário publicado!', 'success');
    await loadComments(currentPoem.code);
  } catch (err) {
    console.error(err);
    showToast('Não foi possível publicar o comentário.', 'error');
  } finally {
    btn.disabled = false;
  }
}

function openReportModal(commentObj) {
  pendingReportComment = commentObj;
  document.getElementById('report-reason-input').value = '';
  document.querySelectorAll('#report-preset-chips .chip-btn').forEach((c) => c.classList.remove('selected'));
  openModal('modal-report');
}

async function handleReportSubmit(e) {
  e.preventDefault();
  if (!pendingReportComment || !currentPoem) return;
  const reasonInput = document.getElementById('report-reason-input');
  const btn = document.getElementById('btn-submit-report');
  const reason = String(reasonInput.value || '').trim();

  if (reason.length < 2) {
    showToast('Informe um motivo para a denúncia.', 'error');
    return;
  }

  btn.disabled = true;
  try {
    await addDoc(collection(db, 'reports'), {
      commentId: pendingReportComment.id,
      poemId: currentPoem.code,
      poemCode: currentPoem.code,
      commentText: pendingReportComment.text || '',
      commentAuthor: pendingReportComment.displayName || '',
      commentAuthorKey: pendingReportComment.usernameKey || '',
      reason,
      reporterToken: getDeviceToken(),
      status: 'pending',
      createdAt: serverTimestamp(),
      createdAtMs: Date.now(),
    });
    closeModal('modal-report');
    showToast('Denúncia enviada ao administrador.', 'success');
  } catch (err) {
    console.error(err);
    showToast('Erro ao enviar denúncia.', 'error');
  } finally {
    btn.disabled = false;
  }
}

// ============================================================================
// CARREGAMENTO DE POEMA ÚNICO E ROTEAMENTO INICIAL
// ============================================================================
async function loadSinglePoem(code) {
  showOnlyView('view-loading');

  if (!SITE_CONFIG.isConfigured) {
    showOnlyView('view-not-found');
    return;
  }

  try {
    const poemRef = doc(db, 'poems', code);
    const snap = await getDoc(poemRef);
    if (!snap.exists()) {
      showOnlyView('view-not-found');
      return;
    }

    currentPoem = { id: snap.id, code: snap.id, ...snap.data() };
    document.title = currentPoem.title
      ? `${currentPoem.title} — ${SITE_CONFIG.projectName}`
      : `${SITE_CONFIG.projectName}`;

    renderPoemCard(currentPoem);
    showOnlyView('view-poem');

    // Registra na coleção pessoal e contabiliza visualização única por sessão
    await recordFoundPoem(currentPoem.code);
    const sessionViewKey = `poema_visto_${currentPoem.code}`;
    if (!sessionStorage.getItem(sessionViewKey)) {
      sessionStorage.setItem(sessionViewKey, '1');
      updateDoc(poemRef, { views: increment(1) }).catch(() => {});
    }

    await Promise.all([loadRatings(currentPoem.code), loadComments(currentPoem.code)]);
  } catch (err) {
    console.error(err);
    showOnlyView('view-not-found');
  }
}

function getRouteInfo() {
  const params = new URLSearchParams(window.location.search);
  const hash = window.location.hash || '';
  const isAdmin =
    params.get('admin') === '1' ||
    params.get('admin') === 'true' ||
    hash === '#/admin' ||
    hash.startsWith('#/admin?');

  let poemCode = params.get('p') || '';
  if (!poemCode && hash.startsWith('#/p/')) {
    poemCode = hash.slice(4).split('?')[0];
  }
  return { isAdmin, poemCode: poemCode.trim() };
}

function bindEvents() {
  // Fechar modais
  document.querySelectorAll('[data-close-modal]').forEach((btn) => {
    btn.addEventListener('click', () => closeModal(btn.dataset.closeModal));
  });
  document.querySelectorAll('.modal-backdrop').forEach((backdrop) => {
    backdrop.addEventListener('click', (e) => {
      if (e.target === backdrop) backdrop.classList.add('hidden');
    });
  });

  // Coleção
  document.getElementById('btn-open-collection').addEventListener('click', openCollectionModal);
  document.getElementById('home-open-collection').addEventListener('click', openCollectionModal);
  document.getElementById('btn-view-collection').addEventListener('click', openCollectionModal);
  document.getElementById('not-found-collection-btn').addEventListener('click', openCollectionModal);
  document.getElementById('btn-collection-sync-user').addEventListener('click', () => {
    pendingReaderAction = { type: 'collection' };
    openUserModal(false);
  });

  // Perfil do leitor / PIN
  document.getElementById('btn-user-badge').addEventListener('click', () => openUserModal(false));
  document.getElementById('btn-manage-reader').addEventListener('click', () => openUserModal(false));
  document.getElementById('home-restore-user').addEventListener('click', () => {
    pendingReaderAction = { type: 'collection' };
    openUserModal(true);
  });

  document.getElementById('form-register-username').addEventListener('submit', handleUsernameSubmit);
  document.getElementById('form-verify-pin').addEventListener('submit', handleVerifyPinSubmit);
  document.getElementById('btn-back-username').addEventListener('click', () => openUserModal(true));
  document.getElementById('btn-close-user-created').addEventListener('click', async () => {
    closeModal('modal-user');
    await executePendingReaderAction();
  });
  document.getElementById('btn-logout-reader').addEventListener('click', () => {
    setActiveReader(null);
    openUserModal(true);
  });

  // Card para Stories
  document.getElementById('btn-save-story').addEventListener('click', handleSaveStoryCard);
  document.getElementById('btn-download-story').addEventListener('click', downloadStoryDataUrl);
  document.getElementById('btn-share-story').addEventListener('click', shareStoryCard);

  // Avaliação por estrelas
  const starButtons = document.querySelectorAll('#rating-stars .star-btn');
  starButtons.forEach((btn) => {
    btn.addEventListener('mouseenter', () => {
      const val = Number(btn.dataset.star);
      starButtons.forEach((b) => b.classList.toggle('hover', Number(b.dataset.star) <= val));
    });
    btn.addEventListener('mouseleave', () => {
      starButtons.forEach((b) => b.classList.remove('hover'));
    });
    btn.addEventListener('click', () => submitStarRating(Number(btn.dataset.star)));
  });

  // Comentários
  const commentInput = document.getElementById('comment-input');
  const charCount = document.getElementById('comment-char-count');
  commentInput.addEventListener('input', () => {
    charCount.textContent = `${commentInput.value.length} / 600`;
  });
  document.getElementById('comment-form').addEventListener('submit', (e) => {
    e.preventDefault();
    submitCommentText(commentInput.value);
  });

  // Denúncias (!)
  document.querySelectorAll('#report-preset-chips .chip-btn').forEach((chip) => {
    chip.addEventListener('click', () => {
      document.querySelectorAll('#report-preset-chips .chip-btn').forEach((c) => c.classList.remove('selected'));
      chip.classList.add('selected');
      document.getElementById('report-reason-input').value = chip.dataset.reason;
    });
  });
  document.getElementById('form-submit-report').addEventListener('submit', handleReportSubmit);
}

async function bootstrap() {
  const brandTitleEl = document.getElementById('brand-title');
  if (brandTitleEl && SITE_CONFIG.projectName) {
    brandTitleEl.textContent = SITE_CONFIG.projectName;
  }

  if (!SITE_CONFIG.isConfigured) {
    document.getElementById('setup-warning').classList.remove('hidden');
  }

  getDeviceToken();
  initTheme();
  updateCollectionBadges();
  updateReaderHeaderUI();
  bindEvents();

  const route = getRouteInfo();
  if (route.isAdmin) {
    document.getElementById('app-main').classList.add('admin-wide');
    showOnlyView('view-admin');
    try {
      const adminMod = await import('./admin.js');
      await adminMod.initAdminPanel({ showToast, isDarkTheme });
    } catch (err) {
      console.error(err);
      document.getElementById('view-admin').innerHTML =
        '<div class="state-box"><h2>Erro ao carregar o painel administrativo.</h2></div>';
    }
    return;
  }

  if (route.poemCode) {
    await loadSinglePoem(route.poemCode);
  } else {
    renderHomeAmbientArt();
    showOnlyView('view-home');
  }
}

bootstrap();
