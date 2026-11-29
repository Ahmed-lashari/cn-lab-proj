"""
ws_handler.py — WebSocket Event Handler.

This file contains the logic for handling every WebSocket message type.
Think of it as the "routing layer" for our custom protocol.

When a message arrives, we:
  1. Parse its "type" field
  2. Call the appropriate handler function
  3. Each handler reads/writes state via NetworkManager
  4. Sends responses back to relevant WebSocket connections

PROTOCOL REFERENCE:
  Client → Server:
    { type: "create_network", name: "Alice" }
    { type: "join_network",   name: "Bob", network_id: "A3F7" }
    { type: "send_request",   to_client_id: "...", message: "Hey!" }
    { type: "respond_to_request", request_id: "...", approved: true/false }

  Server → Client:
    { type: "joined",         client_id, name, network_id }
    { type: "error",          message }
    { type: "client_list",    clients: [{client_id, name}, ...] }
    { type: "comm_request",   request_id, from_name, preview }
    { type: "comm_approved",  message }
    { type: "comm_rejected",  message }
    { type: "message_received", from_name, text }
    { type: "announcement",   text }
"""

import json
from fastapi import WebSocket, WebSocketDisconnect
from network import NetworkManager
from models import (
    msg_joined, msg_error, msg_client_list, msg_comm_request,
    msg_comm_approved, msg_comm_rejected, msg_message_delivered,
    msg_host_announcement
)


# Helper: send JSON over WebSocket
async def send(websocket: WebSocket, payload: dict):
    """Serialize a dict to JSON and send it over the WebSocket."""
    await websocket.send_text(json.dumps(payload))


async def broadcast(manager: NetworkManager, network_id: str, payload: dict):
    """
    Send the same message to ALL clients in a network.
    Used for client-list updates and system announcements.
    Skips any client whose connection has broken.
    """
    for client in manager.get_all_clients(network_id):
        try:
            await send(client.websocket, payload)
        except Exception:
            pass  # Dead connection — will be cleaned up on disconnect


# Host WebSocket endpoint handler
async def handle_host(websocket: WebSocket, manager: NetworkManager):
    """
    Handles the host's WebSocket connection lifecycle.
    
    The host:
      - Creates a network on connect
      - Receives forwarded messages from the manager (not direct client messages)
      - When they disconnect, the entire network is dissolved
    
    Flow:
      1. Host connects to /ws/host
      2. We create a network and send back the network_id
      3. We loop, receiving messages (host can send announcements)
      4. On disconnect, we clean up and notify all clients
    """
    await websocket.accept()
    network_id = None

    try:
        # First message must be create_network with the host's name
        raw = await websocket.receive_text()
        data = json.loads(raw)

        if data.get("type") != "create_network":
            await send(websocket, msg_error("First message must be 'create_network'"))
            await websocket.close()
            return

        host_name = data.get("name", "Host").strip()
        if not host_name:
            await send(websocket, msg_error("Host name cannot be empty"))
            await websocket.close()
            return

        # Create the network — host's WS is stored so we can notify them too
        network_id = manager.create_network(websocket)
        await send(websocket, {
            "type": "network_created",
            "network_id": network_id,
            "host_name": host_name,
            "message": f"Network {network_id} created! Share this ID with clients."
        })

        # Now just keep the connection alive and listen for host actions
        # (The host can send broadcast announcements to all clients)
        while True:
            raw = await websocket.receive_text()
            data = json.loads(raw)
            msg_type = data.get("type")

            if msg_type == "broadcast":
                # Host sends a system-wide message to all clients
                text = data.get("text", "").strip()
                if text and network_id:
                    announcement = msg_host_announcement(f"[Host] {text}")
                    await broadcast(manager, network_id, announcement)

    except WebSocketDisconnect:
        print(f"[ws_handler] Host disconnected from network {network_id}")
    except Exception as e:
        print(f"[ws_handler] Host error: {e}")
    finally:
        # Host disconnected: notify all clients and tear down the network
        if network_id and manager.network_exists(network_id):
            farewell = msg_host_announcement(
                "The host has disconnected. This network is now closed."
            )
            await broadcast(manager, network_id, farewell)
            manager.remove_network(network_id)


