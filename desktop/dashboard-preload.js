/* The dashboard page's one way to talk to the shell: its "Show widget"
 * button (Krzysztof, 2026-12-11 - in place of the browser-era Float button).
 * Exposed only to the dashboard window; in a browser the page sees nothing
 * and shows no button. */
const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("noisyShell", {
  showWidget: () => ipcRenderer.send("widget:show"),
});
