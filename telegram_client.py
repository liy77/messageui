"""Resident Telegram adapter for MessageUI. The client and its database belong to TDLib."""
import datetime as dt
import json
import os
from pathlib import Path
import queue
import shutil
import re
import sys
import threading
import time

PAGE = 20
HISTORY = 30


def formatted(content):
    kind = content.get("@type", "")
    plain = (content.get("text") or content.get("caption") or {}).get("text", "")
    if plain:
        return plain
    return {"messagePhoto": "Foto", "messageVideo": "Vídeo", "messageVoiceNote": "Áudio",
            "messageAudio": "Música", "messageSticker": "Figurinha", "messageAnimation": "GIF",
            "messageLocation": "Localização", "messageContact": "Contato",
            "messageCall": "Chamada", "messagePoll": "Enquete",
            "messageDocument": content.get("document", {}).get("file_name", "Arquivo")
            }.get(kind, "Mensagem de serviço")


def attachment(content):
    if content.get("@type") == "messagePhoto":
        sizes = content["photo"]["sizes"]
        if sizes:
            return max(sizes, key=lambda s: s["width"] * s["height"])["photo"]["id"], "foto.jpg"
    for key, field, default in (("document", "document", "arquivo"), ("video", "video", "video.mp4"),
                                ("audio", "audio", "audio.mp3"), ("voice_note", "voice", "audio.ogg"),
                                ("animation", "animation", "animacao.mp4"), ("sticker", "sticker", "figurinha.webp")):
        data = content.get(key)
        if isinstance(data, dict) and field in data:
            name = Path(data.get("file_name") or default).name
            return data[field]["id"], re.sub(r'[^\w .()-]', '_', name)[:180] or default
    return 0, ""


def choose_file(title, suggested=None):
    import tkinter as tk
    from tkinter import filedialog, messagebox
    window = tk.Tk()
    window.withdraw()
    try:
        if suggested is not None:
            return filedialog.asksaveasfilename(title=title, parent=window, initialfile=suggested)
        path = filedialog.askopenfilename(title=title, parent=window)
        if path and messagebox.askyesno(title, f"Enviar {Path(path).name}?", parent=window):
            return path
    finally:
        window.destroy()


def stamp(m):
    return m.get("date", 0), m.get("id", 0)


def date(m):
    return dt.datetime.fromtimestamp(m["date"]).strftime("%d/%m/%Y %H:%M:%S")


def publish(**updates):
    # SET is one physical line. Never let remote text become a sidecar instruction.
    lines = ["BEGIN"]
    for key, value in updates.items():
        text = str(value).replace("\0", "").replace("\r", " ").replace("\n", " ")
        lines.append(f"SET {key} {text}")
    print("\n".join(lines + ["COMMIT"]), flush=True)


def read_commands(stream, incoming):
    batch = {}
    for line in stream:
        if not line.strip():
            incoming.put(batch)
            batch = {}
        else:
            k, _, v = line.rstrip("\r\n").partition("=")
            batch[k] = re.sub(r"\\([nr\\])", lambda m: {"n": "\n", "r": "\r", "\\": "\\"}[m[1]], v)
    incoming.put(None)


