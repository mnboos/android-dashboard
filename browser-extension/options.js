const api = globalThis.browser ?? globalThis.chrome;
const input = document.getElementById("port");
api.storage.local.get("port").then(({ port = 8765 }) => { input.value = port; });
document.getElementById("save").addEventListener("click", async () => {
  await api.storage.local.set({ port: Number(input.value) || 8765 });
  document.getElementById("status").textContent = "Saved";
});
