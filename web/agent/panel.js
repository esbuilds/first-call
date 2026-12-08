// The Ask panel. The API key lives in the password input and in nothing else: it is read at click
// time, passed to ask(), and never written to storage, the URL, cookies or the console.
// With no key in the field, the panel also lists recorded questions (replay.js): a click runs the
// recorded tool calls again in this tab and shows the recorded answer, labelled as a recording.
// Under either kind of answer, chips show the graph's verdict on each system it names (checkClaims):
// computed when the answer is shown, beside the text, which is never changed.
// After an answer that ran downstream_call_list, the graph's list sits beneath it (rerun in this tab from
// the call's input) with a count of how many of its systems the answer names by PWSID (listLine).
import { ask, checkClaims, chipText, claimStart, runTool, MODELS } from "./tools.js";
import { loadIndex, replayById, stepLine, answerLabel, pageLoader } from "./replay.js";

let promptText = null;

/** How many of a call list's rows text names by PWSID: {named, n, said, line}. said is the set of row PWSIDs named. */
export function listLine(text, rows) {
  const inText = new Set((String(text).match(/\bNC\d{7}\b/gi) ?? []).map((p) => p.toUpperCase()));
  const said = new Set(rows.map((r) => r.pwsid).filter((p) => inText.has(p)));
  return { named: said.size, n: rows.length, said, line: `The model named ${said.size} of these ${rows.length}. The list is the graph's.` };
}

async function loadPrompt() {
  if (promptText) return promptText;
  const r = await fetch(new URL("../data/prompt.md", import.meta.url));
  if (!r.ok) throw new Error(`Could not load data/prompt.md: ${r.status}`);
  return (promptText = await r.text());
}

/**
 * doc, askFn, getPrompt, loader and search default to the page's; the tests pass stand-ins.
 * showRun(run) opens a chip's reach_check_row run; the page's Cypher drawer listens for "firstcall:run".
 * Returns {replaysReady}: a promise that settles once the recorded questions are listed (or hidden).
 */
