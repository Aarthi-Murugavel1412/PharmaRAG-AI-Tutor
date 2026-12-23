"use strict";

const machine = document.querySelector("#machine");
const scenario = document.querySelector("#scenario");
const mode = document.querySelector("#mode");
const question = document.querySelector("#question");
const form = document.querySelector("#chat-form");
const send = document.querySelector("#send");
const messages = document.querySelector("#messages");
const connection = document.querySelector("#connection");
const connectionText = document.querySelector("#connection-text");
let scenarios = [];
let ready = false;
let busy = false;
let systemMode = "PRACTICE";
let examMessage = "";

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function scrollMessages() {
  messages.scrollTop = messages.scrollHeight;
}

function bubble(kind, label, text) {
  const article = element("article", undefined, "message " + kind);
  article.append(element("div", label, "message-label"), element("p", text));
  messages.append(article);
  scrollMessages();
  return article;
}

async function request(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("The tutor service is unavailable. Check that FastAPI is running and try again.");
  }
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error("The tutor service returned an unreadable response.");
  }
  if (!response.ok) {
    throw new Error(data.error?.message || data.detail || "The tutor request failed.");
  }
  return data;
}

async function streamTutor(payload, onProgress) {
  const options = {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload)};
  const response = await fetch("/api/chat/stream", options);
  if (response.status === 404) return request("/api/chat", options);
  if (!response.ok || !response.body) throw new Error("The tutor stream is unavailable.");
  const reader = response.body.getReader(), decoder = new TextDecoder();
  let pending = "", result = null;
  function receive(line) {
    if (!line.trim()) return;
    const event = JSON.parse(line);
    if (event.type === "progress") onProgress(event);
    if (event.type === "error") throw new Error(event.data?.error?.message || "The tutor request failed.");
    if (event.type === "result") result = event.data;
  }
  while (true) {
    const {value, done} = await reader.read();
    pending += decoder.decode(value || new Uint8Array(), {stream:!done});
    const lines = pending.split("\n"); pending = lines.pop();
    lines.forEach(receive);
    if (done) break;
  }
  if (pending.trim()) receive(pending);
  if (!result) throw new Error("The tutor stream ended before an answer arrived.");
  return result;
}

function fillScenarios() {
  const previous = scenario.value;
  scenario.replaceChildren(new Option("No scenario", ""));
  const available = scenarios.filter(item => !machine.value || item.machineCode === machine.value);
  for (const item of available) {
    scenario.add(new Option(item.title + " · " + item.id, item.id));
  }
  if (Array.from(scenario.options).some(option => option.value === previous)) {
    scenario.value = previous;
  }
}

function setConnection(state, text) {
  connection.dataset.state = state;
  connectionText.textContent = text;
}

function renderSystemMode(status) {
  systemMode = status.mode || "PRACTICE";
  examMessage = status.message || "";
  const banner = document.querySelector("#system-mode");
  if (status.examMode) {
    banner.textContent = examMessage;
    banner.hidden = false;
  } else {
    banner.textContent = "";
    banner.hidden = true;
  }
}

async function refreshMode() {
  const status = await request("/api/mode");
  renderSystemMode(status);
  return status;
}

async function refreshContext() {
  const options = await request("/api/tutor/options");
  const previousMachine = machine.value;
  machine.replaceChildren(new Option("Select a Machine", ""));
  for (const item of options.machines) {
    machine.add(new Option(item.code + " · " + item.name, item.code));
  }
  if (Array.from(machine.options).some(option => option.value === previousMachine)) {
    machine.value = previousMachine;
  } else {
    machine.value = "";
  }
  machine.disabled = false;
  scenarios = options.scenarios;
  fillScenarios();
  if (options.systemMode) {
    renderSystemMode({
      mode: options.systemMode,
      examMode: Boolean(options.examMode),
      message: options.examMessage
    });
  }
  ready = true;
}

