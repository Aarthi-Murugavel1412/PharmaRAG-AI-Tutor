"use strict";

const $ = selector => document.querySelector(selector);
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
const timestamp = () => new Date().toISOString();
const node = (tag, text, className) => {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
};

// Standalone examples stay in this tab. A host can supply a workspace adapter.
class PreviewWorkspace {
  constructor() {
    this.machineRows = [
      {id:"VM-DEMO", code:"VM-DEMO", name:"Demo Dryer", description:"Sample machine", aliases:["dryer"], status:"active"},
      {id:"VM-SAMPLE", code:"VM-SAMPLE", name:"Sample Mill", description:"Sample machine", aliases:["mill"], status:"active"}
    ];
    this.rows = [
      {id:"demo-sop", type:"sop", filename:"demo_dryer.md", machine_code:"VM-DEMO", version:1, index_status:"indexed", chunk_count:2},
      {id:"sample-sop", type:"sop", filename:"sample_mill.md", machine_code:"VM-SAMPLE", version:1, index_status:"pending", chunk_count:0},
      {id:"demo-scenario", type:"scenario", filename:"demo_scenario.json", machine_code:"VM-DEMO", version:1, index_status:"indexed", chunk_count:2}
    ];
    this.files = new Map(this.rows.map(row => [row.id, new Blob([
      row.type === "scenario" ? JSON.stringify({id:"demo-scenario", title:"Demo scenario", machineCode:row.machine_code}, null, 2)
        : "# Sample document\n\n## Overview\nPreview content only.\n"
    ], {type:row.type === "scenario" ? "application/json" : "text/markdown"})]));
    this.rows.forEach(row => { row.updated_at = timestamp(); });
  }
  async documents() { return this.rows.map(row => ({...row})); }
  async machines() {
    return this.machineRows.map(row => ({...row, chunk_count:this.rows.filter(d => d.machine_code === row.code)
      .reduce((n, d) => n + (d.chunk_count || 0), 0)}));
  }
  async overview() {
    const active = this.rows.filter(r => r.index_status !== "archived");
    return {machines:this.machineRows.length, sops:active.filter(r => r.type === "sop").length,
      scenarios:active.filter(r => r.type === "scenario").length,
      indexed_chunks:active.reduce((n, r) => n + r.chunk_count, 0),
      indexed_files:active.filter(r => r.index_status === "indexed").length,
      pending_files:active.filter(r => r.index_status === "pending").length,
      failed_files:active.filter(r => r.index_status === "failed").length,
      last_indexed_at:this.lastIndexed || null,
      services:{ChromaDB:"Preview", Firebase:"Not connected", Ollama:"Not checked"}};
  }
  async stage({file, machine_code, document_id, type}) {
    const previous = this.rows.find(r => r.id === document_id);
    if (document_id && !previous) throw new Error("Document was not found.");
    if (type === "sop" && !machine_code) throw new Error("Choose a machine.");
    if (type === "scenario") {
      const scenario = JSON.parse(await file.text());
      machine_code = scenario.machineCode || machine_code;
    }
    const row = {...previous, id:document_id || uid(), type, filename:file.name, machine_code,
      version:(previous?.version || 0) + 1, index_status:"pending", chunk_count:previous?.chunk_count || 0,
      updated_at:timestamp()};
    this.rows = this.rows.filter(r => r.id !== row.id).concat(row);
    this.files.set(row.id, file);
    return row;
  }
  async process(id) {
    const row = this.rows.find(r => r.id === id);
    if (!row) throw new Error("Document was not found.");
    row.index_status = "indexed";
    row.chunk_count = row.type === "scenario" ? 2 : 1;
    row.last_indexed_at = this.lastIndexed = timestamp();
    return row;
  }
  async archive(id) {
    const row = this.rows.find(r => r.id === id);
    if (!row) throw new Error("Document was not found.");
    row.index_status = "archived"; row.chunk_count = 0;
    return row;
  }
  async readDocument(id) {
    if (!this.files.has(id)) throw new Error("Document was not found.");
    return this.files.get(id);
  }
  async saveMachine({code, name, description, aliases}) {
    if (!/^VM-[A-Z0-9]+(?:-[A-Z0-9]+)*$/.test(code) || !name.trim()) throw new Error("Enter a machine code and name.");
    const old = this.machineRows.find(m => m.code === code);
    const row = {id:code, code, name, description, aliases, status:old?.status || "active"};
    this.machineRows = this.machineRows.filter(m => m.code !== code).concat(row);
    return row;
  }
  async deactivateMachine(code) {
    const row = this.machineRows.find(m => m.code === code);
    if (!row) throw new Error("Machine was not found.");
    row.status = "inactive";
    return row;
  }
}

