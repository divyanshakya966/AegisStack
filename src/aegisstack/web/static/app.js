const $ = (id) => document.getElementById(id);

const TOKEN_KEY = "aegis.api.token";

function getToken() {
  return sessionStorage.getItem(TOKEN_KEY) || "";
}

function setToken(value) {
  if (value) {
    sessionStorage.setItem(TOKEN_KEY, value);
  } else {
    sessionStorage.removeItem(TOKEN_KEY);
  }
}

function authHeaders(extra) {
  const headers = extra || {};
  const token = getToken();
  if (token) {
    headers["Authorization"] = "Bearer " + token;
  }
  return headers;
}

function setStatus(id, message, kind) {
  const element = $(id);
  element.textContent = message || "";
  element.className = "status" + (kind ? " " + kind : "");
}

async function readError(response) {
  let detail = "";
  try {
    detail = await response.text();
  } catch (error) {
    detail = "";
  }
  if (!detail) {
    return response.statusText || "request failed";
  }
  try {
    const parsed = JSON.parse(detail);
    return parsed.detail || detail;
  } catch (error) {
    return detail;
  }
}

async function postJSON(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(body)
  });
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  return response.json();
}

async function postFile(url, file) {
  const form = new FormData();
  form.append("file", file);
  const response = await fetch(url, { method: "POST", headers: authHeaders(), body: form });
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  return response.json();
}

async function getJSON(url) {
  const response = await fetch(url, { headers: authHeaders() });
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  return response.json();
}

function appendRow(list, key, value) {
  const item = document.createElement("li");
  const left = document.createElement("span");
  const right = document.createElement("span");
  left.textContent = key;
  right.textContent = value;
  item.appendChild(left);
  item.appendChild(right);
  list.appendChild(item);
}

$("chat-send").addEventListener("click", async () => {
  const message = $("chat-message").value.trim();
  if (!message) return;
  setStatus("chat-status", "thinking…", "warn");
  try {
    const data = await postJSON("/api/chat", { message });
    $("chat-output").textContent = data.response;
    $("chat-message").value = "";
    setStatus("chat-status", "done", "ok");
  } catch (error) {
    setStatus("chat-status", "error: " + error.message, "bad");
  }
});

$("log-send").addEventListener("click", async () => {
  const file = $("log-file").files[0];
  if (!file) { setStatus("log-status", "choose a file first", "warn"); return; }
  setStatus("log-status", "analysing…", "warn");
  try {
    const data = await postFile("/api/analyze-log", file);
    $("log-output").textContent = data.report;
    setStatus("log-status", "done", "ok");
  } catch (error) {
    setStatus("log-status", "error: " + error.message, "bad");
  }
});

$("code-send").addEventListener("click", async () => {
  const file = $("code-file").files[0];
  if (!file) { setStatus("code-status", "choose a file first", "warn"); return; }
  setStatus("code-status", "reviewing…", "warn");
  try {
    const data = await postFile("/api/review-code", file);
    $("code-output").textContent = data.report;
    setStatus("code-status", "done", "ok");
  } catch (error) {
    setStatus("code-status", "error: " + error.message, "bad");
  }
});

$("cve-send").addEventListener("click", async () => {
  const cve = $("cve-id").value.trim();
  if (!cve) { setStatus("cve-status", "enter a CVE identifier", "warn"); return; }
  setStatus("cve-status", "looking up…", "warn");
  try {
    const data = await postJSON("/api/cve", { cve, live: $("cve-live").checked });
    $("cve-output").textContent = data.report;
    setStatus("cve-status", "done", "ok");
  } catch (error) {
    setStatus("cve-status", "error: " + error.message, "bad");
  }
});

async function refreshStats() {
  try {
    const data = await getJSON("/api/stats");
    const list = $("stats-list");
    list.textContent = "";
    appendRow(list, "Model", data.model);
    appendRow(list, "Memory", data.memory_enabled ? "enabled" : "disabled");
    appendRow(list, "Context messages", data.conversation_messages);
    if (data.memory) {
      appendRow(list, "Stored messages", data.memory.messages);
      appendRow(list, "Reports", data.memory.reports);
      appendRow(list, "Actions", data.memory.actions);
    }
    $("header-meta").textContent = "model: " + data.model;
  } catch (error) {
    $("stats-list").textContent = "unavailable";
  }
}

async function refreshTools() {
  try {
    const data = await getJSON("/api/tools");
    const list = $("tools-list");
    list.textContent = "";
    data.tools.forEach((tool) => {
      appendRow(list, tool, "•");
    });
  } catch (error) {
    $("tools-list").textContent = "unavailable";
  }
}

async function setupAuth() {
  try {
    const info = await getJSON("/api/version");
    if (!info.auth_required) {
      return;
    }
    $("auth-panel").classList.remove("hidden");
    const saved = getToken();
    if (saved) {
      $("auth-token").value = saved;
    }
  } catch (error) {
    $("auth-panel").classList.remove("hidden");
  }
}

$("auth-save").addEventListener("click", async () => {
  const token = $("auth-token").value.trim();
  setToken(token);
  setStatus("auth-status", token ? "token stored for this tab" : "token cleared", token ? "ok" : "warn");
  await Promise.all([refreshStats(), refreshTools()]);
});

$("stats-refresh").addEventListener("click", refreshStats);

setupAuth().then(() => Promise.all([refreshStats(), refreshTools()]));
