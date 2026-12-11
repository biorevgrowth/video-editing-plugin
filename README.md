# biorevgrowth-tools

A plugin marketplace for Claude Code. It holds the two tools BioRevGrowth shares with clients and team members: one that turns raw footage into a finished video, and one that schedules a client's social posts. Both run on the person's own machine, and both stop and wait for a yes before anything is sent or published.

Two plugins, four commands. This repository is public, so nobody needs to be given access before installing.

| Plugin | Version | What it covers | Commands |
|---|---|---|---|
| `video-editor` | 1.6.0 | Raw footage in, finished vertical video out, rendered locally | `/video-editor:video-setup`, `/video-editor:video-produce` |
| `zernio` | 1.0.0 | Scheduling a client's social posts in [Zernio](https://zernio.com) | `/zernio:setup`, `/zernio:upload` |

Each plugin has its own page with the full detail: [video-editor](plugins/video-editor/README.md), [zernio](plugins/zernio/README.md).

## Words used on this page

| Word | What it means here |
|---|---|
| Marketplace | A repository Claude Code reads to find plugins. It is added once, and both plugins can then be installed from it |
| Plugin | A set of written instructions for Claude, plus the scripts and templates those instructions use. It runs nothing by itself |
| Command | One task Claude carries out when a person types its name, such as `/zernio:upload` |
| Review gate | A point where the work stops and waits for the person to approve it, change it or redline it |
| Storyboard | The written plan for an edit, one beat per moment: the take chosen, the words spoken, the picture and its timestamp, and every rejected take with a reason |
| EDL | Edit decision list. The machine readable form of the approved storyboard, one entry per cut |
| Runtime | The render environment setup builds on the machine. Each plugin version gets its own, so an update cannot break the one in use |
| Pins | Exact package versions. Setup installs those versions and never substitutes another one to fit the machine |
| Draft, in Zernio | A post saved in Zernio that cannot publish until a person schedules it there |
| Read back | Fetching what was created from the service and comparing it with what was sent |

## How it works

A person types a command and Claude follows its steps on that person's own computer. Nothing runs on a schedule and nothing runs by itself.

The work is split. Claude reads the footage or the draft, decides what to cut and what to say, and explains its reasoning. The arithmetic is done by small scripts kept in this repository, so timings, loudness and character counts are measured rather than estimated. Both plugins check their own output afterwards and report numbers.

Everything a command writes lives in one of three places.

| What | Where it lives | Who can see it |
|---|---|---|
| Footage, transcripts, cuts, renders and QA reports | A project folder on your own computer | You |
| The render runtime, the transcription model and your music library | `~/video-editor/` on your own computer | You |
| A client's Zernio profile, its account ids and the location of its key | A small client file you commit to your own team repository | Your team. The key itself is never in that file |

### Making a video

```mermaid
flowchart LR
  A["Your footage<br/>one folder"] --> B["Local transcript<br/>and shot map"]
  B --> C["Storyboard<br/>YOU APPROVE"]
  C --> D["EDL and rough cut<br/>FFmpeg"]
  D --> E["Grade<br/>YOU PICK"]
  E --> F["Captions and graphics<br/>Remotion"]
  F --> G["Music<br/>YOU PICK"]
  G --> H["Measured delivery<br/>loudness, audio, transcript"]
  C -.->|"redlined"| B
```

1. **Footage in.** You put the original camera or phone exports in one folder and name the brand. Claude asks for the brief: purpose, placements, duration, the speaker's name, music intent, deadline.
2. **Claude transcribes it locally.** Whisper runs on your machine and returns a word by word transcript. A scene scan maps the shots.
3. **You approve the storyboard.** Claude proposes the take selection in writing, with a frame per beat, and lists every take it rejected and why. This is the cheapest point to change anything, so nothing is cut before you approve it. A later change goes back to the storyboard first.
4. **The cut is assembled and checked.** The approved beats become an EDL, one entry per cut, and FFmpeg does the picture. The assembled cut is transcribed again and compared with the storyboard, so a cut that dropped a sentence is caught.
5. **You pick the look, then the music.** Three labeled still pairs for the grade, two or three candidate tracks for the bed, filtered to tracks whose license covers the project. Both picks are recorded with the rejects.
6. **Delivery is measured.** Loudness is normalized to -14 LUFS, and the true peak has to measure at or below -1.0 dBTP after encoding. Dimensions, frame rate and duration are checked against the plan. The finished file is transcribed once more, and audio continuity QA maps every silence in it to a planned one. A silence nobody planned fails the delivery instead of shipping.

The three review gates sit at the taste decisions: the storyboard, the grade, the music. Everything between them runs without stopping.

### Scheduling a day's posts

