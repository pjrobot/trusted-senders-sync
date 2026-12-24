#!/usr/bin/env python3
"""Does the list do what it says? Opens messages with a remote image: only a trusted sender's
is fetched, and the address must match exactly, case included."""
import time
import unittest

from harness import Thunderbirds, missing, wait_until


@unittest.skipIf(missing(), "needs Thunderbird")
class Images(unittest.TestCase):
    def test_images_load_only_for_trusted_senders(self):
        birds = Thunderbirds()
        self.addCleanup(birds.close)
        birds.start("a")
        birds.trust("a", "friend@example.org", "mixedcase@example.org")
        blocked = {"stranger": "stranger@example.org", "case": "MixedCase@Example.org"}
        for name, sender in blocked.items():
            birds.tell("a", "open", name=name, **{"from": sender})
        birds.tell("a", "open", name="friend", **{"from": "friend@example.org"})
        self.assertTrue(wait_until(lambda: "friend" in birds.images))
        time.sleep(2)
        self.assertEqual(set(birds.images), {"friend"})
        # The control: the same messages do load once their senders are trusted.
        birds.trust("a", *blocked.values())
        for name, sender in blocked.items():
            birds.tell("a", "open", name=name, **{"from": sender})
        self.assertTrue(wait_until(lambda: set(birds.images) == {"friend", *blocked}), birds.images)


if __name__ == "__main__":
    unittest.main()
