// Arquivo gerado automaticamente por setup_projeto.py
// SDK oficial modular do Firebase carregado diretamente via CDN (gstatic)

import { initializeApp } from 'https://www.gstatic.com/firebasejs/13.5.1/firebase-app.js';
import { getFirestore } from 'https://www.gstatic.com/firebasejs/13.5.1/firebase-firestore.js';
import { getAuth } from 'https://www.gstatic.com/firebasejs/13.5.1/firebase-auth.js';

export const FIREBASE_CONFIG = {
  "apiKey": "AIzaSyBkeZGFx_VXWP9auAjl1GN5VGrzXEMwlso",
  "authDomain": "poemas-de-rua.firebaseapp.com",
  "projectId": "poemas-de-rua",
  "storageBucket": "poemas-de-rua.firebasestorage.app",
  "messagingSenderId": "61163154851",
  "appId": "1:61163154851:web:b141a30ea921f78e67fe16"
};

export const SITE_CONFIG = {
  "projectName": "Poemas de Rua",
  "baseUrl": "https://github.com/JhonAI13/Poemas-de-Rua/",
  "adminEmail": "jonathas.bbbb@gmail.com",
  "isConfigured": true
};

export const app = initializeApp(FIREBASE_CONFIG);
export const db = getFirestore(app);
export const auth = getAuth(app);
