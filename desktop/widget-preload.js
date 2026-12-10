/* The widget page's one way to talk to the shell: its own Hide button
 * (Krzysztof, 2026-12-10 - a button rather than another global shortcut).
 * Exposed only to the widget window; in a browser the page sees nothing and
 * shows no button. */
const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("noisyShell", {
  hideWidget: () => ipcRenderer.send("widget:hide"),
});