# Client WebSocket endpoint handler
async def handle_client(websocket: WebSocket, manager: NetworkManager):
    """
    Handles a client's WebSocket connection lifecycle.
    
    The client:
      - Joins an existing network using its ID
      - Can see who else is connected
      - Can request to send a message to another client
      - Can approve/reject incoming message requests
    
    Flow:
      1. Client connects to /ws/client
      2. First message must be join_network with name + network_id
      3. We validate and register them
      4. We broadcast updated client list to all
      5. We loop, handling their actions
      6. On disconnect, we clean up and re-broadcast client list
    """
    await websocket.accept()
    network_id = None
    client_id = None

    try:
        # Step 1: Join the network
        raw = await websocket.receive_text()
        data = json.loads(raw)

        if data.get("type") != "join_network":
            await send(websocket, msg_error("First message must be 'join_network'"))
            await websocket.close()
            return

        network_id = data.get("network_id", "").strip().upper()
        name = data.get("name", "").strip()

        # Validate inputs
        if not network_id:
            await send(websocket, msg_error("Network ID is required"))
            await websocket.close()
            return

        if not name:
            await send(websocket, msg_error("Your name is required"))
            await websocket.close()
            return

        if not manager.network_exists(network_id):
            await send(websocket, msg_error(f"Network '{network_id}' does not exist"))
            await websocket.close()
            return

        if manager.name_taken(network_id, name):
            await send(websocket, msg_error(f"The name '{name}' is already taken in this network"))
            await websocket.close()
            return

        # Step 2: Register the client
        client_id = manager.add_client(network_id, name, websocket)

        # Confirm join to this client
        await send(websocket, msg_joined(client_id, name, network_id))

        # Broadcast updated client list to EVERYONE (including the new joiner)
        client_list = msg_client_list(manager.get_client_list_payload(network_id))
        await broadcast(manager, network_id, client_list)

        # Also notify the host
        host_ws = manager.get_network(network_id)["host_ws"]
        await send(host_ws, {
            "type": "client_joined",
            "client_id": client_id,
            "name": name,
            "total_clients": len(manager.get_all_clients(network_id))
        })

        # Step 3: Handle ongoing messages
        while True:
            raw = await websocket.receive_text()
            data = json.loads(raw)
            msg_type = data.get("type")

            # SEND REQUEST
            # Client A wants to message Client B
            # Host mediates: asks B first, then delivers if approved
            if msg_type == "send_request":
                await handle_send_request(
                    websocket, manager, network_id, client_id, data
                )

            # RESPOND TO REQUEST
            # Client B approves or rejects a pending communication request
            elif msg_type == "respond_to_request":
                await handle_respond_to_request(
                    websocket, manager, network_id, client_id, data
                )

            else:
                await send(websocket, msg_error(f"Unknown message type: {msg_type}"))

    except WebSocketDisconnect:
        print(f"[ws_handler] Client {client_id} disconnected from network {network_id}")
    except Exception as e:
        print(f"[ws_handler] Client error: {e}")
    finally:
        # Clean up: remove client and notify everyone
        if network_id and client_id and manager.network_exists(network_id):
            client = manager.get_client(network_id, client_id)
            client_name = client.name if client else client_id

            manager.remove_client(network_id, client_id)

            # Re-broadcast updated client list
            client_list = msg_client_list(manager.get_client_list_payload(network_id))
            await broadcast(manager, network_id, client_list)

            # Notify host
            host_ws = manager.get_network(network_id)["host_ws"]
            await send(host_ws, {
                "type": "client_left",
                "client_id": client_id,
                "name": client_name,
                "total_clients": len(manager.get_all_clients(network_id))
            })

