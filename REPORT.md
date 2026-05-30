# Computer Networks — Homework #5 Report

**Problem #6 — Final Integrated Web-based Network Application**

- **Student ID:** 2022314608
- **Name:** Kim Boseong (김보성)

> Note: paste this content into the provided `.doc` template, insert your own
> screenshots where marked `[Screenshot: …]`, and fill in the city/timestamps
> shown on your machine. The solution must be written in **English**.

---

## 1. Overview

This project integrates the three earlier homeworks into a single
**messenger-style web application**:

- **HW1** — TCP/UDP client–server **file transfer** → file upload/download in chat.
- **HW2** — authenticated **multi-client chat** → login/sign-up + real-time chat.
- **HW4** — **video streaming** → a server-provided video streaming room.

It is built as an application-layer system using **HTTP, WebSocket, a SQLite
database, file transfer, an external API (weather), and a local LLM API
(Ollama)**.

**Technology stack**

| Layer        | Technology                          |
|--------------|-------------------------------------|
| Backend      | Python 3, FastAPI, Uvicorn          |
| Real-time    | WebSocket (Starlette)               |
| Database     | SQLite3                             |
| Frontend     | HTML + CSS + vanilla JavaScript     |
| AI assistant | Ollama local API (`llama3.2:3b`)    |
| Weather      | Open-Meteo public API (no API key)  |

**Architecture**

```
   Browser (Client 1)  ┐                         ┌─ Ollama API (localhost:11434)
   Browser (Client 2)  ┤── HTTP + WebSocket ──►  FastAPI server  ──┤
                       ┘     (port 8000)          + SQLite (app.db) └─ Open-Meteo API (HTTPS)
                                                  + uploads/ + videos/sample.mp4
```

The browser never calls the weather API directly: it calls our server, and the
server calls Open-Meteo and returns the result (as required by the spec).

---

