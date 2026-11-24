---
description: "Connect a client to its Zernio profile and accounts. Run once per client, and again when the client's connected accounts change."
argument-hint: "<client-slug>"
---

# /zernio:setup

Writes the client's Zernio file: which profile and which account per platform its posts go to, its time zone, and where its key lives. The file holds ids and a key *reference*, never the key, so it can be shared with the team.

`CLI` below means: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/zernio_cli.py"`. Every sub-command prints JSON. Never print, echo or write the key itself; never put it on a command line.

## 1. Client slug

Use the argument as the slug (lower case, hyphens). If missing, ask for it. If a client file already exists (`CLI show-client --client <slug>`), show it and ask whether to replace it.

## 2. Where the key lives

Ask where the person keeps, or wants to keep, this client's Zernio key. Offer the three options in plain words, with who each suits:
1. **1Password**: for teams already sharing keys in 1Password. Reference `op://<vault>/<item>/<field>`.
2. **macOS Keychain**: built into every Mac, nothing to install. Reference `keychain:zernio-<slug>`.
3. **Environment variable**: for servers or other systems; the key sits in a file as plain text. Reference `env:ZERNIO_API_KEY_<SLUG>`.

If the key is not stored yet, walk the person through the steps for their choice, one step at a time, from the **Keys** section of `${CLAUDE_PLUGIN_ROOT}/README.md`, substituting the client's slug in every command. The person types the commands that take the key themselves, in their own Terminal: never ask them to paste the key into this conversation, and never run a command that contains it. For the Keychain, they run `security add-generic-password -s zernio-<slug> -a zernio -w` and paste the key at the prompt; then you may run `security find-generic-password -s zernio-<slug> -a zernio` (without `-w`) to confirm the entry exists. If the person does not have the key yet, send them to the API keys page of the Zernio dashboard, https://zernio.com/dashboard/api-keys, and suggest a restricted key limited to this client's profile.

Before first use for a client, ask who pays for that Zernio account and note the answer in your reply. Do not continue until the person names the payer.

Run `CLI key-check --key-ref <ref>`. On an error, show it and stop. Each error already says what to fix (install the 1Password CLI, add the Keychain entry, set the variable); go back to that option's steps in the README with the person. They run installs and key commands, not you.

## 3. Profile

Run `CLI profiles --key-ref <ref>`. Show the profiles as a numbered list (name, default or not, time zone). The person picks one. Never pick for them, even when there is only one.

## 4. Accounts

Run `CLI accounts --key-ref <ref> --profile <id>`. Show the accounts grouped by platform with their usernames.
- If `platformsWithSeveralAccounts` is not empty, ask the person which account to use for each of those platforms. This is the case that made the old uploader post to the wrong account.
- If any account is in `inactive`, say it needs reconnecting in Zernio before posts to it will publish.
The person confirms the platform-to-account list.

## 5. Time zone and options

- Time zone: default to the profile's time zone; the person confirms or gives an IANA name (for example `America/Chicago`).
- X Premium: ask only if an X account was chosen. Premium raises the X limit from 280 to 25,000 characters.
- Approval in Zernio: ask whether posts should wait as "pending approval" in Zernio until someone approves them there. Default no.

## 6. Write and show

Run `CLI write-client --client <slug> --key-ref <ref> --profile <id> --timezone <tz> --account <platform>=<accountId> ...` adding `--x-premium` and `--requires-approval` when chosen. Show where the file was written and its contents. Tell the person to commit that file to the team's repository so everyone posts to the same accounts.