# sub-handlers for specific message types
async def handle_send_request(
    websocket, manager: NetworkManager,
    network_id: str, from_client_id: str, data: dict
):
    """
    Handles: Client A wants to send a message to Client B.
    
    Steps:
      1. Validate the target exists and message is non-empty
      2. Store the request in pending_requests (message held here)
      3. Forward a notification to Client B: "A wants to message you"
    
    The message is NOT delivered yet — that happens in handle_respond_to_request.
    """
    to_client_id = data.get("to_client_id", "")
    message = data.get("message", "").strip()

    if not message:
        await send(websocket, msg_error("Message cannot be empty"))
        return

    if to_client_id == from_client_id:
        await send(websocket, msg_error("You cannot send a message to yourself"))
        return

    # Look up recipient
    to_client = manager.get_client(network_id, to_client_id)
    if not to_client:
        await send(websocket, msg_error("Recipient not found"))
        return

    from_client = manager.get_client(network_id, from_client_id)
    from_name = from_client.name if from_client else "Unknown"

    # Store the request (message held here until approved)
    request_id = manager.create_request(from_client_id, to_client_id, message)

    # Notify the host that a request is in-flight
    host_ws = manager.get_network(network_id)["host_ws"]
    await send(host_ws, {
        "type": "request_created",
        "request_id": request_id,
        "from_name": from_name,
        "to_name": to_client.name,
        "preview": message[:60]
    })

    # Forward request notification to Client B
    await send(to_client.websocket, msg_comm_request(request_id, from_name, message))

    # Acknowledge to Client A that their request was sent
    await send(websocket, {
        "type": "request_sent",
        "message": f"Your message request was sent to {to_client.name}. Waiting for their response..."
    })


async def handle_respond_to_request(
    websocket, manager: NetworkManager,
    network_id: str, responding_client_id: str, data: dict
):
    """
    Handles: Client B approves or rejects a pending request.
    
    Steps:
      1. Look up the request by ID
      2. Verify that the responder is actually the intended recipient
      3a. If APPROVED: forward the held message to Client B, notify Client A
      3b. If REJECTED: notify Client A that request was declined
      4. Clean up the pending request
    
    This is the core of host-mediated communication.
    """
    request_id = data.get("request_id", "")
    approved = data.get("approved", False)

    # Look up the pending request
    request = manager.get_request(request_id)
    if not request:
        await send(websocket, msg_error("Request not found or already resolved"))
        return

    # Security check: only the intended recipient can respond
    if request.to_client_id != responding_client_id:
        await send(websocket, msg_error("You are not the intended recipient of this request"))
        return

    # Look up both parties
    from_client = manager.get_client(network_id, request.from_client_id)
    to_client = manager.get_client(network_id, request.to_client_id)

    if not from_client:
        # Sender disconnected while waiting — just clean up
        manager.remove_request(request_id)
        return

    to_name = to_client.name if to_client else "Unknown"

    # Notify the host of the resolution
    host_ws = manager.get_network(network_id)["host_ws"]

    if approved:
        # APPROVED
        # 1. Deliver the message to Client B (the approver)
        await send(to_client.websocket, msg_message_delivered(from_client.name, request.message))

        # 2. Notify Client A that it went through
        await send(from_client.websocket, msg_comm_approved(to_name))

        # 3. Tell the host
        await send(host_ws, {
            "type": "request_resolved",
            "request_id": request_id,
            "approved": True,
            "from_name": from_client.name,
            "to_name": to_name
        })
    else:
        # REJECTED
        # 1. Notify Client A that it was rejected
        await send(from_client.websocket, msg_comm_rejected(to_name))

        # 2. Tell the host
        await send(host_ws, {
            "type": "request_resolved",
            "request_id": request_id,
            "approved": False,
            "from_name": from_client.name,
            "to_name": to_name
        })

    # Clean up the pending request regardless of outcome
    manager.remove_request(request_id)
