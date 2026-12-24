// The shared list and how copies of it combine. No Thunderbird calls here (tests/merge.test.mjs).
//
// A list maps each address, exactly as Thunderbird stores it, to { trusted, at }: the last
// change made to it and when (ms). Untrusted addresses stay in, or another machine's older
// "trusted" would bring them back.

export const VERSION = 1;

/** The newer change to each address wins; at the same instant, untrusting does. */
export function merge(...lists) {
  const merged = {};
  for (const list of lists) {
    for (const [email, entry] of Object.entries(list)) {
      const other = merged[email];
      if (!other || entry.at > other.at || (entry.at === other.at && !entry.trusted)) {
        merged[email] = { trusted: entry.trusted, at: entry.at };
      }
    }
  }
  return merged;
}

/** Records a change made on this machine. Never older than the one it replaces, whatever the clock says. */
export function record(list, email, trusted, now) {
  if (Boolean(list[email]?.trusted) === trusted) return list;
  return { ...list, [email]: { trusted, at: Math.max(now, (list[email]?.at ?? 0) + 1) } };
}

/**
 * Catches up with changes made while the add-on wasn't running. `current` is Thunderbird's
 * list, [{ email, at }]. If it is empty but shouldn't be, the profile lost it (a deleted or
 * damaged permissions.sqlite): that is not someone untrusting everybody, so nothing is recorded.
 */
export function reconcile(list, current, now) {
  let result = list;
  for (const { email, at } of current) result = record(result, email, true, at);
  if (current.length) {
    const present = new Set(current.map((c) => c.email));
    for (const email of trustedIn(list)) {
      if (!present.has(email)) result = record(result, email, false, now);
    }
  }
  return result;
}

export function trustedIn(list) {
  return Object.keys(list).filter((email) => list[email].trusted).sort();
}

/** One entry per line, sorted, so equal lists are equal text and the message can be read by eye. */
export function serialize(list) {
  const ascii = (value) =>
    JSON.stringify(value).replace(/[\u007f-\uffff]/g, (c) => `\\u${c.charCodeAt(0).toString(16).padStart(4, "0")}`);
  const lines = Object.keys(list).sort().map((email) => {
    const { trusted, at } = list[email];
    return `${ascii(email)}: ${JSON.stringify({ trusted, at })}`;
  });
  return `{"version": ${VERSION}, "senders": {\n${lines.join(",\n")}\n}}`;
}

/** Throws on anything that isn't a list this version understands. */
export function parse(text) {
  const { version, senders } = JSON.parse(text);
  if (version !== VERSION) throw new Error(`unsupported version ${version}`);
  if (senders === null || typeof senders !== "object" || Array.isArray(senders)) throw new Error("no senders");
  for (const [email, entry] of Object.entries(senders)) {
    if (!/^[^\s@]+@[^\s@]+$/.test(email) || typeof entry?.trusted !== "boolean" || !Number.isSafeInteger(entry.at)) {
      throw new Error("bad entry");
    }
  }
  return senders;
}
