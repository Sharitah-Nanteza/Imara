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
  uganda_luganda: {
    label: 'Luganda',
    localCode: 'lug',
    voice: 'en-UG',
    phrases: [
      ['Hello', 'Nkulamusizza'],
      ['Good morning', 'Wasuze otya nno'],
      ['Please', 'Mwattu'],
      ['Thank you', 'Webale nnyo'],
      ['Where is the bathroom?', 'Kaabuyonjo eri ludda wa?'],
      ['I need help', 'Nneetaaga obuyambi']
    ]
  },
  uganda_runyankole: {
    label: 'Runyankole',
    localCode: 'nyn',
    voice: 'en-UG',
    phrases: [
      ['Hello', 'Orairegye'],
      ['Good morning', 'Orairegye'],
      ['Please', 'Nyabura'],
      ['Thank you', 'Webare munonga'],
      ['Where is the bathroom?', "Ekiina ky'okwihiramu kiri nkahi?"],
      ['I need help', 'Niinyenda obuyambi']
    ]
  },
  kenya: { label: 'Swahili', localCode: 'swa', voice: 'sw-KE', phrases: [['Hello', 'Habari'], ['Good morning', 'Habari za asubuhi'], ['Please', 'Tafadhali'], ['Thank you', 'Asante'], ['Where is the bathroom?', 'Choo kiko wapi?'], ['I need help', 'Nahitaji msaada']] },
  tanzania: { label: 'Swahili', localCode: 'swa', voice: 'sw-TZ', phrases: [['Hello', 'Habari'], ['Good morning', 'Habari za asubuhi'], ['Please', 'Tafadhali'], ['Thank you', 'Asante'], ['Where is the bathroom?', 'Choo kiko wapi?'], ['I need help', 'Nahitaji msaada']] },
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
    if (destination.localCode) {
      result.classList.remove('error');
      result.textContent = 'Translating…';
      try {
        const response = await api('/api/translate', {
          method: 'POST',
          body: JSON.stringify({
            text: $('#translation-input').value.trim(),
            direction,
            localCode: destination.localCode
          })
        });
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
  window.imaraToastTimer = setTimeout(() => toast.classList.remove('show'), 3400);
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
  $('#booking-ref').value = p.bookingRef || '';
  $('#guest-email').value = p.email || '';
  language.value = p.language || '';
  checkIn.value = p.checkIn || '';
  checkOut.value = p.checkOut || '';
  $('#guest-phone').value = p.phone || '';
  $('#diet').value = p.dietaryPreference || '';
  $('#pace').value = p.walkingPace || 'Easygoing';
  occasion.value = p.occasion || '';
  occasionDate.value = p.occasionDate || '';
  $('#guest-note').value = p.note || '';
  $('#language-preview').textContent = p.language || 'your home language';
  updateDateFeedback();
}

// Company-first Guest Invite Dropdown Form (Email)
$('#invite-form').addEventListener('submit', async event => {
  event.preventDefault();
  const payload = {
    guestName: $('#invite-name').value.trim(),
    guestEmail: $('#invite-email').value.trim(),
    bookingRef: $('#invite-ref').value.trim()
  };
  try {
    const res = await api('/api/invite', { method: 'POST', body: JSON.stringify(payload) });
    populateForm(res.preferences);
    $('#invite-name').value = '';
    $('#invite-email').value = '';
    $('#invite-ref').value = '';
    $('#invite-dropdown').open = false;
    await renderCompany();
    showToast(`Email invite sent to ${res.preferences.email} (Ref: ${res.preferences.bookingRef}).`);
  } catch (error) {
    showError(error);
  }
});

// Compulsory Guest Intro Video Recorder (15-second max + Delete / Retake)
let mediaRecorder = null;
let recordedChunks = [];
let recordedBlob = null;
let previewObjectUrl = null;
let hasSavedServerVideo = false;
let activeStream = null;
let recordStopTimer = null;

function updateVideoGateUI() {
  const hint = $('#video-gate-hint');
  if (hasSavedServerVideo) {
    hint.textContent = '✓ Intro video verified. Your details are only shared with your licensed host.';
  } else {
    hint.textContent = 'Step 01 intro video required before saving.';
  }
}

function stopCameraStream() {
  if (activeStream) {
    activeStream.getTracks().forEach(track => track.stop());
    activeStream = null;
  }
  clearTimeout(recordStopTimer);
}

function resetGuestVideoPlayer() {
  const preview = $('#video-preview');
  stopCameraStream();
  try { preview.pause(); } catch (_) {}
  preview.srcObject = null;
  if (previewObjectUrl) {
    URL.revokeObjectURL(previewObjectUrl);
    previewObjectUrl = null;
  }
  preview.removeAttribute('src');
  preview.load();
  preview.controls = false;
  preview.muted = true;
}

async function syncGuestVideoState() {
  try {
    const { video } = await api('/api/intro-video');
    hasSavedServerVideo = Boolean(video && video.url);
    if (hasSavedServerVideo && !recordedBlob) {
      const preview = $('#video-preview');
      preview.srcObject = null;
      preview.src = video.url;
      preview.muted = false;
      preview.controls = true;
      $('#video-caption').value = video.caption || '';
      $('#delete-video-btn').disabled = false;
      $('#video-status').textContent = '✓ Intro video verified! You can now save your stay preferences (or delete & re-record).';
    }
    updateVideoGateUI();
  } catch (_) {}
}

$('#start-video-btn').addEventListener('click', async () => {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    $('#video-status').textContent = 'Camera recording is not supported in this browser.';
    return;
  }
  try {
    resetGuestVideoPlayer();
    recordedChunks = [];
    recordedBlob = null;
    activeStream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
    const preview = $('#video-preview');
    preview.srcObject = activeStream;
    preview.muted = true;
    preview.controls = false;
    await preview.play();

    mediaRecorder = new MediaRecorder(activeStream);
    mediaRecorder.ondataavailable = e => {
      if (e.data && e.data.size > 0) recordedChunks.push(e.data);
    };
    mediaRecorder.onstop = () => {
      recordedBlob = new Blob(recordedChunks, { type: mediaRecorder.mimeType || 'video/webm' });
      stopCameraStream();
      preview.srcObject = null;
      previewObjectUrl = URL.createObjectURL(recordedBlob);
      preview.src = previewObjectUrl;
      preview.muted = false;
      preview.controls = true;
      $('#start-video-btn').disabled = false;
      $('#stop-video-btn').disabled = true;
      $('#save-video-btn').disabled = false;
      $('#delete-video-btn').disabled = false;
      $('#video-status').textContent = 'Preview ready! Click "Send intro video" to verify your profile, or Delete video to retake.';
    };

    mediaRecorder.start();
    $('#start-video-btn').disabled = true;
    $('#stop-video-btn').disabled = false;
    $('#save-video-btn').disabled = true;
    $('#delete-video-btn').disabled = true;
    $('#video-status').textContent = 'Recording… say hello! (Stops automatically at 15 seconds)';
    recordStopTimer = setTimeout(() => {
      if (mediaRecorder && mediaRecorder.state === 'recording') mediaRecorder.stop();
    }, 15000);
  } catch (err) {
    stopCameraStream();
    $('#video-status').textContent = 'Could not access camera/microphone. Check browser permissions.';
  }
});

