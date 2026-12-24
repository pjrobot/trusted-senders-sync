import assert from "node:assert/strict";
import { test } from "node:test";
import { canonical, merge, parse, reconcile, record, serialize, tidy, trustedIn } from "../addon/merge.js";

const on = (at) => ({ trusted: true, at });
const off = (at) => ({ trusted: false, at });

test("merging: newest change wins, in any order, and repeating it changes nothing", () => {
  const a = { "x@e.org": on(1), "y@e.org": off(5), "t@e.org": on(3) };
  const b = { "x@e.org": off(2), "y@e.org": on(4), "z@e.org": on(1), "t@e.org": off(3) };
  const want = { "x@e.org": off(2), "y@e.org": off(5), "z@e.org": on(1), "t@e.org": off(3) };
  assert.deepEqual(merge(a, b), want);
  assert.deepEqual(merge(b, a), want);
  assert.deepEqual(merge(merge(a, b), b, a), want);
});

test("a change made here beats the one it replaces even if this clock is behind", () => {
  assert.deepEqual(record({ "x@e.org": on(100) }, "x@e.org", false, 5), { "x@e.org": off(101) });
});

test("recording what is already known changes nothing", () => {
  const list = { "x@e.org": on(1) };
  assert.equal(record(list, "x@e.org", true, 9), list);
  assert.equal(record(list, "unknown@e.org", false, 9), list);
});

test("reconcile finds what changed while the add-on was off", () => {
  const list = { "kept@e.org": on(1), "gone@e.org": on(1) };
  assert.deepEqual(reconcile(list, [{ email: "kept@e.org", at: 1 }, { email: "new@e.org", at: 7 }], 9),
    { "kept@e.org": on(1), "gone@e.org": off(9), "new@e.org": on(7) });
});

test("a list that vanished whole is a loss, not a removal", () => {
  const list = { "x@e.org": on(1) };
  assert.equal(reconcile(list, [], 9), list);
});

test("an address is kept as Thunderbird 163 stores it, however an earlier version wrote it", () => {
  assert.equal(canonical("Some.One@Example.ORG"), "Some.One@example.org");
  assert.equal(canonical("@Example.ORG"), "@example.org");
  assert.equal(canonical("x@bücher.example"), "x@xn--bcher-kva.example");
  assert.equal(canonical("x@b%C3%BCcher.example"), "x@xn--bcher-kva.example");
  assert.equal(canonical("50%off@e.org"), "50%off@e.org");
  assert.equal(canonical("x@100%.example"), "x@100%.example");
});

test("two ways of writing an address become one, and the newer wins", () => {
  const list = { "x@E.org": on(1), "x@e.org": off(2), "y@E.ORG": on(3) };
  assert.deepEqual(tidy(list), { "x@e.org": off(2), "y@e.org": on(3) });
  // An older add-on's message that says the same thing is kept, not rewritten back and forth.
  assert.equal(serialize(parse(serialize(list))), serialize(tidy(list)));
});

test("the message survives a round trip, keeps case, and is plain ASCII", () => {
  const list = { "Mixed.Case@e.org": on(1), "mixed.case@e.org": off(2), "jürgen@e.org": on(3), "@e.org": on(4) };
  assert.deepEqual(parse(serialize(list)), list);
  assert.match(serialize(list), /^[\x20-\x7e\n]*$/);
  assert.deepEqual(trustedIn(list), ["@e.org", "Mixed.Case@e.org", "jürgen@e.org"]);
});

test("anything else is refused", () => {
  for (const text of ["hello", '{"version": 2, "senders": {}}', '{"version": 1}',
    '{"version": 1, "senders": {"x@e.org": {"trusted": "yes", "at": 1}}}',
    '{"version": 1, "senders": {"no address": {"trusted": true, "at": 1}}}']) {
    assert.throws(() => parse(text));
  }
});
