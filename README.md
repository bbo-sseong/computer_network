# Computer Networks HW5 — Integrated Messenger Web Application

A messenger-style web app integrating **authentication, real-time chat, file
transfer, a video-streaming room, an Ollama AI assistant, and an external
weather API**. Built with Python + FastAPI + WebSocket + SQLite.

Student: **Kim Boseong (2022314608)**

---

## 1. Requirements

* **macOS / Windows / Linux** — runs natively, no VM needed. (Tested on macOS, Apple Silicon.)
* **Python 3.9+**
* **Internet access** (for the weather API)
* **Ollama** (optional but required for the AI-assistant feature) — <https://ollama.com>

## 2. Setup

```bash
cd CN26-HW5

# 1) create a virtual environment
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 2) install dependencies
pip install -r requirements.txt

# 3) put the video file in place (see videos/README.txt)
#    -> videos/sample.mp4
```

### Ollama (AI assistant)

```bash
# install the Ollama app from https://ollama.com, then:
ollama pull llama3.2:3b
ollama serve          # usually already running after install (port 11434)
```

If Ollama is not running, the rest of the app still works — the assistant just
replies with a friendly "Ollama is not reachable" message.

## 3. Run

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Then open **<http://127.0.0.1:8000>** in your browser.

> To demo **multiple clients on one machine**, open the app in two windows —
> e.g. a normal window and an Incognito/Private window — and log in as two
> different users. (This is how the assignment's screenshots are made.)

## 4. Demo accounts

Pre-seeded in the database (password = username + `123`):

| Username | Password   | Display name   |
|----------|------------|----------------|
| alice    | alice123   | Alice Anderson |
| bob      | bob123     | Bob Brown      |
| mina     | mina123    | Mina Miller    |
| taylor   | taylor123  | Taylor Swift   |
| emily    | emily123   | Emily Johnson  |

You can also create new accounts from the **Sign up** tab.

## 5. Configuration (optional environment variables)

| Variable       | Default                  | Meaning                        |
|----------------|--------------------------|--------------------------------|
| `OLLAMA_URL`   | `http://localhost:11434` | Ollama API base URL            |
| `OLLAMA_MODEL` | `llama3.2:3b`            | Ollama model name              |
| `WEATHER_CITY` | `Seoul`                  | Default city for the weather   |

```bash
OLLAMA_MODEL=llama3.2:3b WEATHER_CITY=Suwon uvicorn main:app --port 8000
```

## 6. Project layout

```
CN26-HW5/
├── main.py            # FastAPI app: routes, WebSocket, video streaming
├── database.py        # SQLite schema, password hashing, sessions, messages
├── services.py        # Ollama + Open-Meteo weather integrations
├── requirements.txt
├── static/
│   ├── login.html     # login / sign-up page
│   ├── index.html     # messenger UI
│   ├── style.css
│   └── app.js         # front-end logic (REST + WebSocket)
├── uploads/           # uploaded files (created at runtime)
├── videos/            # put sample.mp4 here (not submitted if large)
└── app.db             # SQLite DB (created at runtime)
```

## 7. Troubleshooting

* **Video room empty / 404** — make sure `videos/sample.mp4` exists.
* **Weather says "unavailable"** — you are offline, or the city name was not found.
* **AI assistant "not reachable"** — start Ollama and `ollama pull llama3.2:3b`.
* **Port already in use** — change `--port`, or stop the other process:
  `kill $(lsof -ti tcp:8000)`.
