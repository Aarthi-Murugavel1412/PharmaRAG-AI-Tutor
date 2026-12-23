"use strict";

const $ = selector => document.querySelector(selector);
const node = (tag, text, className) => {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
};

function apiError(message, status = 0, code = "") {
  const error = new Error(message);
  error.status = status;
  error.code = code;
  return error;
}

function errorMessageFromBody(body, fallback) {
  if (!body || typeof body !== "object") return fallback;
  if (body.error?.message) return body.error.message;
  if (typeof body.detail === "string") return body.detail;
  if (Array.isArray(body.detail) && body.detail.length) {
    return body.detail.map(item => item.msg || String(item)).join("; ");
  }
  return fallback;
}

async function api(path, options = {}) {
  if (window.location.protocol === "file:") {
    throw apiError(
      "Open this dashboard from the running FastAPI server at http://127.0.0.1:8000/admin/ to connect to /api/admin endpoints.",
      0,
      "WRONG_ORIGIN"
    );
  }
  const {responseType = "auto", ...fetchOptions} = options;
  const headers = new Headers(fetchOptions.headers || {});
  const key = $("#admin-key").value.trim();
  if (key) headers.set("X-Admin-Key", key);
  let response;
  try {
    response = await fetch(path, {...fetchOptions, headers});
  } catch {
    throw apiError("Could not reach the API server. Check that FastAPI is running and try again.", 0, "NETWORK_ERROR");
  }
  const type = response.headers.get("content-type") || "";
  if (!response.ok) {
    let message = response.statusText || "Request failed";
    let code = "";
    if (type.includes("json")) {
      const body = await response.json().catch(() => null);
      message = errorMessageFromBody(body, message);
      code = body?.error?.code || "";
    }
    throw apiError(message, response.status, code);
  }
  if (responseType === "blob") return response.blob();
  if (responseType === "json" || type.includes("json")) return response.json();
  return response.blob();
}

const workspace = {
  documents: () => api("/api/admin/documents"),
  scenarios: () => api("/api/admin/scenarios"),
  machines: () => api("/api/admin/machines"),
  overview: () => api("/api/admin/overview"),
  async stage({file, machine_code, document_id}) {
    const body = new FormData();
    body.append("file", file, file.name);
    if (machine_code) body.append("machine_code", machine_code);
    if (document_id) body.append("document_id", document_id);
    return api("/api/admin/documents", {method:"POST", body});
  },
  process: id => api("/api/admin/documents/" + encodeURIComponent(id) + "/reindex", {method:"POST"}),
  archive: id => api("/api/admin/documents/" + encodeURIComponent(id), {method:"DELETE"}),
  readDocument: id => api("/api/admin/documents/" + encodeURIComponent(id) + "/file", {responseType:"blob"}),
  saveMachine: payload => api("/api/admin/machines", {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload)
  }),
  deactivateMachine: code => api("/api/admin/machines/" + encodeURIComponent(code) + "/deactivate", {method:"POST"}),
  activateMachine: code => api("/api/admin/machines/" + encodeURIComponent(code) + "/activate", {method:"POST"}),
  storageObjects: prefix => api("/api/admin/storage/objects?prefix=" + encodeURIComponent(prefix || "knowledge-base/")),
  indexInspect: () => api("/api/admin/index"),
  mode: () => api("/api/admin/mode"),
  setMode: mode => api("/api/admin/mode", {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({mode})
  }),
  about: () => api("/api/admin/about")
};

let documents = [], scenarios = [], machines = [], currentTab = "overview", submitEditor = null;
let storageMode = "local", loadedOnce = false, cloudinaryObjects = [], indexInfo = null, modeInfo = null;

function setBadge(text, state = "") {
  const badge = $("#environment");
  badge.textContent = text;
  badge.className = state ? "badge " + state : "badge";
}

function message(text = "", error = false) {
  $("#message").textContent = text;
  $("#message").className = error ? "error" : "";
}

async function run(action) {
  try { message(); await action(); }
  catch (error) { message(error.message || String(error), true); }
}

function actionButton(label, action, danger = false) {
  const button = node("button", label, danger ? "danger" : "");
  button.type = "button";
  button.addEventListener("click", () => run(action));
  return button;
}

