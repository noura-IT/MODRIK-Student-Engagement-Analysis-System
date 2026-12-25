// Draws a PDF report inside the page with the bundled PDF.js library (js/vendor), so the browser's own PDF viewer is never used.
// Browser extensions such as download managers hook that viewer; here the pages are plain canvases and there is nothing to hook.
let loading = null;

function loadLibrary() {
  if (window.pdfjsLib) return Promise.resolve(window.pdfjsLib);
  if (!loading) {
    loading = new Promise((resolve, reject) => {
      const s = document.createElement('script');
      s.src = '/app/js/vendor/pdf.min.js';
      s.onload = () => {
        window.pdfjsLib.GlobalWorkerOptions.workerSrc = '/app/js/vendor/pdf.worker.min.js';
        resolve(window.pdfjsLib);
      };
      s.onerror = () => { loading = null; reject(new Error('The report viewer could not be loaded.')); };
      document.head.appendChild(s);
    });
  }
  return loading;
}

/** Renders every page of `bytes` (ArrayBuffer) into `container`. Resolves with the list of canvases. */
export async function renderPdf(bytes, container) {
  const lib = await loadLibrary();
  const pdf = await lib.getDocument({ data: bytes, isEvalSupported: false }).promise;
  const canvases = [];
  const width = Math.max(container.clientWidth - 24, 320);
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  for (let n = 1; n <= pdf.numPages; n += 1) {
    const page = await pdf.getPage(n);
    const base = page.getViewport({ scale: 1 });
    const scale = (width / base.width) * ratio;
    const viewport = page.getViewport({ scale });
    const canvas = document.createElement('canvas');
    canvas.className = 'pdfpage';
    canvas.width = Math.floor(viewport.width);
    canvas.height = Math.floor(viewport.height);
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label', `Report page ${n} of ${pdf.numPages}`);
    container.appendChild(canvas);
    await page.render({ canvasContext: canvas.getContext('2d'), viewport }).promise;
    canvases.push(canvas);
  }
  return canvases;
}

/** Prints the rendered pages: they are copied into a print-only area that the print style sheet shows alone. */
export function printPages(canvases) {
  const area = document.createElement('div');
  area.id = 'printarea';
  canvases.forEach((c) => {
    const img = document.createElement('img');
    img.src = c.toDataURL('image/png');
    img.alt = '';
    area.appendChild(img);
  });
  document.body.appendChild(area);
  document.body.classList.add('printing');
  const done = () => { document.body.classList.remove('printing'); area.remove(); window.removeEventListener('afterprint', done); };
  window.addEventListener('afterprint', done);
  setTimeout(() => window.print(), 50);
}
