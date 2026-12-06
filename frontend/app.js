/**
 * app.js – College Admission RAG Chatbot frontend logic
 * Communicates with FastAPI backend at /api/chat
 */

const API_BASE = '/api';

// ── State ─────────────────────────────────────────────────────────────────
const state = {
  history: [],         // [{role, content}, ...]
  isLoading: false,
  lastSources: [],
};

// ── DOM refs ──────────────────────────────────────────────────────────────
const messagesArea    = document.getElementById('messagesArea');
const userInput       = document.getElementById('userInput');
const sendBtn         = document.getElementById('sendBtn');
const typingIndicator = document.getElementById('typingIndicator');
const welcomeCard     = document.getElementById('welcomeCard');
const charCount       = document.getElementById('charCount');
const statusDot       = document.querySelector('.status-indicator .dot');
const statusText      = document.getElementById('statusText');
const sidebar         = document.getElementById('sidebar');
const sidebarToggle   = document.getElementById('sidebarToggle');
const sidebarOpenBtn  = document.getElementById('sidebarOpenBtn');
const newChatBtn      = document.getElementById('newChatBtn');
const modalOverlay    = document.getElementById('modalOverlay');
const modalBody       = document.getElementById('modalBody');
const modalClose      = document.getElementById('modalClose');

// ── Sidebar ───────────────────────────────────────────────────────────────
sidebarToggle.addEventListener('click', () => {
  if (window.innerWidth <= 700) {
    sidebar.classList.remove('mobile-open');
  } else {
    sidebar.classList.toggle('collapsed');
  }
});

sidebarOpenBtn.addEventListener('click', () => {
  sidebar.classList.add('mobile-open');
});

// Close sidebar on mobile overlay click
document.addEventListener('click', (e) => {
  if (window.innerWidth <= 700 &&
      sidebar.classList.contains('mobile-open') &&
      !sidebar.contains(e.target) &&
      e.target !== sidebarOpenBtn) {
    sidebar.classList.remove('mobile-open');
  }
});

// ── New chat ──────────────────────────────────────────────────────────────
newChatBtn.addEventListener('click', () => {
  state.history = [];
  state.lastSources = [];
  // Clear messages, re-show welcome card
  messagesArea.innerHTML = '';
  const card = createWelcomeCard();
  messagesArea.appendChild(card);
  userInput.value = '';
  updateSendBtn();
  if (window.innerWidth <= 700) sidebar.classList.remove('mobile-open');
});