function pill(status, title = "") {
  const safe = status || "unknown";
  const el = node("span", safe.replaceAll("_", " "), "pill " + safe);
  if (title) el.title = title;
  return el;
}

function table(target, headings, rows, emptyText = "No matching records.") {
  const container = $(target);
  container.replaceChildren();
  if (!rows.length) { container.append(node("p", emptyText, "notice")); return; }
  const t = node("table"), head = node("thead"), tr = node("tr"), body = node("tbody");
  headings.forEach(h => tr.append(node("th", h)));
  head.append(tr); t.append(head, body);
  rows.forEach(cells => {
    const row = node("tr");
    cells.forEach(value => {
      const cell = node("td");
      if (value instanceof Node) cell.append(value); else cell.textContent = value ?? "—";
      row.append(cell);
    });
    body.append(row);
  });
  container.append(t);
}

function actions(...buttons) {
  const group = node("div", undefined, "actions");
  group.append(...buttons);
  return group;
}

function date(value) { return value ? new Date(value).toLocaleString() : "Unknown"; }

function fileExtension(filename) {
  const parts = String(filename || "").split(".");
  return parts.length > 1 ? parts.pop().toUpperCase() : "—";
}

function findDocument(id) {
  return documents.find(d => d.id === id) || scenarios.find(d => d.id === id);
}

function showTab(tab) {
  currentTab = tab;
  document.querySelectorAll(".page").forEach(p => { p.hidden = p.id !== tab; });
  document.querySelectorAll("[data-tab]").forEach(b => {
    if (b.dataset.tab === tab) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  });
  if (tab === "mode") run(loadMode);
}

function renderMode(status) {
  modeInfo = status;
  const exam = status?.mode === "EXAM";
  const badge = $("#mode-badge");
  badge.textContent = exam ? "Exam Mode" : "Practice Mode";
  badge.className = "pill " + (exam ? "pending" : "indexed");
  document.querySelectorAll('input[name="global-mode"]').forEach(radio => {
    radio.checked = radio.value === (status?.mode || "PRACTICE");
  });
  $("#mode-note").textContent = status?.updatedAt
    ? "Last updated: " + date(status.updatedAt)
    : "Using the default Practice Mode.";
}

async function loadMode() {
  const status = await workspace.mode();
  renderMode(status);
}

async function saveMode() {
  const selected = document.querySelector('input[name="global-mode"]:checked');
  if (!selected) throw new Error("Select Practice Mode or Exam Mode.");
  message("Updating global learner mode…");
  const result = await workspace.setMode(selected.value);
  renderMode(result);
  message("Global mode set to " + (result.mode === "EXAM" ? "Exam Mode" : "Practice Mode") + ".");
}

function aboutRow(label, value) {
  const row = node("div", undefined, "about-row");
  row.append(node("span", label), node("span", String(value ?? "—")));
  return row;
}

function aboutSection(title) {
  const section = node("section", undefined, "about-section");
  section.append(node("h2", title));
  return section;
}

function statusPill(text, ok) {
  return node("span", text || "Unknown", "pill " + (ok ? "indexed" : "failed"));
}

