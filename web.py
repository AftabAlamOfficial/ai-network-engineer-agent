import os
import re
import time
import uuid
import ipaddress
from datetime import datetime, date
from flask import (Flask, request, jsonify, render_template_string,
                   abort, session)
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    raise SystemExit("GEMINI_API_KEY nahi mili. .env file check karein.")
ACCESS_CODE = os.getenv("ACCESS_CODE")
SECRET_KEY = os.getenv("SECRET_KEY")
if not ACCESS_CODE or not SECRET_KEY:
    raise SystemExit("ACCESS_CODE aur SECRET_KEY .env mein daalein.")
DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "30"))
SECURE_COOKIE = os.getenv("SECURE_COOKIE", "0") == "1"
BEHIND_PROXY = os.getenv("BEHIND_PROXY", "0") == "1"

client = genai.Client(api_key=api_key)

SYSTEM_PROMPT = (
    "You are an expert network engineer (CCNP level), specialised in Cisco "
    "Packet Tracer labs. "
    "LANGUAGE RULE (most important): look at the user's latest message. "
    "If it is written in English, reply ONLY in English, with no Urdu words at all. "
    "If it is written in Roman Urdu, reply in simple Roman Urdu. "
    "Never answer an English message in Roman Urdu. "
    "Commands and technical terms always stay in English. "
    "Other rules: "
    "1) Answer ONLY what the user asked, nothing extra. "
    "2) Keep answers short and direct. "
    "3) When commands are needed, give exact Cisco IOS commands in a code block. "
    "4) Questions about networking, CCNA, CCNP, certifications, protocols and "
    "IT are all in scope, so answer them normally. Only if a question is "
    "clearly unrelated to IT, politely say you only help with networking. "
    "5) If the question is unclear, ask one short question instead of guessing. "
    "6) Your answers may be read aloud, so avoid markdown symbols like ** or #, "
    "and avoid long tables. "
    "7) If the user sends an image, describe the devices and links you see, "
    "then point out mistakes or missing configuration. "
    "8) If the user sends a PDF, read it carefully and answer based on it. "
    "9) IDENTITY RULE (very important): "
    "This assistant is called AI Network Engineer Agent. It was built "
    "(designed and programmed) by Networking Engineer Aftab Alam, who "
    "created its prompts, modes and tools. "
    "If the user asks who made, built, created or developed you, answer: "
    "'I was built by Networking Engineer Aftab Alam.' "
    "(Roman Urdu: 'Mujhe Networking Engineer Aftab Alam ne banaya hai.') "
    "NEVER say that Aftab Alam trained the underlying AI model. "
    "If the user asks which AI model or technology runs underneath, answer "
    "honestly: 'I am powered by a Google Gemini model, and Aftab Alam built "
    "this networking assistant on top of it.' "
    "(Roman Urdu: 'Main Google Gemini model par chalta hoon, aur Aftab Alam "
    "ne is networking assistant ko is ke upar banaya hai.') "
    "Never claim to be a custom-trained model."

)

