# NetRelay — Host-Based Client Communication System

### Computer Networks Lab Project

A LAN communication system where all messages route through a central host.
Demonstrates star topology, WebSocket protocol, and host-mediated relay.

---

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Start the server (on the host laptop)

```bash
python3 run.py
```

You'll see output like:

```
══════════════════════════════════════════════════════
  NetRelay — Host-Based Client Communication System
══════════════════════════════════════════════════════

  Local:   http://localhost:8000
  Network: http://192.168.1.42:8000  ← Share this!
```

### 3. Open the app

- **On the host laptop**: open `http://localhost:8000`
- **On client laptops**: open `http://192.168.1.42:8000` (use the Network URL)

> All laptops must be on the same Wi-Fi or LAN.

---

## How It Works

### Step 1 — Create a Network

On one laptop, click **Create Network**. Enter your name and click the button.
You'll get a **4-character Network ID** (e.g. `A3F7`). Share this verbally.

### Step 2 — Join the Network

On other laptops, enter your name + the Network ID, then click **Join Network**.
You'll see the host dashboard and a list of other connected clients.

### Step 3 — Send a Message

1. Select a recipient from the **Send To** dropdown
2. Type your message
3. Click **Send via Host**

The host receives and logs the request, then forwards it to the recipient.

### Step 4 — Accept or Reject

The recipient sees a pop-up: _"Alice wants to send you a message: [preview]"_

- Click **Accept** → message is delivered
- Click **Reject** → sender is notified of refusal

---

## Project Structure

```
network_lab/
├── backend/
│   ├── main.py        # FastAPI app + route definitions
│   ├── models.py      # Message schemas + data classes
│   ├── network.py     # State manager (networks, clients, requests)
│   └── ws_handler.py  # WebSocket protocol implementation
│
├── frontend/
│   ├── index.html     # Landing page (Create / Join)
│   ├── host.html      # Host dashboard
│   ├── client.html    # Client dashboard
│   └── style.css      # Shared styles
│
├── run.py             # Server launcher
├── requirements.txt
└── README.md
```

---

## WebSocket Message Protocol

### Client → Server

| type                 | fields                    | description                       |
| -------------------- | ------------------------- | --------------------------------- |
| `create_network`     | `name`                    | Host creates a new network        |
| `join_network`       | `name`, `network_id`      | Client joins existing network     |
| `send_request`       | `to_client_id`, `message` | Client wants to message someone   |
| `respond_to_request` | `request_id`, `approved`  | Accept or reject incoming request |
| `broadcast`          | `text`                    | Host sends announcement to all    |

### Server → Client

| type               | fields                               | description                        |
| ------------------ | ------------------------------------ | ---------------------------------- |
| `network_created`  | `network_id`                         | Confirms network creation for host |
| `joined`           | `client_id`, `name`, `network_id`    | Confirms join for client           |
| `client_list`      | `clients[]`                          | Full list of connected clients     |
| `comm_request`     | `request_id`, `from_name`, `preview` | Incoming message request           |
| `comm_approved`    | `message`                            | Your request was approved          |
| `comm_rejected`    | `message`                            | Your request was rejected          |
| `message_received` | `from_name`, `text`                  | Actual message after approval      |
| `announcement`     | `text`                               | Host broadcast                     |
| `error`            | `message`                            | Something went wrong               |

---

## Networking Concepts Demonstrated

| Concept             | Implementation                                   |
| ------------------- | ------------------------------------------------ |
| **Star Topology**   | Host is center node; no direct peer links        |
| **TCP/WebSocket**   | Persistent full-duplex connections               |
| **Message Relay**   | Host forwards between clients, never direct      |
| **Approval Gating** | Client B must consent before A's message arrives |
| **LAN Discovery**   | REST endpoint lists active networks on the LAN   |
| **Broadcast**       | Host can send to all clients simultaneously      |

---

## Troubleshooting

**"Network not found" error**

- Make sure the server is still running
- Double-check the Network ID (4 uppercase letters)

**Client laptops can't reach the server**

- Confirm all laptops are on the same Wi-Fi
- Try disabling the firewall temporarily on the host laptop
- Use the Network IP (not localhost) on client laptops

**Port 8000 already in use**

```bash
python run.py --port 8080
```
