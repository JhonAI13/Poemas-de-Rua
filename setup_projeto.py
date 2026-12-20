# === INICIO ETAPA 1 DE 3 ===
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gerador completo do projeto Poemas Urbanos via QR Code (100% estático + Firebase).
Uso:
    python setup_projeto.py
    python setup_projeto.py --serve --port 8000
"""

import argparse
import functools
import http.server
import json
import os
import socketserver
import sys
from pathlib import Path

try:
    from dotenv import dotenv_values
except ImportError:
    print("Erro: a biblioteca 'python-dotenv' não está instalada.")
    print("Execute: pip install python-dotenv")
    sys.exit(1)


PLACEHOLDERS = {
    "FIREBASE_API_KEY": "SUA_FIREBASE_API_KEY",
    "FIREBASE_AUTH_DOMAIN": "SEU-PROJETO.firebaseapp.com",
    "FIREBASE_PROJECT_ID": "SEU-PROJETO",
    "FIREBASE_STORAGE_BUCKET": "SEU-PROJETO.firebasestorage.app",
    "FIREBASE_MESSAGING_SENDER_ID": "000000000000",
    "FIREBASE_APP_ID": "1:000000000000:web:0000000000000000",
    "ADMIN_EMAIL": "admin@exemplo.com",
    "SITE_BASE_URL": "https://SEUUSER.github.io/SEUREPO/",
    "PROJECT_NAME": "Poemas na Rua",
    "OUTPUT_DIR": "site_poemas",
}


ENV_EXAMPLE_CONTENT = r"""# ==============================================================================
# CONFIGURAÇÕES DO PROJETO - POEMAS URBANOS VIA QR CODE
# ==============================================================================
# Copie os valores abaixo para o seu arquivo .env e rode novamente:
#   python setup_projeto.py
#
# ATENÇÃO: Nunca publique o arquivo .env em repositórios públicos caso coloque
# informações sensíveis. As chaves Web do Firebase abaixo são identificadores
# públicos do frontend; a proteção real fica no arquivo firestore.rules.
# ==============================================================================

# 1. Dados do Web App no Firebase Console (Configurações do projeto -> Seus apps)
FIREBASE_API_KEY=SUA_FIREBASE_API_KEY
FIREBASE_AUTH_DOMAIN=SEU-PROJETO.firebaseapp.com
FIREBASE_PROJECT_ID=SEU-PROJETO
FIREBASE_STORAGE_BUCKET=SEU-PROJETO.firebasestorage.app
FIREBASE_MESSAGING_SENDER_ID=000000000000
FIREBASE_APP_ID=1:000000000000:web:0000000000000000

# 2. E-mail do administrador (o mesmo criado no Firebase Authentication)
ADMIN_EMAIL=admin@exemplo.com

# 3. URL pública do GitHub Pages (com barra no final)
# Exemplo: https://seuusuario.github.io/poemas-urbanos/
SITE_BASE_URL=https://SEUUSER.github.io/SEUREPO/

# 4. Nome exibido no projeto e na marca d'água dos cards para Stories
PROJECT_NAME=Poemas na Rua

# 5. Pasta onde os arquivos estáticos serão gerados
OUTPUT_DIR=site_poemas
"""


def load_env_config(base_dir: Path) -> dict:
    """Lê o arquivo .env (ou variáveis do ambiente) usando placeholders seguros."""
    cwd_env = Path.cwd() / ".env"
    script_env = base_dir / ".env"

    env_path = None
    if cwd_env.exists() and cwd_env.stat().st_size > 0:
        env_path = cwd_env
    elif script_env.exists() and script_env.stat().st_size > 0:
        env_path = script_env
    elif cwd_env.exists():
        env_path = cwd_env
    elif script_env.exists():
        env_path = script_env

    raw_values = {}
    if env_path is not None:
        parsed = dotenv_values(env_path)
        for key, val in parsed.items():
            if val is not None and str(val).strip() != "":
                raw_values[key] = str(val).strip()

    cfg = {}
    for key, default_val in PLACEHOLDERS.items():
        env_override = os.environ.get(key, "").strip()
        val = raw_values.get(key) or env_override or default_val
        cfg[key] = val

    if not cfg["SITE_BASE_URL"].endswith("/"):
        cfg["SITE_BASE_URL"] += "/"

    required_firebase_keys = [
        "FIREBASE_API_KEY",
        "FIREBASE_AUTH_DOMAIN",
        "FIREBASE_PROJECT_ID",
        "FIREBASE_APP_ID",
    ]
    missing_or_placeholder = [
        k for k in required_firebase_keys
        if not cfg[k] or cfg[k] == PLACEHOLDERS[k]
    ]
    admin_missing = (not cfg["ADMIN_EMAIL"]) or (cfg["ADMIN_EMAIL"] == PLACEHOLDERS["ADMIN_EMAIL"])

    cfg["_IS_CONFIGURED"] = len(missing_or_placeholder) == 0
    cfg["_ADMIN_CONFIGURED"] = not admin_missing
    cfg["_MISSING_KEYS"] = missing_or_placeholder
    cfg["_ENV_PATH"] = str(env_path) if env_path else ""
    return cfg


def build_firebase_config_js(cfg: dict) -> str:
    """Gera o módulo ES firebase_config.js com SDK oficial do Firebase via CDN."""
    firebase_obj = {
        "apiKey": cfg["FIREBASE_API_KEY"],
        "authDomain": cfg["FIREBASE_AUTH_DOMAIN"],
        "projectId": cfg["FIREBASE_PROJECT_ID"],
        "storageBucket": cfg["FIREBASE_STORAGE_BUCKET"],
        "messagingSenderId": cfg["FIREBASE_MESSAGING_SENDER_ID"],
        "appId": cfg["FIREBASE_APP_ID"],
    }
    site_obj = {
        "projectName": cfg["PROJECT_NAME"],
        "baseUrl": cfg["SITE_BASE_URL"],
        "adminEmail": cfg["ADMIN_EMAIL"],
        "isConfigured": cfg["_IS_CONFIGURED"],
    }

    template = r"""// Arquivo gerado automaticamente por setup_projeto.py
// SDK oficial modular do Firebase carregado diretamente via CDN (gstatic)

import { initializeApp } from 'https://www.gstatic.com/firebasejs/13.5.1/firebase-app.js';
import { getFirestore } from 'https://www.gstatic.com/firebasejs/13.5.1/firebase-firestore.js';
import { getAuth } from 'https://www.gstatic.com/firebasejs/13.5.1/firebase-auth.js';

export const FIREBASE_CONFIG = __FIREBASE_CONFIG_JSON__;

export const SITE_CONFIG = __SITE_CONFIG_JSON__;

export const app = initializeApp(FIREBASE_CONFIG);
export const db = getFirestore(app);
export const auth = getAuth(app);
"""
    return (
        template
        .replace("__FIREBASE_CONFIG_JSON__", json.dumps(firebase_obj, ensure_ascii=False, indent=2))
        .replace("__SITE_CONFIG_JSON__", json.dumps(site_obj, ensure_ascii=False, indent=2))
    )


def build_firestore_rules(cfg: dict) -> str:
    """Gera as regras de segurança firestore.rules com proteção administrativa."""
    admin_email = cfg["ADMIN_EMAIL"]
    template = r"""rules_version = '2';