class Telegram:
    def __init__(self, send, emit=publish):
        self.send, self.emit = send, emit
        self.chats, self.rows, self.users = {}, {}, {}
        self.selected = self.page = self.offset = 0
        self.ready = self.loading = self.end = False
        self.request = self.pending = 0
        self.last_command = None
        self.focus = 0
        self.history_done = False
        self.dirty = False
        self.note = ""
        self.failed = {}
        self.unsent = {}
        self.downloads = {}
        self.previous = {}
        self.filter = ""
        self.deleted = set()
        self.changed = {}

    def query(self, typ, **args):
        self.send({"@type": typ, **args})

    def load_chats(self):
        if self.loading or self.end:
            return
        self.loading = True
        self.query("loadChats", chat_list={"@type": "chatListMain"}, limit=100, **{"@extra": "list"})

    def history(self, extend=False):
        if not self.selected or self.pending or (extend and self.history_done):
            return
        self.request += 1
        self.pending = self.request
        anchor = min(self.rows.values(), key=stamp)["id"] if extend and self.rows else 0
        self.query("getChatHistory", chat_id=self.selected, from_message_id=anchor,
                   offset=0, limit=50, only_local=False, **{"@extra": f"history:{self.request}:{anchor}"})

    def select(self, cid):
        if cid and cid not in self.chats:
            return
        if self.selected:
            self.query("closeChat", chat_id=self.selected)
        self.rows.clear()
        self.deleted.clear()
        self.changed.clear()
        self.selected, self.offset, self.pending, self.history_done = cid, 0, 0, False
        self.note = ""
        if cid:
            self.query("openChat", chat_id=cid)
            self.history()
        self.dirty = True

    def command(self, cmd):
        term = cmd.get("tg_query", "").strip().casefold()
        if term != self.filter:
            self.filter, self.page, self.dirty = term, 0, True
        token = cmd.get("tg_cmd", "0")
        if self.last_command is None or self.last_command == token:
            self.last_command = token
            return
        self.last_command = token
        if not self.ready:
            return
        action = cmd.get("tg_action", "")
        if action == "pick":
            self.select(int(cmd.get("tg_target") or 0))
        elif action == "back":
            self.select(0)
        elif action == "search":
            self.page = 0
            self.filter = cmd.get("tg_query", "").strip().casefold()
        elif action == "next":
            self.page += 1
            self.load_chats()
        elif action == "prev":
            self.page = max(0, self.page - 1)
        elif action == "older":
            if self.offset + HISTORY < len(self.rows):
                self.offset += HISTORY
            if len(self.rows) < self.offset + HISTORY + 1:
                self.history(True)
        elif action == "newer":
            self.offset = 0
        elif action == "refresh":
            if self.selected:
                self.history()
            else:
                self.end = False
                self.load_chats()
        elif action == "restore":
            if self.selected in self.unsent:
                self.emit(tg_draft=self.unsent.pop(self.selected))
                self.note = ""
        elif action in ("attach", "save"):
            if not self.selected or cmd.get("tg_target") != str(self.selected):
                return
            if action == "attach":
                path = choose_file("Enviar para " + self.chats[self.selected]["title"])
                if not path:
                    return
                self.query("sendMessage", chat_id=self.selected, input_message_content={
                    "@type": "inputMessageDocument", "document": {"@type": "inputFileLocal", "path": path}},
                    **{"@extra": "upload:" + token})
                self.note = "Enviando arquivo…"
                self.offset = 0
            else:
                mid = int(cmd.get("tg_file") or 0)
                fid, name = attachment(self.rows.get(mid, {}).get("content", {}))
                if not fid:
                    return
                self.downloads[token] = (self.selected, mid, fid, name)
                self.query("downloadFile", file_id=fid, priority=16, offset=0, limit=0, synchronous=True,
                           **{"@extra": "download:" + token})
                self.note = "Baixando arquivo…"
        elif action == "send":
            text = cmd.get("tg_out", "")
            if not text.strip() or not self.selected or str(self.selected) != cmd.get("tg_target"):
                return
            if len(text) > 4096:
                self.unsent[self.selected] = text
                self.note = "Texto longo demais. Divida a mensagem."
            else:
                self.failed[token] = (self.selected, text)
                self.query("sendMessage", chat_id=self.selected, input_message_content={
                    "@type": "inputMessageText", "text": {"@type": "formattedText", "text": text, "entities": []}},
                    **{"@extra": "send:" + token})
                self.note = "Enviando…"
                self.offset = 0
        self.dirty = True

    def update(self, obj):
        kind = obj["@type"]
        extra = str(obj.get("@extra", ""))
        cid = obj.get("chat_id")
        if extra == "list":
            self.loading = False
            self.end = obj.get("code") == 404
            if kind == "error" and not self.end:
                self.note = "Falha ao carregar conversas. Tente atualizar."
        elif extra.startswith("history:"):
            _, seq, anchor = extra.split(":")
            if self.pending != int(seq):
                return
            self.pending = 0
            if kind == "error":
                self.note = "Não foi possível carregar o histórico."
            else:
                before = len(self.rows)
                for m in obj["messages"]:
                    if m["chat_id"] == self.selected and m["id"] not in self.deleted:
                        if m["id"] in self.changed:
                            m["content"] = self.changed[m["id"]]
                        self.rows.setdefault(m["id"], m)
                if not obj["messages"] or (int(anchor) and len(self.rows) == before):
                    self.history_done = True
                elif len(self.rows) < self.offset + HISTORY + 1:
                    self.history(True)
        elif extra.startswith("download:"):
            job = self.downloads.pop(extra[9:], None)
            if not job or job[0] != self.selected:
                return
            self.note = "Falha ao baixar arquivo."
            local = obj.get("local", {})
            if (obj.get("id") == job[2] and local.get("is_downloading_completed")
                    and attachment(self.rows.get(job[1], {}).get("content", {}))[0] == job[2]):
                dest = choose_file("Salvar arquivo", job[3])
                self.note = ""
                if dest:
                    try:
                        shutil.copyfile(local["path"], dest)
                        self.note = "Arquivo salvo."
                    except OSError:
                        self.note = "Não foi possível salvar o arquivo."
        elif extra.startswith("upload:"):
            self.note = "Falha ao enviar arquivo." if kind == "error" else ""
            if kind == "message" and cid == self.selected and obj["id"] not in self.deleted:
                self.rows[obj["id"]] = obj
        elif extra.startswith("send:"):
            pair = self.failed.pop(extra[5:], None)
            if pair and kind == "error":
                self.unsent[pair[0]] = pair[1]
            if pair and pair[0] == self.selected:
                if kind == "error":
                    self.note = "Falha ao enviar. Tente novamente."
                else:
                    self.emit(tg_sent=extra[5:])
                    self.note = ""
                    if obj["id"] not in self.deleted:
                        self.rows[obj["id"]] = obj
        elif kind == "updateNewChat":
            chat = obj["chat"]
            self.chats[chat["id"]] = chat
        elif kind == "updateUser":
            user = obj["user"]
            self.users[user["id"]] = (user.get("first_name", "") + " " + user.get("last_name", "")).strip()
            if not self.selected:
                return
        elif kind == "updateChatTitle" and cid in self.chats:
            self.chats[cid]["title"] = obj["title"]
        elif kind == "updateChatLastMessage" and cid in self.chats:
            self.chats[cid].update(last_message=obj.get("last_message"), positions=obj["positions"])
        elif kind == "updateChatPosition" and cid in self.chats:
            pos = obj["position"]
            positions = [p for p in self.chats[cid]["positions"] if p["list"] != pos["list"]]
            if int(pos["order"]):
                positions.append(pos)
            self.chats[cid]["positions"] = positions
        elif kind == "updateChatReadInbox" and cid in self.chats:
            self.chats[cid]["unread_count"] = obj["unread_count"]
        elif kind in ("updateNewMessage", "updateMessageSendSucceeded", "updateMessageSendFailed"):
            m = obj["message"]
            cid = m["chat_id"]
            if cid == self.selected:
                if "old_message_id" in obj:
                    self.deleted.add(obj["old_message_id"])
                    self.rows.pop(obj["old_message_id"], None)
                if kind == "updateMessageSendFailed":
                    if m["content"]["@type"] == "messageText":
                        self.unsent[cid] = formatted(m["content"])
                    self.note = "Falha na entrega."
                if m["id"] not in self.deleted:
                    if self.offset and m["id"] not in self.rows:
                        self.offset += 1
                    self.rows[m["id"]] = m
            if cid in self.chats and stamp(m) >= stamp(self.chats[cid].get("last_message") or {}):
                self.chats[cid]["last_message"] = m
        elif kind == "updateMessageContent":
            mid = obj["message_id"]
            if cid == self.selected:
                self.changed[mid] = obj["new_content"]
                if mid in self.rows:
                    self.rows[mid]["content"] = obj["new_content"]
            last = self.chats.get(cid, {}).get("last_message")
            if last and last["id"] == mid:
                last["content"] = obj["new_content"]
        elif kind == "updateDeleteMessages" and not obj.get("from_cache"):
            for mid in obj["message_ids"]:
                if cid == self.selected:
                    self.deleted.add(mid)
                    self.rows.pop(mid, None)
                last = self.chats.get(cid, {}).get("last_message")
                if last and last["id"] == mid:
                    self.chats[cid]["last_message"] = None
        else:
            return
        self.dirty = True

    def render(self):
        out = dict(tg_open=int(bool(self.selected)), tg_note=self.note)
        chats = [c for c in self.chats.values() if any(p["list"]["@type"] == "chatListMain"
                 and int(p["order"]) for p in c["positions"]) and self.filter in c["title"].casefold()]
        chats.sort(key=lambda c: (stamp(c.get("last_message") or {}), c["id"]), reverse=True)
        self.page = min(self.page, max(0, (len(chats)-1)//PAGE))
        subset = chats[self.page*PAGE:][:PAGE]
        out.update(tg_count=len(subset), tg_list_page=self.page+1, tg_current=str(self.selected))
        for i, chat in enumerate(subset, 1):
            m = chat.get("last_message")
            unread = chat.get("unread_count", 0)
            out[f"tg_id{i}"] = str(chat["id"])
            out[f"tg_name{i}"] = (f"({unread}) " if unread else "") + chat["title"]
            out[f"tg_preview{i}"] = formatted(m["content"])[:100] if m else ""
            out[f"tg_time{i}"] = date(m) if m else ""
        if self.selected:
            rows = sorted(self.rows.values(), key=stamp, reverse=True)
            self.offset = min(self.offset, max(0, len(rows)-1))
            page = rows[self.offset:][:HISTORY]
            out.update(tg_title=self.chats[self.selected]["title"], tg_current=str(self.selected),
                       tg_n=len(page), tg_more=int(not self.history_done or len(rows)>self.offset+HISTORY),
                       tg_page=self.offset//HISTORY+1)
            # Reposition only after the new page is ready. Draft edits, file
            # actions and background updates must not pull the user to the end.
            if (out["tg_current"], out["tg_page"]) != (self.previous.get("tg_current"), self.previous.get("tg_page")):
                self.focus += 1
                out["tg_focus"] = self.focus
            for i, m in enumerate(page, 1):
                sender = self.users.get(m.get("sender_id", {}).get("user_id"), self.chats[self.selected]["title"])
                state = (m.get("sending_state") or {}).get("@type")
                mark = " · falhou" if state == "messageSendingStateFailed" else " · enviando" if state else ""
                out[f"tg_meta{i}"] = ("Você" if m["is_outgoing"] else sender) + " · " + date(m) + mark
                out[f"tg_text{i}"] = formatted(m["content"])
                out[f"tg_file{i}"] = str(m["id"]) if attachment(m["content"])[0] else ""
        out["tg_retry"] = int(self.selected in self.unsent)
        delta = {k: v for k, v in out.items() if self.previous.get(k) != v}
        if delta:
            self.emit(**delta)
            self.previous.update(delta)
        self.dirty = False


def credentials(root):
    config = {}
    file = root / "telegram.env"
    if file.is_file():
        for line in file.read_text(encoding="utf-8-sig").splitlines():
            key, _, value = line.partition("=")
            config[key.strip()] = value.strip()
    app = config.get("TELEGRAM_API_ID") or os.getenv("TELEGRAM_API_ID", "")
    secret = config.get("TELEGRAM_API_HASH") or os.getenv("TELEGRAM_API_HASH", "")
    return (int(app), secret) if app.isdigit() and 0 < int(app) < 2**31 and secret else None


def password():
    # Never put a password into a persisted MUI signal, argv or the log.
    import tkinter as tk
    from tkinter import simpledialog
    window = tk.Tk()
    window.withdraw()
    try:
        return simpledialog.askstring("Telegram · MessageUI", "Senha da verificação em duas etapas",
                                      show="*", parent=window)
    finally:
        window.destroy()


class Client:
    def __init__(self, root):
        self.root = root
        self.client = self.td = None
        self.model = Telegram(self.send)
        self.state = ""
        self.qr = None
        self.go = "0"
        self.active = False

    def send(self, request):
        self.td.td_send(self.client, json.dumps(request).encode("utf8"))

    def status(self, step, title, text):
        publish(tg_step=step, tg_state=title, tg_status=text)

    def start(self):
        self.keys = credentials(self.root)
        if not self.keys:
            self.status(4, "Configuração", "Defina TELEGRAM_API_ID e TELEGRAM_API_HASH em .data/telegram.env.")
            return
        if self.client:
            self.authorize()
            return
        import tdjson
        self.td = tdjson
        tdjson.td_execute(b'{"@type":"setLogVerbosityLevel","new_verbosity_level":0}')
        self.client = tdjson.td_create_client_id()
        self.status(1, "Conectando…", "Iniciando o Telegram…")
        self.model.query("getOption", name="version")

    def authorize(self):
        if self.state == "authorizationStateWaitTdlibParameters":
            self.model.query("setTdlibParameters", database_directory=str(self.root / "tdlib"),
                             use_file_database=True, use_chat_info_database=True, use_message_database=True,
                             use_secret_chats=False, api_id=self.keys[0], api_hash=self.keys[1],
                             system_language_code="pt", device_model="MessageUI", system_version="Windows",
                             application_version="1.0", **{"@extra": "auth"})
        elif self.state == "authorizationStateWaitPhoneNumber":
            self.model.query("requestQrCodeAuthentication", other_user_ids=[], **{"@extra": "auth"})
        elif self.state == "authorizationStateWaitPassword" and self.active:
            answer = password()
            if answer:
                self.model.query("checkAuthenticationPassword", password=answer, **{"@extra": "auth"})
            else:
                self.status(4, "Senha necessária", "Clique em Conectar para tentar novamente.")
        elif self.state == "authorizationStateReady":
            self.model.ready = True
            self.status(3, "Conectado", "")
            self.model.load_chats()
        elif self.state == "authorizationStateClosed":
            publish(tg_count=0, tg_open=0, tg_n=0, tg_draft="", tg_out="", tg_target="", tg_query="")
            self.client = None
            self.model = Telegram(self.send)
            self.status(0, "Desconectado", "Conecte a conta novamente.")
        elif self.state in ("authorizationStateLoggingOut", "authorizationStateClosing"):
            self.model.ready = False
            self.status(1, "Encerrando…", "")
        elif self.state not in ("", "authorizationStateWaitOtherDeviceConfirmation"):
            self.status(4, "Ação necessária", "Confirme o acesso no Telegram do celular.")

    def discard_qr(self):
        if self.qr:
            self.qr.unlink(missing_ok=True)
            self.qr = None
            publish(tg_qr="")

    def event(self, obj):
        if obj["@type"] == "updateAuthorizationState":
            state = obj["authorization_state"]
            self.state = state["@type"]
            self.discard_qr()
            if self.state == "authorizationStateWaitOtherDeviceConfirmation":
                import qrcode
                from qrcode.image.pure import PyPNGImage
                self.qr = self.root / f"tg-qr-{time.time_ns()}.png"
                with self.qr.open("wb") as output:
                    qrcode.make(state["link"], image_factory=PyPNGImage).save(output)
                publish(tg_qr=self.qr.as_posix())
                self.status(2, "QR pronto", "No Telegram, abra Dispositivos e escaneie o QR.")
            else:
                self.authorize()
        elif obj["@type"] == "error" and obj.get("@extra") == "auth":
            msg = obj.get("message")
            reason = {"PASSWORD_HASH_INVALID": "Senha incorreta.", "API_ID_INVALID": "Confira o ID e o hash da aplicação."}
            self.status(4, "Não conectado", reason.get(msg, "Verifique a rede e tente novamente."))
        elif obj["@type"] == "updateConnectionState" and self.model.ready:
            online = obj["state"]["@type"] == "connectionStateReady"
            publish(tg_state="Conectado" if online else "Reconectando…")
        else:
            self.model.update(obj)

    def input(self, cmd):
        active = cmd.get("account") == "2"
        resume = active and not self.active
        self.active = active
        go = cmd.get("go_tg", "0")
        if active and (go != self.go or (resume and not self.client and (self.root/"tdlib").is_dir())
                       or (resume and self.state == "authorizationStateWaitPassword")):
            self.start()
        self.go = go
        if (active and cmd.get("tg_action") == "logout" and self.model.ready
                and self.model.last_command is not None and cmd.get("tg_cmd") != self.model.last_command):
            self.model.query("logOut")
        self.model.command(cmd)
        if resume:
            self.model.dirty = True

    def run(self):
        incoming = queue.Queue()
        threading.Thread(target=read_commands, args=(sys.stdin, incoming), daemon=True).start()
        redraw = 0
        try:
            while True:
                try:
                    cmd = incoming.get(timeout=0 if self.client else 0.5)
                    if cmd is None:
                        break
                    self.input(cmd)
                except queue.Empty:
                    pass
                if self.client:
                    data = self.td.td_receive(0.05)
                    if data:
                        event = json.loads(data)
                        if event.get("@client_id") == self.client:
                            self.event(event)
                if self.active and self.model.ready and self.model.dirty and time.monotonic() >= redraw:
                    self.model.render()
                    redraw = time.monotonic() + .12
        finally:
            self.discard_qr()
            if self.client:
                self.model.query("close")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    sys.stdin.reconfigure(encoding="utf8")
    if "--check" in sys.argv:
        import tdjson
        print(json.loads(tdjson.td_execute(b'{"@type":"getOption","name":"version"}'))["value"])
    else:
        try:
            Client(Path(os.environ["MUI_DATA"])).run()
        except Exception:
            publish(tg_step=4, tg_state="Erro", tg_status="Não foi possível iniciar o Telegram. Verifique a instalação.")
            raise SystemExit(1)
