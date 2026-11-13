// The Ask panel. The API key lives in the password input and in nothing else: it is read at click
// time, passed to ask(), and never written to storage, the URL, cookies or the console.
import { ask, MODELS } from "./tools.js";

let promptText = null;

async function loadPrompt() {
  if (promptText) return promptText;
  const r = await fetch(new URL("../data/prompt.md", import.meta.url));
  if (!r.ok) throw new Error(`Could not load data/prompt.md: ${r.status}`);
  return (promptText = await r.text());
}

/** doc, askFn and getPrompt default to the page's; the tests pass stand-ins. */
export function initPanel({ db, doc = document, askFn = ask, getPrompt = loadPrompt }) {
  const $ = (id) => doc.getElementById(id);
  const runs = []; // this tab only, newest first
  $("ask-model").innerHTML = MODELS.map((m) => `<option value="${m}">${m}</option>`).join("");
  const out = $("ask-out");
  const msg = $("ask-msg");
  const go = $("ask-go");
  let pending = false; // one question at a time, whether it came from Enter or the button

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
}