function renderAbout(kind, info) {
  if (kind === "firestore") {
    const fs = info.firestore || {};
    const connection = aboutSection("Firestore connection");
    const statusRow = node("div", undefined, "about-row");
    statusRow.append(node("span", "Status"), statusPill(fs.status, fs.connected));
    connection.append(statusRow);
    connection.append(aboutRow("Firebase project", fs.projectId || "Not configured"));
    connection.append(aboutRow("Active storage mode", info.storageMode || "—"));
    const collections = aboutSection("Firestore collections used");
    const list = node("ul");
    for (const item of fs.collections || []) {
      const li = node("li");
      li.append(node("code", item.name), document.createTextNode(" — " + item.description));
      list.append(li);
    }
    collections.append(list);
    const consoleSection = aboutSection("Firebase Console");
    consoleSection.append(node("p", "Path: " + (fs.consolePath || "Firebase Console -> Firestore Database -> Data")));
    if (fs.consoleLink) {
      const link = node("a", "Open Firestore in Firebase Console");
      link.href = fs.consoleLink;
      link.target = "_blank";
      link.rel = "noopener";
      consoleSection.append(link);
    }
    $("#about-body").replaceChildren(connection, collections, consoleSection);
    return;
  }
  const storage = info.storage || {};
  const connection = aboutSection("Cloudinary connection");
  const statusRow = node("div", undefined, "about-row");
  statusRow.append(node("span", "Status"), statusPill(storage.status, storage.connected));
  connection.append(statusRow);
  connection.append(aboutRow("Provider", storage.provider || "Cloudinary"));
  connection.append(aboutRow("Cloud name", storage.cloudName || "Not configured"));
  connection.append(aboutRow("Asset type", storage.resourceType || "raw"));
  connection.append(aboutRow("Folder prefix", storage.prefix || "knowledge-base/"));
  const structure = aboutSection("Stored files and folders");
  structure.append(node("p", storage.explanation || "Original uploaded files are stored in Cloudinary."));
  const list = node("ul");
  for (const folder of storage.folderStructure || []) {
    const li = node("li");
    li.append(node("code", folder));
    list.append(li);
  }
  structure.append(list);
  const consoleSection = aboutSection("Cloudinary Console");
  consoleSection.append(node("p", "Path: " + (storage.consolePath || "Cloudinary Console -> Assets -> Raw -> knowledge-base/")));
  if (storage.consoleLink) {
    const link = node("a", "Open Cloudinary Console");
    link.href = storage.consoleLink;
    link.target = "_blank";
    link.rel = "noopener";
    consoleSection.append(link);
  }
  $("#about-body").replaceChildren(connection, structure, consoleSection);
}

async function openAbout(kind) {
  const dialog = $("#about-dialog");
  $("#about-title").textContent = kind === "firestore" ? "About Firestore" : "About Storage";
  $("#about-body").replaceChildren(node("p", "Loading configuration status…"));
  if (!dialog.open) dialog.showModal();
  try {
    const info = await workspace.about();
    renderAbout(kind, info);
  } catch (error) {
    $("#about-body").replaceChildren(node("p", error.message || String(error)));
  }
}

function renderStorage() {
  const objectRows = cloudinaryObjects.map(item => {
    const link = node("a", "Open");
    link.href = item.secure_url;
    link.target = "_blank";
    link.rel = "noopener";
    return [
      node("span", item.name || "—", "mono"),
      item.size ?? "—",
      date(item.updated),
      link
    ];
  });
  table("#cloudinary-table", ["Public ID", "Bytes", "Uploaded", "Secure URL"], objectRows, "No Cloudinary raw assets found under knowledge-base/.");
  if (!indexInfo) {
    $("#index-cards").replaceChildren();
    table("#index-by-source", ["Source / document", "Chunks"], [], "No ChromaDB collection data loaded.");
    table("#chunk-table", ["Chunk ID", "Record type", "Machine", "Source / document", "Section / type", "Version", "Preview"], [], "No ChromaDB chunks found.");
    return;
  }
  const cards = [
    ["Collection", indexInfo.collection],
    ["Total records", indexInfo.totalRecords],
    ["Managed chunks", indexInfo.managedChunks],
    ...Object.entries(indexInfo.recordTypes || {}).map(([kind, count]) => [kind, count])
  ];
  $("#index-cards").replaceChildren(...cards.map(([label, value]) => {
    const card = node("div", undefined, "card");
    card.append(node("strong", String(value ?? "—")), node("span", label));
    return card;
  }));
  const sourceRows = Object.entries(indexInfo.chunkCountsBySource || {})
    .sort((a, b) => b[1] - a[1])
    .map(([source, count]) => [node("span", source, "mono"), count]);
  table("#index-by-source", ["Source / document", "Chunks"], sourceRows);
  const chunkRows = (indexInfo.chunks || []).map(item => {
    const meta = item.metadata || {};
    return [
      node("span", item.chunkId, "mono"),
      meta.record_type || "original",
      meta.machine_code || "—",
      node("span", meta.admin_document_id || meta.source_filename || "—", "mono"),
      meta.section_heading || meta.chunk_type || "—",
      meta.document_version ?? "—",
      node("span", item.textPreview || "", "preview")
    ];
  });
  table("#chunk-table", ["Chunk ID", "Record type", "Machine", "Source / document", "Section / type", "Version", "Preview"], chunkRows, "No ChromaDB chunks found.");
}

