const STORAGE = {
  apiKey: "jarvis_mobile_api_key",
  name: "jarvis_mobile_name",
  model: "jarvis_mobile_model",
  theme: "jarvis_mobile_theme",
  messages: "jarvis_mobile_messages",
  memory: "jarvis_mobile_memory",
  speak: "jarvis_mobile_speak",
  autoMemory: "jarvis_mobile_auto_memory",
};

const state = {
  apiKey: localStorage.getItem(STORAGE.apiKey) || "",
  name: (localStorage.getItem(STORAGE.name) || "ULTRON Mobile").replace(/^(?:FRIDAY|F\.R\.I\.D\.A\.Y|JARVIS|J\.A\.R\.V\.I\.S)( Mobile)?$/i, "ULTRON$1"),
  model: localStorage.getItem(STORAGE.model) || "gemini-2.5-flash",
  theme: localStorage.getItem(STORAGE.theme) || "hud",
  speakReplies: loadBool(STORAGE.speak, true),
  autoMemory: loadBool(STORAGE.autoMemory, true),
  messages: loadJson(STORAGE.messages, []),
  memory: loadJson(STORAGE.memory, {}),
  attachment: null,
  recognition: null,
  listening: false,
  installPrompt: null,
};

const els = Object.fromEntries(
  [...document.querySelectorAll("[id]")].map((node) => [node.id, node])
);

boot();

function boot() {
  wireEvents();
  setupSpeechRecognition();
  renderAll();
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("./sw.js").catch(() => {});
  }
  if (state.apiKey) showAssistant();
  else showSetup();
}

function wireEvents() {
  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    state.installPrompt = event;
    els.installButton.hidden = false;
  });

  els.installButton.addEventListener("click", installApp);
  els.saveSetupButton.addEventListener("click", saveSetup);
  els.settingsButton.addEventListener("click", openDrawer);
  els.closeDrawerButton.addEventListener("click", closeDrawer);
  els.saveSettingsButton.addEventListener("click", saveSettings);
  els.sendButton.addEventListener("click", sendPrompt);
  els.voiceButton.addEventListener("click", toggleVoice);
  els.stopSpeechButton.addEventListener("click", stopSpeech);
  els.fileInput.addEventListener("change", loadAttachment);
  els.clearAttachmentButton.addEventListener("click", clearAttachment);
  els.exportChatButton.addEventListener("click", exportChat);
  els.clearChatButton.addEventListener("click", clearChat);
  els.addMemoryButton.addEventListener("click", addMemory);
  els.themeSelect.addEventListener("change", () => applyTheme(els.themeSelect.value));
  els.settingsThemeSelect.addEventListener("change", () => applyTheme(els.settingsThemeSelect.value));

  els.promptInput.addEventListener("input", autoSizePrompt);
  els.promptInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendPrompt();
    }
  });

  document.querySelectorAll("[data-prompt]").forEach((button) => {
    button.addEventListener("click", () => {
      els.promptInput.value = button.dataset.prompt || "";
      autoSizePrompt();
      els.promptInput.focus();
    });
  });

  els.drawer.addEventListener("click", (event) => {
    if (event.target === els.drawer) closeDrawer();
  });
}

async function installApp() {
  if (!state.installPrompt) return;
  state.installPrompt.prompt();
  await state.installPrompt.userChoice;
  state.installPrompt = null;
  els.installButton.hidden = true;
}

function saveSetup() {
  state.apiKey = els.apiKeyInput.value.trim();
  state.name = els.assistantNameInput.value.trim() || "ULTRON Mobile";
  state.model = els.modelSelect.value;
  state.theme = els.themeSelect.value;
  if (!state.apiKey) {
    setStatus("API key required", "bad");
    return;
  }
  persistSettings();
  showAssistant();
  addMessage("assistant", `Online, sir. ${state.name} is ready on this phone.`);
}

function saveSettings() {
  state.apiKey = els.settingsApiKeyInput.value.trim();
  state.name = els.settingsNameInput.value.trim() || "ULTRON Mobile";
  state.model = els.settingsModelSelect.value;
  state.theme = els.settingsThemeSelect.value;
  state.speakReplies = els.speakRepliesToggle.checked;
  state.autoMemory = els.memoryToggle.checked;
  persistSettings();
  closeDrawer();
  renderAll();
  setStatus("Settings saved", "good");
}

function persistSettings() {
  localStorage.setItem(STORAGE.apiKey, state.apiKey);
  localStorage.setItem(STORAGE.name, state.name);
  localStorage.setItem(STORAGE.model, state.model);
  localStorage.setItem(STORAGE.theme, state.theme);
  localStorage.setItem(STORAGE.speak, JSON.stringify(state.speakReplies));
  localStorage.setItem(STORAGE.autoMemory, JSON.stringify(state.autoMemory));
}

function showSetup() {
  els.setupPanel.hidden = false;
  els.composer.hidden = true;
  els.quickActions.hidden = true;
  setStatus("Setup needed", "warn");
}

function showAssistant() {
  els.setupPanel.hidden = true;
  els.composer.hidden = false;
  els.quickActions.hidden = false;
  setStatus("Ready", "good");
}

async function sendPrompt() {
  const text = els.promptInput.value.trim();
  if (!text && !state.attachment) return;
  if (!state.apiKey) {
    showSetup();
    return;
  }

  const userText = text || `Analyze this file: ${state.attachment.name}`;
  els.promptInput.value = "";
  autoSizePrompt();
  addMessage("user", state.attachment ? `${userText}\n[Attached: ${state.attachment.name}]` : userText);
  if (state.autoMemory) rememberFromUserText(userText);

  setStatus("Thinking", "warn");
  els.sendButton.disabled = true;

  try {
    const reply = await callGemini(userText, state.attachment);
    addMessage("assistant", reply);
    if (state.speakReplies) speak(reply);
    clearAttachment();
    setStatus("Ready", "good");
  } catch (error) {
    addMessage("assistant", `I could not complete that: ${error.message}`);
    setStatus("Error", "bad");
  } finally {
    els.sendButton.disabled = false;
  }
}

async function callGemini(userText, attachment) {
  const url = `https://generativelanguage.googleapis.com/v1beta/models/${state.model}:generateContent?key=${encodeURIComponent(state.apiKey)}`;
  const userParts = [{ text: userText }];
  if (attachment) {
    userParts.push({
      inlineData: {
        mimeType: attachment.mimeType,
        data: attachment.base64,
      },
    });
  }

  const body = {
    systemInstruction: { parts: [{ text: buildSystemPrompt() }] },
    contents: [
      ...state.messages.slice(-12).map(toGeminiContent),
      { role: "user", parts: userParts },
    ],
    generationConfig: {
      temperature: 0.62,
      maxOutputTokens: 900,
    },
  };

  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error?.message || `Gemini returned ${response.status}`);
  }
  return data.candidates?.[0]?.content?.parts?.map((part) => part.text || "").join("").trim()
    || "I did not receive a useful response.";
}

function toGeminiContent(message) {
  return {
    role: message.role === "assistant" ? "model" : "user",
    parts: [{ text: message.text }],
  };
}

function buildSystemPrompt() {
  const memoryLines = Object.entries(state.memory)
    .slice(0, 30)
    .map(([key, value]) => `- ${key}: ${value}`)
    .join("\n");

  return [
    `You are ${state.name}, a complete standalone AI assistant running on the user's phone.`,
    "Your style is fast, useful, calm, and slightly witty. Address the user as sir in English.",
    "You help with writing, planning, coding, studying, decisions, summaries, image analysis, and daily tasks.",
    "You cannot control the desktop computer unless the user connects a separate tool. Be honest about app limits.",
    "When the user attaches an image or file, analyze it directly and give useful next steps.",
    "Keep answers phone-friendly: concise by default, structured when useful.",
    "Do not invent current facts. If you are unsure, say so and offer a way to verify.",
    memoryLines ? `Remembered user facts:\n${memoryLines}` : "No saved memory yet.",
  ].join("\n");
}

function rememberFromUserText(text) {
  const patterns = [
    ["name", /\b(?:my name is|i am|i'm)\s+([a-z][a-z\s]{1,40})/i],
    ["city", /\b(?:i live in|i'm from|i am from)\s+([a-z][a-z\s.-]{1,50})/i],
    ["job", /\b(?:i work as|my job is|i'm a|i am a)\s+([a-z][a-z\s.-]{2,60})/i],
    ["favorite_food", /\bmy favorite food is\s+([a-z][a-z\s.-]{1,50})/i],
    ["current_project", /\b(?:i'm building|i am building|i'm working on|i am working on)\s+(.{3,90})/i],
  ];
  let changed = false;
  for (const [key, regex] of patterns) {
    const match = text.match(regex);
    if (!match) continue;
    state.memory[key] = match[1].replace(/[.!?]+$/, "").trim();
    changed = true;
  }
  if (changed) saveMemory();
}

function addMemory() {
  const key = prompt("Memory key, e.g. favorite_music");
  if (!key) return;
  const value = prompt("Memory value");
  if (!value) return;
  state.memory[key.trim().toLowerCase().replace(/[^a-z0-9_]+/g, "_")] = value.trim();
  saveMemory();
  renderMemory();
}

function deleteMemory(key) {
  delete state.memory[key];
  saveMemory();
  renderMemory();
}

function saveMemory() {
  localStorage.setItem(STORAGE.memory, JSON.stringify(state.memory));
}

function openDrawer() {
  els.settingsApiKeyInput.value = state.apiKey;
  els.settingsNameInput.value = state.name;
  els.settingsModelSelect.value = state.model;
  els.settingsThemeSelect.value = state.theme;
  els.speakRepliesToggle.checked = state.speakReplies;
  els.memoryToggle.checked = state.autoMemory;
  renderMemory();
  els.drawer.hidden = false;
}

function closeDrawer() {
  applyTheme(state.theme);
  els.drawer.hidden = true;
}

async function loadAttachment() {
  const file = els.fileInput.files?.[0];
  els.fileInput.value = "";
  if (!file) return;
  if (file.size > 6 * 1024 * 1024) {
    setStatus("File too large", "bad");
    return;
  }
  const dataUrl = await readFileAsDataUrl(file);
  state.attachment = {
    name: file.name,
    mimeType: file.type || "text/plain",
    base64: dataUrl.split(",")[1],
  };
  els.attachmentName.textContent = file.name;
  els.attachmentBar.hidden = false;
}

function clearAttachment() {
  state.attachment = null;
  els.attachmentName.textContent = "";
  els.attachmentBar.hidden = true;
}

function readFileAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("Could not read file."));
    reader.readAsDataURL(file);
  });
}

function setupSpeechRecognition() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    els.voiceButton.disabled = true;
    els.voiceButton.textContent = "No Mic";
    return;
  }
  const recognition = new SpeechRecognition();
  recognition.continuous = false;
  recognition.interimResults = true;
  recognition.lang = navigator.language || "en-US";
  recognition.onstart = () => {
    state.listening = true;
    els.voiceButton.classList.add("active");
    setStatus("Listening", "warn");
  };
  recognition.onend = () => {
    state.listening = false;
    els.voiceButton.classList.remove("active");
    setStatus("Ready", "good");
  };
  recognition.onerror = () => setStatus("Mic error", "bad");
  recognition.onresult = (event) => {
    let transcript = "";
    for (const result of event.results) transcript += result[0].transcript;
    els.promptInput.value = transcript.trim();
    autoSizePrompt();
    if (event.results[event.results.length - 1].isFinal) sendPrompt();
  };
  state.recognition = recognition;
}

function toggleVoice() {
  if (!state.recognition) return;
  if (state.listening) state.recognition.stop();
  else state.recognition.start();
}

function speak(text) {
  if (!("speechSynthesis" in window)) return;
  const clean = text.replace(/```[\s\S]*?```/g, "code block omitted").slice(0, 900);
  const utterance = new SpeechSynthesisUtterance(clean);
  utterance.rate = 1;
  utterance.pitch = 0.94;
  speechSynthesis.cancel();
  speechSynthesis.speak(utterance);
}

function stopSpeech() {
  if ("speechSynthesis" in window) speechSynthesis.cancel();
}

function addMessage(role, text) {
  state.messages.push({ role, text, ts: Date.now() });
  state.messages = state.messages.slice(-80);
  localStorage.setItem(STORAGE.messages, JSON.stringify(state.messages));
  renderMessages();
}

function clearChat() {
  if (!confirm("Clear chat history on this phone?")) return;
  state.messages = [];
  localStorage.setItem(STORAGE.messages, JSON.stringify(state.messages));
  renderMessages();
}

function exportChat() {
  const payload = {
    exportedAt: new Date().toISOString(),
    assistant: state.name,
    model: state.model,
    memory: state.memory,
    messages: state.messages,
  };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "ultron-mobile-chat.json";
  link.click();
  URL.revokeObjectURL(url);
}

function renderAll() {
  els.titleName.textContent = state.name;
  applyTheme(state.theme);
  els.apiKeyInput.value = state.apiKey;
  els.assistantNameInput.value = state.name;
  els.modelSelect.value = state.model;
  els.themeSelect.value = state.theme;
  renderMessages();
  renderMemory();
}

function applyTheme(theme) {
  document.body.dataset.theme = theme || "hud";
}

function renderMessages() {
  els.feed.innerHTML = "";
  if (!state.messages.length) {
    const empty = document.createElement("article");
    empty.className = "empty-state";
    empty.textContent = "Your phone AI is ready. Ask a question, attach an image, or use the mic.";
    els.feed.append(empty);
    return;
  }
  for (const message of state.messages) {
    const article = document.createElement("article");
    article.className = `message ${message.role}`;
    const label = document.createElement("span");
    label.className = "label";
    label.textContent = message.role === "assistant" ? state.name : "You";
    article.append(label, document.createTextNode(message.text));
    els.feed.append(article);
  }
  els.feed.scrollTop = els.feed.scrollHeight;
}

function renderMemory() {
  els.memoryList.innerHTML = "";
  const entries = Object.entries(state.memory);
  if (!entries.length) {
    els.memoryList.innerHTML = `<p class="muted">No saved memories yet.</p>`;
    return;
  }
  for (const [key, value] of entries) {
    const row = document.createElement("div");
    row.className = "memory-row";
    row.innerHTML = `<div><strong>${escapeHtml(key)}</strong><span>${escapeHtml(value)}</span></div>`;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "text-button";
    button.textContent = "Delete";
    button.addEventListener("click", () => deleteMemory(key));
    row.append(button);
    els.memoryList.append(row);
  }
}

function setStatus(text, tone = "good") {
  els.statusText.textContent = text;
  els.statusDot.className = `status-dot ${tone}`;
}

function autoSizePrompt() {
  els.promptInput.style.height = "auto";
  els.promptInput.style.height = `${Math.min(132, els.promptInput.scrollHeight)}px`;
}

function loadJson(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key) || "") || fallback;
  } catch {
    return fallback;
  }
}

function loadBool(key, fallback) {
  const value = localStorage.getItem(key);
  return value === null ? fallback : value === "true";
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;",
  }[char]));
}
