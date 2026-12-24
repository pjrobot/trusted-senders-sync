// Keeps Thunderbird's trusted senders the same on every machine that uses this mailbox.
// The shared list is one message in FOLDER. Every sync merges whatever is there with this
// machine's list, so two machines writing at once only leaves two messages, which the next
// sync folds into one.
import { canonical, merge, parse, reconcile, record, serialize, tidy, trustedIn } from "./merge.js";

// Looks machine-made so that people leave it alone, and x sorts it out of the way.
const FOLDER = "x-trusted-senders-sync";
const OLD_FOLDER = "Trusted senders sync"; // 0.2.0
const SUBJECT = "Trusted senders (kept by the Trusted Senders Sync add-on)";
const POLL_MINUTES = 5;
const SETTLE_MS = 2000;
const TIMEOUT_MS = 60_000;
const RETRY_SECONDS = [5, 15, 60]; // then the next poll

const { trustedSenders } = messenger;
let list = {};
let started = false; // nothing is read or written until the person has agreed on the options page
const read = new Map(); // Message-ID -> its list: messages never change, so read each once

// One thing at a time: a change made during a sync is handled after it.
let queue = Promise.resolve();
function enqueue(task) {
  queue = queue.then(task).catch((e) => console.error("Trusted Senders Sync:", e));
  return queue;
}

function limited(promise) {
  let timer;
  const late = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error("the mail server took too long")), TIMEOUT_MS);
  });
  return Promise.race([promise, late]).finally(() => clearTimeout(timer));
}

async function trustedNow() {
  return (await trustedSenders.list()).map(({ email, at }) => ({ email: canonical(email), at }));
}

async function untrust(email) {
  // Thunderbird 162 can hold the same address with its domain written several ways.
  for (const stored of await trustedSenders.list()) {
    if (canonical(stored.email) === email) await trustedSenders.remove(stored.email);
  }
}

async function save(next) {
  list = next;
  await messenger.storage.local.set({ list });
}

async function imapAccount() {
  const { account } = await messenger.storage.local.get({ account: "" });
  // A chosen account that is gone stops the sync: the list shouldn't turn up in another mailbox.
  if (account) return (await messenger.accounts.list()).find((a) => a.id === account && a.type === "imap");
  const preferred = await messenger.accounts.getDefault();
  if (preferred?.type === "imap") return preferred;
  return (await messenger.accounts.list()).find((a) => a.type === "imap");
}

async function findFolder(account, name = FOLDER) {
  return (await messenger.folders.getSubFolders(account.rootFolder.id, false)).find((f) => f.name === name);
}

async function readLists(folder) {
  const found = [];
  let page = await messenger.messages.list(folder.id);
  while (true) {
    for (const { id, headerMessageId } of page.messages) {
      if (!read.has(headerMessageId)) {
        const raw = await limited(messenger.messages.getRaw(id, { data_format: "BinaryString" }));
        try {
          read.set(headerMessageId, parse(raw.slice(raw.search(/\r?\n\r?\n/))));
        } catch (e) {
          // Not ours, or from a newer version of the add-on: leave it alone.
          console.warn(`Trusted Senders Sync: skipping a message in "${folder.name}": ${e.message}`);
          read.set(headerMessageId, null);
        }
      }
      if (read.get(headerMessageId)) found.push({ id, headerMessageId, list: read.get(headerMessageId) });
    }
    if (!page.id) return found;
    page = await messenger.messages.continueList(page.id);
  }
}

async function writeList(folder, text) {
  const id = `${crypto.randomUUID()}@trusted-senders.invalid`;
  const eml = [
    "From: Trusted Senders Sync <noreply@trusted-senders.invalid>",
    `Subject: ${SUBJECT}`,
    `Date: ${new Date().toUTCString().replace("GMT", "+0000")}`,
    `Message-ID: <${id}>`,
    "MIME-Version: 1.0",
    "Content-Type: text/plain; charset=us-ascii",
    "",
    ...text.split("\n"),
    "",
  ].join("\r\n");
  await limited(messenger.messages.import(new File([eml], "list.eml"), folder.id, { read: true }));
}

