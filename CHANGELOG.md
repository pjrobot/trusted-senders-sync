# Changelog

## 0.3.1 (2026-12-24)

- **Ready for Thunderbird 163**, which can trust a whole domain and ignores capitals after the `@`. Both sync. In 162 a
  sender with capitals after the `@` may need allowing on each computer.
- **Works with Thunderbird 162 and 163, and is turned off in later versions** until a release has been tested with them.
  Thunderbird's add-on site requires this limit. Your list is kept while the add-on is off.

## 0.3.0 (2026-12-24)

- **Nothing is copied until you agree.** After installing, a page says what is stored and where, and syncing begins when
  you press *Start syncing*. If you already use 0.2.0, syncing carries on without asking.
- **The folder is now called `x-trusted-senders-sync`**, so it looks like something to leave alone. The old one is renamed.
  Update all your computers together: one still on 0.2.0 makes the old folder again and doesn't see new changes.

## 0.2.0 (2026-12-24)

The first public version.

- **Senders you allow to show remote images are shared** by every Thunderbird signed in to the same IMAP mailbox, and
  come back after a reinstall.
- **You can choose the account** that holds the list, on the add-on's options page.
- **A sync that fails is tried again** after 5, 15 and 60 seconds, then every five minutes.