service cloud.firestore {
  match /databases/{database}/documents {

    // Verifica se o usuário autenticado é exatamente o administrador configurado
    function isAdmin() {
      return request.auth != null
        && request.auth.token.email == "__ADMIN_EMAIL__";
    }

    // Valida se o leitor possui um perfil criado e se o deviceToken está autorizado
    function isValidReaderToken(usernameKey, token) {
      return token is string
        && token.size() >= 8
        && exists(/databases/$(database)/documents/readers/$(usernameKey))
        && get(/databases/$(database)/documents/readers/$(usernameKey)).data.authorizedTokens.hasAny([token]);
    }

    // =========================================================================
    // POEMAS:
    // - get público (somente quem já tem o código curto aleatório do QR Code)
    // - list bloqueado para visitantes (impede listar/raspar todos os poemas)
    // - criação, edição de conteúdo e exclusão exclusivos do admin
    // - visitantes podem apenas incrementar 'views' de +1 em +1
    // =========================================================================
    match /poems/{poemId} {
      allow get: if true;
      allow list: if isAdmin();
      allow create, delete: if isAdmin();
      allow update: if isAdmin() || (
        request.resource.data.diff(resource.data).affectedKeys().hasOnly(['views'])
        && request.resource.data.views is int
        && request.resource.data.views == resource.data.get('views', 0) + 1
      );

      // Notas de 1 a 5 estrelas (1 documento por usuário: docId == usernameKey)
      match /ratings/{ratingUserId} {
        allow read: if true;
        allow create, update: if request.resource.data.keys().hasAll([
            'usernameKey', 'displayName', 'deviceToken', 'stars', 'updatedAt'
          ])
          && request.resource.data.usernameKey == ratingUserId
          && request.resource.data.stars is int
          && request.resource.data.stars >= 1
          && request.resource.data.stars <= 5
          && request.resource.data.displayName is string
          && request.resource.data.displayName.size() >= 2
          && request.resource.data.displayName.size() <= 30
          && isValidReaderToken(ratingUserId, request.resource.data.deviceToken);
        allow delete: if isAdmin();
      }
    }

    // =========================================================================
    // LEITORES (Sem senha: nome único + deviceToken + hash do PIN de 4 dígitos)
    // - visitante nunca pode alterar 'shadowbanned' nem 'ignoreViews'
    // =========================================================================
    match /readers/{usernameKey} {
      allow get: if true;
      allow list: if isAdmin();

      allow create: if request.resource.data.keys().hasAll([
          'usernameKey', 'displayName', 'pinHash', 'authorizedTokens',
          'foundPoems', 'shadowbanned', 'createdAt', 'updatedAt'
        ])
        && request.resource.data.usernameKey == usernameKey
        && request.resource.data.displayName is string
        && request.resource.data.displayName.size() >= 2
        && request.resource.data.displayName.size() <= 30
        && request.resource.data.pinHash is string
        && request.resource.data.pinHash.size() == 64
        && request.resource.data.authorizedTokens is list
        && request.resource.data.authorizedTokens.size() == 1
        && request.resource.data.foundPoems is list
        && request.resource.data.foundPoems.size() <= 500
        && request.resource.data.shadowbanned == false
        && request.resource.data.get('ignoreViews', false) == false;

      allow update: if isAdmin() || (
        request.resource.data.usernameKey == resource.data.usernameKey
        && request.resource.data.pinHash == resource.data.pinHash
        && request.resource.data.shadowbanned == resource.data.shadowbanned
        && request.resource.data.get('ignoreViews', false) == resource.data.get('ignoreViews', false)
        && request.resource.data.displayName is string
        && request.resource.data.displayName.size() >= 2
        && request.resource.data.displayName.size() <= 30
        && request.resource.data.authorizedTokens is list
        && request.resource.data.authorizedTokens.size() >= 1
        && request.resource.data.authorizedTokens.size() <= 15
        && request.resource.data.foundPoems is list
        && request.resource.data.foundPoems.size() <= 1000
        && (
          resource.data.authorizedTokens.hasAny([request.resource.data.get('lastActiveToken', '')])
          || request.resource.data.get('pinProofHash', '') == resource.data.pinHash
        )
      );

      allow delete: if isAdmin();
    }

    // =========================================================================
    // COMENTÁRIOS
    // =========================================================================
    match /comments/{commentId} {
      allow read: if true;
      allow create: if request.resource.data.keys().hasAll([
          'poemId', 'poemCode', 'usernameKey', 'displayName',
          'deviceToken', 'text', 'shadowbanned', 'createdAt'
        ])
        && request.resource.data.poemId is string
        && request.resource.data.poemId.size() >= 3
        && request.resource.data.text is string
        && request.resource.data.text.size() >= 1
        && request.resource.data.text.size() <= 600
        && request.resource.data.shadowbanned is bool
        && isValidReaderToken(request.resource.data.usernameKey, request.resource.data.deviceToken);
      allow update, delete: if isAdmin();
    }

    // =========================================================================
    // DENÚNCIAS (!)
    // =========================================================================
    match /reports/{reportId} {
      allow read: if isAdmin();
      allow create: if request.resource.data.keys().hasAll([
          'commentId', 'poemId', 'reason', 'status', 'createdAt'
        ])
        && request.resource.data.commentId is string
        && request.resource.data.poemId is string
        && request.resource.data.reason is string
        && request.resource.data.reason.size() >= 2
        && request.resource.data.reason.size() <= 300
        && request.resource.data.status == 'pending';
      allow update, delete: if isAdmin();
    }

    // =========================================================================
    // MODELOS DE ETIQUETA HTML/CSS PARA QR CODES
    // =========================================================================
    match /sticker_templates/{templateId} {
      allow read, write: if isAdmin();
    }
  }
}
"""
    return template.replace("__ADMIN_EMAIL__", admin_email)


STATIC_FILES = {}


STATIC_FILES["index.html"] = r"""<!DOCTYPE html>
<html lang="pt-BR" data-theme="light">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="theme-color" content="#F7F1E3" id="meta-theme-color" />
  <title>Poemas na Rua</title>

  <!-- Aplica o tema antes da pintura inicial para evitar flash claro à noite -->
  <script>
    (function () {
      try {
        var saved = localStorage.getItem('poemas_theme');
        var hour = new Date().getHours();
        var autoTheme = (hour >= 18 || hour < 6) ? 'dark' : 'light';
        var theme = (saved === 'light' || saved === 'dark') ? saved : autoTheme;
        document.documentElement.setAttribute('data-theme', theme);
        var meta = document.getElementById('meta-theme-color');
        if (meta) meta.setAttribute('content', theme === 'dark' ? '#161412' : '#F7F1E3');
      } catch (e) {}
    })();
  </script>

  <!-- Fontes Literárias via Google Fonts -->
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link
    href="https://fonts.googleapis.com/css2?family=Caveat:wght@500;700&family=Cormorant+Garamond:ital,wght@0,500;0,600;0,700;1,400;1,600&family=Courier+Prime:ital,wght@0,400;0,700;1,400&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap"
    rel="stylesheet"
  />

  <link rel="stylesheet" href="./styles.css" />

  <!-- Bibliotecas externas via CDN confiável (sem Node/bundlers) -->
  <script defer src="https://cdn.jsdelivr.net/npm/qrcode-generator@2.0.4/dist/qrcode.min.js"></script>
  <script defer src="https://cdnjs.cloudflare.com/ajax/libs/jspdf/2.5.1/jspdf.umd.min.js"></script>
  <script defer src="https://cdnjs.cloudflare.com/ajax/libs/html2canvas/1.4.1/html2canvas.min.js"></script>
