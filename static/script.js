/**
 * script.js — LexAI Frontend Logic
 * ----------------------------------
 * - Drag & drop file upload
 * - Text input with char counter
 * - Sample document loader
 * - Classification API call with animated progress
 * - Dynamic result rendering (verdict, scores, highlighted text, LIME chart)
 * - PDF report download
 * - Session history management
 * - Dark/light theme toggle
 * - Toast notification system
 */

/* ═══════════════════════════════════════════════════════
   DOM refs
═══════════════════════════════════════════════════════ */
const dropZone          = document.getElementById('dropZone');
const fileInput         = document.getElementById('fileInput');
const fileInfo          = document.getElementById('fileInfo');
const textInput         = document.getElementById('textInput');
const charCount         = document.getElementById('charCount');
const classifyBtn       = document.getElementById('classifyBtn');
const loadingOverlay    = document.getElementById('loadingOverlay');
const loaderText        = document.getElementById('loaderText');
const loaderBarFill     = document.getElementById('loaderBarFill');
const loaderSteps       = document.querySelectorAll('.loader-steps .step');
const resultSection     = document.getElementById('resultSection');
const resultCards       = document.getElementById('resultCards');
const downloadReportBtn = document.getElementById('downloadReportBtn');
const classifyAnotherBtn= document.getElementById('classifyAnotherBtn');
const clearHistoryBtn   = document.getElementById('clearHistoryBtn');
const themeToggle       = document.getElementById('themeToggle');
const sampleBtns        = document.querySelectorAll('.btn-sample');

/* ═══════════════════════════════════════════════════════
   State
═══════════════════════════════════════════════════════ */
let selectedFile = null;   // File object from drop/input
let lastResult   = null;   // Last API response object (for report download)

const CATEGORY_COLORS = {
  'Criminal':       '#ff4d4d',
  'Civil':          '#44d4a0',
  'Corporate':      '#4499ff',
  'Constitutional': '#f0c060',
  'Family Law':     '#bb77ff',
};

/* ═══════════════════════════════════════════════════════
   1. Theme toggle
═══════════════════════════════════════════════════════ */
function initTheme() {
  const saved = localStorage.getItem('lexai-theme') || 'dark';
  document.documentElement.setAttribute('data-theme', saved);
  themeToggle.textContent = saved === 'dark' ? '☀' : '🌙';
}

themeToggle.addEventListener('click', () => {
  const current = document.documentElement.getAttribute('data-theme') || 'dark';
  const next    = current === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  themeToggle.textContent = next === 'dark' ? '☀' : '🌙';
  localStorage.setItem('lexai-theme', next);
});

initTheme();

/* ═══════════════════════════════════════════════════════
   2. Toast
═══════════════════════════════════════════════════════ */
function showToast(message, type = 'info') {
  let toast = document.getElementById('toast');
  if (!toast) {
    toast = document.createElement('div');
    toast.id = 'toast';
    document.body.appendChild(toast);
  }
  toast.textContent = message;
  toast.className   = `show ${type}`;
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => { toast.className = ''; }, 3000);
}

/* ═══════════════════════════════════════════════════════
   3. File drag & drop
═══════════════════════════════════════════════════════ */
dropZone.addEventListener('dragover', (e) => {
  e.preventDefault();
  dropZone.classList.add('drag-over');
});
dropZone.addEventListener('dragleave', () => dropZone.classList.remove('drag-over'));
dropZone.addEventListener('drop', (e) => {
  e.preventDefault();
  dropZone.classList.remove('drag-over');
  const file = e.dataTransfer.files[0];
  if (file) handleFile(file);
});
dropZone.addEventListener('click', (e) => {
  if (e.target.tagName !== 'LABEL') fileInput.click();
});
dropZone.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' || e.key === ' ') fileInput.click();
});
fileInput.addEventListener('change', () => {
  if (fileInput.files[0]) handleFile(fileInput.files[0]);
});

