#!/usr/bin/env python3
"""The add-on in several real Thunderbirds sharing one mailbox."""
import unittest

from harness import OTHER_USER, USER, Mailbox, Thunderbirds, missing, wait_until


def at(name):
    return f"{name}@example.org"


@unittest.skipIf(missing(), f"needs {' and '.join(missing())}")
class Sync(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.mailbox = Mailbox()
        self.addCleanup(self.mailbox.stop)
        self.birds = Thunderbirds(self.mailbox)
        self.addCleanup(self.birds.close)

    def assertAll(self, names, senders):
        want = sorted(senders)
        if not wait_until(lambda: all(self.birds.senders(n) == want for n in names), 30):
            state = {n: self.birds.senders(n) for n in names}
            self.fail(f"want {want}\ngot {state}\nmailbox {self.mailbox.messages()}\n"
                      + "\n".join(f"--- {n}\n{self.birds.log(n)}" for n in names))

    def assertOneMessage(self):
        self.assertTrue(wait_until(lambda: len(self.mailbox.messages()) == 1), self.mailbox.messages())
        self.assertIn("\\Seen", self.mailbox.messages()[0][0])

    def test_two_machines(self):
        birds = self.birds
        birds.start("a", "b")

        # Both write their first list at the same moment, before the folder exists.
        birds.trust("a", at("a1"), "Mixed.Case@Example.org")
        birds.trust("b", at("b1"))
        both = {at("a1"), "Mixed.Case@Example.org", at("b1")}
        self.assertAll("ab", both)
        self.assertOneMessage()

        # A removal reaches the other machine and stays removed.
        birds.trust("a", at("b1"), trusted=False)
        both.remove(at("b1"))
        self.assertAll("ab", both)

        # Different changes on both at once.
        birds.trust("a", at("a2"), at("a3"))
        birds.trust("b", at("b2"))
        birds.trust("b", at("a1"), trusted=False)
        both = both - {at("a1")} | {at("a2"), at("a3"), at("b2")}
        self.assertAll("ab", both)
        self.assertOneMessage()

        # b is off while a changes things, and loses its own list: it catches up, a loses nothing.
        birds.quit("b")
        birds.trust("a", at("a4"))
        birds.trust("a", at("a2"), trusted=False)
        both = both - {at("a2")} | {at("a4")}
        for path in birds.profile("b").glob("permissions.sqlite*"):
            path.unlink()
        birds.start("b")
        self.assertAll("ab", both)

        # A message that isn't a list is left alone.
        with self.mailbox.connect() as imap:
            imap.append('"Trusted senders sync"', "(\\Seen)", None, b"Subject: hi\r\nMessage-ID: <x@y>\r\n\r\nnot a list\r\n")

        # A reinstall starts empty and gets everything.
        birds.start("c")
        birds.trust("c", at("c1"))
        both.add(at("c1"))
        self.assertAll("abc", both)
        self.assertTrue(wait_until(lambda: len(self.mailbox.messages()) == 2), self.mailbox.messages())
        self.assertTrue(any("not a list" in text for _, text in self.mailbox.messages()))

    def test_first_run_with_senders_already_trusted(self):
        birds = self.birds
        birds.start("a")
        birds.trust("a", at("old"), at("removed"))
        self.assertAll("a", {at("old"), at("removed")})
        self.assertOneMessage()
        # As if the add-on were only now installed on a machine with its own list.
        birds.start("b")
        self.assertAll("b", {at("old"), at("removed")})
        birds.tell("b", "forget")
        birds.quit("b")
        birds.trust("a", at("removed"), trusted=False)
        self.assertAll("a", {at("old")})
        birds.start("b")
        # The removal is newer than b's trust, so it wins there too.
        self.assertAll("ab", {at("old")})
        self.assertOneMessage()

    def test_a_failed_save_is_retried_before_the_next_poll(self):
        birds = Thunderbirds(self.mailbox, poll_seconds=300, failing_saves=1)
        self.addCleanup(birds.close)
        birds.start("a")
        birds.trust("a", at("a1"))
        self.assertTrue(wait_until(lambda: birds.tell("a", "saves") >= 1, 15), "it never tried to save")
        self.assertEqual(self.mailbox.messages(), [])
        self.assertTrue(wait_until(self.mailbox.messages, 20), "the save was not tried again")
        self.assertOneMessage()
        self.assertIn(at("a1"), self.mailbox.messages()[0][1])
        self.assertEqual(birds.tell("a", "saves"), 2)

    def test_the_list_goes_to_the_chosen_account(self):
        birds = Thunderbirds(self.mailbox, second_account=True)
        self.addCleanup(birds.close)
        birds.start("a")
        birds.trust("a", at("a1"))
        self.assertOneMessage()
        self.assertEqual(self.mailbox.messages(user=OTHER_USER), [])

        page = birds.tell("a", "options", choose=OTHER_USER)
        self.assertEqual(page, {"offered": ["the default account", USER, OTHER_USER], "before": "the default account"})
        self.assertTrue(wait_until(lambda: self.mailbox.messages(user=OTHER_USER)), birds.log("a"))
        birds.trust("a", at("a2"))
        self.assertTrue(wait_until(lambda: any(at("a2") in m[1] for m in self.mailbox.messages(user=OTHER_USER))))
        self.assertNotIn(at("a2"), self.mailbox.messages()[0][1])

        # The choice survives a restart.
        birds.quit("a")
        birds.start("a")
        self.assertEqual(birds.tell("a", "options", choose=None)["before"], OTHER_USER)


if __name__ == "__main__":
    unittest.main()