</head>
<body>
  <div class="paper-grain" aria-hidden="true"></div>

  <header id="app-header" class="app-header">
    <div class="header-inner">
      <a href="./" id="header-brand" class="brand-link" title="Início">
        <span class="brand-emblem" aria-hidden="true">✦</span>
        <span id="brand-title" class="brand-title">Poemas na Rua</span>
      </a>

      <div class="header-actions">
        <button
          type="button"
          id="btn-open-collection"
          class="btn-ghost btn-pill"
          title="Abrir poemas que você já encontrou"
        >
          <span class="icon-book" aria-hidden="true">📖</span>
          <span class="hide-xs">Minha Coleção</span>
          <span id="collection-count" class="badge-count">0</span>
        </button>

        <button
          type="button"
          id="btn-user-badge"
          class="btn-ghost btn-pill"
          title="Seu nome de leitor"
        >
          <span aria-hidden="true">✎</span>
          <span id="user-badge-label">Entrar</span>
        </button>

        <button
          type="button"
          id="btn-theme-toggle"
          class="btn-icon-only"
          aria-label="Alternar modo claro/escuro"
          title="Alternar tema claro/escuro"
        >
          <span id="theme-icon">🌙</span>
        </button>
      </div>
    </div>
  </header>

  <div id="setup-warning" class="setup-warning hidden" role="alert">
    <strong>Configuração do Firebase pendente:</strong> Preencha o arquivo <code>.env</code> com as chaves do seu projeto Firebase e rode <code>python setup_projeto.py</code> novamente.
  </div>

  <main id="app-main" class="app-main">
    <!-- Estado de Carregamento -->
    <section id="view-loading" class="view-section state-box">
      <div class="ink-loader" aria-hidden="true"></div>
      <p class="state-text">Abrindo páginas ao vento...</p>
    </section>

    <!-- Tela inicial discreta (sem catálogo público!) -->
    <section id="view-home" class="view-section hidden">
      <div class="home-card">
        <div id="home-art-preview" class="home-art" aria-hidden="true"></div>
        <p class="eyebrow">Poesia Urbana</p>
        <h1 class="home-title">Versos escondidos pela cidade</h1>
        <p class="home-desc">
          Cada QR Code colado numa esquina guarda um único poema. Não existe lista pública ou atalho — você só lê os versos que encontrar pelo caminho.
        </p>

        <div class="home-cta-group">
          <button type="button" id="home-open-collection" class="btn-primary">
            Abrir Minha Coleção (<span id="home-collection-count">0</span>)
          </button>
          <button type="button" id="home-restore-user" class="btn-secondary">
            Recuperar coleção com Nome + PIN
          </button>
        </div>

        <p class="home-hint">
          Aponte a câmera do seu celular para um adesivo QR encontrado na rua para desbloquear um novo poema.
        </p>
      </div>
    </section>

    <!-- Código não encontrado -->
    <section id="view-not-found" class="view-section state-box hidden">
      <div class="state-symbol" aria-hidden="true">❦</div>
      <h1 class="state-title">Poema não encontrado</h1>
      <p class="state-text">
        Este código não existe ou foi retirado das ruas. Procure outro QR Code pela cidade.
      </p>
      <button type="button" id="not-found-collection-btn" class="btn-secondary">
        Ver Minha Coleção
      </button>
    </section>

    <!-- Visualização do Poema Escaneado -->
    <article id="view-poem" class="view-section hidden">
      <div id="poem-card" class="poem-card font-serif">
        <div id="poem-art-container" class="poem-art-container" aria-hidden="true"></div>

        <header class="poem-card-header">
          <h1 id="poem-title" class="poem-title hidden"></h1>
        </header>

        <div id="poem-body" class="poem-body"></div>

        <footer class="poem-card-footer">
          <p id="poem-author-line" class="poem-author-line">
            <span id="poem-author" class="poem-author"></span>
            <span id="poem-year" class="poem-year hidden"></span>
          </p>
          <p id="poem-notes" class="poem-notes hidden"></p>
        </footer>
      </div>

      <div class="poem-actions-bar">
        <button type="button" id="btn-save-story" class="btn-primary">
          <span aria-hidden="true">⬇</span> Salvar Card (Stories)
        </button>
        <button type="button" id="btn-view-collection" class="btn-secondary">
          <span>📖</span> Minha Coleção
        </button>
      </div>

      <!-- Avaliações (Estrelas) -->
      <section id="ratings-section" class="interaction-card">
        <div class="interaction-header">
          <h2 class="section-subtitle">O que você sentiu ao ler?</h2>
          <span id="rating-summary" class="rating-summary">Carregando...</span>
        </div>

        <div id="rating-stars" class="rating-stars" role="radiogroup" aria-label="Avaliação de 1 a 5 estrelas">
          <button type="button" class="star-btn" data-star="1" aria-label="1 estrela">★</button>
          <button type="button" class="star-btn" data-star="2" aria-label="2 estrelas">★</button>
          <button type="button" class="star-btn" data-star="3" aria-label="3 estrelas">★</button>
          <button type="button" class="star-btn" data-star="4" aria-label="4 estrelas">★</button>
          <button type="button" class="star-btn" data-star="5" aria-label="5 estrelas">★</button>
        </div>
        <p id="user-rating-note" class="muted-small"></p>
      </section>

      <!-- Comentários -->
      <section id="comments-section" class="interaction-card">
        <div class="interaction-header">
          <h2 class="section-subtitle">Ecos de quem passou por aqui</h2>
          <span id="comments-count-label" class="muted-small">0 comentários</span>
        </div>

        <div id="reader-identity-bar" class="reader-identity-bar">
          <span id="reader-identity-text" class="muted-small"></span>
          <button type="button" id="btn-manage-reader" class="btn-link-inline"></button>
        </div>

        <form id="comment-form" class="comment-form">
          <textarea
            id="comment-input"
            class="comment-textarea"
            rows="3"
            maxlength="600"
            placeholder="Deixe uma impressão, verso ou memória sobre este poema..."
            required
          ></textarea>
          <div class="comment-form-footer">
            <span id="comment-char-count" class="muted-small">0 / 600</span>
            <button type="submit" id="btn-submit-comment" class="btn-primary btn-sm">
              Publicar comentário
            </button>
          </div>
        </form>

        <div id="comments-list" class="comments-list"></div>
      </section>
    </article>

    <!-- Painel Administrativo Oculto (preenchido dinamicamente por admin.js) -->
    <section id="view-admin" class="view-section hidden"></section>
  </main>

  <!-- Modal: Minha Coleção -->
  <div id="modal-collection" class="modal-backdrop hidden" role="dialog" aria-modal="true" aria-labelledby="modal-collection-title">
    <div class="modal-dialog modal-lg">
      <div class="modal-header">
        <h2 id="modal-collection-title" class="modal-title">Minha Coleção</h2>
        <button type="button" class="btn-close-modal" data-close-modal="modal-collection" aria-label="Fechar">✕</button>
      </div>
      <div class="modal-body">
        <div id="collection-sync-bar" class="collection-sync-bar">
          <p id="collection-sync-status" class="muted-small"></p>
          <button type="button" id="btn-collection-sync-user" class="btn-secondary btn-sm">
            Sincronizar / Recuperar
          </button>
        </div>
        <div id="collection-list" class="collection-list"></div>
      </div>
    </div>
  </div>

  <!-- Modal: Nome Único de Leitor + PIN -->
  <div id="modal-user" class="modal-backdrop hidden" role="dialog" aria-modal="true" aria-labelledby="modal-user-title">
    <div class="modal-dialog">
      <div class="modal-header">
        <h2 id="modal-user-title" class="modal-title">Seu Nome de Leitor</h2>
        <button type="button" class="btn-close-modal" data-close-modal="modal-user" aria-label="Fechar">✕</button>
      </div>
      <div class="modal-body">
        <!-- Passo 1: Escolher nome -->
        <div id="user-step-choose">
          <p class="modal-desc">
            Sem senha nem cadastro longo. Escolha um nome único para comentar, dar estrelas e guardar sua coleção neste aparelho.
          </p>
          <form id="form-register-username" class="stack-form">
            <label for="username-input" class="field-label">Nome de usuário</label>
            <input
              type="text"
              id="username-input"
              class="text-input"
              minlength="2"
              maxlength="30"
              placeholder="Ex.: Clara dos Versos"
              required
            />
            <p id="user-modal-msg" class="form-msg hidden"></p>
            <div class="modal-actions">
              <button type="submit" id="btn-register-username" class="btn-primary">Continuar</button>
            </div>
          </form>
        </div>

        <!-- Passo 2: Nome já existe -> pedir PIN de 4 dígitos -->
        <div id="user-step-pin-verify" class="hidden">
          <p class="modal-desc">
            O nome <strong id="pin-verify-username"></strong> já existe. Se ele for seu, digite o PIN de 4 dígitos para vincular este aparelho:
          </p>
          <form id="form-verify-pin" class="stack-form">
            <label for="pin-verify-input" class="field-label">PIN de 4 dígitos</label>
            <input
              type="text"
              id="pin-verify-input"
              class="text-input input-pin"
              inputmode="numeric"
              pattern="[0-9]{4}"
              maxlength="4"
              placeholder="0000"
              required
            />
            <p id="pin-verify-msg" class="form-msg hidden"></p>
            <div class="modal-actions">
              <button type="button" id="btn-back-username" class="btn-secondary">Escolher outro nome</button>
              <button type="submit" id="btn-verify-pin" class="btn-primary">Confirmar PIN</button>
            </div>
          </form>
        </div>

        <!-- Passo 3: Perfil ativo / exibir PIN para anotar -->
        <div id="user-step-created" class="hidden">
          <div class="pin-box">
            <p class="pin-box-title">Perfil ativo: <strong id="active-profile-name"></strong></p>
            <p class="modal-desc">
              Este aparelho está vinculado automaticamente ao seu nome. Caso queira usar a mesma conta e coleção em outro celular, anote seu PIN de 4 dígitos:
            </p>
            <div id="created-pin-display" class="pin-digits">----</div>
          </div>
          <div class="modal-actions modal-actions-split">
            <button type="button" id="btn-logout-reader" class="btn-ghost danger-text">Trocar de nome neste aparelho</button>
            <button type="button" id="btn-close-user-created" class="btn-primary">Pronto</button>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- Modal: Denúncia (!) -->
  <div id="modal-report" class="modal-backdrop hidden" role="dialog" aria-modal="true" aria-labelledby="modal-report-title">
    <div class="modal-dialog">
      <div class="modal-header">
        <h2 id="modal-report-title" class="modal-title">Denunciar comentário</h2>
        <button type="button" class="btn-close-modal" data-close-modal="modal-report" aria-label="Fechar">✕</button>
      </div>
      <div class="modal-body">
        <p class="modal-desc">Ajude a manter os muros poéticos respeitosos. Por que deseja denunciar este comentário?</p>
        <div class="report-chips" id="report-preset-chips">
          <button type="button" class="chip-btn" data-reason="Spam ou link indesejado">Spam / link</button>
          <button type="button" class="chip-btn" data-reason="Ofensa, assédio ou discurso de ódio">Ofensa / ódio</button>
          <button type="button" class="chip-btn" data-reason="Conteúdo impróprio ou fora de contexto">Impróprio</button>
        </div>
        <form id="form-submit-report" class="stack-form">
          <label for="report-reason-input" class="field-label">Motivo</label>
          <textarea
            id="report-reason-input"
            class="comment-textarea"
            rows="3"
            maxlength="300"
            placeholder="Descreva rapidamente o motivo..."
            required
          ></textarea>
          <div class="modal-actions">
            <button type="button" class="btn-secondary" data-close-modal="modal-report">Cancelar</button>
            <button type="submit" id="btn-submit-report" class="btn-primary">Enviar denúncia</button>
          </div>
        </form>
      </div>
    </div>
  </div>

  <!-- Modal: Preview e Download do Card 9:16 para Stories -->
  <div id="modal-story-preview" class="modal-backdrop hidden" role="dialog" aria-modal="true" aria-labelledby="modal-story-title">
    <div class="modal-dialog">
      <div class="modal-header">
        <h2 id="modal-story-title" class="modal-title">Card para Stories (9:16)</h2>
        <button type="button" class="btn-close-modal" data-close-modal="modal-story-preview" aria-label="Fechar">✕</button>
      </div>
      <div class="modal-body story-modal-body">
        <div id="story-preview-wrapper" class="story-preview-wrapper">
          <img id="story-preview-img" alt="Prévia do card para Stories" />
        </div>
        <div class="modal-actions modal-actions-center">
          <button type="button" id="btn-download-story" class="btn-primary">Baixar imagem PNG</button>
          <button type="button" id="btn-share-story" class="btn-secondary hidden">Compartilhar</button>
        </div>
      </div>
    </div>
  </div>

  <!-- Palco invisível usado para renderizar o Card 9:16 em alta resolução -->
  <div id="story-capture-stage" class="story-capture-stage" aria-hidden="true"></div>

  <!-- Notificações Toast -->
  <div id="toast-container" class="toast-container" aria-live="polite"></div>

  <script type="module" src="./app.js"></script>
