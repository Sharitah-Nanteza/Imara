const $ = selector => document.querySelector(selector);
const guestForm = $('#guest-form');
const language = $('#language');
const checkIn = $('#check-in');
const checkOut = $('#check-out');
const occasion = $('#occasion-type');
const occasionDate = $('#occasion-date');
const dateFeedback = $('#date-feedback');
const today = new Date();
const pad = value => String(value).padStart(2, '0');
const todayString = `${today.getFullYear()}-${pad(today.getMonth() + 1)}-${pad(today.getDate())}`;
checkIn.min = checkOut.min = occasionDate.min = todayString;
const destinationLanguages = {
  kenya: { label: 'Swahili', voice: 'sw-KE', phrases: [['Hello', 'Habari'], ['Good morning', 'Habari za asubuhi'], ['Please', 'Tafadhali'], ['Thank you', 'Asante'], ['Where is the bathroom?', 'Choo kiko wapi?'], ['I need help', 'Nahitaji msaada']] },
  tanzania: { label: 'Swahili', voice: 'sw-TZ', phrases: [['Hello', 'Habari'], ['Good morning', 'Habari za asubuhi'], ['Please', 'Tafadhali'], ['Thank you', 'Asante'], ['Where is the bathroom?', 'Choo kiko wapi?'], ['I need help', 'Nahitaji msaada']] },
  france: { label: 'French', voice: 'fr-FR', phrases: [['Hello', 'Bonjour'], ['Good morning', 'Bonjour'], ['Please', "S’il vous plaît"], ['Thank you', 'Merci'], ['Where is the bathroom?', 'Où sont les toilettes ?'], ['I need help', "J’ai besoin d’aide"]] },
  spain: { label: 'Spanish', voice: 'es-ES', phrases: [['Hello', 'Hola'], ['Good morning', 'Buenos días'], ['Please', 'Por favor'], ['Thank you', 'Gracias'], ['Where is the bathroom?', '¿Dónde está el baño?'], ['I need help', 'Necesito ayuda']] },
  germany: { label: 'German', voice: 'de-DE', phrases: [['Hello', 'Hallo'], ['Good morning', 'Guten Morgen'], ['Please', 'Bitte'], ['Thank you', 'Danke'], ['Where is the bathroom?', 'Wo ist die Toilette?'], ['I need help', 'Ich brauche Hilfe']] },
  italy: { label: 'Italian', voice: 'it-IT', phrases: [['Hello', 'Ciao'], ['Good morning', 'Buongiorno'], ['Please', 'Per favore'], ['Thank you', 'Grazie'], ['Where is the bathroom?', 'Dov’è il bagno?'], ['I need help', 'Ho bisogno di aiuto']] }
};

function speak(text, voice) {
  if (!('speechSynthesis' in window)) {
    $('#speech-note').textContent = 'Audio playback is not available in this browser.';
    return;
  }
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = voice;
  window.speechSynthesis.speak(utterance);
}

function renderPhrases() {
  const destination = destinationLanguages[$('#destination-country').value];
  const list = $('#phrase-list');
  list.replaceChildren();
  destination.phrases.forEach(([english, translated]) => {
    const item = document.createElement('div');
    item.className = 'phrase-item';
    const words = document.createElement('div');
    const source = document.createElement('span');
    source.className = 'phrase-english';
    source.textContent = english;
    const local = document.createElement('span');
    local.className = 'phrase-local';
    local.lang = destination.voice;
    local.textContent = translated;
    words.append(source, local);
    const audio = document.createElement('button');
    audio.className = 'audio-button';
    audio.type = 'button';
    audio.setAttribute('aria-label', `Hear ${translated} in ${destination.label}`);
    audio.title = `Hear in ${destination.label}`;
    audio.textContent = '▶';
    audio.addEventListener('click', () => speak(translated, destination.voice));
    item.append(words, audio);
    list.append(item);
  });
}