function handleFile(file) {
  const allowed = ['application/pdf', 'text/plain'];
  if (!allowed.includes(file.type) && !file.name.match(/\.(pdf|txt)$/i)) {
    showToast('Only PDF and TXT files are supported.', 'error');
    return;
  }
  selectedFile = file;
  textInput.value = '';
  charCount.textContent = '0 chars';
  fileInfo.textContent  = `📎 ${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
  fileInfo.classList.remove('hidden');
  classifyBtn.disabled = false;
  showToast(`File loaded: ${file.name}`, 'success');
}

/* ═══════════════════════════════════════════════════════
   4. Text area counter + enable button
═══════════════════════════════════════════════════════ */
textInput.addEventListener('input', () => {
  const len = textInput.value.length;
  charCount.textContent = `${len.toLocaleString()} chars`;
  if (len > 0) {
    selectedFile = null;
    fileInfo.classList.add('hidden');
    classifyBtn.disabled = false;
  } else if (!selectedFile) {
    classifyBtn.disabled = true;
  }
});

/* ═══════════════════════════════════════════════════════
   5. Sample document buttons
═══════════════════════════════════════════════════════ */
sampleBtns.forEach(btn => {
  btn.addEventListener('click', async () => {
    const type = btn.dataset.type;
    try {
      const res  = await fetch(`/sample/${type}`);
      const data = await res.json();
      if (data.text) {
        textInput.value = data.text;
        textInput.dispatchEvent(new Event('input'));
        selectedFile = null;
        fileInfo.classList.add('hidden');
        classifyBtn.disabled = false;
        showToast(`Sample "${btn.textContent}" loaded`, 'success');
        textInput.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    } catch (e) {
      showToast('Failed to load sample document', 'error');
    }
  });
});

/* ═══════════════════════════════════════════════════════
   6. Loading animation steps
═══════════════════════════════════════════════════════ */
const STEP_MESSAGES = [
  'Extracting text from document…',
  'Detecting language…',
  'Translating to English…',
  'Running BERT classifier…',
  'Generating LIME explanation…',
];
const STEP_DURATIONS = [600, 800, 700, 1200, 900]; // ms each

function runLoadingAnimation(onComplete) {
  let currentStep   = 0;
  let cumulativeMs  = 0;
  const total = STEP_DURATIONS.reduce((a, b) => a + b, 0);

  function advance() {
    if (currentStep >= loaderSteps.length) {
      if (onComplete) onComplete();
      return;
    }
    // Mark previous done
    if (currentStep > 0) {
      loaderSteps[currentStep - 1].classList.remove('active');
      loaderSteps[currentStep - 1].classList.add('done');
    }
    loaderSteps[currentStep].classList.add('active');
    loaderText.textContent  = STEP_MESSAGES[currentStep];
    cumulativeMs += STEP_DURATIONS[currentStep];
    const pct = Math.round((cumulativeMs / total) * 92); // leave 8% for final
    loaderBarFill.style.width = `${pct}%`;

    currentStep++;
    setTimeout(advance, STEP_DURATIONS[currentStep - 1]);
  }
  advance();
}

function resetLoadingAnimation() {
  loaderSteps.forEach(s => s.classList.remove('active', 'done'));
  loaderBarFill.style.width = '0%';
}

/* ═══════════════════════════════════════════════════════
   7. Classify — main action
═══════════════════════════════════════════════════════ */
classifyBtn.addEventListener('click', classifyDocument);

async function classifyDocument() {
  if (classifyBtn.disabled) return;

  // Show loading
  loadingOverlay.classList.remove('hidden');
  resetLoadingAnimation();
  resultSection.classList.remove('hidden');
  resultCards.classList.add('hidden');
  classifyBtn.disabled = true;

  runLoadingAnimation(() => {
    loaderBarFill.style.width = '100%';
  });

  // Build FormData
  const formData = new FormData();
  if (selectedFile) {
    formData.append('document', selectedFile);
  } else {
    formData.append('text', textInput.value.trim());
  }

  try {
    const res  = await fetch('/classify', { method: 'POST', body: formData });
    const data = await res.json();

    if (data.error) {
      showToast(`Error: ${data.error}`, 'error');
      loadingOverlay.classList.add('hidden');
      classifyBtn.disabled = false;
      return;
    }

    // Allow animation to finish (min 1s display)
    setTimeout(() => {
      loadingOverlay.classList.add('hidden');
      renderResult(data.result);
      lastResult = data.result;
      classifyBtn.disabled = false;
      updateHistory(data.result);
    }, 800);

  } catch (err) {
    loadingOverlay.classList.add('hidden');
    classifyBtn.disabled = false;
    showToast('Network error. Please try again.', 'error');
    console.error(err);
  }
}

/* ═══════════════════════════════════════════════════════
   8. Render result
═══════════════════════════════════════════════════════ */
function renderResult(r) {
  resultCards.classList.remove('hidden');
  resultSection.scrollIntoView({ behavior: 'smooth', block: 'start' });

  const color = CATEGORY_COLORS[r.label] || '#6699ff';

  // ── Verdict ──
  document.getElementById('verdictLabel').textContent  = r.label;
  document.getElementById('verdictLabel').style.color  = color;
  document.getElementById('verdictConf').textContent   = `${r.confidence}%`;
  document.getElementById('verdictConf').style.color   = color;
  document.getElementById('verdictCard').style.borderColor = color + '55';

  const translatedNote = r.was_translated
    ? `Translated from ${r.lang_name}` : `Language: ${r.lang_name}`;
  document.getElementById('verdictMeta').textContent = `${r.file_name} · ${translatedNote} · ${r.timestamp}`;
  const summaryEl =
    document.getElementById(
        'classificationPlainSummary'
    );

if (summaryEl) {
    summaryEl.textContent =
        r.plain_summary || '';
}

  // ── Score bars ──
  const scoresEl = document.getElementById('scoresContainer');
  scoresEl.innerHTML = '';
  const sorted = Object.entries(r.all_scores).sort((a, b) => b[1] - a[1]);
  sorted.forEach(([label, pct]) => {
    const col = CATEGORY_COLORS[label] || '#6699ff';
    const row = document.createElement('div');
    row.className = 'score-row';
    row.innerHTML = `
      <span class="score-name">${label}</span>
      <div class="score-bar-bg">
        <div class="score-bar-fill" style="background: ${col}; width: 0%;"
             data-target="${pct}"></div>
      </div>
      <span class="score-pct">${pct}%</span>
    `;
    scoresEl.appendChild(row);
  });
  // Animate bars after DOM paint
  requestAnimationFrame(() => requestAnimationFrame(() => {
    scoresEl.querySelectorAll('.score-bar-fill').forEach(el => {
      el.style.width = el.dataset.target + '%';
    });
  }));

  // ── Highlighted text ──
  document.getElementById('highlightedText').innerHTML = r.highlighted_html || '<p class="doc-text">No text available.</p>';

  // ── LIME chart ──
  const chartEl = document.getElementById('explanationChart');
  chartEl.innerHTML = '';
  if (r.top_words && r.top_words.length > 0) {
    const maxAbs = Math.max(...r.top_words.map(([, s]) => Math.abs(s)));
    r.top_words.slice(0, 12).forEach(([word, score], idx) => {
      const isPos = score >= 0;
      const pct   = Math.round((Math.abs(score) / (maxAbs || 1)) * 100);
      const delay = (idx * 60) + 'ms';
      const row   = document.createElement('div');
      row.className = 'explain-row';
      row.innerHTML = `
        <span class="explain-word ${isPos ? 'pos' : 'neg'}">${escapeHtml(word)}</span>
        <div class="explain-bar-bg">
          <div class="explain-bar-fill ${isPos ? 'pos' : 'neg'}" style="--delay:${delay}; width:0%"
               data-target="${pct}"></div>
        </div>
        <span class="explain-score ${isPos ? 'pos' : 'neg'}">${score >= 0 ? '+' : ''}${score.toFixed(3)}</span>
      `;
      chartEl.appendChild(row);
    });
    // Animate
    requestAnimationFrame(() => requestAnimationFrame(() => {
      chartEl.querySelectorAll('.explain-bar-fill').forEach(el => {
        el.style.width = el.dataset.target + '%';
      });
    }));
  } else {
    chartEl.innerHTML = '<p style="color:var(--text-3);font-size:0.85rem;">No explanation data available.</p>';
  }

  // ── Language info ──
  document.getElementById('langInfo').innerHTML = `
    <div class="lang-stat">
      <div class="lang-stat-label">Detected Language</div>
      <div class="lang-stat-value">${r.lang_name}</div>
    </div>
    <div class="lang-stat">
      <div class="lang-stat-label">Lang Confidence</div>
      <div class="lang-stat-value">${r.lang_confidence}%</div>
    </div>
    <div class="lang-stat">
      <div class="lang-stat-label">Translation</div>
      <div class="lang-stat-value">${r.was_translated ? '✅ Applied' : '⊘ Not needed'}</div>
    </div>
    <div class="lang-stat">
      <div class="lang-stat-label">Result ID</div>
      <div class="lang-stat-value" style="font-family:'JetBrains Mono',monospace;font-size:0.85rem">#${r.id}</div>
    </div>
  `;
}

/* ═══════════════════════════════════════════════════════
   9. Download PDF report
═══════════════════════════════════════════════════════ */
downloadReportBtn && downloadReportBtn.addEventListener('click', async () => {
  if (!lastResult) return;
  downloadReportBtn.disabled = true;
  downloadReportBtn.textContent = '⏳ Generating…';
  try {
    const res = await fetch(`/download_report/${lastResult.id}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(lastResult),
    });
    if (!res.ok) throw new Error('Report generation failed');
    const blob = await res.blob();
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement('a');
    a.href     = url;
    a.download = `LexAI_Report_${lastResult.id}.pdf`;
    a.click();
    URL.revokeObjectURL(url);
    showToast('Report downloaded!', 'success');
  } catch (e) {
    showToast('Report download failed.', 'error');
  } finally {
    downloadReportBtn.disabled  = false;
    downloadReportBtn.textContent = '📥 Download PDF Report';
  }
});