</body>
</html>
"""


STATIC_FILES["styles.css"] = r"""/* ============================================================================
   POEMAS URBANOS VIA QR CODE — ESTILOS MOBILE-FIRST
   Tema claro (papel de livro quente) + Tema noturno (carvão literário suave)
   ============================================================================ */

:root {
  --bg-page: #f7f1e3;
  --bg-card: #fffdf7;
  --bg-surface: #efe6d2;
  --bg-input: #faf5e9;
  --text-main: #2a231b;
  --text-muted: #6e6254;
  --accent: #8c5a3c;
  --accent-hover: #70452b;
  --accent-soft: rgba(140, 90, 60, 0.12);
  --border: rgba(74, 58, 40, 0.15);
  --shadow: 0 12px 34px rgba(56, 42, 26, 0.08);
  --star-active: #d4942a;
  --star-empty: #cfc4b0;
  --danger: #b53d37;
  --success: #2f7a53;
  --warning: #b3741e;
  --radius-lg: 18px;
  --radius-md: 12px;
  --radius-sm: 8px;

  --font-ui: 'Plus Jakarta Sans', system-ui, -apple-system, sans-serif;
  --font-serif: 'Cormorant Garamond', Georgia, serif;
  --font-typewriter: 'Courier Prime', 'Courier New', monospace;
  --font-modern: 'Plus Jakarta Sans', system-ui, sans-serif;
  --font-handwritten: 'Caveat', cursive;
}

html[data-theme="dark"] {
  --bg-page: #151311;
  --bg-card: #1f1c18;
  --bg-surface: #2a251f;
  --bg-input: #191613;
  --text-main: #ede4d5;
  --text-muted: #a99e8e;
  --accent: #d6a16b;
  --accent-hover: #e5b480;
  --accent-soft: rgba(214, 161, 107, 0.14);
  --border: rgba(237, 228, 213, 0.12);
  --shadow: 0 16px 42px rgba(0, 0, 0, 0.48);
  --star-active: #e6ac43;
  --star-empty: #4b4339;
  --danger: #e26b64;
  --success: #58b482;
  --warning: #e09f45;
}

*, *::before, *::after {
  box-sizing: border-box;
}

html, body {
  margin: 0;
  padding: 0;
  min-height: 100%;
  background-color: var(--bg-page);
  color: var(--text-main);
  font-family: var(--font-ui);
  line-height: 1.55;
  -webkit-font-smoothing: antialiased;
  transition: background-color 0.25s ease, color 0.25s ease;
}

.paper-grain {
  position: fixed;
  inset: 0;
  pointer-events: none;
  z-index: 0;
  opacity: 0.35;
  background-image: radial-gradient(rgba(120, 96, 68, 0.08) 1px, transparent 0);
  background-size: 24px 24px;
}

html[data-theme="dark"] .paper-grain {
  opacity: 0.18;
  background-image: radial-gradient(rgba(235, 220, 195, 0.08) 1px, transparent 0);
}

.hidden {
  display: none !important;
}

/* ============================================================================
   CABEÇALHO
   ============================================================================ */

.app-header {
  position: sticky;
  top: 0;
  z-index: 30;
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  background-color: color-mix(in srgb, var(--bg-page) 86%, transparent);
  border-bottom: 1px solid var(--border);
}

.header-inner {
  max-width: 1120px;
  margin: 0 auto;
  padding: 0.75rem 1rem;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.6rem;
}

.brand-link {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  color: var(--text-main);
  text-decoration: none;
  font-family: var(--font-serif);
  font-size: 1.35rem;
  font-weight: 700;
  letter-spacing: 0.01em;
}

.brand-emblem {
  color: var(--accent);
  font-size: 1.15rem;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 0.45rem;
}

.setup-warning {
  position: relative;
  z-index: 20;
  max-width: 900px;
  margin: 0.75rem auto 0;
  padding: 0.75rem 1rem;
  border-radius: var(--radius-md);
  background: rgba(179, 116, 30, 0.14);
  border: 1px solid var(--warning);
  color: var(--text-main);
  font-size: 0.88rem;
}

/* ============================================================================
   BOTÕES E CONTROLES GERAIS
   ============================================================================ */

button {
  font-family: var(--font-ui);
  cursor: pointer;
}

.btn-primary,
.btn-secondary,
.btn-ghost,
.btn-icon-only,
.btn-danger {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.4rem;
  border-radius: 999px;
  font-weight: 600;
  font-size: 0.92rem;
  padding: 0.65rem 1.2rem;
  border: 1px solid transparent;
  transition: transform 0.12s ease, background-color 0.2s ease, border-color 0.2s ease, opacity 0.2s ease;
}

.btn-primary:active,
.btn-secondary:active,
.btn-ghost:active {
  transform: scale(0.98);
}

.btn-primary {
  background-color: var(--accent);
  color: #fffaf3;
}

.btn-primary:hover {
  background-color: var(--accent-hover);
}

.btn-primary:disabled,
.btn-secondary:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.btn-secondary {
  background-color: var(--bg-surface);
  color: var(--text-main);
  border-color: var(--border);
}

.btn-secondary:hover {
  background-color: var(--accent-soft);
  border-color: var(--accent);
}

.btn-ghost {
  background-color: transparent;
  color: var(--text-main);
  border-color: var(--border);
  padding: 0.45rem 0.85rem;
  font-size: 0.85rem;
}

.btn-ghost:hover {
  background-color: var(--accent-soft);
}

.btn-danger {
  background-color: var(--danger);
  color: #fff;
}

.btn-sm {
  padding: 0.42rem 0.85rem;
  font-size: 0.82rem;
}

.btn-pill {
  padding: 0.42rem 0.8rem;
}

.btn-icon-only {
  width: 38px;
  height: 38px;
  padding: 0;
  background-color: var(--bg-surface);
  border-color: var(--border);
  color: var(--text-main);
  font-size: 1.05rem;
}

.btn-link-inline {
  background: none;
  border: none;
  padding: 0;
  color: var(--accent);
  font-weight: 600;
  font-size: 0.86rem;
  text-decoration: underline;
}

.badge-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 20px;
  padding: 0 5px;
  border-radius: 999px;
  background-color: var(--accent);
  color: #fffaf3;
  font-size: 0.75rem;
  font-weight: 700;
}

.danger-text {
  color: var(--danger);
}

.muted-small {
  color: var(--text-muted);
  font-size: 0.84rem;
  margin: 0;
}

/* ============================================================================
   ÁREA PRINCIPAL E TELAS DE ESTADO / HOME
   ============================================================================ */

.app-main {
  position: relative;
  z-index: 1;
  max-width: 700px;
  margin: 0 auto;
  padding: 1.25rem 1rem 3.5rem;
}

.app-main.admin-wide {
  max-width: 1140px;
}

.state-box {
  background-color: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 3rem 1.5rem;
  text-align: center;
  box-shadow: var(--shadow);
}

