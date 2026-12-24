#!/usr/bin/env python3
"""The add-on in several real Thunderbirds sharing one mailbox."""
import re
import time
import unittest

from harness import OLD_FOLDER, OTHER_USER, POLL_SECONDS, USER, Mailbox, Thunderbirds, missing, wait_until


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
        birds.trust("a", at("a1"), "Mixed.Case@example.org")
        birds.trust("b", at("b1"))
        both = {at("a1"), "Mixed.Case@example.org", at("b1")}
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
            imap.append('"x-trusted-senders-sync"', "(\\Seen)", None, b"Subject: hi\r\nMessage-ID: <x@y>\r\n\r\nnot a list\r\n")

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

    def test_nothing_is_stored_until_start_is_pressed(self):
        birds = Thunderbirds(self.mailbox, press_start=False)
        self.addCleanup(birds.close)
        birds.start("a")
        birds.trust("a", at("a1"))
        self.assertEqual(birds.tell("a", "welcome", press=False), {"offered": True, "started": False})
        time.sleep(2 * POLL_SECONDS + 1)
        self.assertNotIn("trusted", self.folders().lower())
        # Pressing it sends what was already trusted, and it stays on after a restart.
        self.assertEqual(birds.tell("a", "welcome", press=True), {"offered": True, "started": True})
        self.assertOneMessage()
        birds.quit("a")
        birds.start("a")
        self.assertIsNone(birds.tell("a", "welcome", press=False, tries=20))
        birds.trust("a", at("a2"))
        self.assertTrue(wait_until(lambda: any(at("a2") in m[1] for m in self.mailbox.messages())))

    def test_capitals_and_whole_domains(self):
        self.birds.start("a", "b")
        self.birds.trust("a", "Some.One@Example.ORG", "@shop.example")
        self.assertTrue(wait_until(lambda: self.birds.senders("b") == ["@shop.example", "Some.One@example.org"]),
                        self.birds.senders("b"))
        self.assertOneMessage()
        sent = self.mailbox.messages()
        time.sleep(2 * POLL_SECONDS + 1)
        self.assertEqual(self.mailbox.messages(), sent)  # both agree, so neither writes it again
        # Untrusted on b, it goes from a too, however a's Thunderbird stored it.
        self.birds.trust("b", "Some.One@example.org", trusted=False)
        self.assertTrue(wait_until(lambda: self.birds.senders("a") == ["@shop.example"]), self.birds.senders("a"))
        self.assertOneMessage()

    def test_moving_on_from_version_0_2_0(self):
        birds = Thunderbirds(self.mailbox, old_version=True)
        self.addCleanup(birds.close)
        self.birds = birds
        birds.start("a", "b")
        birds.trust("a", at("a1"))
        self.assertAll("ab", {at("a1")})
        self.assertEqual(len(self.mailbox.messages(OLD_FOLDER)), 1)
        birds.update("a", "b")

        # No start button for someone already syncing, and the folder is renamed, not copied.
        birds.start("a")
        self.assertOneMessage()
        self.assertNotIn(OLD_FOLDER, self.folders())
        self.assertIsNone(birds.tell("a", "welcome", press=False, tries=10))

        # The other computer still remembers the old folder, which has gone.
        birds.start("b")
        birds.trust("b", at("b1"))
        self.assertAll("ab", {at("a1"), at("b1")})

        # A computer still on 0.2.0 makes the old folder again: its senders arrive, its list stays.
        text = self.mailbox.messages()[0][1].replace("b1@", "c1@")
        text = re.sub(r"(?im)^message-id: [^\r\n]*", "Message-ID: <old@example.org>", text)
        with self.mailbox.connect() as imap:
            imap.create(f'"{OLD_FOLDER}"')
            imap.subscribe(f'"{OLD_FOLDER}"')  # as Thunderbird does; it lists no others
            imap.append(f'"{OLD_FOLDER}"', r"(\Seen)", None, text.encode())
        self.assertAll("ab", {at("a1"), at("b1"), at("c1")})
        self.assertOneMessage()
        self.assertEqual(len(self.mailbox.messages(OLD_FOLDER)), 1)

    def folders(self):
        with self.mailbox.connect() as imap:
            return b" ".join(imap.list()[1]).decode()


if __name__ == "__main__":
    unittest.main()
