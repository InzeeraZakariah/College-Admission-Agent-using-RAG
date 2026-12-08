/**
 * app.js – College Admission RAG Chatbot frontend logic
 * Talks to the FastAPI backend at /api/chat
 */

// Same-origin when served by FastAPI (port 8000); absolute URL when opened from Live Server etc.
const API_BASE =
  ['localhost', '127.0.0.1'].includes(location.hostname) && location.port !== '8000'
    ? 'http://localhost:8000/api'
    : '/api';

const REQUEST_TIMEOUT_MS = 60000;

// ── State ─────────────────────────────────────────────────────────────────
const state = {
  history: [],         // [{role, content}, ...]
  isLoading: false,
};

// ── DOM refs ──────────────────────────────────────────────────────────────
const messagesArea    = document.getElementById('messagesArea');
const userInput       = document.getElementById('userInput');
const sendBtn         = document.getElementById('sendBtn');
const typingIndicator = document.getElementById('typingIndicator');
const charCount       = document.getElementById('charCount');
const statusDot       = document.getElementById('statusDot');
const statusText      = document.getElementById('statusText');

// ── Textarea behaviour ────────────────────────────────────────────────────
userInput.addEventListener('input', () => {
  autoResizeTextarea();
  updateSendBtn();
  charCount.textContent = userInput.value.length;
});

userInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    if (!sendBtn.disabled) handleSend();
  }
});

sendBtn.addEventListener('click', handleSend);

function autoResizeTextarea() {
  userInput.style.height = 'auto';
  userInput.style.height = Math.min(userInput.scrollHeight, 140) + 'px';
}

function updateSendBtn() {
  sendBtn.disabled = userInput.value.trim().length === 0 || state.isLoading;
}

// ── Send ──────────────────────────────────────────────────────────────────
function handleSend() {
  const text = userInput.value.trim();
  if (!text || state.isLoading) return;
  userInput.value = '';
  autoResizeTextarea();
  charCount.textContent = '0';
  updateSendBtn();
  submitQuestion(text);
}