.ink-loader {
  width: 36px;
  height: 36px;
  margin: 0 auto 1rem;
  border-radius: 50%;
  border: 3px solid var(--accent-soft);
  border-top-color: var(--accent);
  animation: spin 0.9s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.state-symbol {
  font-size: 2.5rem;
  color: var(--accent);
  margin-bottom: 0.5rem;
}

.state-title {
  font-family: var(--font-serif);
  font-size: 1.9rem;
  margin: 0 0 0.5rem;
}

.state-text {
  color: var(--text-muted);
  margin: 0 0 1.4rem;
}

.home-card {
  background-color: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 2rem 1.5rem;
  text-align: center;
  box-shadow: var(--shadow);
}

.home-art {
  max-width: 320px;
  margin: 0 auto 1rem;
}

.eyebrow {
  text-transform: uppercase;
  letter-spacing: 0.16em;
  font-size: 0.74rem;
  font-weight: 700;
  color: var(--accent);
  margin: 0 0 0.35rem;
}

.home-title {
  font-family: var(--font-serif);
  font-size: clamp(1.9rem, 5vw, 2.5rem);
  line-height: 1.15;
  margin: 0 0 0.85rem;
}

.home-desc {
  color: var(--text-muted);
  max-width: 48ch;
  margin: 0 auto 1.5rem;
  font-size: 0.98rem;
}

.home-cta-group {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 0.75rem;
  margin-bottom: 1.35rem;
}

.home-hint {
  font-size: 0.83rem;
  color: var(--text-muted);
  margin: 0;
}

/* ============================================================================
   CARD DO POEMA E TIPOGRAFIAS
   ============================================================================ */

.poem-card {
  position: relative;
  background-color: var(--bg-card);
  color: var(--text-main);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 1.75rem 1.5rem 2rem;
  box-shadow: var(--shadow);
  overflow: hidden;
}

.poem-card.font-serif {
  font-family: var(--font-serif);
}

.poem-card.font-typewriter {
  font-family: var(--font-typewriter);
}

.poem-card.font-modern {
  font-family: var(--font-modern);
}

.poem-card.font-handwritten {
  font-family: var(--font-handwritten);
}

.poem-art-container {
  width: 100%;
  max-width: 380px;
  margin: 0 auto 1.1rem;
  display: flex;
  justify-content: center;
  align-items: center;
}

.poem-art-container svg,
.home-art svg {
  width: 100%;
  height: auto;
  display: block;
}

.poem-card-header {
  text-align: center;
  margin-bottom: 1rem;
}

.poem-title {
  margin: 0;
  font-size: clamp(1.55rem, 4.5vw, 2.15rem);
  font-weight: 700;
  line-height: 1.2;
}

.poem-body {
  white-space: pre-wrap;
  word-break: break-word;
  font-size: clamp(1.16rem, 3.3vw, 1.35rem);
  line-height: 1.72;
  margin: 0 auto 1.65rem;
  max-width: 44ch;
}

.poem-card.font-typewriter .poem-body {
  font-size: clamp(0.98rem, 2.8vw, 1.08rem);
  line-height: 1.78;
}

.poem-card.font-modern .poem-body {
  font-size: clamp(1.03rem, 2.9vw, 1.14rem);
  line-height: 1.75;
}

.poem-card.font-handwritten .poem-body {
  font-size: clamp(1.38rem, 4vw, 1.62rem);
  line-height: 1.55;
}

.poem-card-footer {
  border-top: 1px solid color-mix(in srgb, currentColor 14%, transparent);
  padding-top: 1rem;
  text-align: right;
  max-width: 44ch;
  margin: 0 auto;
}

.poem-author-line {
  margin: 0;
  font-size: 1.08rem;
  font-weight: 600;
}

.poem-year {
  opacity: 0.78;
  font-weight: 400;
  margin-left: 0.35rem;
}

.poem-notes {
  margin: 0.55rem 0 0;
  font-family: var(--font-ui);
  font-size: 0.8rem;
  opacity: 0.72;
  text-align: left;
}

.poem-actions-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 0.75rem;
  margin: 1.15rem 0 1.35rem;
}

/* ============================================================================
   INTERAÇÕES: ESTRELAS E COMENTÁRIOS
   ============================================================================ */

.interaction-card {
  background-color: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 1.25rem;
  margin-bottom: 1rem;
  box-shadow: var(--shadow);
}

.interaction-header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-bottom: 0.75rem;
}

.section-subtitle {
  font-family: var(--font-serif);
  font-size: 1.35rem;
  margin: 0;
}

.rating-summary {
  font-size: 0.88rem;
  color: var(--text-muted);
  font-weight: 600;
}

.rating-stars {
  display: inline-flex;
  gap: 0.35rem;
  margin-bottom: 0.4rem;
}

.star-btn {
  background: none;
  border: none;
  padding: 0.15rem;
  font-size: 2rem;
  line-height: 1;
  color: var(--star-empty);
  transition: transform 0.12s ease, color 0.15s ease;
}

.star-btn.active,
.star-btn.hover {
  color: var(--star-active);
}

.star-btn:hover {
  transform: scale(1.14);
}

.reader-identity-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.5rem;
  padding: 0.55rem 0.75rem;
  background-color: var(--bg-surface);
  border-radius: var(--radius-sm);
  margin-bottom: 0.85rem;
}

.comment-form {
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
  margin-bottom: 1.25rem;
}

.comment-textarea,
.text-input,
.select-input {
  width: 100%;
  padding: 0.7rem 0.85rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border);
  background-color: var(--bg-input);
  color: var(--text-main);
  font-family: var(--font-ui);
  font-size: 0.95rem;
  resize: vertical;
}

.comment-textarea:focus,
.text-input:focus,
.select-input:focus {
  outline: none;
  border-color: var(--accent);
}

.comment-form-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}

.comments-list {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.comment-item {
  padding: 0.85rem 0.95rem;
  border-radius: var(--radius-md);
  background-color: var(--bg-surface);
  border: 1px solid var(--border);
}

.comment-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  margin-bottom: 0.35rem;
}

.comment-author-wrap {
  display: flex;
  align-items: baseline;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.comment-author {
  font-weight: 700;
  font-size: 0.9rem;
}

.comment-date {
  font-size: 0.76rem;
  color: var(--text-muted);
}

.btn-report-comment {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  border: 1px solid var(--border);
  background: transparent;
  color: var(--text-muted);
  font-weight: 700;
  font-size: 0.78rem;
  line-height: 1;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.btn-report-comment:hover {
  color: var(--danger);
  border-color: var(--danger);
  background: rgba(181, 61, 55, 0.08);
}

.comment-text {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 0.94rem;
}

/* ============================================================================
   MODAIS E MINHA COLEÇÃO
   ============================================================================ */

.modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 60;
  background-color: rgba(15, 12, 9, 0.65);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 1rem;
}

.modal-dialog {
  width: 100%;
  max-width: 460px;
  max-height: 90vh;
  display: flex;
  flex-direction: column;
  background-color: var(--bg-card);
  color: var(--text-main);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow);
  overflow: hidden;
}

.modal-dialog.modal-lg {
  max-width: 640px;
}

.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 1rem 1.25rem;
  border-bottom: 1px solid var(--border);
}

.modal-title {
  margin: 0;
  font-family: var(--font-serif);
  font-size: 1.45rem;
}

.btn-close-modal {
  background: none;
  border: none;
  font-size: 1.15rem;
  color: var(--text-muted);
  padding: 0.25rem 0.45rem;
}

.modal-body {
  padding: 1.2rem 1.25rem;
  overflow-y: auto;
}

.modal-desc {
  margin: 0 0 0.95rem;
  color: var(--text-muted);
  font-size: 0.92rem;
}

.stack-form {
  display: flex;
  flex-direction: column;
  gap: 0.7rem;
}

.field-label {
  font-size: 0.84rem;
  font-weight: 600;
  color: var(--text-main);
}

.input-pin {
  text-align: center;
  font-size: 1.5rem;
  letter-spacing: 0.45em;
  font-weight: 700;
}

.form-msg {
  margin: 0;
  font-size: 0.86rem;
  padding: 0.55rem 0.75rem;
  border-radius: var(--radius-sm);
}

.form-msg.error {
  background: rgba(181, 61, 55, 0.14);
  color: var(--danger);
}

.form-msg.success {
  background: rgba(47, 122, 83, 0.14);
  color: var(--success);
}

.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 0.6rem;
  margin-top: 0.5rem;
  flex-wrap: wrap;
}

.modal-actions-split {
  justify-content: space-between;
}

.modal-actions-center {
  justify-content: center;
}

.pin-box {
  background-color: var(--bg-surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  padding: 1rem;
  text-align: center;
  margin-bottom: 0.85rem;
}

.pin-box-title {
  margin: 0 0 0.45rem;
}

.pin-digits {
  font-family: var(--font-typewriter);
  font-size: 2rem;
  font-weight: 700;
  letter-spacing: 0.35em;
  color: var(--accent);
  padding: 0.4rem 0;
}

.collection-sync-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.6rem;
  flex-wrap: wrap;
  padding: 0.7rem 0.85rem;
  border-radius: var(--radius-sm);
  background-color: var(--bg-surface);
  margin-bottom: 1rem;
}

.collection-list {
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
}

.collection-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.85rem 1rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--border);
  background-color: var(--bg-surface);
  text-decoration: none;
  color: var(--text-main);
  transition: border-color 0.2s ease, transform 0.12s ease;
}

.collection-item:hover {
  border-color: var(--accent);
  transform: translateY(-1px);
}

.collection-item-title {
  font-family: var(--font-serif);
  font-size: 1.15rem;
  font-weight: 700;
  margin: 0 0 0.15rem;
}

.collection-item-meta {
  font-size: 0.82rem;
  color: var(--text-muted);
  margin: 0;
}

.collection-empty {
  text-align: center;
  padding: 1.5rem 0.5rem;
  color: var(--text-muted);
}