You write the day in the draft format, then run `/zernio:upload`. The order never changes.

1. **Check, with nothing sent.** Fields, times (a post must be at least 15 minutes ahead, because Zernio publishes a past time at once), the client's connected platforms, the character count for X, media sizes, a first comment leaking into the post text, and ids or text already in the queue.
2. **Plan.** One line per post. Nothing goes further without your yes.
3. **Upload.** Media goes to storage first, up to 5 GB with progress shown. Zernio validates every post. Only then are the posts created, each with a one time key, so a retry cannot make a duplicate.
4. **Read back.** Every post is fetched from Zernio and compared with what was sent, and the result is written to a file beside your draft.

Add `as-draft` and the posts are saved as Zernio drafts instead. They never publish, and someone schedules them in the Zernio dashboard.

## The four commands

| Command | When it runs | What it does |
|---|---|---|
| `/video-editor:video-setup` | Once after installing, and again after every update | Checks the host, then installs what is missing with a prompt for each: FFmpeg, an isolated Python environment on pinned versions, the transcription model, Node, the official Remotion skill. Builds the new render runtime beside the old one, smoke tests it, and only then switches over. Ends with a PASS or FAIL table and the exact next command for every FAIL. Safe to run again at any time; it never touches your music library |
| `/video-editor:video-produce` | Each edit | Runs the whole pipeline above for one brand and one footage folder. Stops at the three review gates, and stops outright if the plugin and the runtime are on different versions |
| `/zernio:setup` | Once per client | Asks where that client's Zernio key is kept, lists the profiles, then the accounts in the profile you pick, and writes the client file. The file holds ids and the location of the key, never the key |
| `/zernio:upload` | Each batch of posts | Checks the draft, shows the plan, waits for a yes, uploads, and reads back what landed |

## A first edit, as an example

Jamie has three takes of a founder talking to camera and wants a vertical cut for Instagram.

Jamie puts the three camera files in one folder and runs `/video-editor:video-produce acme ~/Movies/acme-founder`. Claude asks for the brief, transcribes the three files locally, and comes back with a storyboard: seven beats, the take chosen for each, a frame to look at, and a note that take two was rejected because the second sentence was clipped.

Jamie moves two beats and asks for the other read of the opening line. Claude rewrites the storyboard and shows it again. Jamie approves it.

The cut is assembled, transcribed again and compared with the approved text. Claude then renders three grade previews. Jamie picks the middle one, and from the music library picks the second of three suggested beds.

The finished file lands in the project's `renders/` folder with its QA report: measured loudness, the silence map with the end card as the only planned silence, dimensions and duration, and a note on each take it left out.

## What stays local, and what waits for your yes

- **Transcription is local.** Whisper runs on your own computer. No footage or audio is uploaded anywhere without your explicit authorization.
- **Rendering is local.** FFmpeg and Remotion run on your machine, and the staging copies Remotion needs are deleted after a verified delivery.
- **A Zernio key is never stored by the plugin, printed, or written to a repository.** It stays in 1Password, in the macOS Keychain or in an environment variable, and the client file records only which of those holds it.
- **Nothing is published without a yes.** `/zernio:upload` shows the plan first, refuses any time less than 15 minutes ahead, and will not publish immediately.
- **A speaker is never named from a guess.** The lower third carries a name only after you confirm it.

## What these plugins do not do