const preview = !window.adminWorkspaceAdapter;
const workspace = window.adminWorkspaceAdapter || new PreviewWorkspace();
if (!preview) {
  $("#environment").textContent = "Workspace";
  $("#preview-note").hidden = true;
}
let documents = [], machines = [], currentTab = "overview", submitEditor = null;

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
function pill(status) {
  const safe = status || "unknown";
  return node("span", safe.replaceAll("_", " "), "pill " + safe);
}
function table(target, headings, rows) {
  const container = $(target);
  container.replaceChildren();
  if (!rows.length) { container.append(node("p", "No matching records.", "notice")); return; }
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
function showTab(tab) {
  currentTab = tab;
  document.querySelectorAll(".page").forEach(p => { p.hidden = p.id !== tab; });
  document.querySelectorAll("[data-tab]").forEach(b => {
    if (b.dataset.tab === tab) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  });
}
async function fileAction(id, download) {
  const row = documents.find(d => d.id === id);
  const blob = await workspace.readDocument(id);
  const url = URL.createObjectURL(blob);
  const link = node("a");
  link.href = url;
  if (download) { link.download = row.filename; link.click(); }
  else { link.target = "_blank"; link.click(); }
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}
async function process(id) {
  message("Indexing document…");
  await workspace.process(id);
  await refresh();
  message(preview ? "Preview indexing simulated." : "Indexing completed.");
}
async function archive(id) {
  if (!window.confirm("Archive this document and remove its indexed chunks?")) return;
  await workspace.archive(id, true);
  await refresh(); message("Document archived.");
}
function documentActions(row) {
  return actions(
    actionButton("Open", () => fileAction(row.id, false)),
    actionButton("Download", () => fileAction(row.id, true)),
    actionButton("Replace", () => uploadEditor(row.type, row.id)),
    actionButton("Index", () => process(row.id)),
    actionButton("Archive", () => archive(row.id), true)
  );
}
function renderDocuments() {
  const search = $("#search").value.trim().toLowerCase();
  const code = $("#filter-machine").value;
  const sops = documents.filter(r => r.type === "sop" && (!code || r.machine_code === code) &&
    (r.filename + " " + (r.machine_code || "")).toLowerCase().includes(search));
  const row = r => [r.filename, r.machine_code, r.filename.split(".").pop().toUpperCase(),
    date(r.uploaded_at), r.version, pill(r.index_status), r.chunk_count || 0, documentActions(r)];
  table("#sop-table", ["Filename", "Machine", "Type", "Uploaded", "Version", "Status", "Chunks", "Actions"], sops.map(row));
  table("#scenario-table", ["Filename", "Machine", "Version", "Status", "Actions"],
    documents.filter(r => r.type === "scenario").map(r => [r.filename, r.machine_code, r.version,
      pill(r.index_status), documentActions(r)]));
}
function renderMachines() {
  table("#machine-table", ["Code", "Name", "Description", "Status", "Chunks", "Actions"],
    machines.map(m => [m.code, m.name, m.description || "", pill(m.status), m.chunk_count || 0, actions(
      actionButton("Edit", () => machineEditor(m)),
      actionButton("Deactivate", async () => {
        if (!window.confirm("Deactivate this machine?")) return;
        await workspace.deactivateMachine(m.code, true); await refresh(); message("Machine deactivated.");
      }, true)
    )]));
  const filter = $("#filter-machine"), selected = filter.value;
  filter.replaceChildren(new Option("All machines", ""));
  machines.forEach(m => filter.add(new Option(m.code + " · " + m.name, m.code)));
  filter.value = selected;
}
async function refresh() {
  const [summary, docs, machineList] = await Promise.all([
    workspace.overview(), workspace.documents(), workspace.machines()
  ]);
  documents = docs; machines = machineList;
  const cardLabels = {machines:"Registered machines", sops:"SOP documents", scenarios:"Scenario files",
    indexed_chunks:"Indexed chunks", indexed_files:"Indexed files", pending_files:"Pending files", failed_files:"Failed files"};
  $("#cards").replaceChildren(...Object.entries(cardLabels).map(([key, label]) => {
    const card = node("div", undefined, "card");
    card.append(node("strong", summary[key] ?? "—"), node("span", label)); return card;
  }));
  const statuses = {...(summary.services || {}), "Last indexing":date(summary.last_indexed_at)};
  $("#services").replaceChildren(...Object.entries(statuses).map(([label, value]) => {
    const item = node("div", undefined, "service");
    item.append(node("b", label), node("span", value)); return item;
  }));
  table("#recent", ["Filename", "Machine", "Status", "Updated"], [...documents]
    .sort((a,b) => (b.updated_at || "").localeCompare(a.updated_at || "")).slice(0, 6)
    .map(r => [r.filename, r.machine_code, pill(r.index_status), date(r.updated_at)]));
  renderMachines(); renderDocuments();
}
function field(label, control) {
  const wrap = node("label", label);
  wrap.append(control); $("#fields").append(wrap); return control;
}
function input(label, value = "", type = "text") {
  const item = node("input"); item.type = type; item.value = value;
  return field(label, item);
}
function editor(title, submit) {
  $("#editor-title").textContent = title;
  $("#fields").replaceChildren(); submitEditor = submit;
}
function machineEditor(machine = null) {
  let code, name, description, aliases;
  editor(machine ? "Edit machine" : "Add machine", async () => {
    await workspace.saveMachine({code:code.value.trim(), name:name.value.trim(),
      description:description.value.trim(), aliases:aliases.value.split(",").map(s => s.trim()).filter(Boolean)});
  });
  code = input("Machine code", machine?.code || ""); code.required = true; code.readOnly = !!machine;
  name = input("Machine name", machine?.name || ""); name.required = true;
  description = input("Description", machine?.description || "");
  aliases = input("Aliases, separated by commas", (machine?.aliases || []).join(", "));
  $("#editor").showModal();
}
function uploadEditor(type, id = null) {
  let files, select;
  editor(id ? "Replace document" : type === "scenario" ? "Add scenario" : "Upload SOPs", async () => {
    const list = Array.from(files.files);
    if (!list.length) throw new Error("Choose a file.");
    for (let i = 0; i < list.length; i++) {
      message("Processing file " + (i + 1) + " of " + list.length + "…");
      const row = await workspace.stage({file:list[i], machine_code:select?.value || null, document_id:id, type});
      await workspace.process(row.id);
    }
  });
  if (type === "sop") {
    select = field("Machine", node("select"));
    machines.filter(m => m.status !== "inactive").forEach(m => select.add(new Option(m.code + " · " + m.name, m.code)));
    if (id) select.value = documents.find(d => d.id === id)?.machine_code || "";
  }
  files = input("Choose files", "", "file");
  files.accept = type === "scenario" ? ".json" : ".md,.pdf";
  files.multiple = !id && type === "sop"; files.required = true;
  $("#editor").showModal();
}
$("#editor-form").addEventListener("submit", event => {
  event.preventDefault();
  const button = $("#save"); button.disabled = true;
  run(async () => {
    try {
      await submitEditor(); $("#editor").close(); await refresh(); message(preview ? "Preview updated." : "Workspace updated.");
    } finally { button.disabled = false; }
  });
});
$("#cancel").addEventListener("click", () => $("#editor").close());
document.querySelectorAll("[data-tab]").forEach(b => b.addEventListener("click", () => showTab(b.dataset.tab)));
$("#search").addEventListener("input", renderDocuments);
$("#filter-machine").addEventListener("change", renderDocuments);
$("#add-machine").addEventListener("click", () => machineEditor());
$("#upload-sops").addEventListener("click", () => uploadEditor("sop"));
$("#upload-scenarios").addEventListener("click", () => uploadEditor("scenario"));
run(refresh);