.report-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
  margin-bottom: 0.9rem;
}

.chip-btn {
  border: 1px solid var(--border);
  background-color: var(--bg-surface);
  color: var(--text-main);
  border-radius: 999px;
  padding: 0.35rem 0.75rem;
  font-size: 0.8rem;
}

.chip-btn.selected {
  border-color: var(--accent);
  background-color: var(--accent-soft);
  color: var(--accent);
  font-weight: 600;
}

/* ============================================================================
   CARD PARA STORIES (STAGE OFFSCREEN + PREVIEW)
   ============================================================================ */

.story-modal-body {
  text-align: center;
}

.story-preview-wrapper {
  max-width: 270px;
  margin: 0 auto 1rem;
  border-radius: 14px;
  overflow: hidden;
  border: 1px solid var(--border);
  box-shadow: var(--shadow);
}

.story-preview-wrapper img {
  width: 100%;
  height: auto;
  display: block;
}

.story-capture-stage {
  position: fixed;
  left: -9999px;
  top: 0;
  width: 360px;
  height: 640px;
  pointer-events: none;
  z-index: -1;
}

.story-poster {
  width: 360px;
  height: 640px;
  padding: 28px 26px 22px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  position: relative;
  overflow: hidden;
}

.story-poster-art {
  width: 100%;
  height: 155px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.story-poster-art img {
  max-width: 100%;
  max-height: 155px;
  object-fit: contain;
}

.story-poster-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 10px 0;
  overflow: hidden;
}

.story-poster-title {
  margin: 0 0 10px;
  font-size: 20px;
  font-weight: 700;
  line-height: 1.2;
  text-align: center;
}

.story-poster-body {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 15px;
  line-height: 1.56;
  text-align: left;
}

.story-poster-footer {
  border-top: 1px solid currentColor;
  padding-top: 10px;
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 8px;
}

.story-poster-author {
  font-size: 13px;
  font-weight: 700;
}

.story-poster-watermark {
  font-family: var(--font-ui);
  font-size: 10px;
  opacity: 0.65;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

/* ============================================================================
   TOASTS
   ============================================================================ */

.toast-container {
  position: fixed;
  bottom: 1.1rem;
  left: 50%;
  transform: translateX(-50%);
  z-index: 90;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  width: min(92vw, 400px);
  pointer-events: none;
}

.toast {
  padding: 0.75rem 1rem;
  border-radius: var(--radius-md);
  background-color: var(--text-main);
  color: var(--bg-page);
  font-size: 0.88rem;
  font-weight: 600;
  box-shadow: var(--shadow);
  text-align: center;
  animation: toastIn 0.2s ease;
}

.toast.toast-error {
  background-color: var(--danger);
  color: #fff;
}

.toast.toast-success {
  background-color: var(--success);
  color: #fff;
}

@keyframes toastIn {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}

/* ============================================================================
   PAINEL ADMINISTRATIVO OCULTO
   ============================================================================ */

.admin-login-card {
  max-width: 420px;
  margin: 2rem auto;
  background-color: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 1.8rem 1.5rem;
  box-shadow: var(--shadow);
}

.admin-shell {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.admin-topbar {
  background-color: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 1rem 1.25rem;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.75rem;
  box-shadow: var(--shadow);
}

.admin-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
}

.admin-tab-btn {
  padding: 0.55rem 1rem;
  border-radius: 999px;
  border: 1px solid var(--border);
  background-color: var(--bg-card);
  color: var(--text-main);
  font-weight: 600;
  font-size: 0.88rem;
}

.admin-tab-btn.active {
  background-color: var(--accent);
  border-color: var(--accent);
  color: #fffaf3;
}

.admin-card {
  background-color: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 1.25rem;
  box-shadow: var(--shadow);
}

.admin-grid-2 {
  display: grid;
  grid-template-columns: 1fr;
  gap: 1.25rem;
}

@media (min-width: 860px) {
  .admin-grid-2 {
    grid-template-columns: 1.15fr 0.85fr;
    align-items: start;
  }
}

.admin-form-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 0.75rem;
}

@media (min-width: 600px) {
  .admin-form-grid.cols-2 {
    grid-template-columns: 1fr 1fr;
  }
  .admin-form-grid.cols-3 {
    grid-template-columns: 1fr 1fr 1fr;
  }
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
}

.inline-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.color-picker-wrap {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.35rem 0.55rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border);
  background-color: var(--bg-input);
}

.color-picker-wrap input[type="color"] {
  width: 32px;
  height: 28px;
  border: none;
  background: none;
  padding: 0;
  cursor: pointer;
}

.tag-suggestions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.35rem;
  margin-top: 0.25rem;
}

.tag-chip {
  font-size: 0.74rem;
  padding: 0.2rem 0.55rem;
  border-radius: 999px;
  border: 1px solid var(--border);
  background-color: var(--bg-surface);
  color: var(--text-muted);
}

.tag-chip:hover {
  border-color: var(--accent);
  color: var(--text-main);
}

.admin-table-wrap {
  overflow-x: auto;
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
}

.admin-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.86rem;
}

.admin-table th,
.admin-table td {
  text-align: left;
  padding: 0.65rem 0.75rem;
  border-bottom: 1px solid var(--border);
  vertical-align: top;
}

.admin-table th {
  background-color: var(--bg-surface);
  font-weight: 700;
  font-size: 0.78rem;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--text-muted);
}

.badge-pill {
  display: inline-block;
  padding: 0.16rem 0.55rem;
  border-radius: 999px;
  font-size: 0.74rem;
  font-weight: 700;
}

.badge-ok {
  background: rgba(47, 122, 83, 0.16);
  color: var(--success);
}

.badge-warn {
  background: rgba(181, 61, 55, 0.16);
  color: var(--danger);
}

.badge-muted {
  background: var(--bg-surface);
  color: var(--text-muted);
}

.dropzone {
  border: 2px dashed var(--border);
  border-radius: var(--radius-md);
  padding: 1.5rem 1rem;
  text-align: center;
  background-color: var(--bg-surface);
  cursor: pointer;
  transition: border-color 0.2s ease, background-color 0.2s ease;
}

.dropzone.dragover {
  border-color: var(--accent);
  background-color: var(--accent-soft);
}

.preview-scroll {
  max-height: 360px;
  overflow-y: auto;
}

.progress-bar-wrap {
  width: 100%;
  height: 10px;
  border-radius: 999px;
  background-color: var(--bg-surface);
  overflow: hidden;
  margin-top: 0.5rem;
}

.progress-bar-fill {
  height: 100%;
  width: 0%;
  background-color: var(--accent);
  transition: width 0.2s ease;
}

.pdf-poem-list {
  max-height: 340px;
  overflow-y: auto;
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  padding: 0.45rem;
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
}

.pdf-poem-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.65rem;
  padding: 0.5rem 0.65rem;
  border-radius: var(--radius-sm);
  background-color: var(--bg-surface);
}

.pdf-poem-row label {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  flex: 1;
  cursor: pointer;
  font-size: 0.88rem;
}

.qty-input {
  width: 72px;
  padding: 0.32rem 0.45rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border);
  background-color: var(--bg-input);
  color: var(--text-main);
  text-align: center;
}

.pdf-layout-summary {
  padding: 0.85rem 1rem;
  border-radius: var(--radius-md);
  background-color: var(--accent-soft);
  border: 1px solid color-mix(in srgb, var(--accent) 40%, transparent);
  font-size: 0.88rem;
  font-weight: 600;
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 0.75rem;
  margin-bottom: 1rem;
}

.kpi-card {
  background-color: var(--bg-surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  padding: 0.9rem 1rem;
}

.kpi-value {
  font-family: var(--font-serif);
  font-size: 1.9rem;
  font-weight: 700;
  line-height: 1.1;
  color: var(--accent);
}

.kpi-label {
  font-size: 0.78rem;
  color: var(--text-muted);
  margin-top: 0.25rem;
}

.mod-item {
  border: 1px solid var(--border);
  background-color: var(--bg-surface);
  border-radius: var(--radius-md);
  padding: 0.9rem 1rem;
  margin-bottom: 0.75rem;
}

.mod-meta {
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.4rem;
  font-size: 0.8rem;
  color: var(--text-muted);
  margin-bottom: 0.4rem;
}

.mod-quote {
  margin: 0.45rem 0 0.7rem;
  padding: 0.55rem 0.75rem;
  border-left: 3px solid var(--accent);
  background-color: var(--bg-card);
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  font-size: 0.92rem;
  white-space: pre-wrap;
}

.mod-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
}

@media (max-width: 520px) {
  .hide-xs {
    display: none;
  }
  .poem-card {
    padding: 1.35rem 1.1rem 1.55rem;
  }
}

/* ============================================================================
   ORDENAÇÃO DE TABELAS, EDITOR DE ETIQUETAS HTML E BLOQUEIO DE VIEWS
   ============================================================================ */