$('#destination-country').addEventListener('change', () => {
  renderPhrases();
  $('#translation-result').classList.remove('error');
  $('#translation-result').replaceChildren(document.createTextNode('Translation will appear here.'));
});
$('#translate-button').addEventListener('click', async () => {
  const destination = destinationLanguages[$('#destination-country').value];
  const query = $('#translation-input').value.trim().toLocaleLowerCase();
  const direction = $('#translation-direction').value;
  if (!query) return;
  let found;
  if (direction === 'to-local') {
    found = destination.phrases.find(([english]) => english.toLocaleLowerCase() === query);
    if (found) showTranslation(found[1], destination.voice);
  } else {
    found = destination.phrases.find(([, local]) => local.toLocaleLowerCase() === query);
    if (found) showTranslation(found[0], 'en-US');
  }
  if (!found) {
    const result = $('#translation-result');
    if (destination.label === 'Swahili') {
      result.classList.remove('error');
      result.textContent = 'Translating…';
      try {
        const response = await api('/api/translate', { method: 'POST', body: JSON.stringify({ text: $('#translation-input').value.trim(), direction }) });
        showTranslation(response.translation, direction === 'to-local' ? destination.voice : 'en-US');
      } catch (error) {
        result.classList.add('error');
        result.textContent = error.message;
      }
    } else {
      result.classList.add('error');
      result.replaceChildren(document.createTextNode('For now, this destination supports the common phrases listed above.'));
    }
  }
});
function showTranslation(text, voice) {
  const result = $('#translation-result');
  result.classList.remove('error');
  result.replaceChildren();
  const output = document.createElement('span');
  output.className = 'translated-text';
  output.textContent = text;
  const audio = document.createElement('button');
  audio.type = 'button';
  audio.setAttribute('aria-label', 'Hear translated phrase');
  audio.title = 'Hear phrase';
  audio.textContent = '▶';
  audio.addEventListener('click', () => speak(text, voice));
  result.append(output, audio);
}
renderPhrases();

