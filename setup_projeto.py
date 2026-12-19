# === INICIO PARTE 1 ===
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
    // - get público para checar disponibilidade, status shadowban e validar PIN
    // - list exclusivo do admin
    // - visitante nunca pode alterar o próprio campo 'shadowbanned'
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
        && request.resource.data.shadowbanned == false;

      allow update: if isAdmin() || (
        request.resource.data.usernameKey == resource.data.usernameKey
        && request.resource.data.pinHash == resource.data.pinHash
        && request.resource.data.shadowbanned == resource.data.shadowbanned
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
    // - leitura pública (shadowbanned fica oculto na camada da interface para terceiros)
    // - criação exige perfil de leitor válido e deviceToken autorizado
    // - edição (liberar/shadowban) e exclusão exclusivos do admin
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
    // - qualquer leitor pode enviar uma denúncia
    // - leitura, resolução e exclusão exclusivos do admin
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
  }
}
"""
    return template.replace("__ADMIN_EMAIL__", admin_email)


STATIC_FILES = {}
# === FIM PARTE 1 ===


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
# === FIM PARTE 2 ===

### Código da PARTE 3 de 8

# === INICIO PARTE 3 ===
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
"""
# === FIM PARTE 3 ===
### Código da PARTE 4 de 8

# === INICIO PARTE 4 ===
STATIC_FILES["art_engine.js"] = r"""// Motor de Arte Procedural SVG e Gerador de Card 9:16 para Stories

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
"""
# === FIM PARTE 4 ===

### Código da PARTE 5 de 8

# === INICIO PARTE 5 ===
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
# === FIM PARTE 5 ===


### Código da PARTE 6 de 8

# === INICIO PARTE 6 ===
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
"""
# === FIM PARTE 6 ===

### Código da PARTE 7 de 8

# === INICIO PARTE 7 ===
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
"""
# === FIM PARTE 7 ===

### Código da PARTE 8 de 8 (Final)

# === INICIO PARTE 8 ===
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
# === FIM PARTE 8 ===