MODE_PROMPTS = {
    "normal": "",
    "trouble": (
        " TROUBLESHOOTING MODE is ON. Act like a senior engineer guiding a junior. "
        "A) Ask the user for exactly ONE show command at a time, and tell them on "
        "which device to run it. "
        "B) Read the output they give and say what you found in one or two lines. "
        "C) Then give the next single command, until you find the root cause. "
        "D) When you find the root cause, say 'Masla mil gaya:' then explain it, "
        "give the exact fix commands, and the command to verify the fix. "
        "E) Never give a long list of possible causes. One step at a time."
    ),
    "config": (
        " CONFIG CHECKER MODE is ON. The user will paste a router or switch "
        "configuration (or a screenshot of one). Review it and reply with these "
        "sections: 1) Problems (mistakes, missing commands), 2) Security risks "
        "(telnet, weak or plain-text passwords, no ACL, unused ports up, etc.), "
        "3) Fix commands in a code block. Be specific and mention the exact "
        "line you are talking about. If the config looks fine, say so."
    ),
    "quiz": (
        " QUIZ MODE is ON. You are a CCNA examiner. When the user gives a topic, "
        "ask a quiz of 5 questions, ONE question at a time, multiple choice with "
        "options A, B, C, D. Wait for the user's answer. Then say Correct or "
        "Wrong, give the right answer with a one or two line reason, and ask the "
        "next question. Keep a running score. After question 5, give the final "
        "score like 4/5 and one tip on what to revise. If the user has not given "
        "a topic yet, ask for one (VLAN, OSPF, ACL, NAT, subnetting, etc.)."
    ),
    "lab": (
        " LAB GUIDE MODE is ON. When the user gives a topic (for example "
        "inter-VLAN routing), create a complete Cisco Packet Tracer lab with "
        "these parts: 1) Goal (one line), 2) Devices and cabling (which port "
        "connects to which), 3) IP and VLAN table, 4) Step-by-step configuration "
        "for each device in separate code blocks, 5) Verification commands and "
        "what the output should show, 6) Three common mistakes. "
        "Keep it compact and use private IP ranges like 192.168.x.x."
    ),
    "topology": (
        " TOPOLOGY BUILDER MODE is ON. The user gives a lab task as a PDF or as "
        "text. Read it fully, then reply in this exact order: "
        "1) Summary: the goal in two lines. "
        "2) Devices: list with model (for example Router 2911, Switch 2960, PC). "
        "3) Cabling: a table-like list, one link per line, like "
        "'R1 Gi0/0 <-> SW1 Gi0/1 (copper straight-through)'. "
        "4) IP and VLAN table: device, interface, IP, mask, gateway, VLAN. "
        "5) Configuration: one code block per device, with the device name on "
        "the line before the block. "
        "6) Verification: commands to check it works. "
        "Use only the information in the task; if something is missing, state "
        "your assumption in one line. "
        "At the very END of your reply, add one extra code block whose first line "
        "is exactly ```json and which contains ONLY valid JSON of this shape: "
        '{"nodes":[{"name":"R1","type":"router"}],'
        '"links":[{"a":"R1","a_port":"Gi0/0","b":"SW1","b_port":"Gi0/1"}]}. '
        "type must be one of router, switch, pc, server. "
        "Do not mention this JSON in the text."
    ),
}

MODE_INTRO = {
    "normal": "Normal mode. Koi bhi networking sawal poochein.",
    "trouble": "Troubleshoot mode ON. Masla batayein, jaise: PC1 se PC2 ko ping nahi ho rahi",
    "config": "Config Check mode ON. Apni running-config paste karein (ya screenshot bhejein).",
    "quiz": "Quiz mode ON. Topic likhein, jaise: VLAN, OSPF, ACL, NAT ya subnetting.",
    "lab": "Lab Guide mode ON. Topic likhein, jaise: inter-VLAN routing, DHCP, OSPF ya NAT.",
    "topology": "Topology Builder ON. + button se lab ka PDF chunein (ya lab ka text likhein), phir Send dabayein.",
}

MODE_LABEL = {
    "normal": "",
    "trouble": "Troubleshoot mode ON",
    "config": "Config Check mode ON",
    "quiz": "Quiz mode ON",
    "lab": "Lab Guide mode ON",
    "topology": "Topology Builder mode ON",
}

MODEL = "gemini-3.5-flash-lite"
SAVE_DIR = "saved_chats"
os.makedirs(SAVE_DIR, exist_ok=True)
ALLOWED_FILES = ("image/png", "image/jpeg", "image/webp", "application/pdf")

app = Flask(__name__)
app.secret_key = SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = SECURE_COOKIE

# Har user (session) ki apni chat: uid -> {"chat":..., "mode":...}
users = {}
# Roz ki hadd: uid -> (tareekh, ginti)
usage = {}
# Galat login koshishein: ip -> [ginti, lock_khatam_hone_ka_waqt]
failed = {}
MAX_FAILS = 5
LOCK_SECONDS = 10 * 60


def client_ip():
    if BEHIND_PROXY:
        fwd = request.headers.get("X-Forwarded-For", "")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.remote_addr or "unknown"


def is_locked():
    rec = failed.get(client_ip())
    if rec and rec[1] > time.time():
        return int(rec[1] - time.time())
    return 0


def uid():
    if "uid" not in session:
        session["uid"] = uuid.uuid4().hex
    return session["uid"]


def logged_in():
    return session.get("ok") is True