## 2. How to Run

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# place the video at videos/sample.mp4
ollama pull llama3.2:3b          # for the AI assistant
uvicorn main:app --reload --host 0.0.0.0 --port 8000
# open http://127.0.0.1:8000  (use two browser windows for two clients)
```

Pre-seeded demo accounts (password = username + `123`): `alice`, `bob`, `mina`,
`taylor`, `emily`.

`[Screenshot: server terminal showing "Application startup complete" and HTTP/WebSocket request logs]`

---

## 3. Functional Requirements — Coverage

### 3.1 User authentication
- Sign up, log in, log out are implemented (`/api/auth/*`).
- User accounts are stored in **SQLite** (`users` table).
- Passwords are stored **only as salted PBKDF2-HMAC-SHA256 hashes**
  (`database.hash_password` / `verify_password`), never as plain text.
- The server manages login state with **server-side sessions** (`sessions`
  table) keyed by a random token stored in an **HttpOnly cookie**.

`[Screenshot: login page and sign-up page]`

### 3.2 Messenger-style user list
- The sidebar lists all registered users plus two special contacts
  (`Ollama`, `HW4 Live Stream Room`).
- Online users show a **green** dot; offline users a **gray** dot.
- Online status is derived from active WebSocket connections and updated live
  via `presence` events when users log in / out.

`[Screenshot: sidebar with green/gray status dots for online/offline users]`

### 3.3 Real-time chat
- One-to-one chat over a single **WebSocket** (`/ws/chat/{username}`).
- Messages are delivered in real time to the recipient when online.
- All messages are stored in the SQLite `messages` table, so reopening a
  conversation shows the **persisted history** (`/api/messages`).

`[Screenshot: two browsers — alice and emily exchanging messages in real time]`

### 3.4 File transfer
- Files are attached via the 📎 button and uploaded with `POST /api/upload`.
- Uploaded files are saved on the server under `uploads/`, and a **file record**
  is stored in the `messages` table (`message_type='file'`, `file_name`,
  `file_url`, `file_preview`=byte size).
- The receiver downloads via `GET /api/download/{id}` (forces the original
  filename). The chat bubble shows the file name and exact **byte count**.

`[Screenshot: file upload bubble "Sent a file: X (N bytes)" and the download link working]`

### 3.5 Video streaming room
- Selecting **HW4 Live Stream Room** opens a video page that plays the
  server-provided `videos/sample.mp4`.
- The server streams it at `GET /api/stream/video` with **HTTP Range support
  (206 Partial Content)**, so multiple clients can open the room and the video
  can be sought/scrubbed.
- Large video files are **not** included in the submission (see `videos/README.txt`).

`[Screenshot: two browsers both watching the streaming room]`

### 3.6 Ollama AI assistant
- A special **Ollama** contact is always shown online.
- Messages sent to it are forwarded by the server to the **local Ollama API**
  (`POST http://localhost:11434/api/chat`, model `llama3.2:3b`); the response is
  stored and shown in the chat.
- If Ollama is offline, the app degrades gracefully with an explanatory message.

`[Screenshot: conversation with the Ollama assistant answering a networking question]`

### 3.7 External weather API
- The top-right badge shows today's weather via **Open-Meteo** (no API key).
- Flow: browser → `GET /api/weather/today` → **server** calls Open-Meteo →
  result returned to the browser (the browser never calls Open-Meteo directly).
- Default city is **Seoul** (configurable via `WEATHER_CITY`).

`[Screenshot: weather badge, e.g. "Seoul: 23°C, Clear sky | H/L 25/15°C | rain 5%"]`

---

## 4. Database Design (SQLite — `app.db`)

```sql
users(    username PK, display_name, password (PBKDF2 hash), created_at )
messages( id PK AUTOINCREMENT, sender, receiver, body,
          message_type ('text'|'file'), file_name, file_url, file_preview, created_at )
sessions( token PK, username, created_at )
```

`[Screenshot: SQLite users table — passwords shown as hashes]`
`[Screenshot: SQLite messages table — text + file rows]`

---

## 5. API Reference

| Method | Path                      | Purpose                              |
|--------|---------------------------|--------------------------------------|
| POST   | `/api/auth/signup`        | Create account + start session       |
| POST   | `/api/auth/login`         | Log in + start session               |
| POST   | `/api/auth/logout`        | End session                          |
| GET    | `/api/auth/me`            | Current user                         |
| GET    | `/api/contacts`           | User list + online status            |
| GET    | `/api/messages?peer=`     | Chat history with a peer             |
| POST   | `/api/upload`             | Upload a file into a chat            |
| GET    | `/api/download/{id}`      | Download a file                      |
| GET    | `/api/video/info`         | Whether sample.mp4 is available      |
| GET    | `/api/stream/video`       | Range-based video stream (206)       |
| GET    | `/api/weather/today`      | Today's weather (server → Open-Meteo)|
| WS     | `/ws/chat/{username}`     | Real-time chat + presence            |

---

## 6. Integration with HW1, HW2, and HW4

This is the core of the assignment: HW5 reuses the **concepts and logic** built
in the previous homeworks and adapts them to the application layer (web).

### 6.1 HW1 → File transfer
HW1 implemented **TCP/UDP file transfer**: the client read a file in fixed-size
**chunks** (`chunk_size`), sent it, and the server counted
`total_received_bytes` and computed **throughput** (`safe_throughput` in
`common.py`), framing metadata with length-prefixed JSON
(`send_length_prefixed_json`).

In HW5, the **file upload/download** feature inherits this idea:
`POST /api/upload` reads the uploaded file in **64 KiB chunks** and records the
exact **byte count**, which is shown in the chat as *"Sent a file: X (N bytes)"*
— the same byte-accounting that HW1 reported as `total_received_bytes`. The
download endpoint reconstructs the file the receiver requested, mirroring HW1's
client→server→client file delivery, now over HTTP instead of raw sockets.

### 6.2 HW2 → Authentication + real-time chat
HW2 was an **authenticated multi-client TCP chat**: a SQLite `users` table
(username, displayname, password), hashed passwords, a `LOGIN`/`SIGNUP`
text protocol, a `clients` dictionary of connected sockets, a `broadcast()`
routine, and `JOIN`/`LEAVE` notifications.

HW5 reuses this design almost one-to-one, lifted to the web:

| HW2 (TCP sockets)                        | HW5 (HTTP + WebSocket)                                   |
|------------------------------------------|----------------------------------------------------------|
| SQLite `users` (username/displayname/pw) | SQLite `users` (username/display_name/password)          |
| `hashlib.md5` password                   | **PBKDF2-HMAC-SHA256 + salt** (stronger)                 |
| `LOGIN` / `SIGNUP` text commands         | `POST /api/auth/login` / `/signup` + session cookie      |
| `clients = {socket: name}` dictionary    | `ConnectionManager.active = {username: {WebSocket}}`     |
| `broadcast()` to all sockets             | `manager.send_to()` / `manager.broadcast()`              |
| `JOIN` / `LEAVE` messages                | `presence` events (online/offline dots)                  |

In addition, HW5 **persists chat history** in a `messages` table (HW2 only kept
users), so conversations survive a restart.

### 6.3 HW4 → Video streaming
HW4 was a **real-time UDP video streaming** server that read `sample.mp4` frame
by frame with OpenCV, JPEG-encoded each frame, split it into UDP **chunks** with
a binary header, and streamed to multiple registered clients.

HW5's **streaming room** serves the **same `sample.mp4`** but over the
application layer: `GET /api/stream/video` streams the file with **HTTP Range
requests (206 Partial Content)**, so multiple browser clients can watch and seek
within the video. The conceptual shift is instructive and worth noting in the
report:

| Aspect        | HW4 (UDP live stream)           | HW5 (HTTP stored stream)         |
|---------------|---------------------------------|----------------------------------|
| Transport     | UDP, connectionless             | HTTP/TCP, reliable               |
| Delivery      | Server **pushes** live frames   | Client **pulls** byte ranges     |
| Reliability   | Best-effort (frames may drop)   | Reliable, seekable               |
| Multi-client  | Registered clients in `clients` | Each browser issues Range GETs   |
| Same asset    | `sample.mp4`                    | **the same `sample.mp4`**        |

Together, the three homeworks compose into one coherent application: HW2's
authenticated real-time messaging is the backbone, HW1's file-transfer logic
becomes in-chat file sharing, and HW4's video delivery becomes the streaming
room — all unified by HTTP/WebSocket and a shared SQLite database.

---

## 7. Screenshot Checklist (for submission)

- [ ] Server terminal running (startup + request logs)
- [ ] Login and sign-up pages
- [ ] User list with online (green) and offline (gray) status — **two clients**
- [ ] Real-time chat between two users (two browser windows)
- [ ] File upload bubble with byte count + successful download
- [ ] Video streaming room playing sample.mp4 (two clients)
- [ ] Chat with the Ollama AI assistant
- [ ] Weather badge in the UI
- [ ] SQLite `users` table (hashed passwords)
- [ ] SQLite `messages` table (text + file rows)

> All screenshots must show **multiple clients running simultaneously** and
> include your PC username / proof that you ran it.

## 8. Notes & Limitations

- Webcam / WebRTC / live broadcasting are intentionally **not** implemented (the
  spec only requires serving a prepared video file).
- Sessions are stored server-side in SQLite; the cookie is HttpOnly.
- The app runs entirely on `localhost`; no VM or Linux environment is required.
