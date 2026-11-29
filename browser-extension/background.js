// Sends the URL and title of the active tab of the focused window to the
// local agent (POST http://127.0.0.1:<port>/context).
const api = globalThis.browser ?? globalThis.chrome;
let lastSent = "";

async function agentUrl() {
  const { port = 8765 } = await api.storage.local.get("port");
  return `http://127.0.0.1:${port}/context`;
}

async function report(tab) {
  if (!tab) return;
  const payload = JSON.stringify({ url: tab.url ?? "", title: tab.title ?? "" });
  if (payload === lastSent) return;
  lastSent = payload;
  try {
    await fetch(await agentUrl(), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: payload,
    });
  } catch (e) {
    lastSent = ""; // agent not running - retry on the next event
  }
}

async function reportActive() {
  const [tab] = await api.tabs.query({ active: true, lastFocusedWindow: true });
  await report(tab);
}

api.tabs.onActivated.addListener(reportActive);
api.tabs.onUpdated.addListener((_id, change, tab) => {
  if (tab.active && (change.url || change.title || change.status === "complete")) reportActive();
});
api.windows.onFocusChanged.addListener((windowId) => {
  // Browser lost focus: clear the URL so the dashboard leaves the web screen
  // even on systems where the agent cannot detect the active window.
  if (windowId === api.windows.WINDOW_ID_NONE) report({ url: "", title: "" });
  else reportActive();
});
api.runtime.onStartup?.addListener(reportActive);
api.runtime.onInstalled?.addListener(reportActive);
// Service workers can be suspended; re-report periodically while alive.
setInterval(() => { lastSent = ""; reportActive(); }, 30000);