th.sortable {
  cursor: pointer;
  user-select: none;
  white-space: nowrap;
  transition: color 0.15s ease, background-color 0.15s ease;
}

th.sortable:hover {
  color: var(--text-main);
  background-color: var(--accent-soft);
}

th.sortable.sort-active {
  color: var(--accent);
}

.sort-ind {
  display: inline-block;
  margin-left: 0.25rem;
  font-size: 0.72rem;
  opacity: 0.55;
}

th.sortable.sort-active .sort-ind {
  opacity: 1;
}

.tpl-editor-box {
  padding: 0.9rem;
  border-radius: var(--radius-md);
  background-color: var(--bg-surface);
  border: 1px solid var(--border);
}

.code-textarea {
  font-family: var(--font-typewriter);
  font-size: 0.82rem;
  line-height: 1.45;
}

.tpl-preview-frame {
  width: 100%;
  height: 210px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: #ece8df;
  display: block;
}

.prompt-box {
  padding: 0.75rem 0.85rem;
  border-radius: var(--radius-sm);
  background-color: var(--bg-card);
  border: 1px solid var(--border);
}

.btn-ignore-active {
  background-color: rgba(181, 61, 55, 0.14) !important;
  border-color: var(--danger) !important;
  color: var(--danger) !important;
}
"""


STATIC_FILES["pdf_generator.js"] = r"""// Gerador Vetorial de Folhas PDF com QR Codes Configuráveis para Adesivos

export const PAPER_FORMATS = {
  a4: { label: 'A4 (210 × 297 mm)', widthMm: 210, heightMm: 297 },
  letter: { label: 'Carta / Letter (215,9 × 279,4 mm)', widthMm: 215.9, heightMm: 279.4 },
};

function sanitizePdfText(str) {
  // Mantém caracteres Latin-1 (português suportado pela fonte padrão Helvetica do jsPDF)
  return String(str || '')
    .replace(/[\r\n\t]+/g, ' ')
    .replace(/[^\x20-\x7E\xA0-\xFF]/g, '')
    .trim();
}

export function buildPoemQrUrl(baseUrl, code) {
  const cleanBase = String(baseUrl || '').trim().replace(/\/+$/, '');
  const cleanCode = encodeURIComponent(String(code || '').trim());
  if (!cleanBase) {
    return `${window.location.origin}${window.location.pathname}?p=${cleanCode}`;
  }
  return `${cleanBase}/?p=${cleanCode}`;
}

export function calculatePdfLayout(options, totalStickers = 0) {
  const paper = PAPER_FORMATS[options.paperSize] || PAPER_FORMATS.a4;
  const qrSizeMm = Math.max(12, Math.min(120, Number(options.qrSizeMm) || 30));
  const paddingMm = Math.max(1, Math.min(20, Number(options.paddingMm) || 3));
  const gapMm = Math.max(0, Math.min(30, Number(options.gapMm) || 4));
  const marginMm = Math.max(4, Math.min(30, Number(options.marginMm) || 10));
  const labelMode = options.labelMode || 'code_title';
  const labelHeightMm = labelMode === 'none' ? 0 : 4.8;

  const cellWidthMm = qrSizeMm + paddingMm * 2;
  const cellHeightMm = qrSizeMm + paddingMm * 2 + labelHeightMm;

  const usableW = paper.widthMm - marginMm * 2;
  const usableH = paper.heightMm - marginMm * 2;

  const cols = Math.max(1, Math.floor((usableW + gapMm) / (cellWidthMm + gapMm)));
  const rows = Math.max(1, Math.floor((usableH + gapMm) / (cellHeightMm + gapMm)));
  const perPage = cols * rows;
  const pages = totalStickers > 0 ? Math.ceil(totalStickers / perPage) : 0;

  return {
    paper,
    qrSizeMm,
    paddingMm,
    gapMm,
    marginMm,
    labelMode,
    labelHeightMm,
    cellWidthMm,
    cellHeightMm,
    cols,
    rows,
    perPage,
    totalStickers,
    pages,
  };
}

export function generateQrDataUrl(url, cellSize = 4, margin = 2) {
  if (typeof window.qrcode !== 'function') {
    throw new Error('Biblioteca qrcode-generator não carregada.');
  }
  const qr = window.qrcode(0, 'M');
  qr.addData(url);
  qr.make();
  return qr.createDataURL(cellSize, margin);
}

