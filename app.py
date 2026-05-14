from flask import Flask, render_template, request, jsonify, send_from_directory
from flask_socketio import SocketIO, emit
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
import json, os

app = Flask(__name__)
app.config["SECRET_KEY"] = "chatapp2026"
app.config["UPLOAD_FOLDER"] = "/app/data/uploads"
socketio = SocketIO(app, cors_allowed_origins="*")

USERS_FILE    = "/app/data/users.json"
MESSAGES_FILE = "/app/data/messages.json"
ALLOWED       = {"png","jpg","jpeg","gif","pdf","txt"}
ADMIN         = "jiji"
online_users  = {}
def load(path, default):
    if os.path.exists(path):
        with open(path) as f: return json.load(f)
    return default

def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f: json.dump(data, f)

def members():
    return [{"name": u, "online": u in online_users.values()}
            for u in load(USERS_FILE, {})]
@app.route("/")
def home(): return render_template("index.html")

@app.route("/register", methods=["POST"])
def register():
    d = request.get_json()
    u, p = d.get("username","").strip(), d.get("password","").strip()
    if len(u) < 3 or len(p) < 4:
        return jsonify({"ok": False, "msg": "Username ≥3 chars, password ≥4 chars"})
    users = load(USERS_FILE, {})
    if u in users: return jsonify({"ok": False, "msg": "Username taken!"})
    users[u] = generate_password_hash(p)
    save(USERS_FILE, users)
    return jsonify({"ok": True, "msg": "Account created!"})

@app.route("/login", methods=["POST"])
def login():
    d = request.get_json()
    u, p = d.get("username","").strip(), d.get("password","").strip()
    users = load(USERS_FILE, {})
    if u not in users or not check_password_hash(users[u], p):
        return jsonify({"ok": False, "msg": "Wrong username or password"})
    return jsonify({"ok": True, "admin": u == ADMIN})

@app.route("/upload", methods=["POST"])
def upload():
    file = request.files.get("file")
    user = request.form.get("username", "?")
    if not file or file.filename.rsplit(".",1)[-1].lower() not in ALLOWED:
        return jsonify({"ok": False})
    fn = datetime.now().strftime("%Y%m%d%H%M%S") + "_" + secure_filename(file.filename)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    file.save(os.path.join(app.config["UPLOAD_FOLDER"], fn))
    msgs = load(MESSAGES_FILE, [])
    msg  = {"id": len(msgs), "user": user, "text": "", "file": fn,
            "time": datetime.now().strftime("%H:%M"), "deleted": False}
    msgs.append(msg); save(MESSAGES_FILE, msgs)
    socketio.emit("new_message", msg)
    return jsonify({"ok": True})

@app.route("/uploads/<fn>")
def get_file(fn): return send_from_directory(app.config["UPLOAD_FOLDER"], fn)

@app.route("/admin/users")
def admin_users():
    if request.args.get("requester") != ADMIN:
        return jsonify({"ok": False})
    return jsonify({"ok": True, "users": members()})

@app.route("/admin/delete_user", methods=["POST"])
def admin_delete_user():
    d = request.get_json()
    if d.get("requester") != ADMIN: return jsonify({"ok": False})
    target = d.get("username","")
    users = load(USERS_FILE, {})
    if target in users: del users[target]; save(USERS_FILE, users)
    socketio.emit("force_logout", {"user": target})
    return jsonify({"ok": True})

@app.route("/admin/clear", methods=["POST"])
def admin_clear():
    if request.get_json().get("requester") != ADMIN: return jsonify({"ok": False})
    save(MESSAGES_FILE, [])
    socketio.emit("cleared")
    return jsonify({"ok": True})
@socketio.on("history")
def history(): emit("history", load(MESSAGES_FILE, []))

@socketio.on("msg")
def handle_msg(d):
    msgs = load(MESSAGES_FILE, [])
    m = {"id": len(msgs), "user": d["user"], "text": d["text"], "file": "",
         "time": datetime.now().strftime("%H:%M"), "deleted": False}
    msgs.append(m); save(MESSAGES_FILE, msgs)
    emit("msg", m, broadcast=True)

@socketio.on("del")
def handle_del(d):
    msgs = load(MESSAGES_FILE, [])
    i = d["id"]
    if 0 <= i < len(msgs):
        if msgs[i]["user"] == d["user"] or d["user"] == ADMIN:
            msgs[i]["deleted"] = True; msgs[i]["text"] = ""
            save(MESSAGES_FILE, msgs)
            emit("del", {"id": i}, broadcast=True)

@socketio.on("join")
def handle_join(d):
    online_users[request.sid] = d["user"]
    emit("members", members(), broadcast=True)

@socketio.on("disconnect")
def handle_disc():
    online_users.pop(request.sid, None)
    emit("members", members(), broadcast=True)

if __name__ == "__main__":
    socketio.run(app, host="0.0.0.0", port=5000, debug=True)
