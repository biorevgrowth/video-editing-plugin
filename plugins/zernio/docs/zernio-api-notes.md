# Zernio API: what the plugin uses

Checked 2026-11-23 against docs.zernio.com (via context7). Every field the plugin sends is listed here with its source. Do not add a field without adding it here first.

Base URL `https://zernio.com/api/v1`. Auth header `Authorization: Bearer <key>`. Keys are made on the dashboard's API keys page (https://zernio.com/dashboard/api-keys, docs.zernio.com/glossary); a full key starts `sk_`, a restricted key `zrk_` and can be limited to chosen profiles (docs.zernio.com/multi-tenant).

| Call | Used for | Source |
|---|---|---|
| `GET /profiles` | Setup: list the account's profiles | docs.zernio.com/guides/profiles |
| `GET /accounts?profileId=<id>` | Setup: list a profile's connected accounts (`_id`, `platform`, `username`, `isActive`) | docs.zernio.com/accounts/list-accounts |
| `POST /media/presign` `{filename, contentType, size}` | Get `uploadUrl` (PUT, valid 1 hour) and `publicUrl`; files up to 5 GB | docs.zernio.com/media/get-media-presigned-url |
| `PUT <uploadUrl>` | Send the file straight to storage, before the post exists | docs.zernio.com/guides/media-uploads |
| `POST /posts` | Create a scheduled post | docs.zernio.com/posts/create-post |
| `GET /posts?profileId&fromDate&toDate&status&view=summary` | Duplicate check and read-back | docs.zernio.com/posts/list-posts |
| `GET /posts/{postId}` | Read back one post: overall and per-platform status, `errorMessage` | docs.zernio.com/guides/post-lifecycle |
| `DELETE /posts/{postId}` | Live test clean-up only; unpublished posts only | docs.zernio.com/products/scheduler |
| `POST /tools/validate/post` | The check: Zernio's own validation of a post body, nothing created | docs.zernio.com/products/posting |

## Fields on `POST /posts`

- `content`: the post text. Per platform, `customContent` on the platform entry replaces it (how X stays under 280 characters).
- `mediaItems`: `[{type, url}]`, `type` one of image, video, gif, document; `url` must be public HTTPS (use the presign `publicUrl`). An Instagram carousel is several items, up to 20, mixing images and video.
- `platforms`: `[{platform, accountId, platformSpecificData}]`.
  - `platformSpecificData.firstComment`: Facebook (feed posts and Reels, not Stories), Instagram, LinkedIn.
  - `platformSpecificData.threadItems`: X threads, `[{content}]`.
- `scheduledFor` plus `timezone` (IANA). Without an offset the time is read as local time in `timezone`.
- `tags`: the plugin adds `zernio-plugin` and the post's draft id, so read-back finds exactly its own posts.
- Header `Idempotency-Key`: one UUID per post, reused on every retry; a retry within 24 hours returns the original post instead of a duplicate.

## Hazards the plugin guards against

- **A `scheduledFor` in the past publishes immediately** ("published synchronously in the same request"). The plugin refuses any time less than 15 minutes ahead.
- `publishNow: true` publishes on the spot. The plugin never sends it.
- With no `scheduledFor`, the post becomes a draft. The plugin always sends a time.
- `requiresApproval: true` holds a post as pending until approved in Zernio. Offered as a client setting.
- Large video: the presigned PUT is one request; the plugin streams the file and shows progress, and only creates the post after the PUT succeeds, so scheduling never waits on an upload.

## Size limits checked before upload

Per platform, from each platform's page on docs.zernio.com, not the brain's older `late-api` media page (that page says X takes 1 to 4 images; Zernio's X page says 20). X (docs.zernio.com/platforms/twitter): 280 characters free, 25,000 Premium, links count 23 and emojis 2; up to 20 images at 5 MB, or 1 video up to 512 MB, or 1 GIF up to 15 MB; duplicate text on one account within 24 hours returns 409; over 25 posts an hour per account are held; an X rate limit starts a cool-down of 10 minutes that doubles; X bills every API call. Instagram: carousel up to 20 items, 4:5 to 1.91:1. The plugin keeps this table in `scripts/limits.py` with the source page and date for each row.

`POST /tools/validate/post` checks a post body for errors without creating it (docs.zernio.com/products/posting). The plugin's check calls it for every post after its own checks pass.

## Live test, 2026-11-24

Run on the owner's own Zernio account (profile Default, one LinkedIn account), as drafts at the owner's request ("upload as drafts"), key from 1Password `op://Zernio/biorevgrowth/credential`.

- Key read from 1Password at call time; never printed. `GET /profiles`, `GET /accounts?profileId`, `GET /posts` and `POST /tools/validate/post` answered in the shapes above.
- `POST /media/presign` plus a streamed PUT carried a 233 MB, 60-second 1080x1920 video and a 92 KB image; the whole run, both uploads, validation and two creates, took 171 seconds.
- `POST /posts` with `isDraft: true` saved both as drafts (`status: draft`); tags, text, first comment and media were stored as sent.
- **Shape found live:** `GET /posts/{id}` returns `platforms[].accountId` as the full account object (`{_id, platform, username, displayName, isActive, profileId, ...}`), not an id string. Read-back reads `accountId._id`; tests use this shape.
- The duplicate check found both drafts by tag in the live queue and refused a second upload.
- `DELETE /posts/{id}` removed both; a follow-up `GET` returned 404.
- Scheduled post, same day (owner: "yes run test schedule post"): `scheduledFor` `2026-12-15T10:00:00` with `timezone` `Europe/Rome` was stored as `status: scheduled` at `2026-12-15T09:00:00Z`, the correct instant (Rome is UTC+1 in December). Read-back now compares stored and sent instants. Deleted, 404 confirmed.
- Not covered live: Facebook, Instagram and X (only LinkedIn is connected on this account).

