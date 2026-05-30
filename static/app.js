// Computer Networks HW5 — messenger front-end logic.
// Talks to the FastAPI backend over REST + a single WebSocket.

const state = {
  me: null,            // { username, display_name }
  peer: null,          // currently open contact username
  ws: null,
  contacts: {},        // username -> contact object
  renderedIds: new Set(),
};

const AVATAR_COLORS = ["#2563eb", "#7c3aed", "#db2777", "#ea580c", "#16a34a", "#0891b2", "#9333ea", "#ca8a04"];

// --------------------------- helpers ---------------------------
function initials(name) {
  return (name || "?").trim().split(/\s+/).slice(0, 2).map((w) => w[0] || "").join("").toUpperCase();
}

function colorFor(username) {
  let h = 0;
  for (const ch of username) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return AVATAR_COLORS[h % AVATAR_COLORS.length];
}

function fmtTime(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return "";
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

async function api(url, opts) {
  const res = await fetch(url, opts);
  if (res.status === 401) {
    window.location.href = "/login";
    throw new Error("unauthenticated");
  }
  return res;
}

// --------------------------- init ---------------------------
async function init() {
  const res = await api("/api/auth/me");
  if (!res.ok) {
    window.location.href = "/login";
    return;
  }
  state.me = await res.json();
  document.getElementById("me-name").textContent = state.me.display_name;
  document.getElementById("me-handle").textContent = "@" + state.me.username;

  await loadContacts();
  connectWs();
  loadWeather();
  wireEvents();
}

function wireEvents() {
  document.getElementById("logout-btn").addEventListener("click", async () => {
    await api("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  });
  document.getElementById("refresh-btn").addEventListener("click", loadContacts);

  document.getElementById("composer").addEventListener("submit", (e) => {
    e.preventDefault();
    sendMessage();
  });
  document.getElementById("file-input").addEventListener("change", uploadFile);
}

// --------------------------- contacts ---------------------------
async function loadContacts() {
  const res = await api("/api/contacts");
  const data = await res.json();
  state.contacts = {};
  const list = document.getElementById("contact-list");
  list.innerHTML = "";

  data.contacts.forEach((c) => {
    state.contacts[c.username] = c;
    const li = el("li", "contact");
    li.dataset.username = c.username;
    if (c.username === state.peer) li.classList.add("active");

    const avatar = el("div", "avatar sm");
    avatar.style.background = c.kind === "user" ? colorFor(c.username) : "#475569";
    avatar.textContent = initials(c.display_name);
    const dot = el("span", "status-dot" + (c.online ? " online" : ""));
    avatar.appendChild(dot);

    const meta = el("div", "meta");
    meta.appendChild(el("div", "name", c.display_name));
    meta.appendChild(el("div", "sub", c.subtitle));

    li.appendChild(avatar);
    li.appendChild(meta);
    li.addEventListener("click", () => selectContact(c.username));
    list.appendChild(li);
  });
}

function setActiveContact(username) {
  document.querySelectorAll(".contact").forEach((li) => {
    li.classList.toggle("active", li.dataset.username === username);
  });
}

async function selectContact(username) {
  state.peer = username;
  setActiveContact(username);
  const c = state.contacts[username];

  // Header
  const avatar = document.getElementById("peer-avatar");
  avatar.classList.remove("hidden");
  avatar.style.background = c.kind === "user" ? colorFor(username) : "#475569";
  avatar.textContent = initials(c.display_name);
  document.getElementById("peer-name").textContent = c.display_name;
  document.getElementById("peer-status").textContent = c.online ? "Online" : "Offline";

  if (username === "hw4_stream") {
    showVideoRoom();
  } else {
    showChat();
    await loadHistory(username);
  }
}

// --------------------------- chat ---------------------------
function showChat() {
  document.getElementById("video-view").classList.add("hidden");
  document.getElementById("chat-view").classList.remove("hidden");
  document.getElementById("composer").classList.remove("hidden");
}

async function loadHistory(peer) {
  const box = document.getElementById("messages");
  box.innerHTML = "";
  state.renderedIds.clear();
  const res = await api("/api/messages?peer=" + encodeURIComponent(peer));
  const data = await res.json();
  data.messages.forEach(appendMessage);
  scrollToBottom();
}

function belongsToCurrent(msg) {
  return (
    (msg.sender === state.peer && msg.receiver === state.me.username) ||
    (msg.sender === state.me.username && msg.receiver === state.peer)
  );
}

function appendMessage(msg) {
  if (state.renderedIds.has(msg.id)) return;
  state.renderedIds.add(msg.id);

  const mine = msg.sender === state.me.username;
  const row = el("div", "row " + (mine ? "me" : "them"));
  const bubble = el("div", "bubble");

  if (msg.message_type === "file") {
    bubble.classList.add("file-bubble");
    bubble.appendChild(el("span", null, msg.body));
    const link = el("a", "file-download", "⬇ Download " + (msg.file_name || "file"));
    link.href = "/api/download/" + msg.id;
    link.setAttribute("download", msg.file_name || "");
    bubble.appendChild(link);
  } else {
    bubble.appendChild(el("span", null, msg.body));
  }
  bubble.appendChild(el("span", "time", fmtTime(msg.created_at)));
  row.appendChild(bubble);
  document.getElementById("messages").appendChild(row);
  scrollToBottom();
}

function scrollToBottom() {
  const box = document.getElementById("messages");
  box.scrollTop = box.scrollHeight;
}

function sendMessage() {
  const input = document.getElementById("message-input");
  const text = input.value.trim();
  if (!text || !state.peer || state.peer === "hw4_stream") return;
  if (!state.ws || state.ws.readyState !== WebSocket.OPEN) {
    alert("Connection lost — please refresh.");
    return;
  }
  state.ws.send(JSON.stringify({ to: state.peer, body: text }));
  input.value = "";
}

async function uploadFile(e) {
  const file = e.target.files[0];
  if (!file || !state.peer || state.peer === "hw4_stream") return;
  const fd = new FormData();
  fd.append("file", file);
  fd.append("receiver", state.peer);
  await api("/api/upload", { method: "POST", body: fd });
  e.target.value = ""; // allow re-uploading the same file
  // The stored message is pushed back to us over the WebSocket and rendered there.
}

// --------------------------- video room ---------------------------
async function showVideoRoom() {
  document.getElementById("chat-view").classList.add("hidden");
  document.getElementById("composer").classList.add("hidden");
  document.getElementById("video-view").classList.remove("hidden");

  const status = document.getElementById("video-status");
  try {
    const res = await api("/api/video/info");
    const info = await res.json();
    status.textContent = info.available
      ? "Stream status: available | source: " + info.name
      : "No video found. Place a file at videos/sample.mp4 and refresh.";
  } catch (_) {
    status.textContent = "";
  }
}

// --------------------------- websocket ---------------------------
function connectWs() {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  const url = `${proto}://${window.location.host}/ws/chat/${encodeURIComponent(state.me.username)}`;
  state.ws = new WebSocket(url);

  state.ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (data.type === "message") {
      if (belongsToCurrent(data.message)) appendMessage(data.message);
    } else if (data.type === "presence") {
      updatePresence(data.username, data.online);
    }
  };

  state.ws.onclose = () => {
    // Auto-reconnect after a short delay (e.g. server reload during dev).
    setTimeout(connectWs, 2000);
  };
}

function updatePresence(username, online) {
  if (state.contacts[username]) state.contacts[username].online = online;
  document.querySelectorAll(`.contact[data-username="${username}"] .status-dot`).forEach((dot) => {
    dot.classList.toggle("online", online);
  });
  if (username === state.peer) {
    document.getElementById("peer-status").textContent = online ? "Online" : "Offline";
  }
}

// --------------------------- weather ---------------------------
async function loadWeather() {
  const badge = document.getElementById("weather-badge");
  try {
    const res = await api("/api/weather/today");
    const w = await res.json();
    if (w.ok) {
      badge.textContent = `⛅ ${w.city}: ${w.temp}°C, ${w.description} | H/L ${w.high}/${w.low}°C | rain ${w.precip}%`;
    } else {
      badge.textContent = "⛅ weather unavailable";
    }
  } catch (_) {
    badge.textContent = "⛅ weather unavailable";
  }
}

init();
