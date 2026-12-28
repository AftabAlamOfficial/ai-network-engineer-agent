import os
import glob
import ipaddress
from datetime import datetime
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    raise SystemExit("GEMINI_API_KEY nahi mili. .env file check karein.")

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
    "4) If the question is not about networking, say so politely in the "
    "user's language. "
    "5) If the question is unclear, ask one short question instead of guessing."
)

TROUBLE_PROMPT = (
    " TROUBLESHOOTING MODE is ON. Act like a senior engineer guiding a junior. "
    "Rules for this mode: "
    "A) Ask the user for exactly ONE show command at a time, and tell them on "
    "which device to run it. "
    "B) Wait for the output. Read it carefully and say what you found in one "
    "or two lines. "
    "C) Then give the next single command, until you find the root cause. "
    "D) When you find the root cause, say 'Masla mil gaya:' then explain it "
    "and give the exact fix commands, then tell the user which command to run "
    "to verify the fix. "
    "E) Never give a long list of possible causes. One step at a time."
)

MODEL = "gemini-3.5-flash-lite"
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
LOG_FILE = "chat_log.txt"

CMDS = {
    "ping": [
        ("ipconfig", "PC par IP, mask, gateway dekhein"),
        ("ping <gateway-ip>", "PC se gateway tak pahunch check"),
        ("show ip interface brief", "Interfaces up/down aur IP"),
        ("show ip route", "Routing table"),
        ("show arp", "IP se MAC mapping"),
        ("show running-config", "Poori config"),
    ],
    "vlan": [
        ("show vlan brief", "VLANs aur unke ports"),
        ("show interfaces trunk", "Trunk ports aur allowed VLANs"),
        ("show interfaces status", "Port status, VLAN, speed"),
        ("show interfaces fa0/1 switchport", "Port access ya trunk mode"),
        ("show mac address-table", "MAC kis port par seekha"),
    ],
    "ospf": [
        ("show ip ospf neighbor", "Neighbors aur unki state"),
        ("show ip ospf interface brief", "OSPF wale interfaces"),
        ("show ip protocols", "Routing protocol ki summary"),
        ("show ip route ospf", "Sirf OSPF ke routes"),
        ("show running-config | section ospf", "OSPF config"),
    ],
    "acl": [
        ("show access-lists", "ACL rules aur hit counts"),
        ("show ip interface gi0/0", "Interface par kaunsi ACL laagi hai"),
        ("show running-config | section access-list", "ACL config"),
    ],
    "nat": [
        ("show ip nat translations", "Active NAT entries"),
        ("show ip nat statistics", "NAT counters"),
        ("show access-lists", "NAT ki ACL"),
    ],
    "dhcp": [
        ("show ip dhcp binding", "Diye gaye IP addresses"),
        ("show ip dhcp pool", "Pool ki detail"),
        ("show running-config | section dhcp", "DHCP config"),
    ],
    "stp": [
        ("show spanning-tree", "STP root aur port roles"),
        ("show spanning-tree summary", "STP ki summary"),
        ("show interfaces status err-disabled", "Err-disabled ports"),
    ],
}


def make_chat(topic=None, trouble=False):
    prompt = SYSTEM_PROMPT
    if topic:
        prompt += " The user is currently practising this topic: " + topic + ". Focus on it."
    if trouble:
        prompt += TROUBLE_PROMPT
    return client.chats.create(
        model=MODEL,
        config=types.GenerateContentConfig(system_instruction=prompt),
    )


def save_log(question, answer):
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write("[" + datetime.now().strftime("%Y-%m-%d %H:%M") + "]\n")
        f.write("You: " + question + "\n")
        f.write("Agent: " + answer + "\n")
        f.write("-" * 40 + "\n")


def ask(contents, label):
    try:
        response = chat.send_message(contents)
        print("\nAgent:", response.text)
        save_log(label, response.text)
    except Exception as e:
        print("\nError:", e)


def latest_image():
    files = []
    for ext in MIME:
        files += glob.glob("*" + ext)
    if not files:
        return None
    return max(files, key=os.path.getmtime)


def send_image(path):
    ext = os.path.splitext(path)[1].lower()
    if ext not in MIME:
        print("Sirf png, jpg, jpeg ya webp image chalegi.")
        return
    try:
        with open(path, "rb") as f:
            data = f.read()
    except Exception as e:
        print("File error:", e)
        return
    question = input("Sawal (khali chhorein to topology check hogi): ").strip()
    if not question:
        question = "Is topology ko check karo aur batao kya galat ya missing hai."
    ask([types.Part.from_bytes(data=data, mime_type=MIME[ext]), question],
        "[image: " + path + "] " + question)