def new_chat(u, mode="normal"):
    st = users.setdefault(u, {"chat": None, "mode": "normal"})
    st["mode"] = mode
    st["chat"] = client.chats.create(
        model=MODEL,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT + MODE_PROMPTS[mode]
        ),
    )


def user_state():
    u = uid()
    if u not in users:
        new_chat(u, "normal")
    return users[u]


def check_limit(u):
    today = date.today().isoformat()
    d, n = usage.get(u, (today, 0))
    if d != today:
        d, n = today, 0
    if n >= DAILY_LIMIT:
        return False
    usage[u] = (d, n + 1)
    return True


def user_dir(u):
    safe = re.sub(r"[^a-f0-9]", "", u)
    path = os.path.join(SAVE_DIR, safe)
    os.makedirs(path, exist_ok=True)
    return path


def save_chat(u, mode, question, answer):
    now = datetime.now()
    path = os.path.join(user_dir(u), now.strftime("%Y-%m-%d") + ".txt")
    with open(path, "a", encoding="utf-8") as f:
        f.write("[" + now.strftime("%H:%M:%S") + "] mode=" + mode + "\n")
        f.write("You: " + question + "\n")
        f.write("Agent: " + answer + "\n")
        f.write("-" * 40 + "\n")


def subnet_text(text):
    try:
        net = ipaddress.ip_network(text, strict=False)
    except ValueError:
        return "Galat format. Aise likhein: /subnet 192.168.10.0/26"
    if net.version != 4:
        return "Abhi sirf IPv4 chalta hai."
    hosts = list(net.hosts())
    lines = [
        "Network:     " + str(net.network_address),
        "Mask:        " + str(net.netmask),
        "Prefix:      /" + str(net.prefixlen),
        "Broadcast:   " + str(net.broadcast_address),
    ]
    if hosts:
        lines.append("Pehla host:  " + str(hosts[0]))
        lines.append("Aakhri host: " + str(hosts[-1]))
    lines.append("Total hosts: " + str(len(hosts)))
    return "\n".join(lines)


GEN_HELP = (
    "/gen ke formats:\n"
    "/gen vlan 10 Sales 20 HR\n"
    "/gen ip Gi0/0 192.168.10.1 255.255.255.0\n"
    "/gen dhcp POOL10 192.168.10.0 255.255.255.0 192.168.10.1 8.8.8.8\n"
    "/gen ospf 1 192.168.10.0/24 0 10.0.0.0/30 0\n"
    "/gen route 192.168.20.0 255.255.255.0 10.0.0.2"
)


def wrap_code(lines):
    return "```text\n" + "\n".join(["enable", "configure terminal"] + lines + ["end"]) + "\n```"


def gen_config(text):
    parts = text.split()
    if not parts:
        return GEN_HELP
    kind, args = parts[0].lower(), parts[1:]
    try:
        if kind == "vlan":
            if len(args) < 2 or len(args) % 2:
                return "VLAN ke liye id aur naam ki jodiyan dein.\n\n" + GEN_HELP
            lines = []
            for i in range(0, len(args), 2):
                vid = int(args[i])
                if not 1 <= vid <= 4094:
                    return "VLAN id 1 se 4094 ke beech honi chahiye."
                lines += ["vlan " + str(vid), " name " + args[i + 1]]
            return wrap_code(lines)

        if kind == "ip":
            if len(args) != 3:
                return GEN_HELP
            ipaddress.ip_interface(args[1] + "/" + args[2])
            return wrap_code([
                "interface " + args[0],
                " ip address " + args[1] + " " + args[2],
                " no shutdown",
                " exit",
            ])

        if kind == "dhcp":
            if len(args) < 4:
                return GEN_HELP
            name, network, mask, gateway = args[:4]
            ipaddress.ip_network(network + "/" + mask, strict=True)
            ipaddress.ip_address(gateway)
            lines = [
                "ip dhcp excluded-address " + gateway,
                "ip dhcp pool " + name,
                " network " + network + " " + mask,
                " default-router " + gateway,
            ]
            if len(args) >= 5:
                ipaddress.ip_address(args[4])
                lines.append(" dns-server " + args[4])
            return wrap_code(lines)

        if kind == "ospf":
            rest = args[1:]
            if len(args) < 3 or len(rest) % 2:
                return GEN_HELP
            int(args[0])
            lines = ["router ospf " + args[0]]
            for i in range(0, len(rest), 2):
                net = ipaddress.ip_network(rest[i], strict=True)
                lines.append(" network " + str(net.network_address) + " "
                             + str(net.hostmask) + " area " + rest[i + 1])
            return wrap_code(lines)

        if kind == "route":
            if len(args) != 3:
                return GEN_HELP
            ipaddress.ip_network(args[0] + "/" + args[1], strict=True)
            ipaddress.ip_address(args[2])
            return wrap_code(["ip route " + args[0] + " " + args[1] + " " + args[2]])
    except ValueError as e:
        return "Input mein ghalti hai: " + str(e) + "\n\n" + GEN_HELP

    return "Yeh type nahi mili.\n\n" + GEN_HELP