export function initPanel({ db, doc = document, askFn = ask, getPrompt = loadPrompt, loader = pageLoader,
  search = globalThis.location?.search ?? "", showRun = (run) => doc.dispatchEvent(new CustomEvent("firstcall:run", { detail: run })) }) {
  const $ = (id) => doc.getElementById(id);
  const runs = []; // this tab only, newest first
  $("ask-model").innerHTML = MODELS.map((m) => `<option value="${m}">${m}</option>`).join("");
  const out = $("ask-out");
  const msg = $("ask-msg");
  const go = $("ask-go");
  let pending = false; // one question at a time, whether it came from Enter or the button
  const checks = $("ask-checks"); // absent in a page without the chip row: then no checks run

  function clearChecks() {
    if (!checks) return;
    checks.replaceChildren();
    checks.hidden = true;
  }

  // The chips for one answer: problems first; with more than 8, the ones with a path fold away.
  async function drawChecks(text, calls) {
    const start = checks && claimStart(calls);
    if (!start) return;
    let chips;
    try {
      chips = await checkClaims(db, start.startId, text, { includeEmergency: start.includeEmergency });
    } catch {
      return; // a failed check shows no chips; the answer is untouched either way
    }
    if (!chips.length) return;
    const kind = { path: "path", "no path": "nopath", "not checked": "unchecked" };
    const chip = (c) => {
      const li = doc.createElement("li");
      const el = doc.createElement(c.run ? "button" : "span");
      if (c.run) {
        el.type = "button";
        el.title = "Open the reach_check_row run that decided this";
        el.addEventListener("click", () => showRun(c.run));
      }
      el.className = `chip ${kind[c.status]}`;
      el.textContent = chipText(c);
      li.append(el);
      return li;
    };
    const count = (s) => chips.filter((c) => c.status === s).length;
    const head = doc.createElement("p");
    head.className = "ask-checks-head";
    head.textContent = `Checked against the graph with reach_check_row from ${start.startId}: `
      + [[count("path"), "with a path"], [count("no path"), "with no path"], [count("not checked"), "not checked"]]
        .filter(([n]) => n).map(([n, s]) => `${n} ${s}`).join(", ") + ".";
    const problems = chips.filter((c) => c.status !== "path"), paths = chips.filter((c) => c.status === "path");
    const ul = doc.createElement("ul");
    const parts = [head, ul];
    if (chips.length <= 8) ul.append(...[...problems, ...paths].map(chip));
    else {
      ul.append(...problems.map(chip));
      const more = doc.createElement("details"), sum = doc.createElement("summary"), list = doc.createElement("ul");
      sum.textContent = `${paths.length} with a path`;
      list.append(...paths.map(chip));
      more.append(sum, list);
      parts.push(more);
    }
    checks.replaceChildren(...parts);
    checks.hidden = false;
  }

  // The graph's list under an answer whose calls include downstream_call_list (the last one that ran).
  let listBox = $("ask-list");
  function clearList() {
    if (!listBox) return;
    listBox.replaceChildren();
    listBox.hidden = true;
  }
  async function drawList(text, calls) {
    const call = [...calls].reverse().find((c) => (c.tool ?? c.name) === "downstream_call_list" && !c.error);
    if (!call) return;
    let res;
    try {
      res = await runTool(db, "downstream_call_list", call.input ?? {});
    } catch {
      return; // a call that no longer runs shows no list; the answer is untouched either way
    }
    if (!res.rows?.length) return;
    if (!listBox) {
      if (!out.after) return; // a page without a place for it
      listBox = doc.createElement("div");
      listBox.id = "ask-list";
      out.after(listBox);
    }
    const { line, said } = listLine(text, res.rows);
    const head = doc.createElement("p");
    head.className = "ask-list-head";
    head.textContent = line;
    const more = doc.createElement("details"), sum = doc.createElement("summary"), ol = doc.createElement("ol");
    more.open = res.rows.length <= 20;
    sum.textContent = `The graph's call list, ${res.rows.length} systems: river systems in the order the river reaches their intakes, buyers under their sellers`;
    ol.append(...res.rows.map((r) => {
      const li = doc.createElement("li");
      li.textContent = `${r.name} (${r.pwsid})`;
      if (said.has(r.pwsid)) li.className = "named";
      return li;
    }));
    more.append(sum, ol);
    listBox.replaceChildren(head, more);
    listBox.hidden = false;
  }

  function renderRuns() {
    const list = $("ask-runs");
    list.hidden = !runs.length;
    list.replaceChildren(...runs.map((r) => {
      const li = doc.createElement("li");
      li.textContent = `${r.started_at.slice(11, 19)} UTC: ${r.question} (${r.query}; ${r.result_summary})`;
      return li;
    }));
  }

  async function submit() {
    if (pending) return;
    const question = $("ask-q").value.trim();
    const apiKey = $("ask-key").value.trim();
    if (!question) return;
    msg.classList.remove("error");
    out.textContent = "";
    clearReplay();
    clearChecks();
    clearList();
    if (!apiKey) {
      msg.textContent = "Paste an Anthropic API key above. It is only needed for this panel.";
      msg.classList.add("error");
      return;
    }
    pending = true;
    go.disabled = true;
    const t0 = Date.now();
    const tick = () => { msg.textContent = `Waiting for the model, ${Math.round((Date.now() - t0) / 1000)} s`; };
    tick();
    const timer = setInterval(tick, 1000);
    try {
      const res = await askFn(question, { apiKey, model: $("ask-model").value, db, prompt: await getPrompt() });
      if (res.error) {
        msg.textContent = res.error;
        msg.classList.add("error");
      } else {
        msg.textContent = res.toolCalls.length
          ? `Ran ${res.toolCalls.map((c) => c.name).join(", ")} in this tab.`
          : "Answered without running a query.";
        out.textContent = res.text;
        runs.unshift(res.run);
        renderRuns();
        await drawChecks(res.text, res.toolCalls);
        await drawList(res.text, res.toolCalls);
      }
    } catch (err) {
      msg.textContent = String(err.message).replace(/\s+/g, " ");
      msg.classList.add("error");
    } finally {
      clearInterval(timer);
      pending = false;
      go.disabled = false;
    }
  }

  $("ask-go").addEventListener("click", submit);
  $("ask-q").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); }
  });

  // ---------------------------------------------------------------- recorded questions (no key)
  const box = $("ask-replays"); // absent in a page without the replay markup: then nothing below runs
  const steps = $("ask-replay-steps");
  const label = $("ask-replay-label");
  let index = [];

  // A replayed answer never stays on screen as if it were a live one: any new question clears it.
  function clearReplay() {
    if (!box) return;
    steps.textContent = "";
    label.textContent = "";
    steps.hidden = label.hidden = true;
    out.classList.remove("replayed");
  }

  // The list shows only while the key field is empty. With a key the panel is as it was.
  function showList() {
    if (box) box.hidden = !index.length || $("ask-key").value.trim() !== "";
  }

  async function replay(entry) {
    if (pending) return;
    pending = true;
    go.disabled = true;
    msg.classList.remove("error");
    out.textContent = "";
    clearReplay();
    clearChecks();
    clearList();
    msg.textContent = "Running the recorded queries in this tab.";
    try {
      const r = await replayById(db, entry, loader);
      steps.textContent = r.steps.map((s) => stepLine(s, r.rec)).join("\n");
      steps.hidden = !r.steps.length;
      label.textContent = answerLabel(r.rec);
      label.hidden = false;
      out.classList.add("replayed");
      out.textContent = r.rec.answer;
      await drawChecks(r.rec.answer, r.rec.steps);
      await drawList(r.rec.answer, r.rec.steps);
      msg.textContent = "Replayed a recording. No model was called.";
    } catch (err) {
      msg.textContent = String(err.message).replace(/\s+/g, " ");
      msg.classList.add("error");
    } finally {
      pending = false;
      go.disabled = false;
    }
  }

  async function initReplays() {
    if (!box) return;
    index = await loadIndex(loader);
    $("ask-replay-list").replaceChildren(...index.map((entry) => {
      const li = doc.createElement("li");
      const b = doc.createElement("button");
      b.type = "button";
      b.className = "linkbtn";
      b.textContent = entry.question;
      b.addEventListener("click", () => replay(entry));
      li.append(b);
      return li;
    }));
    showList();
    $("ask-key").addEventListener("input", showList);
    // ?ask=<id> opens the panel and replays that recording.
    const want = new URLSearchParams(search).get("ask");
    const entry = want && index.find((e) => e.id === want);
    if (entry) {
      $("ask").open = true;
      await replay(entry);
    }
  }

  // Replays are an extra: if they fail to start, the list stays hidden and the panel works as before.
  const replaysReady = initReplays().catch(() => { if (box) box.hidden = true; });
  return { replaysReady };
}