export function generateQrStickersPdf(items, options = {}) {
  if (!window.jspdf || typeof window.jspdf.jsPDF !== 'function') {
    throw new Error('Biblioteca jsPDF não carregada.');
  }
  if (typeof window.qrcode !== 'function') {
    throw new Error('Biblioteca qrcode-generator não carregada.');
  }

  // Expande cada poema conforme a quantidade de cópias selecionada
  const expanded = [];
  for (const item of items) {
    const copies = Math.max(0, Math.min(500, parseInt(item.copies, 10) || 0));
    for (let c = 0; c < copies; c++) {
      expanded.push(item.poem);
    }
  }

  if (expanded.length === 0) {
    throw new Error('Selecione pelo menos 1 poema com 1 ou mais cópias.');
  }

  const layout = calculatePdfLayout(options, expanded.length);
  const { jsPDF } = window.jspdf;
  const doc = new jsPDF({
    orientation: 'portrait',
    unit: 'mm',
    format: options.paperSize === 'letter' ? 'letter' : 'a4',
    compress: true,
  });

  // Centraliza a grade dentro da folha para alinhamento limpo de corte
  const gridWidthMm = layout.cols * layout.cellWidthMm + (layout.cols - 1) * layout.gapMm;
  const gridHeightMm = layout.rows * layout.cellHeightMm + (layout.rows - 1) * layout.gapMm;
  const startX = Math.max(layout.marginMm, (layout.paper.widthMm - gridWidthMm) / 2);
  const startY = Math.max(layout.marginMm, (layout.paper.heightMm - gridHeightMm) / 2);

  const showCutLines = options.showCutLines !== false;
  const baseUrl = options.baseUrl || '';

  // Cache das matrizes QR caso o mesmo poema tenha dezenas de cópias
  const qrMatrixCache = new Map();

  for (let idx = 0; idx < expanded.length; idx++) {
    if (idx > 0 && idx % layout.perPage === 0) {
      doc.addPage();
    }

    const pageIndex = idx % layout.perPage;
    const col = pageIndex % layout.cols;
    const row = Math.floor(pageIndex / layout.cols);

    const cellX = startX + col * (layout.cellWidthMm + layout.gapMm);
    const cellY = startY + row * (layout.cellHeightMm + layout.gapMm);
    const poem = expanded[idx];
    const code = poem.code || poem.id || '';

    // Fundo branco explícito no adesivo
    doc.setFillColor(255, 255, 255);
    doc.rect(cellX, cellY, layout.cellWidthMm, layout.cellHeightMm, 'F');

    // Linhas de corte pontilhadas opcionais
    if (showCutLines) {
      doc.setDrawColor(168, 168, 168);
      doc.setLineWidth(0.2);
      if (typeof doc.setLineDashPattern === 'function') {
        doc.setLineDashPattern([1.2, 1.2], 0);
      }
      doc.rect(cellX, cellY, layout.cellWidthMm, layout.cellHeightMm, 'S');
      if (typeof doc.setLineDashPattern === 'function') {
        doc.setLineDashPattern([], 0);
      }
    }

    // Gera ou recupera matriz QR
    let matrix = qrMatrixCache.get(code);
    if (!matrix) {
      const targetUrl = buildPoemQrUrl(baseUrl, code);
      const qr = window.qrcode(0, 'M');
      qr.addData(targetUrl);
      qr.make();
      const count = qr.getModuleCount();
      const rowsArr = [];
      for (let r = 0; r < count; r++) {
        const colsArr = [];
        for (let c = 0; c < count; c++) {
          colsArr.push(qr.isDark(r, c));
        }
        rowsArr.push(colsArr);
      }
      matrix = { count, rowsArr };
      qrMatrixCache.set(code, matrix);
    }

    const qrX = cellX + layout.paddingMm;
    const qrY = cellY + layout.paddingMm;
    const moduleSize = layout.qrSizeMm / matrix.count;
    // Leve sobreposição de 0.025mm evita frestas subpixel entre módulos em visualizadores PDF
    const drawSize = moduleSize + 0.025;

    doc.setFillColor(18, 18, 18);
    for (let r = 0; r < matrix.count; r++) {
      for (let c = 0; c < matrix.count; c++) {
        if (matrix.rowsArr[r][c]) {
          doc.rect(
            qrX + c * moduleSize,
            qrY + r * moduleSize,
            drawSize,
            drawSize,
            'F'
          );
        }
      }
    }

    // Micro-identificação opcional abaixo do QR para o admin saber qual poema é antes de colar
    if (layout.labelMode !== 'none') {
      const cleanTitle = sanitizePdfText(poem.title || '');
      const cleanAuthor = sanitizePdfText(poem.author || '');
      const shortSnippet = cleanTitle || cleanAuthor || sanitizePdfText(poem.body || '').slice(0, 22);

      let labelText = '';
      if (layout.labelMode === 'code') {
        labelText = `#${code}`;
      } else if (layout.labelMode === 'title') {
        labelText = shortSnippet || `#${code}`;
      } else {
        labelText = shortSnippet ? `${code} · ${shortSnippet}` : code;
      }

      // Trunca para caber confortavelmente na largura da célula
      const maxChars = Math.max(8, Math.floor(layout.cellWidthMm * 0.72));
      if (labelText.length > maxChars) {
        labelText = labelText.slice(0, maxChars - 1) + '…';
      }

      doc.setFont('helvetica', 'normal');
      doc.setFontSize(layout.qrSizeMm < 24 ? 5.2 : 6.2);
      doc.setTextColor(95, 95, 95);
      doc.text(
        labelText,
        cellX + layout.cellWidthMm / 2,
        qrY + layout.qrSizeMm + 3.4,
        { align: 'center', maxWidth: layout.cellWidthMm - 2 }
      );
    }
  }

  const timestamp = new Date().toISOString().slice(0, 10);
  const filename = `adesivos-qr-poemas-${timestamp}.pdf`;
  doc.save(filename);

  return {
    filename,
    totalStickers: expanded.length,
    pages: layout.pages,
  };
}
"""
# === FIM ETAPA 1 DE 3 ===
# === INICIO ETAPA 2 DE 3 ===
STATIC_FILES["art_engine.js"] = r"""// Motor de Arte Procedural SVG V2 (Composição em Camadas) e Gerador de Card 9:16 para Stories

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
"""


STATIC_FILES["app.js"] = r"""// Aplicação Pública - Poemas Urbanos via QR Code
import { db, SITE_CONFIG } from './firebase_config.js';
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
const LS_IGNORE_VIEWS = 'poemas_ignore_views';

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
        ignoreViews: false,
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
        const existingLocal = getActiveReader();
        const savedPin = existingLocal && existingLocal.usernameKey === usernameKey ? existingLocal.pin : '';
        setActiveReader({ usernameKey, displayName: data.displayName || displayName, pin: savedPin });
        await mergeCloudAndLocalCollection(data.foundPoems || []);
        closeModal('modal-user');
        showToast(`Bem-vindo de volta, ${data.displayName || displayName}!`, 'success');
        await executePendingReaderAction();
      } else {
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
async function maybeIncrementPoemView(poemRef, poemCode) {
  const sessionViewKey = `poema_visto_${poemCode}`;
  if (sessionStorage.getItem(sessionViewKey)) return;

  // 1. Flag local do navegador (útil para testes do admin mesmo sem usuário logado)
  if (localStorage.getItem(LS_IGNORE_VIEWS) === '1') return;

  // 2. Flag ignoreViews do leitor ativo no Firestore
  const reader = getActiveReader();
  if (reader && SITE_CONFIG.isConfigured) {
    try {
      const readerSnap = await getDoc(doc(db, 'readers', reader.usernameKey));
      if (readerSnap.exists() && readerSnap.data().ignoreViews === true) {
        return;
      }
    } catch (e) {}
  }

  sessionStorage.setItem(sessionViewKey, '1');
  updateDoc(poemRef, { views: increment(1) }).catch(() => {});
}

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

    await recordFoundPoem(currentPoem.code);
    await maybeIncrementPoemView(poemRef, currentPoem.code);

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
"""
# === FIM ETAPA 2 DE 3 ===
# === INICIO ETAPA 3 DE 3 ===
STATIC_FILES["admin.js"] = r"""// Painel Administrativo Oculto (100% Online via Firebase Auth + Firestore)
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
"""


class StaticSiteHandler(http.server.SimpleHTTPRequestHandler):
    """Handler HTTP estático com MIME types corretos para ES Modules e WASM."""

    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".mjs": "application/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml",
        ".wasm": "application/wasm",
        ".md": "text/markdown; charset=utf-8",
    }

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, must-revalidate")
        super().end_headers()


class ReusableTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def write_text_utf8(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)


def write_project(base_dir: Path, cfg: dict) -> Path:
    """Gera o .env.example e todos os arquivos estáticos do site + regras Firebase."""
    env_example_path = base_dir / ".env.example"
    write_text_utf8(env_example_path, ENV_EXAMPLE_CONTENT)

    output_dir = Path(cfg["OUTPUT_DIR"])
    if not output_dir.is_absolute():
        output_dir = base_dir / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    # Arquivos estáticos e documentação definidos nas partes anteriores
    for rel_name, content in STATIC_FILES.items():
        write_text_utf8(output_dir / rel_name, content)

    # Arquivos gerados dinamicamente com base no .env
    write_text_utf8(output_dir / "firebase_config.js", build_firebase_config_js(cfg))
    write_text_utf8(output_dir / "firestore.rules", build_firestore_rules(cfg))
    write_text_utf8(output_dir / ".nojekyll", "")

    print("\n" + "=" * 72)
    print(" PROJETO GERADO / ATUALIZADO COM SUCESSO!")
    print("=" * 72)
    print(f" Pasta de saída : {output_dir}")
    print(f" Modelo .env    : {env_example_path}")
    if cfg["_ENV_PATH"]:
        print(f" .env lido de   : {cfg['_ENV_PATH']}")
    else:
        print(" .env lido de   : (nenhum .env encontrado; usando placeholders)")

    print("\n Arquivos gerados:")
    generated_names = sorted(list(STATIC_FILES.keys()) + ["firebase_config.js", "firestore.rules", ".nojekyll"])
    for fname in generated_names:
        print(f"   - {cfg['OUTPUT_DIR']}/{fname}")

    if not cfg["_IS_CONFIGURED"] or not cfg["_ADMIN_CONFIGURED"]:
        print("\n [AVISO DE CONFIGURAÇÃO PENDENTE]")
        print(" O site foi gerado com placeholders seguros para você já visualizar a estrutura.")
        print(" Para conectar ao seu Firebase real, preencha o arquivo '.env' (veja '.env.example'):")
        if cfg["_MISSING_KEYS"]:
            print(f"   - Chaves Firebase pendentes: {', '.join(cfg['_MISSING_KEYS'])}")
        if not cfg["_ADMIN_CONFIGURED"]:
            print("   - E-mail do admin pendente : ADMIN_EMAIL")
        print(" Depois de preencher o '.env', basta rodar novamente: python setup_projeto.py")
        print(f" Leia o passo a passo completo em: {output_dir / 'GUIA_DEPLOY.md'}")
    else:
        print("\n [OK] Chaves do Firebase e ADMIN_EMAIL carregados do .env!")
        print(f" Lembre-se de copiar '{output_dir / 'firestore.rules'}' para o Firebase Console.")

    print("=" * 72 + "\n")
    return output_dir


def run_local_server(directory: Path, host: str = "127.0.0.1", port: int = 8000) -> None:
    """Inicia um servidor HTTP local simples para testar o site no PC."""
    handler = functools.partial(StaticSiteHandler, directory=str(directory))
    try:
        with ReusableTCPServer((host, port), handler) as httpd:
            display_host = "localhost" if host in ("127.0.0.1", "0.0.0.0") else host
            print(f" Servidor local ativo em: http://{display_host}:{port}/")
            print(f" Painel Admin Oculto  : http://{display_host}:{port}/?admin=1")
            if host == "0.0.0.0":
                print(" (Modo rede local ativo — acessível pelo celular na mesma rede Wi-Fi)")
            print(" Pressione Ctrl+C para encerrar.\n")
            httpd.serve_forever()
    except OSError as exc:
        print(f"Não foi possível iniciar o servidor na porta {port}: {exc}")
        print(f"Tente outra porta com: python setup_projeto.py --serve --port {port + 1}")
    except KeyboardInterrupt:
        print("\nServidor local encerrado.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Gerador de aplicativo web estático Poemas Urbanos via QR Code + Firebase."
    )
    parser.add_argument(
        "--serve",
        action="store_true",
        help="Inicia automaticamente um servidor HTTP local após gerar os arquivos.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Porta do servidor HTTP local (padrão: 8000).",
    )
    parser.add_argument(
        "--host",
        type=str,
        default="127.0.0.1",
        help="Host de escuta do servidor local (use 0.0.0.0 para testar no celular via Wi-Fi).",
    )
    parser.add_argument(
        "--no-prompt",
        action="store_true",
        help="Não pergunta se deseja abrir o servidor local ao finalizar.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    base_dir = Path.cwd()
    cfg = load_env_config(base_dir)
    output_dir = write_project(base_dir, cfg)

    if args.serve:
        run_local_server(output_dir, host=args.host, port=args.port)
    elif not args.no_prompt and sys.stdin.isatty():
        try:
            answer = input("Deseja iniciar um servidor local agora para testar no navegador? (s/N): ").strip().lower()
        except EOFError:
            answer = "n"
        if answer in ("s", "sim", "y", "yes"):
            run_local_server(output_dir, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
# === FIM ETAPA 3 DE 3 ===