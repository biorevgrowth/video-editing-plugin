# zernio

Schedule a client's social posts in [Zernio](https://zernio.com) from Claude Code, safely: check the draft, show the plan, wait for a yes, upload (large video included), and read back what landed.

## Install (once per person)

1. In Claude Code: `/plugin marketplace add biorevgrowth/video-editing-plugin`, then `/plugin install zernio@biorevgrowth-tools`.
2. Python 3.9 or newer (macOS already has it). Nothing else to install for the plugin itself.
3. Choose where your Zernio keys live: see **Keys** below.

## Keys

Each client's Zernio API key stays in one place you choose. The client file only says *where* it is, so a key is never written to the repository or shown on screen. Pick one of three:

| Option | Best for | Needs |
|---|---|---|
| 1Password | Teams that already share keys in 1Password | A 1Password account and the 1Password CLI |
| macOS Keychain | Anyone on a Mac who does not use 1Password | Nothing; built into every Mac |
| Environment variable | Servers, or other operating systems | Editing a shell file; the key sits there as plain text |

Get the key itself from Zernio first: sign in and open the **API keys** page of the Zernio dashboard (https://zernio.com/dashboard/api-keys). A key starts with `sk_` (full access) or `zrk_` (restricted). For a team, prefer a restricted key limited to the client's profile: it can only post for that client. Copy the key straight into one of the places below; do not paste it into chat or email. Ask who pays for that Zernio account before you use it.

### Keys: 1Password

1. Install the CLI: open Terminal and run `brew install 1password-cli`.
2. In the 1Password app: **Settings > Developer**, turn on **Integrate with 1Password CLI**.
3. Save the key as an item in a vault you can open (for example vault `Clients`, item `Zernio Acme`, field `credential`).
4. In `/zernio:setup`, give the reference `op://Clients/Zernio Acme/credential`.

When the plugin needs the key, 1Password may ask you to approve with Touch ID.

### Keys: macOS Keychain

1. Choose a name for the entry: `zernio-` plus the client's slug, for example `zernio-acme`.
2. Open **Terminal** (Applications > Utilities > Terminal).
3. Type this line, with your entry name, and press Return:

   ```
   security add-generic-password -s zernio-acme -a zernio -w
   ```

4. At the prompt, paste the Zernio key and press Return. If it asks again, paste it again. Nothing shows while you paste; that is normal.
5. Check it saved:

   ```
   security find-generic-password -s zernio-acme -a zernio
   ```

   You should see details of the entry (not the key). "could not be found" means the name in step 3 was different; repeat step 3.
6. In `/zernio:setup`, give the reference `keychain:zernio-acme`.

The first time the plugin reads the key, macOS may ask whether to allow access. Choose **Always Allow**.

To replace a key later, run step 3 with `-U` added: `security add-generic-password -U -s zernio-acme -a zernio -w`. To remove it: `security delete-generic-password -s zernio-acme -a zernio`.

### Keys: environment variable

1. Choose a name: `ZERNIO_API_KEY_` plus the client in capitals, for example `ZERNIO_API_KEY_ACME`.
2. Add a line to your shell file (`~/.zshrc` on a Mac): `export ZERNIO_API_KEY_ACME="paste-the-key-here"`.
3. Open a new Terminal window, or restart Claude Code, so it reads the change.
4. In `/zernio:setup`, give the reference `env:ZERNIO_API_KEY_ACME`.

The key is stored as plain text in that file, so prefer the Keychain on a Mac.

## Connect a client (once per client)

`/zernio:setup <client-slug>` asks for the key's location (`op://...`, `keychain:...` or `env:...`, see **Keys**), lists the Zernio profiles, then the accounts in the profile you pick, and writes the client file. Commit that file to your team's repository so everyone posts to the same accounts. It holds ids and the key's location, never the key.

Where the client file lives: `config/clients/<slug>/zernio.json` if that folder exists, otherwise `zernio/clients/<slug>.json`, or `$ZERNIO_CLIENTS_DIR/<slug>.json` if set.

## Schedule a day's posts

Write the day in the draft format (`docs/draft-format.md`, with an example), then `/zernio:upload path/to/draft.md`. Add `as-draft` to save the posts as Zernio drafts instead: they never publish, and someone reviews and schedules them in the Zernio dashboard.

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