async function connect() {
  setConnection("checking", "Checking connection");
  try {
    await refreshContext();
    await refreshMode();
    await request("/health/ollama");
    setConnection("online", "Tutor connected");
  } catch (error) {
    setConnection("offline", "Connection unavailable");
    connection.title = error.message + " Click to retry.";
  }
  send.disabled = busy || !ready;
}

function showDetails(article, data) {
  if (data.needsClarification || !data.machineUsed) return;
  const details = element("details");
  details.append(element("summary", "Sources and retrieval details"));
  const context = [data.machineUsed + " · " + data.machineName];
  if (data.scenarioUsed) context.push("Scenario: " + data.scenarioUsed);
  details.append(element("div", context.join(" | "), "details-meta"));
  if (data.routingNote) details.append(element("p", data.routingNote));
  const groups = [
    ["Scenario", data.retrievalDetails?.scenario],
    ["SOP sections", data.retrievalDetails?.sopSections],
    ["General controls", data.retrievalDetails?.generalControls]
  ];
  for (const [label, sources] of groups) {
    if (!sources?.length) continue;
    details.append(element("strong", label));
    const list = element("ul");
    for (const source of sources) {
      const name = source.sourceFilename || source.id;
      list.append(element("li", name + (source.sectionHeading ? " — " + source.sectionHeading : "")));
    }
    details.append(list);
  }
  if (!data.sources?.length) details.append(element("p", "No source sections were used."));
  article.append(details);
  const identified = element("div", "Machine: " + data.machineUsed +
    (data.scenarioUsed ? " · Scenario: " + data.scenarioUsed : ""), "details-meta");
  article.append(identified);
  if (data.insufficientInformation) {
    article.append(element("p", "Insufficient information in the retrieved sources.", "insufficient"));
  }
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  const text = question.value.trim();
  if (!text || busy || !ready) return;
  busy = true;
  send.disabled = true;
  bubble("user", "You", text);
  question.value = "";
  const loading = bubble("assistant", "AI Tutor", "Generating an answer…");
  try {
    const data = await streamTutor({
        question: text,
        activeMachine: machine.value,
        activeScenarioId: scenario.value || null,
        mode: mode.value
    }, event => {
      const labels = {routing:"Selecting machine context…", embedding:"Preparing the question…",
        retrieving:"Finding relevant sections…", preparing:"Preparing the context…", generating:"Generating an answer…"};
      loading.querySelector("p").textContent = labels[event.stage] || "Working on your answer…";
    });
    loading.querySelector("p").textContent = data.answer;
    if (data.examMode) {
      loading.querySelector(".message-label").textContent = "AI Tutor";
      renderSystemMode({mode:"EXAM", examMode:true, message:data.answer});
    } else if (data.needsClarification) {
      loading.querySelector(".message-label").textContent = "AI Tutor · Clarification";
    } else if (data.answerStyle === "source_hint") {
      loading.querySelector(".message-label").textContent = "AI Tutor · Source hint";
    } else if (data.answerStyle === "source_fact") {
      loading.querySelector(".message-label").textContent = "AI Tutor · Source fact";
    }
    if (!data.examMode && !data.needsClarification) showDetails(loading, data);
    setConnection("online", "Tutor connected");
  } catch (error) {
    loading.classList.add("error");
    loading.querySelector(".message-label").textContent = "Tutor error";
    loading.querySelector("p").textContent = error.message;
    setConnection("offline", "Request failed");
  } finally {
    busy = false;
    send.disabled = !ready;
    scrollMessages();
    question.focus();
  }
});

question.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    form.requestSubmit();
  }
});
machine.addEventListener("change", fillScenarios);
connection.addEventListener("click", connect);
document.querySelector("#refresh-context").addEventListener("click", connect);
window.addEventListener("focus", () => {
  if (!busy) refreshContext().catch(() => setConnection("offline", "Connection unavailable"));
});
document.querySelectorAll("[data-question]").forEach(button => {
  button.addEventListener("click", () => {
    question.value = button.dataset.question;
    question.focus();
  });
});
setInterval(() => {
  if (busy || document.hidden) return;
  refreshMode().catch(() => {});
  refreshContext().catch(() => {});
}, 3000);
connect();
