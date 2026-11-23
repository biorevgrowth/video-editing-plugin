# zernio

Schedule a client's social posts in [Zernio](https://zernio.com) from Claude Code, safely: check the draft, show the plan, wait for a yes, upload (large video included), and read back what landed.

## Install (once per person)

1. In Claude Code: `/plugin marketplace add biorevgrowth/video-editing-plugin`, then `/plugin install zernio@biorevgrowth-tools`.
2. Python 3.9 or newer (macOS already has it). Nothing else to install for the plugin itself.
3. For keys in 1Password (recommended): `brew install 1password-cli`, then in the 1Password app turn on Settings > Developer > "Integrate with 1Password CLI". You sign in with your own 1Password account; you only see the vaults you have been given.

## Connect a client (once per client)

`/zernio:setup <client-slug>` asks for the key's location (`op://<vault>/<item>/<field>`, or `env:<NAME>`), lists the Zernio profiles, then the accounts in the profile you pick, and writes the client file. Commit that file to your team's repository so everyone posts to the same accounts. It holds ids and the key's location, never the key.

Where the client file lives: `config/clients/<slug>/zernio.json` if that folder exists, otherwise `zernio/clients/<slug>.json`, or `$ZERNIO_CLIENTS_DIR/<slug>.json` if set.

## Schedule a day's posts

Write the day in the draft format (`docs/draft-format.md`, with an example), then `/zernio:upload path/to/draft.md`.

What happens:
1. **Check**, nothing sent: fields, times (at least 15 minutes ahead; Zernio publishes a past time immediately), the client's connected platforms, X's 280-character count, media sizes, first comments leaking into post text, ids or X text already in the queue.
2. **Plan**: one line per post. Nothing goes further without your yes.
3. **Upload**: media files go straight to storage first (up to 5 GB, with progress), Zernio validates every post, and only then are posts created, each with a one-time key so a retry never makes a duplicate.
4. **Read back**: every post is fetched from Zernio and compared with what was sent.

A `<draft>.zernio-result.json` file records what was created.

## What it never does

Publish immediately, store a key, guess an account, or delete a post (apart from its own live-test clean-up).

## For developers

- Tests (offline, no key): `python3 -m unittest discover -s plugins/zernio/tests`
- Every Zernio field the plugin sends is listed with its source in `docs/zernio-api-notes.md`. Add a field there before using it.
- `scripts/zernio/api.py` is the only file that talks to Zernio.
