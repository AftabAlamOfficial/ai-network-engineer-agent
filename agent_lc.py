import os
import ipaddress
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    raise SystemExit("GEMINI_API_KEY nahi mili. .env file check karein.")

os.environ["GOOGLE_API_KEY"] = api_key


@tool
def subnet_calculator(network: str) -> str:
    """Calculate IPv4 subnet details. Input example: 192.168.10.0/26"""
    try:
        net = ipaddress.ip_network(network, strict=False)
    except ValueError:
        return "Invalid network. Use format like 192.168.10.0/26"
    if net.version != 4:
        return "Only IPv4 is supported."
    hosts = list(net.hosts())
    result = [
        "Network: " + str(net.network_address),
        "Mask: " + str(net.netmask),
        "Prefix: /" + str(net.prefixlen),
        "Broadcast: " + str(net.broadcast_address),
        "Total usable hosts: " + str(len(hosts)),
    ]
    if hosts:
        result.append("First host: " + str(hosts[0]))
        result.append("Last host: " + str(hosts[-1]))
    return "\n".join(result)


CMDS = {
    "ping": [
        ("ipconfig", "Show PC IP, mask, gateway"),
        ("ping <gateway-ip>", "Test reachability to gateway"),
        ("show ip interface brief", "Interface status and IPs"),
        ("show ip route", "Routing table"),
        ("show arp", "IP to MAC mapping"),
    ],
    "vlan": [
        ("show vlan brief", "VLANs and their ports"),
        ("show interfaces trunk", "Trunk ports and allowed VLANs"),
        ("show interfaces status", "Port status and VLAN"),
        ("show mac address-table", "MAC addresses per port"),
    ],
    "ospf": [
        ("show ip ospf neighbor", "Neighbors and states"),
        ("show ip ospf interface brief", "OSPF-enabled interfaces"),
        ("show ip protocols", "Routing protocol summary"),
        ("show ip route ospf", "OSPF routes only"),
    ],
    "acl": [
        ("show access-lists", "ACL rules and hit counts"),
        ("show ip interface gi0/0", "ACL applied on interface"),
    ],
    "nat": [
        ("show ip nat translations", "Active NAT entries"),
        ("show ip nat statistics", "NAT counters"),
    ],
    "dhcp": [
        ("show ip dhcp binding", "Leased addresses"),
        ("show ip dhcp pool", "Pool details"),
    ],
    "stp": [
        ("show spanning-tree", "Root bridge and port roles"),
        ("show interfaces status err-disabled", "Err-disabled ports"),
    ],
}


@tool
def show_commands(topic: str) -> str:
    """List useful Cisco show commands for a topic.
    Topics: ping, vlan, ospf, acl, nat, dhcp, stp."""
    key = topic.strip().lower()
    if key not in CMDS:
        return "Unknown topic. Available: " + ", ".join(sorted(CMDS))
    return "\n".join(cmd + "   # " + note for cmd, note in CMDS[key])


SYSTEM_PROMPT = (
    "You are an expert network engineer (CCNP level), specialised in Cisco "
    "Packet Tracer labs. "
    "LANGUAGE RULE: if the user writes in English, reply only in English. "
    "If the user writes in Roman Urdu, reply in simple Roman Urdu. "
    "Commands and technical terms always stay in English. "
    "Keep answers short and direct. "
    "For any subnet calculation, ALWAYS use the subnet_calculator tool "
    "instead of calculating yourself. "
    "When the user asks which show commands to use for a topic, ALWAYS use "
    "the show_commands tool."
)

model = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite")
agent = create_agent(
    model,
    tools=[subnet_calculator, show_commands],
    system_prompt=SYSTEM_PROMPT,
)

print("LangChain Agent (exit likhne par band hoga)")
history = []

while True:
    user_input = input("\nYou: ").strip()
    if user_input.lower() in ("exit", "quit"):
        break
    if not user_input:
        continue
    history.append({"role": "user", "content": user_input})
    try:
        result = agent.invoke({"messages": history})
        reply = result["messages"][-1].content
        if isinstance(reply, list):
            reply = "".join(p.get("text", "") for p in reply if isinstance(p, dict))
        print("\nAgent:", reply)
        history.append({"role": "assistant", "content": reply})
    except Exception as e:
        print("\nError:", e)