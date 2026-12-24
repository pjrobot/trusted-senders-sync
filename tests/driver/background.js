// Test only: signs in, starts the real background script, then does what the harness asks.
import { FAILING_SAVES, NAME, PASSWORD, URL_BASE } from "./config.js";

const { driver, trustedSenders } = messenger;
const messages = new Map();
let saves = 0;
const actions = {
  list: async () => (await trustedSenders.list()).map((s) => s.email).sort(),
  set: async ({ email, trusted }) => driver.nativeSet(email, trusted),
  // What a person does on the add-on's options page. Returns the choices it offers.
  async options({ choose }) {
    const { id } = await messenger.tabs.create({ url: "/options.html" });
    let select;
    while (!select?.value && !select?.options.length) {
      await new Promise((resolve) => setTimeout(resolve, 100));
      select = messenger.extension.getViews({ type: "tab" })[0]?.document.getElementById("account");
    }
    await new Promise((resolve) => setTimeout(resolve, 300));
    const offered = [...select.options].map((o) => o.text);
    const before = select.selectedOptions[0].text;
    if (choose) {
      select.value = [...select.options].find((o) => o.text === choose).value;
      select.dispatchEvent(new Event("change"));
      await new Promise((resolve) => setTimeout(resolve, 300));
    }
    await messenger.tabs.remove(id);
    return { offered, before };
  },
  saves: async () => saves,
  forget: async () => messenger.storage.local.clear(),
  async open({ name, from }) {
    if (!messages.has(name)) {
      const local = (await messenger.accounts.list()).find((a) => a.type === "none" || a.type === "local");
      const folder = (await messenger.folders.getSubFolders(local.rootFolder.id, false)).find((f) => f.name === "Mail")
        ?? (await messenger.folders.create(local.rootFolder.id, "Mail"));
      const eml = [
        `From: ${from}`, "To: me@example.org", `Subject: ${name}`, `Message-ID: <${name}@example.org>`,
        "Date: Wed, 23 Dec 2026 12:00:00 +0000", "MIME-Version: 1.0", "Content-Type: text/html; charset=utf-8",
        "", `<html><body><img src="${URL_BASE}/images/${name}.png"></body></html>`, "",
      ].join("\r\n");
      messages.set(name, await messenger.messages.import(new File([eml], `${name}.eml`), folder.id));
    }
    await messenger.messageDisplay.open({ messageId: messages.get(name).id, location: "window" });
  },
};

await driver.setPassword(PASSWORD);
// Gmail can refuse the first save into a folder it has only just made.
const realImport = messenger.messages.import;
messenger.messages.import = async (...args) => {
  if (saves++ < FAILING_SAVES) throw new Error("refused by the test");
  return realImport(...args);
};
await import("../background.js");
let result = null;
while (true) {
  const response = await fetch(`${URL_BASE}/next/${NAME}`, { method: "POST", body: JSON.stringify(result) });
  const { action, ...args } = await response.json();
  if (action === "quit") break;
  try {
    result = { ok: (await actions[action](args)) ?? null };
  } catch (e) {
    result = { error: `${e}\n${e.stack}` };
  }
}
await driver.quit();
