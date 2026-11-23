# Zernio API: what the plugin uses

Checked 2026-11-23 against docs.zernio.com (via context7). Every field the plugin sends is listed here with its source. Do not add a field without adding it here first.

Base URL `https://zernio.com/api/v1`. Auth header `Authorization: Bearer <key>`.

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

From the Zernio media page (`.claude/skills/late-api/rules/media.md` in the brain): images 5 MB to 32 MB and video 50 MB to 5 GB depending on platform; X 1 to 4 images, 2 min 20 s video; Instagram 4:5 to 1.91:1; Bluesky 4 images, 3 min. The plugin keeps this table in `scripts/limits.py` with the source date.