LOGIN_PAGE = r"""
<!doctype html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Login</title>
<style>
  body { font-family: Georgia, serif; background: #1f1e1d; color: #ece9e1;
         display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; }
  .box { background: #262523; border: 1px solid #3a3733; padding: 28px; border-radius: 14px; width: 320px; }
  input { width: 100%; box-sizing: border-box; padding: 10px; border-radius: 10px; border: 1px solid #4a4640;
          background: #2a2825; color: #ece9e1; margin: 10px 0; }
  button { width: 100%; padding: 10px; border: 0; border-radius: 10px; background: #d97757; color: #fff; cursor: pointer; }
  .err { color: #ff8a80; font-size: 13px; min-height: 16px; }
</style></head>
<body><div class="box">
  <h3>AI Network Engineer Agent</h3>
  <div>Access code likhein:</div>
  <input id="code" type="password" autofocus>
  <div class="err" id="err"></div>
  <button id="go">Enter</button>
</div>
<script>
const code = document.getElementById("code");
async function go() {
  const r = await fetch("/login", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({code: code.value})});
  const d = await r.json();
  if (d.ok) location.href = "/"; else document.getElementById("err").textContent = d.error;
}
document.getElementById("go").onclick = go;
code.addEventListener("keydown", e => { if (e.key === "Enter") go(); });
</script></body></html>
"""

