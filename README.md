<div align="center">

# ✨ Poemas de Rua

**Espalhando poemas pela cidade através de QR Codes para transformar a rotina apressada em pequenas pausas de leitura.**

[![Status](https://img.shields.io/badge/Status-No%20Ar-2ea44f?style=for-the-badge)](https://jhonai13.github.io/Poemas-de-Rua/)
[![Hospedagem](https://img.shields.io/badge/GitHub%20Pages-100%25%20Est%C3%A1tico-24292e?style=for-the-badge&logo=github)](https://pages.github.com/)
[![Backend](https://img.shields.io/badge/Firebase-Firestore%20%2B%20Auth-FFCA28?style=for-the-badge&logo=firebase&logoColor=black)](https://firebase.google.com/)
[![Gerador](https://img.shields.io/badge/Python-Setup%20Autom%C3%A1tico-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)

</div>

> [!NOTE]
> **Nota do Autor:** *"Fiz este projeto pois eu mesmo não leio poemas, mas eu acho que as pessoas deveriam ler mais poemas."*

---

## 📖 Para quem chegou por curiosidade

Sabe quando você está andando na rua, esperando o ônibus ou passando por uma esquina qualquer e vê um pequeno adesivo com um QR Code colado em um poste ou muro?

Este projeto nasceu para colocar poesia exatamente nesses lugares inesperados.

### ✨ Como funciona na prática

| Recurso | O que faz |
| :--- | :--- |
| 🗺️ **Descoberta na rua** | Não existe catálogo público nem botão de "próximo poema". Você só lê os versos que encontrar e escanear fisicamente pela cidade. |
| 📚 **Minha Coleção** | Cada QR Code escaneado fica salvo no seu celular como figurinhas de um álbum urbano para você reler quando quiser. |
| ✍️ **Sem senhas chatas** | Ler não exige cadastro. Para dar estrelas ou comentar, basta escolher um apelido único (o site gera um PIN de 4 dígitos caso queira usar em outro celular). |
| 🌗 **Papel de livro & Noite** | O visual imita papel amarelado durante o dia e muda sozinho para modo noturno confortável após as 18h. |
| 🎨 **Arte única & Stories** | Cada poema gera uma ilustração exclusiva em SVG e tem um botão **"Salvar Card"** que baixa uma imagem pronta para Instagram Stories / WhatsApp. |

---

## 🛠️ Documentação Técnica (Para Desenvolvedores e IAs)

> [!TIP]
> Esta seção documenta a arquitetura, regras de dados e restrições do projeto para que qualquer desenvolvedor ou IA consiga dar manutenção ou criar novos recursos com segurança.

### 🧱 Stack e Decisões Arquiteturais
* **Frontend 100% Estático:** HTML5, CSS3 e JavaScript puro em **ES Modules** (zero Node.js, npm, React, Vite ou bundlers). Hospedado diretamente no **GitHub Pages**.
* **Backend Serverless:** **Firebase** (`Cloud Firestore` + `Firebase Authentication` v13.5.1 via CDN oficial `gstatic.com`).
* **Bibliotecas via CDN:**
  * `qrcode-generator` (`2.0.4`) — matriz QR para geração de adesivos.
  * `jsPDF` (`2.5.1`) — geração vetorial de folhas A4/Carta em milímetros.
  * `html2canvas` (`1.4.1`) — renderização do card vertical 9:16 (`1080×1920`) para Stories.
  * `sql.js` (`1.13.0`) — leitura local de arquivos SQLite (`.db`) direto no navegador.
* **Gerador de Ambiente (`setup_projeto.py`):** Lê o `.env` (via `python-dotenv`), gera os arquivos estáticos, injeta `firebase_config.js` e `firestore.rules`, e disponibiliza servidor HTTP local (`--serve`).

---

### 📂 Estrutura de Arquivos

| Arquivo | Função |
| :--- | :--- |
| `setup_projeto.py` | Script Python gerador do projeto e servidor local de testes (`--serve`) |
| `.env` / `.env.example` | Variáveis do Firebase, `ADMIN_EMAIL`, `SITE_BASE_URL` e `OUTPUT_DIR` |
| `index.html` / `styles.css` | Estrutura semântica mobile-first, 4 fontes literárias e tema dia/noite |
| `firebase_config.js` | Configuração modular do Firebase e `SITE_CONFIG` (gerado via `.env`) |
| `firestore.rules` | Regras de segurança do banco vinculadas ao `ADMIN_EMAIL` |
| `app.js` | Roteamento (`?p=`, `?admin=1`), coleção, perfil sem senha, anti-spam e denúncias |
| `art_engine.js` | PRNG determinístico (`mulberry32`) para arte SVG por tags + gerador 9:16 |
| `pdf_generator.js` | Desenho vetorial de QR Codes em PDF com linhas de corte e micro-títulos |
| `admin.js` | Painel oculto (lazy-loaded) com CRUD, importação `.txt`/`.json`/`.db` e moderação |
| `.nojekyll` | Desativa o Jekyll no GitHub Pages |

---

### 🗄️ Modelo de Dados no Firestore

> [!IMPORTANT]
> **Regra de ouro das consultas:** O código evita combinar `where()` com `orderBy()` em campos diferentes para não exigir criação manual de índices compostos no Firebase. A ordenação é feita em JavaScript após o `getDocs`.

* **`poems/{code}`** *(ID = código aleatório de 6 caracteres, ex.: `fn7mwv`)*
  * `code`, `title`, `author`, `year`, `body`, `tags` *(ocultas ao público)*, `notes`, `seed`, `style`, `views`, `qrPrintedAt`, `createdAt`, `updatedAt`.
  * Leitura pública apenas via `get` (quem já possui o código); `list` bloqueado para visitantes; `update` público restrito a `views + 1`.
  * Subcoleção **`ratings/{usernameKey}`**: 1 avaliação (`1` a `5` estrelas) por usuário validada por `deviceToken`.
* **`readers/{usernameKey}`** *(Visitantes sem senha)*
  * `usernameKey`, `displayName`, `pinHash` *(SHA-256 com fallback puro JS)*, `authorizedTokens`, `foundPoems`, `shadowbanned`, `createdAt`, `updatedAt`.
* **`comments/{commentId}`** *(Comentários com Shadowban silencioso)*
  * `poemId`, `poemCode`, `poemTitle`, `usernameKey`, `displayName`, `deviceToken`, `text`, `shadowbanned`, `shadowbanReason`, `createdAt`, `createdAtMs`.
  * Filtro automático em `app.js` marca `shadowbanned: true` para links, flood ou palavras de `SPAM_CONFIG.profanityList` sem avisar o autor (que continua vendo o próprio comentário normalmente).
* **`reports/{reportId}`** *(Fila de denúncias `!`)*
  * `commentId`, `poemId`, `poemCode`, `commentText`, `commentAuthor`, `commentAuthorKey`, `reason`, `reporterToken`, `status`, `createdAt`, `createdAtMs`.

---

### 🚀 Como rodar localmente

```bash
pip install python-dotenv
python setup_projeto.py --serve --port 8000
```
* **Público:** `http://localhost:8000/`
* **Admin Oculto:** `http://localhost:8000/?admin=1`

---

### 📍 Prompt para IA: Buscar Poemas por Região (Domínio Público)

Copie o prompt abaixo, preencha a **região** e a **quantidade**, e envie para qualquer IA gerar um arquivo `.txt` pronto para subir na aba **Importar** do painel administrativo:

```text
Atue como um curador de poesia urbana para o projeto "Poemas de Rua".

Sua tarefa é selecionar [QUANTIDADE, ex: 10] poemas para serem colados em adesivos com QR Code na seguinte região:
Região limite: [DIGITE AQUI A CIDADE, BAIRRO OU ZONA — ex: Centro de São Paulo / Copacabana, RJ]

Regras obrigatórias:
1. APENAS DOMÍNIO PÚBLICO / LICENÇA ABERTA: Escolha exclusivamente poemas comprovadamente em domínio público (ex.: autores falecidos há mais de 70 anos ou obras abertas verificadas). Nunca use poemas protegidos por direitos autorais e nunca invente autoria.
2. CURADORIA POR LOCAL REAL: Escolha pontos reais dentro da região informada (ex.: praça, ponto de ônibus, árvore de parque, escadaria, muro de esquina, beira-mar) e selecione poemas cujo tema ou clima combine com aquele lugar específico.
3. TAGS PARA A ARTE VISUAL: No campo "Tags:", use de 1 a 3 palavras que combinem com o poema, dando preferência às palavras reconhecidas pelo motor de arte SVG do site: borboleta, amor, noite, lua, mar, flor, tempo, cidade.
4. FORMATO DE SAÍDA: Entregue APENAS um único bloco de código pronto para salvar como arquivo .txt, separando cada poema com "---" em uma linha isolada e usando exatamente estes rótulos:

Titulo: Nome do Poema (ou deixe em branco se não tiver)
Autor: Nome do Autor
Ano: Ano aproximado
Tags: tag1, tag2...
Outros: Sugestão exata de onde colar na região escolhida (ex: Poste da Praça da Sé, lado da sombra)
Poema:
Primeira linha do poema
Segunda linha do poema
---
(próximo poema...)
```

### 🤖 Diretrizes para IAs que forem evoluir este projeto
* **Zero bundlers:** não introduzir `npm`, `webpack` ou `vite`; tudo precisa rodar estaticamente no GitHub Pages.
* **Privacidade de descoberta:** nunca criar listagem pública de poemas ou botões de "próximo poema".
* **Tags ocultas:** manter `tags` invisíveis ao leitor comum (usadas apenas no `art_engine.js` e no admin).
* **Sincronia:** se editar `index.html`, `app.js`, `admin.js`, `styles.css`, `art_engine.js` ou `pdf_generator.js` diretamente, lembre-se de não sobrescrevê-los rodando um `setup_projeto.py` desatualizado.