/* ═══════════════════════════════════════════════════════
   10. Classify another
═══════════════════════════════════════════════════════ */
classifyAnotherBtn && classifyAnotherBtn.addEventListener('click', () => {
  resultCards.classList.add('hidden');
  resultSection.classList.add('hidden');
  selectedFile = null;
  fileInfo.classList.add('hidden');
  fileInput.value    = '';
  textInput.value    = '';
  charCount.textContent = '0 chars';
  classifyBtn.disabled = true;
  lastResult = null;
  document.getElementById('upload-section').scrollIntoView({ behavior: 'smooth' });
});

/* ═══════════════════════════════════════════════════════
   11. Clear history
═══════════════════════════════════════════════════════ */
clearHistoryBtn && clearHistoryBtn.addEventListener('click', async () => {
  try {
    await fetch('/history/clear', { method: 'POST' });
    const histList = document.getElementById('historyList');
    histList.innerHTML = '<p class="empty-history">No predictions yet</p>';
    clearHistoryBtn.remove();
    showToast('History cleared', 'success');
  } catch (e) {
    showToast('Could not clear history', 'error');
  }
});

/* ═══════════════════════════════════════════════════════
   12. Live history update (without reload)
═══════════════════════════════════════════════════════ */
function updateHistory(r) {
  const histList = document.getElementById('historyList');
  const empty    = histList.querySelector('.empty-history');
  if (empty) empty.remove();

  const slug  = r.label.toLowerCase().replace(' ', '-');
  const entry = document.createElement('div');
  entry.className      = 'history-entry';
  entry.dataset.label  = r.label;
  entry.innerHTML = `
    <span class="hist-label hist-${slug}">${r.label}</span>
    <span class="hist-file">${r.file_name.length > 22 ? r.file_name.slice(0,22)+'…' : r.file_name}</span>
    <span class="hist-conf">${r.confidence}%</span>
    <span class="hist-time">${r.timestamp}</span>
  `;
  histList.insertBefore(entry, histList.firstChild);

  // Cap at 20
  const entries = histList.querySelectorAll('.history-entry');
  if (entries.length > 20) entries[entries.length - 1].remove();
}