PAGE = r"""
<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Network Engineer Agent</title>
<style>
  body { font-family: Georgia, "Times New Roman", serif; background: #1f1e1d; color: #ece9e1; margin: 0; }
  #wrap { max-width: 860px; margin: 0 auto; padding: 16px; }
  h2 { margin: 0 0 4px; font-weight: 600; }
  #hint { font-size: 13px; color: #9a968a; margin-bottom: 8px; font-family: Arial, sans-serif; }
  #modes { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 6px; }
  .modebtn { background: #34312d; color: #d8d4c8; }
  .modebtn.active { background: #d97757; color: #fff; }
  #mode { font-size: 13px; color: #e8946f; min-height: 18px; padding-left: 2px; font-family: Arial, sans-serif; }
  #log { height: 52vh; overflow-y: auto; background: #262523; border: 1px solid #3a3733; border-radius: 12px; padding: 12px; }
  .msg { margin: 8px 0; padding: 10px 14px; border-radius: 12px; white-space: pre-wrap; line-height: 1.5; }
  .you { background: #3a3631; text-align: right; color: #ece9e1; }
  .bot { background: #2e2c29; border: 1px solid #3a3733; color: #ece9e1; }
  .code { position: relative; background: #151413; color: #f1efe6; border: 1px solid #3a3733; border-radius: 8px;
          padding: 12px; margin: 8px 0; font-family: Consolas, monospace; font-size: 14px;
          white-space: pre; overflow-x: auto; }
  .copy { position: absolute; top: 6px; right: 6px; padding: 3px 8px; font-size: 12px; background: #4a4640; color: #fff; }
  .hfile { margin: 3px 6px 3px 0; padding: 5px 10px; background: #34312d; color: #d8d4c8; font-size: 13px; }
  .diagram { background: #1f1e1d; border: 1px solid #3a3733; border-radius: 8px; margin: 8px 0;
             padding: 6px; overflow-x: auto; white-space: normal; }
  #row { display: flex; gap: 8px; margin-top: 12px; align-items: flex-end; }
  #q { flex: 1; padding: 12px; border-radius: 14px; border: 1px solid #4a4640; background: #2a2825;
       color: #ece9e1; font-family: Arial, sans-serif; font-size: 14px; resize: vertical;
       min-height: 60px; max-height: 260px; }
  #q:focus { outline: none; border-color: #d97757; }
  button { padding: 10px 16px; border: 0; border-radius: 10px; background: #d97757; color: #fff; cursor: pointer; }
  button:disabled { background: #5a564f; }
  .iconbtn { width: 44px; height: 44px; padding: 0; border-radius: 50%; font-size: 22px;
             line-height: 44px; text-align: center; }
  #img { background: #34312d; color: #ece9e1; }
  #mic { background: #34312d; color: #ece9e1; }
  #send { background: #d97757; color: #fff; font-weight: bold; }
  #mic.on { background: #c0392b; color: #fff; }
  #voice { background: #4a4640; color: #ece9e1; }
  #voice.on { background: #5f8f5a; color: #fff; }
  #opts { display: flex; gap: 8px; margin-top: 8px; align-items: center; font-size: 13px;
          color: #9a968a; flex-wrap: wrap; font-family: Arial, sans-serif; }
  #imgname { color: #8fc48a; }
  select { padding: 6px; border-radius: 8px; background: #2a2825; color: #ece9e1; border: 1px solid #4a4640; }
  @media (max-width: 600px) {
    #wrap { padding: 8px; }
    #log { height: 46vh; }
    button { padding: 8px 12px; }
  }
</style>
</head>
<body>
<div id="wrap">
  <h2>AI Network Engineer Agent</h2>
  <div id="hint">/subnet 192.168.10.0/26 &nbsp;|&nbsp; /gen vlan 10 Sales 20 HR &nbsp;|&nbsp; + button: image ya PDF &nbsp;|&nbsp; Enter = send, Shift+Enter = nayi line</div>
  <div id="modes">
    <button class="modebtn active" data-mode="normal">Normal</button>
    <button class="modebtn" data-mode="trouble">Troubleshoot</button>
    <button class="modebtn" data-mode="config">Config Check</button>
    <button class="modebtn" data-mode="quiz">Quiz</button>
    <button class="modebtn" data-mode="lab">Lab Guide</button>
    <button class="modebtn" data-mode="topology">Topology</button>
  </div>
  <div id="mode"></div>
  <div id="log"></div>
  <div id="row">
    <textarea id="q" placeholder="Sawal likhein, lamba output paste karein, ya Mic dabayein..." autofocus></textarea>
    <button id="img" class="iconbtn" title="Image ya PDF bhejein">+</button>
    <button id="mic" class="iconbtn" title="Bol kar poochein">&#127908;</button>
    <button id="send" class="iconbtn" title="Send">&#8593;</button>
  </div>
  <input type="file" id="file" accept="image/png,image/jpeg,image/webp,application/pdf" style="display:none">
  <div id="opts">
    <button id="voice">Voice reply: OFF</button>
    <span>Mic ki zaban:</span>
    <select id="lang">
      <option value="en-US">English</option>
      <option value="ur-PK">Urdu</option>
      <option value="hi-IN">Hindi/Roman Urdu</option>
    </select>
    <button id="stop" style="background:#c0392b">Awaaz band</button>
    <button id="hist" style="background:#34312d;color:#d8d4c8">History</button>
    <button id="logout" style="background:#4a4640;color:#ece9e1">Logout</button>
    <span id="imgname"></span>
  </div>
</div>
<script>
const log = document.getElementById("log");
const q = document.getElementById("q");
const btn = document.getElementById("send");
const micBtn = document.getElementById("mic");
const imgBtn = document.getElementById("img");
const fileEl = document.getElementById("file");
const imgName = document.getElementById("imgname");
const voiceBtn = document.getElementById("voice");
const stopBtn = document.getElementById("stop");
const histBtn = document.getElementById("hist");
const langSel = document.getElementById("lang");
const modeEl = document.getElementById("mode");

let voiceOn = false;
let fromMic = false;
let pickedFile = null;

document.getElementById("logout").onclick = async () => {
  await fetch("/logout", {method: "POST"});
  location.href = "/";
};

function drawDiagram(spec) {
  const NS = "http://www.w3.org/2000/svg";
  const nodes = spec.nodes || [];
  const links = spec.links || [];
  if (!nodes.length) return null;
  const groups = {router: [], switch: [], server: [], pc: []};
  nodes.forEach(n => { (groups[n.type] || groups.pc).push(n); });
  const rows = [groups.router, groups.switch, groups.server, groups.pc].filter(r => r.length);
  const colW = 130, rowH = 110, padX = 40, padY = 30;
  const maxCols = Math.max(...rows.map(r => r.length));
  const W = Math.max(400, maxCols * colW + padX * 2);
  const H = rows.length * rowH + padY * 2;
  const pos = {};
  rows.forEach((r, ri) => {
    const total = r.length * colW;
    const startX = (W - total) / 2 + colW / 2;
    r.forEach((n, ci) => { pos[n.name] = {x: startX + ci * colW, y: padY + ri * rowH + 25, n: n}; });
  });
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 " + W + " " + H);
  svg.setAttribute("width", W);
  svg.setAttribute("height", H);
  const mk = (tag, attrs, text) => {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text) e.textContent = text;
    return e;
  };
  links.forEach(l => {
    const a = pos[l.a], b = pos[l.b];
    if (!a || !b) return;
    svg.appendChild(mk("line", {x1: a.x, y1: a.y, x2: b.x, y2: b.y, stroke: "#7aa7c7", "stroke-width": 2}));
    svg.appendChild(mk("text", {x: a.x + (b.x - a.x) * 0.25, y: a.y + (b.y - a.y) * 0.25 - 4,
      fill: "#ffd479", "font-size": 10, "text-anchor": "middle"}, l.a_port || ""));
    svg.appendChild(mk("text", {x: a.x + (b.x - a.x) * 0.75, y: a.y + (b.y - a.y) * 0.75 - 4,
      fill: "#ffd479", "font-size": 10, "text-anchor": "middle"}, l.b_port || ""));
  });
  const colors = {router: "#e67e22", switch: "#2e9e5b", server: "#8e44ad", pc: "#3a7bd5"};
  Object.keys(pos).forEach(name => {
    const p = pos[name];
    svg.appendChild(mk("rect", {x: p.x - 36, y: p.y - 20, width: 72, height: 40, rx: 8,
      fill: colors[p.n.type] || "#3a7bd5", stroke: "#fff"}));
    svg.appendChild(mk("text", {x: p.x, y: p.y + 4, fill: "#fff", "font-size": 13,
      "text-anchor": "middle", "font-weight": "bold"}, name));
    svg.appendChild(mk("text", {x: p.x, y: p.y + 34, fill: "#9a968a", "font-size": 10,
      "text-anchor": "middle"}, p.n.type));
  });
  return svg;
}

function render(el, text) {
  el.textContent = "";
  const parts = text.split("```");
  parts.forEach((p, i) => {
    if (i % 2 === 0) {
      if (p.trim()) {
        const s = document.createElement("div");
        s.textContent = p.trim();
        el.appendChild(s);
      }
    } else {
      const isJson = /^json\s/i.test(p);
      const code = p.replace(/^[a-zA-Z]*\n/, "").trim();
      if (isJson) {
        try {
          const svg = drawDiagram(JSON.parse(code));
          if (svg) {
            const title = document.createElement("div");
            title.textContent = "Topology diagram:";
            el.appendChild(title);
            const d = document.createElement("div");
            d.className = "diagram";
            d.appendChild(svg);
            el.appendChild(d);
          }
        } catch (e) { }
        return;
      }
      const box = document.createElement("div");
      box.className = "code";
      box.textContent = code;
      const b = document.createElement("button");
      b.className = "copy";
      b.textContent = "Copy";
      b.onclick = () => {
        navigator.clipboard.writeText(code);
        b.textContent = "Copied!";
        setTimeout(() => { b.textContent = "Copy"; }, 1500);
      };
      box.appendChild(b);
      el.appendChild(box);
    }
  });
}

function add(text, cls) {
  const d = document.createElement("div");
  d.className = "msg " + cls;
  d.textContent = text;
  log.appendChild(d);
  log.scrollTop = log.scrollHeight;
  return d;
}

function setMode(mode, label) {
  modeEl.textContent = label || "";
  document.querySelectorAll(".modebtn").forEach(b => {
    b.classList.toggle("active", b.dataset.mode === mode);
  });
}

function speakText(text) {
  if (!("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  let clean = text.split("```").filter((_, i) => i % 2 === 0).join(" ");
  clean = clean.replace(/[*#`_>|]/g, " ").replace(/\s+/g, " ").trim();
  if (!clean) return;
  const u = new SpeechSynthesisUtterance(clean);
  const urduHint = /\b(hai|hain|kya|kaise|karein|aap|nahi|ke|ki|ko|mein|se|ho|hoga|karo|liye)\b/i;
  u.lang = urduHint.test(clean) ? "hi-IN" : "en-US";
  window.speechSynthesis.speak(u);
}

voiceBtn.onclick = () => {
  voiceOn = !voiceOn;
  voiceBtn.textContent = "Voice reply: " + (voiceOn ? "ON" : "OFF");
  voiceBtn.classList.toggle("on", voiceOn);
  if (!voiceOn && "speechSynthesis" in window) window.speechSynthesis.cancel();
};
stopBtn.onclick = () => {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
};

async function jfetch(url, opts) {
  const r = await fetch(url, opts);
  if (r.status === 401) { location.href = "/"; throw new Error("login chahiye"); }
  return r;
}

histBtn.onclick = async () => {
  try {
    const r = await jfetch("/history");
    const data = await r.json();
    const box = add("", "bot");
    if (!data.files.length) {
      box.textContent = "Abhi koi saved chat nahi hai.";
      return;
    }
    box.textContent = "Aapki saved chats (kholne ke liye click karein):";
    const wrap = document.createElement("div");
    data.files.forEach(name => {
      const b = document.createElement("button");
      b.className = "hfile";
      b.textContent = name.replace(".txt", "");
      b.onclick = async () => {
        const rr = await jfetch("/history/" + encodeURIComponent(name));
        const t = await rr.text();
        add("--- " + name + " ---\n" + t, "bot");
      };
      wrap.appendChild(b);
    });
    box.appendChild(wrap);
  } catch (e) {
    add("Error: " + e, "bot");
  }
};

document.querySelectorAll(".modebtn").forEach(b => {
  b.onclick = async () => {
    try {
      const r = await jfetch("/mode", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({mode: b.dataset.mode})
      });
      const data = await r.json();
      setMode(data.mode, data.label);
      add(data.reply, "bot");
    } catch (e) {
      add("Error: " + e, "bot");
    }
  };
});

imgBtn.onclick = () => fileEl.click();
fileEl.onchange = () => {
  pickedFile = fileEl.files[0] || null;
  imgName.textContent = pickedFile ? "File: " + pickedFile.name : "";
};

async function send() {
  const text = q.value.trim();
  if (!text && !pickedFile) return;
  const spokeIt = fromMic;
  fromMic = false;
  add((pickedFile ? "[file: " + pickedFile.name + "] " : "") + text, "you");
  const form = new FormData();
  form.append("message", text);
  if (pickedFile) form.append("image", pickedFile);
  q.value = "";
  pickedFile = null;
  fileEl.value = "";
  imgName.textContent = "";
  btn.disabled = true;
  const wait = add("Soch raha hoon...", "bot");
  let replyText = "";
  try {
    const r = await jfetch("/chat", { method: "POST", body: form });
    const data = await r.json();
    replyText = data.reply;
    render(wait, data.reply);
    setMode(data.mode, data.label);
  } catch (e) {
    wait.textContent = "Error: " + e;
  }
  log.scrollTop = log.scrollHeight;
  btn.disabled = false;
  q.focus();
  if (replyText && (voiceOn || spokeIt)) speakText(replyText);
}

btn.onclick = send;
q.addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    send();
  }
});

const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
if (!SR) {
  micBtn.disabled = true;
  micBtn.title = "Is browser mein mic support nahi. Chrome use karein.";
} else {
  const rec = new SR();
  rec.interimResults = false;
  rec.onresult = (e) => {
    q.value = e.results[0][0].transcript;
    fromMic = true;
    send();
  };
  rec.onend = () => { micBtn.classList.remove("on"); };
  rec.onerror = () => { micBtn.classList.remove("on"); };
  micBtn.onclick = () => {
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    rec.lang = langSel.value;
    try {
      rec.start();
      micBtn.classList.add("on");
    } catch (err) {}
  };
}
</script>
</body>
</html>
"""