async function loadStorage() {
  const [objects, info] = await Promise.all([workspace.storageObjects(), workspace.indexInspect()]);
  cloudinaryObjects = objects.objects || [];
  indexInfo = info;
  renderStorage();
}

async function fileAction(id, download) {
  const row = findDocument(id);
  const blob = await workspace.readDocument(id);
  const url = URL.createObjectURL(blob);
  const link = node("a");
  link.href = url;
  if (download) { link.download = row?.filename || "document"; }
  else { link.target = "_blank"; link.rel = "noopener"; }
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

async function process(id) {
  message("Reindexing document…");
  await workspace.process(id);
  await refresh();
  message("Reindex completed.");
}

async function archive(id) {
  const target = storageMode === "cloudinary" ? "Cloudinary and Firestore" : storageMode === "firebase" ? "Firebase" : "the local catalog";
  if (!window.confirm(`Delete this uploaded document from ${target} and the learner index?`)) return;
  await workspace.archive(id);
  await refresh();
  message("Document deleted.");
}

function documentActions(row) {
  const buttons = [
    actionButton("Open", () => fileAction(row.id, false)),
    actionButton("Download", () => fileAction(row.id, true))
  ];
  if (row.origin === "upload") {
    buttons.push(
      actionButton("Replace", () => uploadEditor(row.type, row.id)),
      actionButton("Reindex", () => process(row.id)),
      actionButton("Delete", () => archive(row.id), true)
    );
  }
  return actions(...buttons);
}

function renderDocuments() {
  const search = $("#search").value.trim().toLowerCase();
  const code = $("#filter-machine").value;
  const type = $("#filter-type").value;
  const filtered = documents.filter(r =>
    (type ? r.type === type : r.type !== "scenario") &&
    (!code || r.machine_code === code) &&
    ((r.filename || "") + " " + (r.machine_code || "") + " " + (r.type || "")).toLowerCase().includes(search));
  const row = r => [
    r.filename,
    r.machine_code || "—",
    r.type === "sop" ? fileExtension(r.filename) : r.type.toUpperCase(),
    date(r.uploaded_at),
    r.version,
    pill(r.index_status, r.index_error || ""),
    r.chunk_count ?? 0,
    documentActions(r)
  ];
  table("#sop-table", ["Filename", "Machine", "Type", "Uploaded", "Version", "Status", "Chunks", "Actions"], filtered.map(row));
  table("#scenario-table", ["Filename", "Machine", "Version", "Updated", "Status", "Chunks", "Actions"],
    scenarios.map(r => [
      r.filename,
      r.machine_code || "—",
      r.version,
      date(r.updated_at),
      pill(r.index_status, r.index_error || ""),
      r.chunk_count ?? 0,
      documentActions(r)
    ]));
}

function renderMachines() {
  table("#machine-table", ["Code", "Name", "Description", "Status", "Chunks", "Actions"],
    machines.map(m => [
      m.code,
      m.name,
      m.description || "",
      pill(m.status),
      m.chunk_count ?? 0,
      actions(
        actionButton("Edit", () => machineEditor(m)),
        m.status === "inactive"
          ? actionButton("Reactivate", async () => {
              await workspace.activateMachine(m.code);
              await refresh();
              message("Machine reactivated.");
            })
          : actionButton("Deactivate", async () => {
              if (!window.confirm("Deactivate this machine?")) return;
              await workspace.deactivateMachine(m.code);
              await refresh();
              message("Machine deactivated.");
            }, true)
      )
    ]));
  const filter = $("#filter-machine"), selected = filter.value;
  filter.replaceChildren(new Option("All machines", ""));
  machines.forEach(m => filter.add(new Option(m.code + " · " + m.name, m.code)));
  filter.value = selected;
}

function renderDisconnectedState(error) {
  if (error.status === 401) {
    setBadge("Key required", "warn");
    $("#preview-note").textContent = "Enter the configured ADMIN_API_KEY above and click Connect to load saved data.";
    $("#admin-key").focus();
  } else if (error.code === "ADMIN_NOT_CONFIGURED") {
    setBadge("Not configured", "warn");
    $("#preview-note").textContent = "Set ADMIN_API_KEY in .env and restart FastAPI, then enter that key above.";
  } else {
    setBadge("Disconnected", "error");
    $("#preview-note").textContent = error.message;
  }
  if (!loadedOnce) {
    const hint = error.status === 401
      ? "Waiting for admin key to load saved records."
      : error.message;
    $("#cards").replaceChildren(node("p", hint, "notice"));
    $("#services").replaceChildren();
    table("#recent", ["Filename", "Machine", "Status", "Updated"], [], hint);
    table("#sop-table", ["Filename", "Machine", "Type", "Uploaded", "Version", "Status", "Chunks", "Actions"], [], hint);
    table("#machine-table", ["Code", "Name", "Description", "Status", "Chunks", "Actions"], [], hint);
    table("#scenario-table", ["Filename", "Machine", "Version", "Updated", "Status", "Chunks", "Actions"], [], hint);
  }
}

async function refresh() {
  try {
    const [summary, docs, scenarioList, machineList, modeStatus] = await Promise.all([
      workspace.overview(),
      workspace.documents(),
      workspace.scenarios(),
      workspace.machines(),
      workspace.mode()
    ]);
    documents = docs;
    scenarios = scenarioList;
    machines = machineList;
    storageMode = summary.storage_mode || "local";
    loadedOnce = true;
    renderMode(modeStatus);

    setBadge("Connected", "ok");
    $("#preview-note").textContent = storageMode === "cloudinary"
      ? "Uploads are stored in Cloudinary (raw), metadata in Firestore, indexed in ChromaDB, and used by the learner. Prepacked SOPs stay unchanged."
      : storageMode === "firebase"
      ? "Uploads are stored in Firebase, indexed in ChromaDB, and used by the learner. Prepacked SOPs stay unchanged."
      : "Uploads are stored in the local catalog (data/admin_catalog.sqlite3), indexed in ChromaDB, and used by the learner. Prepacked SOPs stay unchanged.";

    const cardLabels = {
      machines:"Registered machines",
      sops:"SOP documents",
      scenarios:"Scenario files",
      indexed_chunks:"Indexed chunks",
      indexed_files:"Indexed files",
      pending_files:"Pending files",
      failed_files:"Failed files"
    };
    $("#cards").replaceChildren(...Object.entries(cardLabels).map(([key, label]) => {
      const card = node("div", undefined, "card");
      card.append(node("strong", summary[key] ?? "—"), node("span", label));
      return card;
    }));
    const storageLabel = storageMode === "cloudinary" ? "Cloudinary + Firestore" : storageMode === "firebase" ? "Firebase" : "Local catalog";
    const statuses = {...(summary.services || {}), "Storage": storageLabel, "Last indexing": date(summary.last_indexed_at)};
    $("#services").replaceChildren(...Object.entries(statuses).map(([label, value]) => {
      const item = node("div", undefined, "service");
      item.append(node("b", label), node("span", value));
      return item;
    }));
    table("#recent", ["Filename", "Machine", "Status", "Updated"], [...documents]
      .sort((a, b) => (b.updated_at || "").localeCompare(a.updated_at || "")).slice(0, 6)
      .map(r => [r.filename, r.machine_code || "—", pill(r.index_status, r.index_error || ""), date(r.updated_at)]));
    renderMachines();
    renderDocuments();
    try { await loadStorage(); }
    catch (storageError) { renderStorage(); message(storageError.message || String(storageError), true); }
  } catch (error) {
    renderDisconnectedState(error);
    throw error;
  }
}

function field(label, control) {
  const wrap = node("label", label);
  wrap.append(control);
  $("#fields").append(wrap);
  return control;
}

function input(label, value = "", type = "text") {
  const item = node("input");
  item.type = type;
  item.value = value;
  return field(label, item);
}

function setEditorError(text = "") {
  const el = $("#editor-error");
  el.textContent = text;
  el.hidden = !text;
}

function editor(title, submit) {
  $("#editor-title").textContent = title;
  setEditorError();
  $("#fields").replaceChildren();
  submitEditor = submit;
}

function machineEditor(machine = null) {
  let code, name, description, aliases;
  editor(machine ? "Edit machine" : "Add machine", async () => {
    await workspace.saveMachine({
      code: code.value.trim(),
      name: name.value.trim(),
      description: description.value.trim(),
      aliases: aliases.value.split(",").map(s => s.trim()).filter(Boolean)
    });
  });
  code = input("Machine code", machine?.code || "");
  code.required = true;
  code.readOnly = !!machine;
  code.placeholder = "VM-EXAMPLE";
  name = input("Machine name", machine?.name || "");
  name.required = true;
  description = input("Description", machine?.description || "");
  aliases = input("Aliases, separated by commas", (machine?.aliases || []).join(", "));
  $("#editor").showModal();
}

function uploadEditor(type, id = null) {
  let files, select;
  editor(id ? "Replace document" : type === "scenario" ? "Add scenario" : "Upload SOPs", async () => {
    const list = Array.from(files.files);
    if (!list.length) throw new Error("Choose a file.");
    const selectedCode = select?.value || null;
    let firstError = null;
    let anyAttempted = false;
    for (let i = 0; i < list.length; i++) {
      const file = list[i];
      const lower = file.name.toLowerCase();
      if (type === "sop" && !selectedCode && (lower.endsWith(".pdf") || lower.endsWith(".txt"))) {
        firstError = new Error("Select a machine for PDF or TXT files.");
        break;
      }
      anyAttempted = true;
      message("Uploading and indexing file " + (i + 1) + " of " + list.length + "…");
      try {
        await workspace.stage({file, machine_code: selectedCode, document_id: id});
      } catch (error) {
        firstError = error;
        break;
      }
    }
    if (firstError) {
      if (anyAttempted) await refresh().catch(() => {});
      throw firstError;
    }
  });
  if (type === "sop") {
    select = field("Machine", node("select"));
    if (!id) select.add(new Option("Auto-detect from Markdown", ""));
    machines.filter(m => m.status !== "inactive").forEach(m => select.add(new Option(m.code + " · " + m.name, m.code)));
    if (id) select.value = findDocument(id)?.machine_code || "";
  }
  files = input("Choose files", "", "file");
  files.accept = type === "scenario" ? ".json" : ".md,.pdf,.txt";
  files.multiple = !id && type === "sop";
  files.required = true;
  $("#editor").showModal();
}

$("#editor-form").addEventListener("submit", event => {
  event.preventDefault();
  const button = $("#save");
  button.disabled = true;
  setEditorError();
  run(async () => {
    try {
      await submitEditor();
      $("#editor").close();
      await refresh();
      message("Saved.");
    } catch (error) {
      setEditorError(error.message || String(error));
      throw error;
    } finally {
      button.disabled = false;
    }
  });
});

$("#cancel").addEventListener("click", () => $("#editor").close());
document.querySelectorAll("[data-tab]").forEach(b => b.addEventListener("click", () => showTab(b.dataset.tab)));
$("#search").addEventListener("input", renderDocuments);
$("#filter-type").addEventListener("change", renderDocuments);
$("#filter-machine").addEventListener("change", renderDocuments);
$("#add-machine").addEventListener("click", () => machineEditor());
$("#upload-sops").addEventListener("click", () => uploadEditor("sop"));
$("#upload-scenarios").addEventListener("click", () => uploadEditor("scenario"));
$("#refresh-storage").addEventListener("click", () => run(async () => {
  await loadStorage();
  message("Storage and index refreshed.");
}));
$("#save-mode").addEventListener("click", () => run(saveMode));
$("#about-firestore").addEventListener("click", () => openAbout("firestore"));
$("#about-storage").addEventListener("click", () => openAbout("storage"));
$("#about-close").addEventListener("click", () => $("#about-dialog").close());

const adminKey = $("#admin-key");
adminKey.value = sessionStorage.getItem("adminApiKey") || "";
function connect() {
  sessionStorage.setItem("adminApiKey", adminKey.value.trim());
  run(refresh);
}
adminKey.addEventListener("change", connect);
adminKey.addEventListener("keydown", event => {
  if (event.key === "Enter") {
    event.preventDefault();
    connect();
  }
});
$("#connect").addEventListener("click", connect);
run(refresh);