async function api(path, options = {}) {
  const response = await fetch(path, { ...options, headers: { 'Content-Type': 'application/json', ...options.headers } });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || 'Could not complete that request.');
  return body;
}
function formatDate(value) {
  if (!value) return '—';
  return new Date(`${value}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}
function showToast(message) {
  const toast = $('#toast');
  toast.textContent = `✓  ${message}`;
  toast.classList.add('show');
  clearTimeout(window.imaraToastTimer);
  window.imaraToastTimer = setTimeout(() => toast.classList.remove('show'), 3200);
}
function showError(error) { showToast(error.message); }

function switchRole(role) {
  const guest = role === 'guest';
  $('#guest-view').hidden = !guest;
  $('#company-view').hidden = guest;
  $('#guest-tab').classList.toggle('active', guest);
  $('#company-tab').classList.toggle('active', !guest);
  $('#guest-tab').setAttribute('aria-selected', String(guest));
  $('#company-tab').setAttribute('aria-selected', String(!guest));
  if (!guest) renderCompany();
}
$('#guest-tab').addEventListener('click', () => switchRole('guest'));
$('#company-tab').addEventListener('click', () => switchRole('company'));

language.addEventListener('change', () => {
  $('#language-preview').textContent = language.value || 'your home language';
});
checkIn.addEventListener('change', () => {
  checkOut.min = checkIn.value || todayString;
  occasionDate.min = checkIn.value || todayString;
  if (checkOut.value && checkOut.value <= checkIn.value) checkOut.value = '';
  updateDateFeedback();
});
checkOut.addEventListener('change', updateDateFeedback);
occasionDate.addEventListener('change', updateDateFeedback);
function updateDateFeedback() {
  dateFeedback.textContent = '';
  if (!occasionDate.value) return;
  if (checkIn.value && occasionDate.value < checkIn.value) dateFeedback.textContent = 'Choose a date during your stay.';
  else if (checkOut.value && occasionDate.value >= checkOut.value) dateFeedback.textContent = 'Choose a date before check-out.';
}

function populateForm(p) {
  if (!p) return;
  $('#guest-name').value = p.name || '';
  language.value = p.language || '';
  checkIn.value = p.checkIn || '';
  checkOut.value = p.checkOut || '';
  $('#diet').value = p.dietaryPreference || '';
  $('#pace').value = p.walkingPace || 'Easygoing';
  occasion.value = p.occasion || '';
  occasionDate.value = p.occasionDate || '';
  $('#guest-note').value = p.note || '';
  $('#language-preview').textContent = p.language || 'your home language';
  updateDateFeedback();
}

guestForm.addEventListener('submit', async event => {
  event.preventDefault();
  const date = occasionDate.value;
  if ((date && !occasion.value) || (occasion.value && !date)) {
    const missing = !occasion.value ? occasion : occasionDate;
    missing.setCustomValidity(!occasion.value ? 'Please select the occasion.' : 'Please select the celebration date.');
    missing.reportValidity();
    missing.addEventListener('change', () => missing.setCustomValidity(''), { once: true });
    return;
  }
  if (checkOut.value <= checkIn.value) {
    checkOut.setCustomValidity('Check-out must be after check-in.');
    checkOut.reportValidity();
    checkOut.addEventListener('change', () => checkOut.setCustomValidity(''), { once: true });
    return;
  }
  if (date && (date < checkIn.value || date >= checkOut.value)) {
    occasionDate.setCustomValidity('The celebration date must fall during your stay.');
    occasionDate.reportValidity();
    occasionDate.addEventListener('change', () => occasionDate.setCustomValidity(''), { once: true });
    return;
  }
  const preferences = {
    name: $('#guest-name').value.trim(), language: language.value,
    checkIn: checkIn.value, checkOut: checkOut.value,
    dietaryPreference: $('#diet').value, walkingPace: $('#pace').value,
    occasion: occasion.value, occasionDate: date, note: $('#guest-note').value.trim()
  };
  try {
    await api('/api/booking', { method: 'PUT', body: JSON.stringify(preferences) });
    await renderCompany();
    showToast('Preferences saved. Your host can now see them.');
  } catch (error) { showError(error); }
});

function addMessages(container, messages, currentRole, guestName) {
  container.replaceChildren();
  if (!messages.length) {
    const empty = document.createElement('p');
    empty.className = 'empty-message';
    empty.textContent = currentRole === 'guest' ? 'No messages yet. Your conversation will appear here.' : 'Messages from your guest will appear here.';
    container.append(empty);
    return;
  }
  messages.forEach(message => {
    const bubble = document.createElement('div');
    bubble.className = `chat-message${message.sender === currentRole ? ' mine' : ''}`;
    bubble.append(document.createTextNode(message.message));
    const meta = document.createElement('small');
    const time = new Date(`${message.created_at.replace(' ', 'T')}Z`).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    meta.textContent = `${message.sender === 'guest' ? (guestName || 'Guest') : 'Tour company'} · ${time}`;
    bubble.append(meta);
    container.append(bubble);
  });
  container.scrollTop = container.scrollHeight;
}

async function renderMessages(guestName = '') {
  const { messages } = await api('/api/messages');
  addMessages($('#guest-messages'), messages, 'guest', guestName);
  addMessages($('#operator-messages'), messages, 'company', guestName);
}

async function renderCompany() {
  try {
    const { preferences: p } = await api('/api/booking');
    $('#operator-name').textContent = p?.name || 'Guest details will appear here';
    $('#operator-chat-name').textContent = p?.name || 'your guest';
    $('#operator-stay').textContent = p ? `${formatDate(p.checkIn)} – ${formatDate(p.checkOut)}` : 'Waiting for the guest to save their booking details.';
    $('#operator-status').textContent = p ? 'PREFERENCES RECEIVED' : 'NEW BOOKING';
    $('#operator-language').textContent = p?.language || '—';
    $('#operator-diet').textContent = p?.dietaryPreference || 'No preference';
    $('#operator-pace').textContent = p?.walkingPace || '—';
    $('#operator-note').textContent = p?.note || '—';
    const occasionBox = $('#operator-occasion');
    occasionBox.replaceChildren();
    const symbol = document.createElement('span');
    symbol.className = 'occasion-symbol';
    symbol.textContent = '✳';
    const detail = document.createElement('div');
    if (p?.occasion && p?.occasionDate) {
      const title = document.createElement('b');
      title.textContent = `${p.occasion} · ${formatDate(p.occasionDate)}`;
      const alert = document.createElement('p');
      const alertDate = new Date(`${p.occasionDate}T12:00:00`);
      alertDate.setDate(alertDate.getDate() - 2);
      alert.textContent = `Host reminder: ${formatDate(`${alertDate.getFullYear()}-${pad(alertDate.getMonth()+1)}-${pad(alertDate.getDate())}`)} · Greeting in ${p.language}.`;
      detail.append(title, alert);
    } else {
      const title = document.createElement('b');
      title.textContent = 'No occasion shared yet';
      const info = document.createElement('p');
      info.textContent = 'When a guest shares a special date, it will appear here.';
      detail.append(title, info);
    }
    occasionBox.append(symbol, detail);
    await renderMessages(p?.name || '');
  } catch (error) { showError(error); }
}

async function sendMessage(sender, inputSelector) {
  const input = $(inputSelector);
  const message = input.value.trim();
  if (!message) return;
  try {
    await api('/api/messages', { method: 'POST', body: JSON.stringify({ sender, message }) });
    input.value = '';
    const { preferences } = await api('/api/booking');
    await renderMessages(preferences?.name || '');
  } catch (error) { showError(error); }
}
$('#guest-message-form').addEventListener('submit', event => { event.preventDefault(); sendMessage('guest', '#guest-message'); });
$('#operator-message-form').addEventListener('submit', event => { event.preventDefault(); sendMessage('company', '#operator-message'); });

async function initialize() {
  try {
    const { preferences } = await api('/api/booking');
    populateForm(preferences);
    await renderCompany();
  } catch (error) { showError(error); }
}
initialize();
window.setInterval(() => {
  if (!$('#guest-view').hidden) renderMessages($('#guest-name').value);
  else renderCompany();
}, 5000);
