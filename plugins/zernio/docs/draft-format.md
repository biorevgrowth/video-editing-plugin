# Draft format

One markdown file holds one day of posts for one client. People write it by hand or `/sm-content-cycle` writes it. `/zernio:upload` reads it, checks it, shows the plan and waits for a yes.

## Example

```markdown
---
client: acme-clinic
date: 2026-12-01
timezone: America/Chicago
---

## Post 1
id: d1-p1
time: 9:00 AM
platforms: facebook, instagram, linkedin
media: images/winter-hours.jpg
first comment: Book online: https://acme.example/book

Our winter hours start Monday. We open at 8 and close at 6, Monday to Friday.

Walk-ins are welcome before noon.

### linkedin
Winter hours start Monday: 8 to 6, Monday to Friday. Walk-ins welcome before noon.

## Post 2
id: d1-p2
time: 12:30 PM
platforms: x
media: none

### x thread
Three things to bring to your first visit.
---
1. Your insurance card. We check cover before the appointment, not after.
---
2. A list of your medications, with doses.
---
3. Your questions, written down. Appointments go fast.

## Post 3
id: d1-p3
time: 5:00 PM
platforms: instagram, facebook, tiktok
media: video/tour.mp4

A 40-second tour of the new treatment room.
```

## The rules

**Top block (between the `---` lines):**

| Field | Required | Meaning |
|---|---|---|
| `client` | yes | The client's slug. Must be set up with `/zernio:setup`. |
| `date` | yes | The day these posts go out, `YYYY-MM-DD`. |
| `timezone` | no | IANA name. Default: the client's time zone from setup. |

**Each post** starts with `## Post <n>`. Directly under the heading, one field per line:

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | Unique within the client, for example `d1-p1`. Used to find the post again and to stop it being uploaded twice. |
| `time` | yes | `9:00 AM` or `09:00`, local to the time zone. Must be at least 15 minutes in the future when you upload. |
| `platforms` | yes | Comma list: `facebook`, `instagram`, `linkedin`, `x`, `threads`, `tiktok`, `youtube`, `pinterest`, `bluesky`, `googlebusiness`, and any other Zernio platform the client has connected. |
| `media` | yes | `none`, or a comma list of files (relative to this draft file) or HTTPS links. Several images make a carousel, in the order listed. |
| `first comment` | no | Posted as the first comment on Facebook, Instagram and LinkedIn. Never part of the post text. |
| `first comment <platform>` | no | A different first comment for one platform, for example `first comment instagram:`. |

After the fields, a blank line, then the **post text**, used on every platform.

**Per-platform text:** a `### <platform>` section under the post replaces the text for that platform only.

**X threads:** a `### x thread` section; each part separated by a line holding only `---`. The first part is the opening post. Each part follows the X rules below.

## What the check stops on

- A missing required field, an unknown platform, or a platform the client has not connected.
- A time in the past or less than 15 minutes ahead (Zernio publishes a past time immediately).
- The same `id` twice in the file, or an `id` already in the client's Zernio queue.
- First-comment text inside the post text (the old Facebook leak).
- Text over a platform's limit (X 280 per part, unless split into a thread).

## X rules (checked 2026-11-23 against docs.zernio.com/platforms/twitter)

- **280 characters per post or thread part** on a free X account, counted the way X counts: every link is 23 characters, every emoji 2. A client whose X account is Premium sets `x premium: yes` in setup, which raises the limit to 25,000.
- **Media per post:** up to 20 images (5 MB each), or 1 video (MP4 or MOV, up to 512 MB; X sets the allowed length per account), or 1 GIF (up to 15 MB). Not a mix.
- **No repeats:** X rejects the same or very similar text on the same account within 24 hours. The check compares each X post with the account's queue and recent posts.
- **Volume:** more than 25 posts an hour on one account are held by Zernio until the hour frees up. The check warns when a day's file would go over that.
- **Rate limits:** if X rate-limits the account, every post scheduled inside the cool-down fails (10 minutes, doubling on each further hit within 24 hours). Read-back reports these failures by post id.
- **Cost:** X charges for every API call, and Zernio passes that on. Each X post and each thread part is a call.
- A missing media file, or a file over the platform's size limit.

The check lists every problem at once, so one run shows everything to fix.