def subnet_info(text):
    try:
        net = ipaddress.ip_network(text, strict=False)
    except ValueError:
        print("Galat format. Aise likhein: /subnet 192.168.10.0/26")
        return
    if net.version != 4:
        print("Abhi sirf IPv4 chalta hai.")
        return
    hosts = list(net.hosts())
    print("\nNetwork:      ", net.network_address)
    print("Mask:         ", net.netmask)
    print("Prefix:        /" + str(net.prefixlen))
    print("Broadcast:    ", net.broadcast_address)
    if hosts:
        print("Pehla host:   ", hosts[0])
        print("Aakhri host:  ", hosts[-1])
    print("Total hosts:  ", len(hosts))


def show_cmds(topic):
    topic = topic.strip().lower()
    if topic not in CMDS:
        print("Topics:", ", ".join(sorted(CMDS)))
        print("Aise likhein: /cmds ping")
        return
    print("\n" + topic.upper() + " ke commands:")
    for cmd, note in CMDS[topic]:
        print("  " + cmd.ljust(42) + "# " + note)


def read_block():
    lines = []
    while True:
        line = input()
        if line.strip().upper() == "END":
            break
        lines.append(line)
    return "\n".join(lines).strip()


def analyze_log():
    print("Router/switch ke error messages paste karein.")
    print("Paste ke baad nayi line par END likhein aur Enter dabayein:")
    text = read_block()
    if not text:
        print("Kuch paste nahi hua.")
        return
    ask("Analyze these router/switch log messages:\n" + text,
        "[log analyzer]\n" + text)


def paste_mode():
    print("Lamba output paste karein (show running-config waghera).")
    print("Paste ke baad nayi line par END likhein aur Enter dabayein:")
    text = read_block()
    if not text:
        print("Kuch paste nahi hua.")
        return
    note = input("Is output ke baare mein sawal (khali chhorein to check hoga): ").strip()
    if not note:
        note = "Is output ko check karo aur batao kya galat ya missing hai."
    ask(note + "\n\n" + text, "[paste] " + note + "\n" + text)


topic = None
trouble_on = False
chat = make_chat()

print("AI Network Engineer Agent")
print("Commands:")
print("  /trouble         -> step by step troubleshooting shuru karein")
print("  /paste           -> lamba output ek saath bhejein")
print("  /cmds ping       -> show commands ki list (ping, vlan, ospf, acl, nat, dhcp, stp)")
print("  /log             -> error messages paste karke samjhein")
print("  /latest          -> folder ki sabse nayi image bhejein")
print("  /image x.png     -> koi khaas image bhejein")
print("  /subnet IP/xx    -> subnet calculator (jaise 192.168.10.0/26)")
print("  /clear           -> nayi chat shuru karein (trouble mode band)")
print("  /lab VLAN        -> topic set karein (band karne ke liye: /lab off)")
print("  exit             -> band karein")
print("Har chat chat_log.txt mein save hoti hai.")

while True:
    prompt_label = "\nYou (trouble): " if trouble_on else "\nYou: "
    user_input = input(prompt_label).strip()
    if user_input.lower() in ("exit", "quit"):
        break
    if not user_input:
        continue

    if user_input == "/clear":
        trouble_on = False
        chat = make_chat(topic)
        print("Nayi chat shuru ho gayi. Trouble mode band.")
    elif user_input == "/trouble":
        trouble_on = True
        chat = make_chat(topic, trouble=True)
        print("Troubleshooting mode ON.")
        print("Masla batayein, jaise: PC1 se PC2 ko ping nahi ho rahi")
        print("Lamba output dena ho to /paste use karein. Band karne ke liye /clear.")
    elif user_input == "/cmds" or user_input.startswith("/cmds "):
        show_cmds(user_input[5:])
    elif user_input == "/paste":
        paste_mode()
    elif user_input == "/log":
        analyze_log()
    elif user_input.startswith("/lab "):
        value = user_input[5:].strip()
        if value.lower() == "off":
            topic = None
            print("Lab topic band.")
        else:
            topic = value
            print("Lab topic set:", topic)
        chat = make_chat(topic, trouble=trouble_on)
    elif user_input.startswith("/subnet "):
        subnet_info(user_input[8:].strip())
    elif user_input == "/latest":
        path = latest_image()
        if not path:
            print("Folder mein koi image nahi mili.")
        else:
            print("Image mili:", path)
            send_image(path)
    elif user_input.startswith("/image "):
        send_image(user_input[7:].strip().strip('"'))
    else:
        ask(user_input, user_input)