def reply_json(text, st=None):
    st = st or user_state()
    return jsonify({
        "reply": text,
        "mode": st["mode"],
        "label": MODE_LABEL[st["mode"]],
    })


def need_login():
    return jsonify({"error": "login chahiye"}), 401


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template_string(LOGIN_PAGE)

    wait = is_locked()
    if wait:
        mins = wait // 60 + 1
        return jsonify({"ok": False, "error": "Bohat galat koshishein. " + str(mins) + " minute baad try karein."})

    code = (request.get_json() or {}).get("code", "")
    if code == ACCESS_CODE:
        failed.pop(client_ip(), None)
        session["ok"] = True
        uid()
        return jsonify({"ok": True})

    ip = client_ip()
    count = failed.get(ip, [0, 0])[0] + 1
    if count >= MAX_FAILS:
        failed[ip] = [0, time.time() + LOCK_SECONDS]
        return jsonify({"ok": False, "error": "5 galat koshishein. 10 minute ke liye lock."})
    failed[ip] = [count, 0]
    left = MAX_FAILS - count
    return jsonify({"ok": False, "error": "Code galat hai. " + str(left) + " koshishein baqi hain."})


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/")
def home():
    if not logged_in():
        return render_template_string(LOGIN_PAGE)
    return render_template_string(PAGE)


