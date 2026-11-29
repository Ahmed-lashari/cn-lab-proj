"""
models.py — Data schemas for all WebSocket messages.

Every message exchanged over WebSocket is a JSON object with a "type" field.
This file defines what each message looks like, acting as a contract between
frontend and backend.

MESSAGE FLOW OVERVIEW:
  Client → Host:  join | send_request | respond_to_request | send_message
  Host → Client:  joined | error | client_list | comm_request | 
                  comm_approved | comm_rejected | message_delivered | message_received
"""

from dataclasses import dataclass, field
from typing import Optional


# Client state tracked by the server
@dataclass
class ClientInfo:
    """
    Represents one connected client on the server side.
    We store their name and WebSocket object so we can send them messages.
    """
    client_id: str          # Unique ID (UUID assigned at join)
    name: str               # Human-readable display name chosen by user
    websocket: object       # The actual WebSocket connection (FastAPI WebSocket)


@dataclass
class PendingRequest:
    """
    Represents a communication request that is waiting for approval.
    
    When Client A wants to message Client B:
      1. A sends a 'send_request' to host
      2. Host creates a PendingRequest and stores it here
      3. Host asks B to approve/reject
      4. When B responds, we look up this record to know who requested what
    """
    request_id: str         # Unique ID for this request
    from_client_id: str     # Who is asking to communicate
    to_client_id: str       # Who they want to reach
    message: str            # The actual message (held until approved)


# Message builders (host → client)
# These functions return plain dicts that get JSON-serialized over WebSocket.
def msg_joined(client_id: str, name: str, network_id: str) -> dict:
    """Sent to a client immediately after they successfully join."""
    return {
        "type": "joined",
        "client_id": client_id,
        "name": name,
        "network_id": network_id,
        "message": f"Welcome, {name}! You are now connected to network {network_id}."
    }


def msg_error(reason: str) -> dict:
    """Sent when something goes wrong (e.g. network not found, name taken)."""
    return {
        "type": "error",
        "message": reason
    }


def msg_client_list(clients: list[dict]) -> dict:
    """
    Broadcast to ALL clients whenever someone joins or leaves.
    Clients use this to populate their 'who can I message?' dropdown.
    """
    return {
        "type": "client_list",
        "clients": clients   # list of {"client_id": "...", "name": "..."}
    }


def msg_comm_request(request_id: str, from_name: str, preview: str) -> dict:
    """
    Sent to Client B when Client A wants to communicate with them.
    B will see: "Alice wants to send you a message. Accept or Reject?"
    We include a preview of the message so B can make an informed decision.
    """
    return {
        "type": "comm_request",
        "request_id": request_id,
        "from_name": from_name,
        "preview": preview[:60] + "..." if len(preview) > 60 else preview
    }


def msg_comm_approved(to_name: str) -> dict:
    """Sent to Client A when their request was approved by Client B."""
    return {
        "type": "comm_approved",
        "message": f"{to_name} accepted your message request. Your message has been delivered."
    }


def msg_comm_rejected(to_name: str) -> dict:
    """Sent to Client A when their request was rejected by Client B."""
    return {
        "type": "comm_rejected",
        "message": f"{to_name} declined your message request."
    }


def msg_message_delivered(from_name: str, text: str) -> dict:
    """Sent to Client B after they approved — this is the actual message content."""
    return {
        "type": "message_received",
        "from_name": from_name,
        "text": text
    }


def msg_host_announcement(text: str) -> dict:
    """Broadcast from the host to all clients (system-level notice)."""
    return {
        "type": "announcement",
        "text": text
    }