/* ═══════════════════════════════════════════════════════
   Utility
═══════════════════════════════════════════════════════ */
function escapeHtml(str) {
  return str.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

/* ═══════════════════════════════════════════════════════
   Smooth scroll for nav links
═══════════════════════════════════════════════════════ */
document.querySelectorAll('a[href^="#"]').forEach(a => {
  a.addEventListener('click', e => {
    e.preventDefault();
    const target = document.querySelector(a.getAttribute('href'));
    if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
});

/* ═══════════════════════════════════════════════════════
   Keyboard shortcut: Ctrl+Enter to classify
═══════════════════════════════════════════════════════ */
document.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
    if (!classifyBtn.disabled) classifyDocument();
  }
});

/* ═══════════════════════════════════════════════════════
   Global Text Selection Translator
═══════════════════════════════════════════════════════ */

document.addEventListener('mouseup', () => {
    console.log('MOUSE UP FIRED');
});

console.log("TRANSLATOR FEATURE LOADED");

let selectedTextForTranslation = '';

document.addEventListener('DOMContentLoaded', () => {

  // Create popup dynamically
  const popup = document.createElement('div');
  popup.id = 'translatePopup';
  popup.innerHTML = `
    <div style="display:flex;gap:8px;align-items:center;">
      <select id="translateLanguage">
        <option value="hi">Hindi</option>
        <option value="kn">Kannada</option>
        <option value="ta">Tamil</option>
        <option value="te">Telugu</option>
        <option value="ml">Malayalam</option>
        <option value="mr">Marathi</option>
        <option value="bn">Bengali</option>
        <option value="gu">Gujarati</option>
        <option value="en">English</option>
      </select>

      <button id="translateSelectedBtn">
        🌐 Translate
      </button>
    </div>
  `;

  document.body.appendChild(popup);

  // Result box
  const resultBox = document.createElement('div');
  resultBox.id = 'translationResult';
  document.body.appendChild(resultBox);

  // Show popup on text selection
  document.addEventListener('mouseup', () => {

    selectedTextForTranslation =
        window.getSelection().toString().trim();

    if (!selectedTextForTranslation) {
        popup.style.display = 'none';
        return;
    }

    const selection = window.getSelection();

    if (!selection.rangeCount) return;

    const range = selection.getRangeAt(0);
    const rect = range.getBoundingClientRect();
    
    resultBox.style.display = 'block';

const closeTranslation = (event) => {

    if (
        !resultBox.contains(event.target) &&
        !popup.contains(event.target)
    ) {

        resultBox.style.display = 'none';
        popup.style.display = 'none';

        document.removeEventListener(
            'click',
            closeTranslation,
            true
        );
    }
};

setTimeout(() => {
    document.addEventListener(
        'click',
        closeTranslation,
        true
    );
}, 100);
resultBox.style.display = 'none';
resultBox.innerHTML = '';
    popup.style.display = 'block';

    popup.style.left =
        `${window.scrollX + rect.left}px`;

    popup.style.top =
        `${window.scrollY + rect.top - 60}px`;

});

  // Translate click
  popup.addEventListener('click', async (e) => {

    if (e.target.id !== 'translateSelectedBtn') return;

    const lang =
      document.getElementById('translateLanguage').value;

    try {

      const response = await fetch('/translate-selection', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          text: selectedTextForTranslation,
          target: lang
        })
      });

      const data = await response.json();

      resultBox.innerHTML = `
        <div style="font-weight:600;margin-bottom:6px;">
          Translation
        </div>
        <div>${data.translated}</div>
      `;

      resultBox.style.display = 'block';
      resultBox.style.left = popup.style.left;
      resultBox.style.top =
        `${parseInt(popup.style.top) + 55}px`;

      popup.style.display = 'none';

    } catch (err) {

      console.error(err);

      resultBox.innerHTML =
        'Translation failed';

      resultBox.style.display = 'block';
    }
  });

  // Hide popup when clicking elsewhere
  document.addEventListener('mousedown', (e) => {

    if (
      !popup.contains(e.target) &&
      !resultBox.contains(e.target)
    ) {

      setTimeout(() => {

        if (
          !window.getSelection()
            .toString()
            .trim()
        ) {
          popup.style.display = 'none';
        }

      }, 100);
    }
  });

});