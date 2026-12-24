# CLAUDE.md

Read README.md first. This file is for anyone, person or agent, changing the add-on.

- **`mise run test` before and after any change, and after a Thunderbird upgrade.** It needs Thunderbird, Podman and node,
  and uses only throwaway profiles and mailboxes; never test on a real one. `mise run -c test` lets every suite finish
  when one fails.
- **Layout:** `addon/merge.js` is the list and how copies combine (pure, unit-tested); `addon/background.js` does the
  syncing; `addon/experiment/` is the only code using Thunderbird internals. `tests/driver/` is packed into the test
  build only, and `tests/harness.py` runs it.
- **Trusted senders are `image` permissions** on `chrome://messenger/content/email=<address>`. No standard WebExtension
  API reaches them, hence the Experiment, which a Thunderbird upgrade can break.
- **Addresses are case-sensitive before the `@` only.** Since 163 Thunderbird stores the domain in lower-case ASCII, and
  `canonical()` in `merge.js` does the same for lists from any version. Don't lower-case the rest.
- **Write the merged message before deleting the ones it replaces**, and only delete messages that were read and merged.
- **`strict_max_version` is the newest Thunderbird the tests have passed on**, betas included, and Thunderbird turns
  the add-on off past it. Raise it for each release, lately every two weeks, while that version is still in beta: put
  the beta's folder first in `PATH`, run `mise run test`, then release. The add-on site requires the limit for
  Experiments.
- **A message that doesn't parse is left alone.** It may be from a newer version: bump `VERSION` in `merge.js` when the
  format changes, and an older add-on will ignore what it can't read.
- **CI runs only the unit tests, the build and the secret scan.** Say in a PR that the full `mise run test` passed.
- **A release is a tag**, `v` and the version in `addon/manifest.json`, once its section in `CHANGELOG.md` has a date.
  Run `mise run test` first: `.github/workflows/release.yml` can't run real Thunderbirds. Then it publishes the file.
- **The README's status table is part of the product.** Don't list a version, system or provider that hasn't been run.
- **Treat the repo as public**, in files and commit messages: no private infrastructure, and never a real address.
  Tests use example.org.