$('#stop-video-btn').addEventListener('click', () => {
  if (mediaRecorder && mediaRecorder.state === 'recording') mediaRecorder.stop();
});

$('#save-video-btn').addEventListener('click', async () => {
  if (!recordedBlob) return;
  const formData = new FormData();
  formData.append('video', recordedBlob, 'guest_intro.webm');
  formData.append('caption', $('#video-caption').value.trim());
  try {
    $('#save-video-btn').disabled = true;
    const response = await fetch('/api/intro-video', { method: 'POST', body: formData });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Could not upload intro video.');
    recordedBlob = null;
    hasSavedServerVideo = true;
    updateVideoGateUI();
    $('#delete-video-btn').disabled = false;
    $('#video-status').textContent = '✓ Intro video verified and shared with your host!';
    await renderMessages($('#guest-name').value);
    await renderCompany();
    showToast('Intro video verified! Now save your stay details in Step 02.');
  } catch (error) {
    $('#save-video-btn').disabled = false;
    showError(error);
  }
});

$('#delete-video-btn').addEventListener('click', async () => {
  try {
    if (hasSavedServerVideo) {
      await api('/api/intro-video', { method: 'DELETE' });
    }
  } catch (_) {}
  recordedBlob = null;
  recordedChunks = [];
  hasSavedServerVideo = false;
  updateVideoGateUI();
  resetGuestVideoPlayer();
  $('#video-caption').value = '';
  $('#save-video-btn').disabled = true;
  $('#delete-video-btn').disabled = true;
  $('#start-video-btn').disabled = false;
  $('#video-status').textContent = 'Video deleted. Required: click Start recording to record your hello video.';
  await renderCompany();
  showToast('Intro video deleted.');
});

guestForm.addEventListener('submit', async event => {
  event.preventDefault();
  if (!hasSavedServerVideo) {
    showToast('Please record and send your compulsory 15-second intro video in Step 01 first.');
    $('#intro-video-card').scrollIntoView({ behavior: 'smooth' });
    return;
  }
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
    name: $('#guest-name').value.trim(),
    bookingRef: $('#booking-ref').value.trim(),
    email: $('#guest-email').value.trim(),
    language: language.value,
    checkIn: checkIn.value,
    checkOut: checkOut.value,
    phone: $('#guest-phone').value.trim(),
    dietaryPreference: $('#diet').value,
    walkingPace: $('#pace').value,
    occasion: occasion.value,
    occasionDate: date,
    note: $('#guest-note').value.trim()
  };
  try {
    await api('/api/booking', { method: 'PUT', body: JSON.stringify(preferences) });
    await renderCompany();
    showToast('Verified pass saved & email confirmation sent!');
  } catch (error) { showError(error); }
});

