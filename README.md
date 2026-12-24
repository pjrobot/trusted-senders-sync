<p align="center">
  <img src="assets/icon.png" width="160" alt="">
</p>

<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: light)"
            srcset="assets/title-light.svg">
    <img src="assets/title-dark.svg"
         height="48" alt="trusted-senders-sync">
  </picture>
</h1>

Trusted Senders Sync is a Thunderbird add-on that keeps the senders you allow to show remote images the same on every
computer, and brings them back after a reinstall.

Thunderbird blocks remote images until you choose *Allow remote content from this sender*, and remembers that only in
the current profile. On a second computer, or after a reinstall, you start again. This add-on keeps the list in your own
mailbox instead, so every Thunderbird signed in to it shares one list.

## Status

Early, and not yet widely used.

| | |
| --- | --- |
| **Thunderbird** | 162 or later. Run on 162 only. |
| **System** | Run on Linux and Windows 11. macOS should work but is untested. |
| **Mail account** | IMAP. Used with Gmail, and tested with Dovecot. Other providers are untested. |

## Before you install it

- **Thunderbird will warn that it has full, unrestricted access** to Thunderbird and your computer. No standard add-on
  interface reaches the trusted-senders list, so it uses an [Experiment][experiments], and Thunderbird gives that
  warning for all of those. The code that uses it is short: [`addon/experiment/api.js`](addon/experiment/api.js).
- **A Thunderbird update can break it**, for the same reason.
- **It talks to nothing but your mail server.** There is no account, server or tracking of its own. The list sits in
  your mailbox as readable text, so anyone who can read your mail can read it.
- **It uses your default account** if that is IMAP, otherwise the first IMAP account. You can choose another on its
  options page (*Add-ons and Themes* → *Trusted Senders Sync* → *Options*). Pick the same mailbox on every computer.

## Install

On each computer, download `trusted-senders-<version>.xpi` from the [latest release][releases]. In Firefox, right-click it
and choose *Save Link As*, or Firefox tries to install it itself. Then, in Thunderbird: *Add-ons and Themes* → the gear →
*Install Add-on From File*, and choose that file. It doesn't update itself, so install new releases the same way.

A folder called *Trusted senders sync* appears in your mailbox. Leave it there.

To keep a way back, close Thunderbird first and copy `permissions.sqlite` from your profile folder.

## How it works

- **The list is one message** in that folder: each address, whether it is trusted, and when that last changed.
- **Changes are sent after two seconds.** Other computers pick them up within five minutes, and when Thunderbird starts.
  A sync that fails is tried again after 5, 15 and 60 seconds, then every five minutes.
- **The newest change to an address wins.** Removals are kept too, so a sender you stop trusting doesn't come back.
- **Two computers writing at once** leave two messages for a moment. The next sync folds them into one.
- **Replaced messages go to the bin**, so you will see a few there.
- **A list that disappears all at once is put back.** A damaged profile doesn't untrust everyone everywhere.
- **Addresses must match exactly**, capitals included, because that is how Thunderbird compares them.

To stop using it, remove the add-on from every computer, then delete the folder. Each computer keeps the list it has.

## Development

```sh
mise run test    # everything, in parallel: throwaway profiles and a throwaway mailbox
mise run build   # dist/trusted-senders-<version>.xpi (or scripts/build.sh, which needs only Python 3)
```

The tests run several real Thunderbirds against a Dovecot server in Podman, and never open your own profile. They need
Linux with Thunderbird, Podman, Python 3 and Node. The commands behind each task are in [`mise.toml`](mise.toml).

## Licence

[MIT](LICENSE)

This is an independent project, not made or endorsed by Thunderbird. Thunderbird is a trademark of Mozilla.org
in the US and other countries.

[releases]: https://github.com/pjrobot/trusted-senders-sync/releases/latest
[experiments]: https://developer.thunderbird.net/add-ons/mailextensions/experiments
