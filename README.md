# AI Network Engineer Agent

Cisco Packet Tracer aur CCNA/CCNP labs ke liye ek AI assistant. Yeh troubleshooting, config check, quiz, lab guide aur topology banane mein madad karta hai. English aur Roman Urdu dono mein jawab deta hai.

Built by **Networking Engineer Aftab Alam**.

---

## Features

- **Normal mode**: koi bhi networking sawal
- **Troubleshoot mode**: ek waqt mein ek `show` command poochta hai, jab tak masla na mile
- **Config Check mode**: running-config paste karein, problems aur security risks ke saath fix commands milte hain
- **Quiz mode**: CCNA style sawal, ek ek karke, score ke saath
- **Lab Guide mode**: topic dein, poori lab (topology, IP table, configs, verification) milti hai
- **Topology Builder mode**: lab ka PDF dein, devices, cabling, configs aur diagram milta hai
- **Image aur PDF upload**: topology screenshot ya lab ka PDF bhej sakte hain
- **Voice**: Mic se bolein, jawab awaaz mein bhi sunein
- **Copy button**: commands ek click mein copy hote hain
- **History**: apni purani chats dekhein

## Commands

| Command | Kaam |
|---|---|
| `/subnet 192.168.10.0/26` | Subnet calculator (bina AI) |
| `/gen vlan 10 Sales 20 HR` | VLAN config |
| `/gen ip Gi0/0 192.168.10.1 255.255.255.0` | Interface IP config |
| `/gen dhcp POOL10 192.168.10.0 255.255.255.0 192.168.10.1 8.8.8.8` | DHCP config |
| `/gen ospf 1 192.168.10.0/24 0` | OSPF config |
| `/gen route 192.168.20.0 255.255.255.0 10.0.0.2` | Static route |
| `/clear` | Nayi chat |
| `/trouble` | Troubleshoot mode |

## Security

- Access code se login
- 5 galat koshishon par 10 minute ka lock
- Har user ki alag chat aur alag history
- Roz ke sawalon ki hadd (`DAILY_LIMIT`)
- API keys sirf environment variables mein, code mein nahi

## Tech Stack

- Python, Flask, Gunicorn
- Google Gemini API (`google-genai`)
- HTML, CSS, JavaScript (single page)
- LangChain aur LangSmith (`agent_lc.py`, optional)

## Project Files

| File | Kaam |
|---|---|
| `web.py` | Web app (main agent) |
| `main.py` | Terminal version |
| `agent_lc.py` | LangChain agent with tools |
| `requirements.txt` | Python libraries |
| `.gitignore` | Private files ko upload se rokta hai |

## Local Setup

1. Python 3.12 install karein
2. Project download karein aur folder kholein
3. Libraries install karein:
   ```bash
   pip install -r requirements.txt
   ```
4. `.env` file banayein:
