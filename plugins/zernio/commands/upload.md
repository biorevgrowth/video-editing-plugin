---
description: "Schedule a day's posts in Zernio: check, show the plan, wait for a yes, upload (large video included), read back"
argument-hint: "<path/to/draft.md> [skip-existing] [as-draft]"
---

# /zernio:upload

Schedules the posts in one draft file (format: `${CLAUDE_PLUGIN_ROOT}/docs/draft-format.md`) for the client named in its top block. Posts are always *scheduled*; nothing is published on the spot. With `as-draft`, they are saved as Zernio drafts instead: they never publish, and someone reviews and schedules them in the Zernio dashboard.

`CLI` below means: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/zernio_cli.py"`. Every sub-command prints JSON. Never print or write the key; never put it on a command line. Never edit the draft yourself to make a check pass: report the problem and let the person fix the text.

## 1. Check (nothing is sent)

Run `CLI check --draft <file>` (add `--skip-existing` only if the person passed `skip-existing`).

- If `ok` is false, list every item in `problems` in plain sentences, grouped by post, and stop. The person fixes the draft and runs the command again.
- Show any `warnings`.
- If the client file is missing, tell the person to run `/zernio:setup <client>` first.

## 2. Show the plan and wait

From `plan`, show one line per post: id, local time and time zone, platforms with account names, media files, first comments, X thread length, and the start of the text. Say where the key comes from (`keyFrom`) and how many posts and media files will be sent.

Ask: "Schedule these N posts? (yes / no)", or with `as-draft`: "Save these N posts as Zernio drafts? (yes / no)". Continue only on an explicit yes in the person's own message. Anything else stops here with nothing sent.

## 3. Upload

Run `CLI upload --draft <file> --yes` (plus `--skip-existing` if used in step 1, and `--as-draft` for drafts). Progress for each media file prints as it uploads; a large video can take minutes, which is expected.

- If it stops at `validationErrors`, nothing was created. Show the errors by post and stop.
- If any other error appears part way, show it and point to the result file (`<draft>.zernio-result.json`): it lists every post already created. Do not rerun blindly; rerun with `skip-existing` once the cause is fixed, so created posts are not repeated.

## 4. Read back and report

The upload ends by reading every created post back from Zernio (`readBack`). Report, per post: Zernio's post id, overall status, and each platform's status. List every item in `problems` (text differs, wrong or missing account, a failed platform) prominently. A clean report ends with the result file's path.

To read back again later: `CLI verify --result <draft>.zernio-result.json`.

## Never

- Never send `publishNow`, never pick a time less than 15 minutes ahead, never change an account the client file names.
- Never delete posts. The only delete is `CLI delete-test`, used by the plugin's own live test.
