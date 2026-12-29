<p align="center">
  <img src="assets/logo.svg" width="128" alt="MessageUI logo">
</p>

<h1 align="center">MessageUI</h1>

<p align="center">
  A native messenger for Windows with WhatsApp and Telegram.<br>
  Written in <a href="https://github.com/liy77/mikasa">Mikasa</a> and <a href="https://github.com/liy77/mocida">MocidaUI</a>, with no Electron and no embedded browser.
</p>

---

The interface of the app is in Portuguese.

## What already works (WhatsApp)

| Area | Features |
| --- | --- |
| **Chats** | List with photos, unread, pinned and muted chats and disappearing messages; archived chats; Unread, Favorites and Groups filters; your own lists; search |
| **Messages** | Arrive in real time, including the ones you send from your phone; delivery and read receipts; quoted replies that jump to the original message; clickable links; the sender's photo in groups |
| **Starred messages** | Star a message from its menu and find all of them in one place |
| **History** | Older messages load as you scroll up, with a label for each day; what is not on this computer is requested from your phone (that request is not tested yet) |
| **Media** | Photos, videos with a liquid glass player, audio with waveforms and playback speed, animated stickers and GIFs; Media, links and docs panel |
| **GIFs** | GIPHY search and trending GIFs (needs your own key, see below), and the GIFs from your chats |
| **Sending** | Text, replies, reactions, edits, deletions, stickers, GIFs and text status (still being tested) |
| **Files** | Photos, videos, audio and documents: from the paper clip, by dropping them on the window or with Ctrl+V, with a preview, a caption and "View once" (a real upload is not tested yet) |
| **View once** | Has its own icon in the list and in the chat; the content only opens on the phone, because WhatsApp does not deliver it to linked devices |
| **Side rail** | Chats, calls, status, channels and communities, with counters, and starred messages |
| **Calls** | History and a card for the call that is ringing, with Decline and Hide |
| **Chat menu** | Archive, mute, pin, mark as unread, favorites and lists |
| **Window** | Single instance, notification area icon, Windows notifications, themes, wallpaper and accessibility (font size, transparency, motion) |

**Telegram** uses TDLib for QR sign-in and two-step verification. Search loaded chats, browse history, send text and documents, and save supported attachments. Conversations show recent activity first. Each chat opens at the bottom with the newest messages. Scroll up to read older history. WhatsApp keeps pinned chats together.

### Still missing

- Recording audio.
- Answering calls on the computer: for now, only on the phone.
- Lottie stickers are shown still.
- Telegram secret chats, calls, inline media playback and sending voice recordings.

## Running it

You need:

- Windows 11;
- `mikasa` on your `PATH`, from the [mikasa](https://github.com/liy77/mikasa) repository;
- `mui-native`, the native host from the [mocida](https://github.com/liy77/mocida) repository (Win32, Direct2D and Direct3D 12, without SDL);
- `ffmpeg` on your `PATH`, used to convert media and make video thumbnails.

> **Note:** the app uses recent features of Mikasa and Mocida. Build both from their `main` branch; older versions do not run the whole app.

In the project folder:

```sh
mui-native messageui.mika
```

The native host refuses an `app.bundle` next to the interface.

### As a program

```sh
./build-messageui.ps1
```

This requires `uv` to package TDLib and the Telegram worker. It creates `dist/integrated/MessageUI.exe`, with its icon, and the `runtime` folder with the background programs already compiled. Keep both beside `assets`; the person who runs it needs neither Mikasa nor Mocida, only `ffmpeg`. `mikasa-rt.exe` and `mui-native.exe` have to be beside `mikasa.exe` when building, or name the host in `MUI_NATIVE_BIN`.

The X sends the window to the tray, where the app goes on receiving messages. Opening it again brings that window back.

### Measuring scroll performance on Windows

Run `python measure_scroll.py` with a current `mui-native` on PATH or pass
`--host path/to/mui-native.exe`. The test opens the actual view with 30 synthetic
chats and 30 messages. Its temporary document has no sidecar, so it never
connects to accounts. It scrolls in both directions over the chat and sidebar,
then reports median, p95 and maximum frame intervals, render and paint times.
The paint callback rate covers only the input window. It counts logged canvas paints,
including repaints, and excludes the glide after input. Compare it with the loop
rate to detect ticks without a paint. Neither rate measures monitor presentation.
Intervals measure the host's animation loop. The loop rate is the inverse of the mean interval.
It includes stalls and does not measure frames presented by the monitor.
Pass `--hz 143` to count intervals over a 143 Hz frame budget and see the
longest consecutive run over budget. The default is 60 Hz. Compare runs at
the same window size, refresh rate and system load. Add `--precision` to send
small deltas every 8 ms. For high-frequency input use `--precision --input-hz 250`
or `--precision --input-hz 500`. Each precision step travels 120 units over 80 ms. This checks the
high-frequency wheel path without requiring a physical touchpad.

## Accounts

### WhatsApp

Click WA on the rail and scan the QR code under **Linked devices** on your phone. There is room for two accounts; switch between them from the profile photo at the top of the rail. A device that was paired with an old version of the app has to be removed on the phone and paired again before it can send.

### Telegram

The app needs its own `api_id` and `api_hash`, created at [my.telegram.org](https://my.telegram.org). Put them in `.data/telegram.env`:

```
TELEGRAM_API_ID=123456
TELEGRAM_API_HASH=0123456789abcdef0123456789abcdef
```

Environment variables with the same names also work. Open Telegram and scan the QR from the Devices section on your phone. If prompted, enter your two-step password in the local dialog. TDLib stores its session in `.data/tdlib`. A session from the old QR worker requires pairing again. Keep this directory and your credentials private.

For source runs, build once and copy `dist/integrated/runtime/telegram` to `runtime/telegram`. Run `python -B test_message_order.py` and `python -B test_telegram.py` for offline checks without personal data.

### GIPHY

GIF search uses the GIPHY API with your own free key. Create an app of type API at [developers.giphy.com](https://developers.giphy.com) and paste the key once in the GIF tab of the emoji box. It is kept in `.data/giphy.txt`.

## Your data

Sessions, keys, history and media stay on this computer only, in `.data/` (the second WhatsApp account uses `.data/wa1/`). The folder is not part of the git repository. To use another place, set `MESSAGEUI_DATA`.

**Do not share that folder:** whoever has its files can get into your account.

## How it is built

| File | Role |
| --- | --- |
| `messageui.mika` | The whole interface: window, rail, list, chat and settings |
| `messageui.sidecar` | Connects the signals of the interface to the programs that run behind it |
| `wa_qr.mika` | WhatsApp: pairing, Noise, Signal, history, app state, media and sending |
| `history.mika`, `hist_ix.mika` | Index of the message history and reading of older messages |
| `media_up.mika` | Encrypts attached files and uploads them |
| `giphy.mika`, `json_bytes.mika` | GIF search, and the JSON reader it uses |
| `outbox.mika`, `views.mika`, `bytes.mika`, `proto.mika` | Shared modules: outgoing queue, last view of each chat, bytes and protobuf |
| `telegram_client.py` | Telegram login, chat updates, messages and files via TDLib |
| `act_msg`, `send_msg`, `stk_send`, `st_send`, `chat_act` | Queue what the user does |
| `chat_search`, `emoji_append`, `gal_open`, `play_clip`, `wall` | Search, emoji, gallery, playback and wallpaper |

- The connection (`go_wa!`) and the chat reader (`sel@`) are resident processes. They talk to the interface with `SET signal value` lines.
- Lines between `BEGIN` and `COMMIT` are applied in the same frame; `DROP` discards the batch. Switching chats therefore never mixes the old one with the new one.
- A message only shows as sent after the service accepts it.
- `tray: MessageUI` in the sidecar turns on the single instance, the notification area icon and notifications.

## Disclaimer

An independent project, not affiliated with WhatsApp, Meta or Telegram. Unofficial clients may go against the terms of use of these services; use it at your own risk.

The Roboto font (`assets/fonts`) is distributed by Google.