// ── Quick topic buttons ───────────────────────────────────────────────────
document.querySelectorAll('.topic-btn, .chip').forEach(btn => {
  btn.addEventListener('click', () => {
    const q = btn.dataset.q;
    if (q) submitQuestion(q);
    if (window.innerWidth <= 700) sidebar.classList.remove('mobile-open');
  });
});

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
  hideWelcomeCard();
  appendMessage('user', question);
  state.history.push({ role: 'user', content: question });

  setLoading(true);

  try {
    const response = await fetch(`${API_BASE}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        question,
        history: state.history.slice(-12),   // last 6 turns
      }),
    });

    if (!response.ok) {
      const err = await response.json().catch(() => ({}));
      throw new Error(err.detail || `HTTP ${response.status}`);
    }

    const data = await response.json();
    const answer = data.answer || 'Sorry, I could not generate an answer.';
    const sources = data.sources || [];

    appendMessage('bot', answer, sources);
    state.history.push({ role: 'assistant', content: answer });
    state.lastSources = sources;
    setStatus('online');

  } catch (err) {
    console.error('Chat error:', err);
    appendMessage('error', `⚠️ Error: ${err.message}`);
    setStatus('error');
    // Auto-recover status after 3s
    setTimeout(() => setStatus('online'), 3000);
  } finally {
    setLoading(false);
  }
}

// ── Message rendering ─────────────────────────────────────────────────────
function appendMessage(role, text, sources = []) {
  const row = document.createElement('div');
  row.className = `message-row ${role === 'user' ? 'user-row' : 'bot-row'}`;

  const avatar = document.createElement('div');
  avatar.className = `avatar ${role === 'user' ? 'user' : 'bot'}`;
  avatar.textContent = role === 'user' ? '👤' : '🤖';

  const bubble = document.createElement('div');
  bubble.className = `bubble ${role === 'error' ? 'error' : role === 'user' ? 'user' : 'bot'}`;
  bubble.innerHTML = formatText(text);

  // Source tags
  if (role === 'bot' && sources.length > 0) {
    const footer = document.createElement('div');
    footer.className = 'sources-footer';

    const label = document.createElement('span');
    label.textContent = 'Sources:';
    footer.appendChild(label);

    // Deduplicate by source name
    const seen = new Set();
    sources.forEach(s => {
      if (seen.has(s.source)) return;
      seen.add(s.source);
      const tag = document.createElement('button');
      tag.className = 'src-tag';
      tag.textContent = s.source;
      tag.title = `${s.source} – page ${s.page}`;
      tag.addEventListener('click', () => openSourceModal(sources));
      footer.appendChild(tag);
    });

    const detailBtn = document.createElement('button');
    detailBtn.className = 'sources-btn';
    detailBtn.textContent = 'View all →';
    detailBtn.addEventListener('click', () => openSourceModal(sources));
    footer.appendChild(detailBtn);

    bubble.appendChild(footer);
  }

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

function formatText(text) {
  // Convert markdown-ish formatting to HTML
  return text
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.*?)\*/g, '<em>$1</em>')
    .replace(/`(.*?)`/g, '<code>$1</code>')
    .replace(/^#{1,3}\s+(.+)$/gm, '<strong>$1</strong>')
    .replace(/^\s*[-•]\s+(.+)$/gm, '<li>$1</li>')
    .replace(/(<li>.*<\/li>)+/gs, m => `<ul>${m}</ul>`)
    .replace(/\n{2,}/g, '</p><p>')
    .replace(/\n/g, '<br>')
    .replace(/^(.+)$/, '<p>$1</p>');
}

// ── Loading state ─────────────────────────────────────────────────────────
function setLoading(val) {
  state.isLoading = val;
  typingIndicator.classList.toggle('hidden', !val);
  sendBtn.disabled = val;
  if (val) scrollToBottom();
}

function setStatus(s) {
  statusDot.className = `dot ${s}`;
  statusText.textContent = s === 'online' ? 'Online' : s === 'busy' ? 'Thinking…' : 'Error';
  if (s === 'busy') statusDot.className = 'dot busy';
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
       and general FAQs — all from official college documents.</p>
    <div class="suggestion-chips">
      <button class="chip" data-q="How do I apply for admission?">How do I apply?</button>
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

// ── Source modal ──────────────────────────────────────────────────────────
const SOURCE_ICONS = {
  admission:   '📋',
  fees:        '💰',
  scholarship: '🎓',
  hostel:      '🏠',
  faq:         '❓',
};

function openSourceModal(sources) {
  modalBody.innerHTML = '';

  if (!sources || sources.length === 0) {
    modalBody.innerHTML = '<p style="color:var(--muted)">No source information available.</p>';
  } else {
    sources.forEach(s => {
      const item = document.createElement('div');
      item.className = 'source-item';
      item.innerHTML = `
        <div class="source-icon">${SOURCE_ICONS[s.source] || '📄'}</div>
        <div class="source-meta">
          <strong>${s.source}</strong>
          <span>Page ${s.page}</span>
        </div>
      `;
      modalBody.appendChild(item);
    });
  }

  modalOverlay.classList.remove('hidden');
}

modalClose.addEventListener('click', () => modalOverlay.classList.add('hidden'));
modalOverlay.addEventListener('click', (e) => {
  if (e.target === modalOverlay) modalOverlay.classList.add('hidden');
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') modalOverlay.classList.add('hidden');
});

// ── Health check on load ──────────────────────────────────────────────────
(async function checkHealth() {
  try {
    const res = await fetch(`${API_BASE}/health`);
    if (res.ok) {
      const data = await res.json();
      const modelLabel = document.getElementById('modelLabel');
      if (modelLabel && data.model) {
        // Show short model name
        const short = data.model.replace('ibm/', '').replace('-v2', '');
        modelLabel.textContent = short;
      }
      setStatus('online');
    } else {
      setStatus('error');
    }
  } catch {
    setStatus('error');
  }
})();
