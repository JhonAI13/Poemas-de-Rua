// Arquivo gerado automaticamente por setup_projeto.py
// SDK oficial modular do Firebase carregado diretamente via CDN (gstatic)

import { initializeApp } from 'https://www.gstatic.com/firebasejs/13.5.1/firebase-app.js';
import { getFirestore } from 'https://www.gstatic.com/firebasejs/13.5.1/firebase-firestore.js';
import { getAuth } from 'https://www.gstatic.com/firebasejs/13.5.1/firebase-auth.js';

export const FIREBASE_CONFIG = {
  "apiKey": "SUA_FIREBASE_API_KEY",
  "authDomain": "SEU-PROJETO.firebaseapp.com",
  "projectId": "SEU-PROJETO",
  "storageBucket": "SEU-PROJETO.firebasestorage.app",
  "messagingSenderId": "000000000000",
  "appId": "1:000000000000:web:0000000000000000"
};

export const SITE_CONFIG = {
  "projectName": "Poemas na Rua",
  "baseUrl": "https://SEUUSER.github.io/SEUREPO/",
  "adminEmail": "admin@exemplo.com",
  "isConfigured": false
};

export const app = initializeApp(FIREBASE_CONFIG);
export const db = getFirestore(app);
export const auth = getAuth(app);