- They do not license music for you, and they do not ship any. You license your own tracks and register them in the library index setup creates. A track whose license scope does not cover the project is not offered.
- They do not license Remotion for you. See [What you license yourself](#what-you-license-yourself).
- They do not upload footage to any service, or edit in the cloud. Everything renders on the machine, which is also why the machine needs the disk space.
- They do not replace your judgement on the cut. Claude proposes the take selection and explains it; the storyboard gate is where a person decides.
- They do not run on Linux, or on Windows on ARM. The host check refuses both before any package command runs.
- They do not post to a social account on their own, delete a post, or guess which account a post belongs to.

## What you need

| | Requirement |
|---|---|
| Machine | macOS on Apple Silicon or Intel, or Windows 10 (version 1809 or later) or Windows 11 on x64 |
| On Windows | Git for Windows, with Claude Code launched from Git Bash so it can run its Bash tool, and WinGet for the three installs |
| Python | Intel Mac: 3.10, 3.11 or 3.12, because the last Intel builds of torch and numba do not go past 3.12. Windows: 3.11 or newer. Apple Silicon: 3.11 or newer, which is what the pinned numpy needs. Setup offers to install a suitable version |
| Disk | About 8 GB free: the transcription model is about 1.5 GB, and the render runtime and working renders take the rest |
| Installed by setup | FFmpeg, an isolated Python environment, Node, the official Remotion skill, the render runtime. Each install is a separate prompt |
| For zernio | Python 3.9 or newer, which every Mac already has, and a Zernio API key per client. Nothing else |

Setup asks before every installation and every download, and a declined install is one FAIL row rather than the end of the run.

## Installing

Add the marketplace once, then install the plugins you want.

```
/plugin marketplace add biorevgrowth/video-editing-plugin
/plugin install video-editor@biorevgrowth-tools
/plugin install zernio@biorevgrowth-tools
```

Then, for the video plugin, run its setup:

```
/video-editor:video-setup
```

Commands from an installed plugin are namespaced, so typing `/video-editor:` or `/zernio:` offers them. The zernio plugin installs ready to use; its own `/zernio:setup` is run per client, when you connect one.

If GitHub is not reachable from a machine, unzip a delivered copy of this repository and run `/plugin marketplace add /path/to/video-editing-plugin` instead. Every update then needs a replacement copy, so use it only where it is the only way in.

## Updating

Updates are manual, and nothing changes under you until you ask for one.

```
/plugin marketplace update biorevgrowth-tools
/plugin update video-editor@biorevgrowth-tools
```

Then run `/reload-plugins`, or restart Claude Code if that command is not in your version, and run `/video-editor:video-setup` again. Setup brings the render runtime up to the new version, keeps the previous one for rollback, and leaves your music library alone. If you skip it, `/video-editor:video-produce` stops and tells you to run it.

## What you license yourself

- **Remotion.** The finishing renderer is Remotion, which is free for individuals, non-profits and for-profit organizations with up to 3 employees. Larger for-profit companies need a company license from remotion.pro. The current terms are at https://github.com/remotion-dev/remotion/blob/main/LICENSE.md. Confirm your own eligibility before production use. This states the requirement and is not legal advice.
- **Music.** No tracks ship here. Register the tracks you have licensed in the library index, with their scope, and the produce command will only offer the ones that cover the project.
- **Zernio.** Your own account and API key. Check who pays for an account before using it for a client.

Provenance and license notices for everything this plugin adapts are in [THIRD_PARTY_NOTICES.md](plugins/video-editor/THIRD_PARTY_NOTICES.md).

## How far this has been tested

- **Apple Silicon Mac: proven end to end.** Install, setup, the full pipeline and delivery have all been run there, including real client edits delivered from it. The Python suite is 189 tests, all passing on 2026-12-11.
- **Intel Mac: the setup path passes on GitHub's Intel Mac runner,** across Python 3.10, 3.11 and 3.12: the Intel pins install, the suite passes, the transcription fixture comes back word for word, the Remotion smoke frame renders with its caption visible, and unsupported Pythons are refused with a reason. No Intel Mac belonging to a person has run setup yet, so a first run there is the remaining proof.
- **Windows: written and shipped, never run on a real PC.** The code path, the launcher and the pins are in place and the Mac fixture render is unchanged by them, but no Windows machine has run setup or produced an edit. Treat it as unproven until one has.
- **Remotion 4.0.549 since plugin 1.6.0,** checked on an Apple Silicon Mac: the smoke still is the same file as on the previous version and a ten second render gives identical decoded frames. Not re-checked on an Intel Mac, on Windows, or on a client job.
- **zernio: live on one account, with LinkedIn only.** Drafts, including a 233 MB video, and one scheduled post were created, read back, refused as duplicates on a retry and then deleted. Facebook, Instagram and X have not been tested live. The offline suite is 39 tests, all passing on 2026-12-11.

## For the maintainer

The internal source repository is the source of truth. This repository is the sanitized distribution copy, so a change goes in here only after the decoupling and redaction steps have been re-applied to every file it touches.

To ship an update:

1. Re-apply those steps for each changed file.
2. Run `bash plugins/video-editor/scripts/verify-sanitization.sh --self-test` and require a clean pass. The self-test has to detect its own positive control first; a clean scan with no positive control proves nothing.
3. Bump `version` in that plugin's `.claude-plugin/plugin.json`. It is the single version source, which is why the marketplace entry deliberately carries no version.
4. Open a pull request. Shaun merges, then updates the installed copy from the marketplace and checks it against merged `main`.

Running the suites locally:

```bash
# video-editor, from plugins/video-editor/skills/video-editing/scripts
python3 -m pytest -q

# zernio, from the repository root, offline and with no key
python3 -m unittest discover -s plugins/zernio/tests
```

Per client, before a handoff:

- [ ] `plugins/video-editor/THIRD_PARTY_NOTICES.md` current, and the client's own Remotion eligibility confirmed and recorded internally, never in this repository
- [ ] The client has run `/video-editor:video-setup` to a PASS, on their own machine
- [ ] Install and update instructions sent, with the walkthrough offered