async function sync() {
  if (!started || !navigator.onLine) return;
  const account = await imapAccount();
  if (!account) return;
  await limited(trustedSenders.refreshFolder(account.id, FOLDER));
  let folder = await findFolder(account);
  const oldFolder = await findFolder(account, OLD_FOLDER);
  if (oldFolder && !folder) {
    await limited(messenger.folders.rename(oldFolder.id, FOLDER));
    await limited(trustedSenders.refreshFolder(account.id, FOLDER));
    folder = await findFolder(account);
  }
  if (!folder) {
    if (!Object.keys(list).length) return;
    folder = await limited(messenger.folders.create(account.rootFolder.id, FOLDER));
  }

  const messages = await readLists(folder);
  // Both exist when a computer still on 0.2.0 has made the old one again. Take what it holds but
  // leave it there: that computer would only write it again, on every sync.
  let leftovers = [];
  if (await findFolder(account, OLD_FOLDER)) {
    await limited(trustedSenders.refreshFolder(account.id, OLD_FOLDER));
    leftovers = await readLists(oldFolder);
  }
  const before = list;
  const merged = merge(list, ...[...messages, ...leftovers].map((m) => m.list));
  await save(merged);
  // Only what this sync changed, so a click made meanwhile isn't undone.
  for (const [email, { trusted }] of Object.entries(merged)) {
    if (trusted !== Boolean(before[email]?.trusted)) await (trusted ? trustedSenders.add(email) : untrust(email));
  }

  // Every message read is now contained in `merged`. Keep one that already says all of it (the
  // same one on every machine), or write it; only then drop the rest.
  const text = serialize(merged);
  const keep = messages
    .filter((m) => serialize(m.list) === text)
    .sort((a, b) => (a.headerMessageId < b.headerMessageId ? -1 : 1))[0];
  if (!keep && Object.keys(merged).length) await writeList(folder, text);
  const old = messages.filter((m) => m !== keep).map((m) => m.id);
  // To the bin, not expunged: on Gmail that would leave every old copy in All Mail.
  if (old.length) await limited(messenger.messages.delete(old, { deletePermanently: false }));
}

// A save can fail for a moment, as Gmail's did into the folder just created for it. Whatever the
// failed sync got done is found and merged by the next one.
let failures = 0;
let retrying;
async function syncOrRetry() {
  clearTimeout(retrying);
  try {
    await sync();
    failures = 0;
  } catch (e) {
    const seconds = RETRY_SECONDS[failures++];
    if (seconds) retrying = setTimeout(() => enqueue(syncOrRetry), seconds * 1000);
    throw e;
  }
}

let settling;
trustedSenders.onChanged.addListener((changed) => {
  enqueue(async () => {
    if (!started) return;
    if (changed === null) {
      await restore(); // the whole list was wiped at once
      return;
    }
    // What holds now, not what the event says: when Thunderbird 163 tidies an address it adds the
    // new form and then removes the old one, which isn't someone untrusting the sender.
    const email = canonical(changed);
    const trusted = (await trustedNow()).some((s) => s.email === email);
    const next = record(list, email, trusted, Date.now());
    if (next === list) return; // our own change coming back
    await save(next);
    clearTimeout(settling);
    settling = setTimeout(() => enqueue(syncOrRetry), SETTLE_MS);
  });
});

async function restore() {
  const present = new Set((await trustedNow()).map((s) => s.email));
  for (const email of trustedIn(list)) if (!present.has(email)) await trustedSenders.add(email);
}

async function start() {
  if (started) return;
  const stored = await messenger.storage.local.get({ list: {} });
  started = true;
  await messenger.storage.local.set({ started });
  await save(reconcile(tidy(stored.list), await trustedNow(), Date.now()));
  await restore();
}

messenger.storage.onChanged.addListener((changes, area) => {
  if (area !== "local") return;
  if (changes.started?.newValue) enqueue(start);
  if (changes.started?.newValue || changes.account) enqueue(syncOrRetry);
});
messenger.alarms.onAlarm.addListener(() => enqueue(syncOrRetry));
messenger.alarms.create("sync", { periodInMinutes: POLL_MINUTES });
enqueue(async () => {
  const stored = await messenger.storage.local.get({ list: {}, started: false, welcomed: false });
  // 0.2.0 had no start button, but a list in storage means it was already syncing.
  if (stored.started || Object.keys(stored.list).length) {
    await start();
  } else if (!stored.welcomed) {
    await messenger.tabs.create({ url: "/options.html" });
    await messenger.storage.local.set({ welcomed: true });
  }
});
enqueue(syncOrRetry);