async function submitPulse(status) {
  const note = $('#pulse-note').value.trim();
  try {
    await api('/api/pulse', { method: 'POST', body: JSON.stringify({ status, note }) });
    $('#pulse-note').value = '';
    const { preferences } = await api('/api/booking');
    await renderMessages(preferences?.name || '');
    await renderCompany();
    showToast(status === 'HELP' ? 'Quick help alert sent to your licensed host!' : 'Thank you! Glad your stay is going great.');
  } catch (error) { showError(error); }
}
$('#pulse-great-btn').addEventListener('click', () => submitPulse('GREAT'));
$('#pulse-help-btn').addEventListener('click', () => submitPulse('HELP'));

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
    meta.textContent = `${message.sender === 'guest' ? (guestName || 'Guest') : 'Licensed operator'} · ${time}`;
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
    const { pulse, smsLog } = await api('/api/pulse');
    const { video } = await api('/api/intro-video');
    const hasVideo = Boolean(video && video.url);
    const hasDates = Boolean(p?.checkIn && p?.checkOut);

    $('#operator-name').textContent = p?.name || 'Guest details will appear here';
    $('#operator-chat-name').textContent = p?.name || 'your guest';
    $('#operator-stay').textContent = hasDates
      ? `${formatDate(p.checkIn)} – ${formatDate(p.checkOut)} · Ref: ${p.bookingRef || '—'}`
      : (p?.invitedAt ? `Email invite sent (${p.invitedAt}) · Ref: ${p.bookingRef || '—'} · Waiting for guest video & dates.` : 'Waiting for the guest to complete video verification & booking details.');
    $('#operator-status').textContent = pulse?.status === 'HELP'
      ? 'QUICK HELP ALERT'
      : (hasDates && hasVideo ? '✓ VERIFIED REAL GUEST' : (hasVideo ? 'VIDEO RECEIVED' : (p?.invitedAt ? 'INVITE SENT' : 'UNVERIFIED')));
    $('#operator-ref').textContent = p?.bookingRef || '—';
    $('#operator-email').textContent = p?.email || '—';
    $('#operator-language').textContent = p?.language || '—';
    $('#operator-diet').textContent = p?.dietaryPreference || 'No preference';
    $('#operator-pace').textContent = p?.walkingPace || '—';
    $('#operator-note').textContent = p?.note || '—';
    $('#operator-video-badge').textContent = hasVideo ? 'Video verified ✓' : 'Pending video';

    $('#operator-pulse-summary').textContent = pulse
      ? `Quick comfort check-in: ${pulse.status === 'HELP' ? 'NEEDS QUICK HELP' : 'Loving it'}${pulse.note ? ` ("${pulse.note}")` : ''}`
      : 'Quick comfort check-in: No check-in submitted yet.';

    const videoBox = $('#operator-video-box');
    videoBox.replaceChildren();
    if (hasVideo) {
      const player = document.createElement('video');
      player.src = video.url;
      player.controls = true;
      player.playsInline = true;
      player.style.width = '100%';
      player.style.maxHeight = '280px';
      player.style.borderRadius = '12px';
      player.style.background = '#141a17';
      videoBox.append(player);
      if (video.caption) {
        const cap = document.createElement('p');
        cap.className = 'section-copy';
        cap.style.marginTop = '8px';
        cap.textContent = `"${video.caption}"`;
        videoBox.append(cap);
      }
    } else {
      const emptyVid = document.createElement('p');
      emptyVid.className = 'empty-message';
      emptyVid.textContent = 'Waiting for the guest’s mandatory 15-second hello video.';
      videoBox.append(emptyVid);
    }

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

    const smsContainer = $('#operator-sms-log');
    smsContainer.replaceChildren();
    if (!smsLog || !smsLog.length) {
      const empty = document.createElement('p');
      empty.className = 'empty-message';
      empty.textContent = 'No dispatches yet.';
      smsContainer.append(empty);
    } else {
      smsLog.forEach(item => {
        const line = document.createElement('div');
        line.className = 'chat-message';
        line.textContent = `[${item.channel || 'SMS'} · ${item.status}] ${item.recipient}: ${item.message}`;
        const ts = document.createElement('small');
        ts.textContent = item.timestamp;
        line.append(ts);
        smsContainer.append(line);
      });
    }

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
    await syncGuestVideoState();
    await renderCompany();
  } catch (error) { showError(error); }
}
initialize();
window.setInterval(() => {
  if (!$('#guest-view').hidden) renderMessages($('#guest-name').value);
  else renderCompany();
}, 5000);