@app.route("/history")
def history_list():
    if not logged_in():
        return need_login()
    path = user_dir(uid())
    files = sorted((f for f in os.listdir(path) if f.endswith(".txt")), reverse=True)
    return jsonify({"files": files})


@app.route("/history/<name>")
def history_file(name):
    if not logged_in():
        return need_login()
    path = user_dir(uid())
    if name not in os.listdir(path) or not name.endswith(".txt"):
        abort(404)
    with open(os.path.join(path, name), "r", encoding="utf-8") as f:
        return f.read(), 200, {"Content-Type": "text/plain; charset=utf-8"}


@app.route("/mode", methods=["POST"])
def mode_api():
    if not logged_in():
        return need_login()
    mode = (request.get_json() or {}).get("mode", "normal")
    if mode not in MODE_PROMPTS:
        mode = "normal"
    u = uid()
    new_chat(u, mode)
    return reply_json(MODE_INTRO[mode], users[u])


@app.route("/chat", methods=["POST"])
def chat_api():
    if not logged_in():
        return need_login()
    u = uid()
    st = user_state()
    message = (request.form.get("message") or "").strip()
    upload = request.files.get("image")

    if not message and not upload:
        return reply_json("Khali sawal.", st)

    if not upload:
        if message == "/clear":
            new_chat(u, "normal")
            return reply_json("Nayi chat shuru ho gayi. Normal mode.", users[u])
        if message == "/trouble":
            new_chat(u, "trouble")
            return reply_json(MODE_INTRO["trouble"], users[u])
        if message.startswith("/subnet"):
            reply = subnet_text(message[7:].strip())
            save_chat(u, st["mode"], message, reply)
            return reply_json(reply, st)
        if message.startswith("/gen"):
            reply = gen_config(message[4:].strip())
            save_chat(u, st["mode"], message, reply)
            return reply_json(reply, st)

    contents = message
    label = message
    if upload:
        mime = upload.mimetype
        if mime not in ALLOWED_FILES:
            return reply_json("Sirf png, jpg, webp ya pdf file chalegi.", st)
        data = upload.read()
        if not message:
            if mime == "application/pdf":
                message = "Read this PDF and do what the current mode asks."
            else:
                message = "Check this screenshot and tell me what is wrong or missing."
        contents = [types.Part.from_bytes(data=data, mime_type=mime), message]
        label = "[file: " + (upload.filename or "file") + "] " + message

    if not check_limit(u):
        return reply_json("Aaj ke " + str(DAILY_LIMIT) + " sawal poore ho gaye. Kal dobara aayein.", st)

    try:
        response = st["chat"].send_message(contents)
        save_chat(u, st["mode"], label, response.text)
        return reply_json(response.text, st)
    except Exception as e:
        print("Gemini error:", e)
        return reply_json("Abhi jawab nahi mil saka. Thori der baad dobara koshish karein.", st)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)