// Gerador Vetorial de Folhas PDF com QR Codes Configuráveis para Adesivos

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