async function submitQuestion(question) {
  if (state.isLoading) return;

  hideWelcomeCard();
  appendMessage('user', question);

  const payload = { question, history: state.history.slice(-12) };
  state.history.push({ role: 'user', content: question });

  setLoading(true);
  setStatus('busy');

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  try {
    const response = await fetch(`${API_BASE}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });

    if (!response.ok) {
      const err = await response.json().catch(() => ({}));
      const detail = typeof err.detail === 'string' ? err.detail : null;
      throw new Error(detail || `HTTP ${response.status}`);
    }

    const data = await response.json();
    const answer = data.answer || 'Sorry, I could not generate an answer.';

    appendMessage('bot', answer);
    state.history.push({ role: 'assistant', content: answer });
    setStatus('online');

  } catch (err) {
    console.error('Chat error:', err);
    state.history.pop();
    const msg = err.name === 'AbortError'
      ? 'The request timed out. Please try again.'
      : err.message;
    appendMessage('error', `⚠️ Error: ${msg}`);
    setStatus('error');
  } finally {
    clearTimeout(timer);
    setLoading(false);
  }
}

// ── Message rendering ─────────────────────────────────────────────────────
function appendMessage(role, text) {
  const row = document.createElement('div');
  row.className = `message-row ${role === 'user' ? 'user-row' : 'bot-row'}`;

  const avatar = document.createElement('div');
  avatar.className = `avatar ${role === 'user' ? 'user' : 'bot'}`;
  avatar.textContent = role === 'user' ? '👤' : '🤖';

  const bubble = document.createElement('div');
  bubble.className = `bubble ${role === 'error' ? 'error' : role === 'user' ? 'user' : 'bot'}`;
  bubble.innerHTML = formatText(text);

  if (role === 'user') {
    row.appendChild(bubble);
    row.appendChild(avatar);
  } else {
    row.appendChild(avatar);
    row.appendChild(bubble);
  }

  messagesArea.appendChild(row);
  scrollToBottom();
}

// Small, safe markdown subset: headings, bullet/numbered lists, **bold**, *italic*, `code`.
function escapeHtml(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function inlineFormat(s) {
  return s
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(?=\S)([^*\n]*?\S)\*/g, '<em>$1</em>');
}

function formatText(text) {
  const lines = escapeHtml(String(text)).split('\n');
  let html = '';
  let list = null;
  let para = [];

  const flushPara = () => {
    if (para.length) { html += `<p>${para.join('<br>')}</p>`; para = []; }
  };
  const closeList = () => {
    if (list) { html += `</${list}>`; list = null; }
  };
  const openList = (type) => {
    if (list !== type) { closeList(); html += `<${type}>`; list = type; }
  };

  for (const raw of lines) {
    const line = raw.trim();
    let m;
    if (!line) { flushPara(); closeList(); continue; }

    if ((m = line.match(/^#{1,3}\s+(.+)$/))) {
      flushPara(); closeList();
      html += `<p><strong>${inlineFormat(m[1])}</strong></p>`;
    } else if ((m = line.match(/^[-•*]\s+(.+)$/))) {
      flushPara(); openList('ul');
      html += `<li>${inlineFormat(m[1])}</li>`;
    } else if ((m = line.match(/^\d+[.)]\s+(.+)$/))) {
      flushPara(); openList('ol');
      html += `<li>${inlineFormat(m[1])}</li>`;
    } else {
      closeList();
      para.push(inlineFormat(line));
    }
  }
  flushPara(); closeList();
  return html;
}

// ── Loading / status ──────────────────────────────────────────────────────
function setLoading(val) {
  state.isLoading = val;
  typingIndicator.classList.toggle('hidden', !val);
  updateSendBtn();
  if (val) scrollToBottom();
}

function setStatus(s) {
  statusDot.className = `dot ${s}`;
  statusText.textContent = s === 'online' ? 'Online' : s === 'busy' ? 'Thinking…' : 'Error';
}

function scrollToBottom() {
  requestAnimationFrame(() => {
    messagesArea.scrollTop = messagesArea.scrollHeight;
  });
}

function hideWelcomeCard() {
  const card = document.getElementById('welcomeCard');
  if (card) card.remove();
}

function createWelcomeCard() {
  const div = document.createElement('div');
  div.id = 'welcomeCard';
  div.className = 'welcome-card';
  div.innerHTML = `
    <div class="welcome-icon">🎓</div>
    <h2>Welcome to College Admission Assistant</h2>
    <p>I can answer questions about admissions, tuition fees, scholarships, hostel accommodation,
       courses and general FAQs — all from official college documents.</p>
    <div class="suggestion-chips">
      <button class="chip" data-q="How do I apply for admission?">How do I apply?</button>
      <button class="chip" data-q="What courses and programmes are available?">Courses offered</button>
      <button class="chip" data-q="What is the total fee structure?">Fee structure</button>
      <button class="chip" data-q="Are there merit scholarships?">Scholarships</button>
      <button class="chip" data-q="What hostel facilities are available?">Hostel info</button>
    </div>
  `;
  div.querySelectorAll('.chip').forEach(btn => {
    btn.addEventListener('click', () => submitQuestion(btn.dataset.q));
  });
  return div;
}

// Wire up welcome-card chips already in the HTML
document.querySelectorAll('.chip').forEach(btn => {
  btn.addEventListener('click', () => {
    const q = btn.dataset.q;
    if (q) submitQuestion(q);
  });
});

// ── Health check on load ──────────────────────────────────────────────────
(async function checkHealth() {
  try {
    const res = await fetch(`${API_BASE}/health`);
    if (res.ok) {
      const data = await res.json();
      const modelLabel = document.getElementById('modelLabel');
      if (modelLabel && data.model) {
        modelLabel.textContent = data.model.replace('ibm/', '');
      }
      setStatus('online');
    } else {
      setStatus('error');
    }
  } catch {
    setStatus('error');
  }
})();
