# In-page Ask panel: request timeout

The plan set a 30 s per-request timeout. The page now allows 120 s per request, still non-streaming.

Why: the final turn for the Asheboro question writes about 77 rows plus a notice, roughly 4 to 5 thousand output tokens, which a non-streaming request cannot reliably finish in 30 s. A 120 s limit still guarantees the panel never hangs. The preamble also asks for a compact call sheet (river systems in full, buyers grouped under their seller one line each, one notice template) to keep the turn short, and the panel shows elapsed seconds while it waits. See `TIMEOUT_MS` in `web/agent/tools.js`.

The panel is loaded with a dynamic `import()` after the map and call list are ready, so a failure in the agent code hides the panel and cannot break the page.
