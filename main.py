from __future__ import annotations

import os
import re
import secrets
from typing import Dict, List, Optional, Set

from fastapi import (
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import database as db
from services import get_weather, ollama_chat

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
VIDEO_PATH = os.path.join(BASE_DIR, "videos", "sample.mp4")

COOKIE_NAME = "session_token"
DEFAULT_CITY = os.environ.get("WEATHER_CITY", "Seoul")

# Special, non-human contacts that always appear in everyone's chat list.
SPECIAL_CONTACTS = [
    {
        "username": "ollama",
        "display_name": "Ollama",
        "subtitle": "Always online - local Ollama API",
        "kind": "bot",
    },
    {
        "username": "hw4_stream",
        "display_name": "HW4 Live Stream Room",
        "subtitle": "Server video stream available",
        "kind": "room",
    },
]
SPECIAL_USERNAMES = {c["username"] for c in SPECIAL_CONTACTS}

app = FastAPI(title="CN HW5 Messenger")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

db.init_db()


# WebSocket connection manager (tracks who is online)
class ConnectionManager:
    def __init__(self) -> None:
        self.active: Dict[str, Set[WebSocket]] = {}

    async def connect(self, username: str, ws: WebSocket) -> None:
        await ws.accept()
        self.active.setdefault(username, set()).add(ws)

    def disconnect(self, username: str, ws: WebSocket) -> None:
        conns = self.active.get(username)
        if conns:
            conns.discard(ws)
            if not conns:
                self.active.pop(username, None)

    def is_online(self, username: str) -> bool:
        return bool(self.active.get(username))

    async def send_to(self, username: str, data: dict) -> None:
        for ws in list(self.active.get(username, set())):
            try:
                await ws.send_json(data)
            except Exception:
                pass

    async def broadcast(self, data: dict) -> None:
        for conns in list(self.active.values()):
            for ws in list(conns):
                try:
                    await ws.send_json(data)
                except Exception:
                    pass


manager = ConnectionManager()


# --------------------------------------------------------------------------- #
# Auth helpers
# --------------------------------------------------------------------------- #
def current_username(request: Request) -> Optional[str]:
    return db.get_session_user(request.cookies.get(COOKIE_NAME))


def require_user(request: Request) -> str:
    user = current_username(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


class SignupIn(BaseModel):
    username: str
    password: str
    display_name: str


class LoginIn(BaseModel):
    username: str
    password: str


# Pages
@app.get("/")
def index(request: Request):
    if not current_username(request):
        return RedirectResponse("/login")
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/login")
def login_page():
    return FileResponse(os.path.join(STATIC_DIR, "login.html"))


# Auth API
@app.post("/api/auth/signup")
def signup(body: SignupIn, response: Response):
    username = body.username.strip()
    display_name = body.display_name.strip() or username
    if not username or not body.password:
        raise HTTPException(status_code=400, detail="Username and password are required")
    if username in SPECIAL_USERNAMES:
        raise HTTPException(status_code=400, detail="That username is reserved")
    if not db.create_user(username, body.password, display_name):
        raise HTTPException(status_code=409, detail="Username already exists")
    token = db.create_session(username)
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax", max_age=60 * 60 * 24 * 7)
    return {"username": username, "display_name": display_name}


@app.post("/api/auth/login")
def login(body: LoginIn, response: Response):
    user = db.authenticate(body.username.strip(), body.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    token = db.create_session(user["username"])
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax", max_age=60 * 60 * 24 * 7)
    return user


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    db.delete_session(request.cookies.get(COOKIE_NAME))
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@app.get("/api/auth/me")
def me(request: Request):
    user = require_user(request)
    return db.get_user(user)


# Contacts (user list with online/offline status)
@app.get("/api/contacts")
def contacts(request: Request):
    user = require_user(request)
    items: List[dict] = []
    for c in SPECIAL_CONTACTS:
        items.append({**c, "online": True})
    for u in db.list_users(exclude=user):
        items.append(
            {
                "username": u["username"],
                "display_name": u["display_name"],
                "subtitle": "@" + u["username"],
                "kind": "user",
                "online": manager.is_online(u["username"]),
            }
        )
    return {"me": user, "contacts": items}


# Chat history
@app.get("/api/messages")
def messages(request: Request, peer: str):
    user = require_user(request)
    return {"messages": db.get_history(user, peer)}


# File transfer  (HW1 concept: chunked transfer + byte accounting)
@app.post("/api/upload")
async def upload(
    request: Request,
    receiver: str = Form(...),
    file: UploadFile = File(...),
):
    user = require_user(request)
    original = os.path.basename(file.filename or "file")
    stored = f"{secrets.token_hex(8)}__{original}"
    dest = os.path.join(UPLOAD_DIR, stored)

    size = 0
    with open(dest, "wb") as out:
        while True:
            chunk = await file.read(1024 * 64)  # stream in 64 KiB chunks
            if not chunk:
                break
            out.write(chunk)
            size += len(chunk)

    body = f"Sent a file: {original} ({size} bytes)"
    msg = db.save_message(
        sender=user,
        receiver=receiver,
        body=body,
        message_type="file",
        file_name=original,
        file_url=f"/uploads/{stored}",
        file_preview=str(size),
    )
    await manager.send_to(receiver, {"type": "message", "message": msg})
    await manager.send_to(user, {"type": "message", "message": msg})
    return msg


@app.get("/api/download/{message_id}")
def download(request: Request, message_id: int):
    require_user(request)
    msg = db.get_message(message_id)
    if not msg or msg["message_type"] != "file" or not msg["file_url"]:
        raise HTTPException(status_code=404, detail="File not found")
    path = os.path.join(BASE_DIR, msg["file_url"].lstrip("/"))
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="File missing on server")
    return FileResponse(path, filename=msg["file_name"], media_type="application/octet-stream")


# Video streaming room  (HW4 concept: serve the same sample.mp4)
@app.get("/api/video/info")
def video_info():
    return {"available": os.path.exists(VIDEO_PATH), "name": "sample.mp4"}


@app.get("/api/stream/video")
def stream_video(request: Request):
    if not os.path.exists(VIDEO_PATH):
        raise HTTPException(status_code=404, detail="Place a video at videos/sample.mp4")

    file_size = os.path.getsize(VIDEO_PATH)
    range_header = request.headers.get("range")
    chunk_size = 1024 * 1024  # 1 MiB

    def file_iter(start: int, end: int):
        with open(VIDEO_PATH, "rb") as f:
            f.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                data = f.read(min(chunk_size, remaining))
                if not data:
                    break
                remaining -= len(data)
                yield data

    if range_header:
        m = re.search(r"bytes=(\d+)-(\d*)", range_header)
        start = int(m.group(1)) if m else 0
        end = int(m.group(2)) if (m and m.group(2)) else file_size - 1
        end = min(end, file_size - 1)
        headers = {
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(end - start + 1),
            "Content-Type": "video/mp4",
        }
        return StreamingResponse(file_iter(start, end), status_code=206, headers=headers)

    headers = {"Accept-Ranges": "bytes", "Content-Length": str(file_size), "Content-Type": "video/mp4"}
    return StreamingResponse(file_iter(0, file_size - 1), headers=headers)


# Weather API  (browser -> our server -> Open-Meteo)
@app.get("/api/weather/today")
async def weather_today(request: Request, city: Optional[str] = None):
    require_user(request)
    return await get_weather(city or DEFAULT_CITY)


# Real-time chat over WebSocket
@app.websocket("/ws/chat/{username}")
async def ws_chat(ws: WebSocket, username: str):
    # Authenticate the socket using the same session cookie.
    session_user = db.get_session_user(ws.cookies.get(COOKIE_NAME))
    if not session_user or session_user != username:
        await ws.close(code=1008)
        return

    await manager.connect(username, ws)
    await manager.broadcast({"type": "presence", "username": username, "online": True})
    try:
        while True:
            data = await ws.receive_json()
            to = (data.get("to") or "").strip()
            text = (data.get("body") or "").strip()
            if not to or not text or to == "hw4_stream":
                continue

            msg = db.save_message(username, to, text, "text")
            await manager.send_to(username, {"type": "message", "message": msg})

            if to == "ollama":
                history = db.get_history(username, "ollama")
                reply = await ollama_chat(text, history)
                reply_msg = db.save_message("ollama", username, reply, "text")
                await manager.send_to(username, {"type": "message", "message": reply_msg})
            else:
                await manager.send_to(to, {"type": "message", "message": msg})
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(username, ws)
        if not manager.is_online(username):
            await manager.broadcast({"type": "presence", "username": username, "online": False})
