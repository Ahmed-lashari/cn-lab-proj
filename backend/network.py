"""
network.py — Network State Manager.

This is the brain of the application. It holds all runtime state:
  - Which networks exist
  - Who is connected to each network
  - Which communication requests are pending

Think of this as the "routing table" + "session table" of our mini network.

IMPORTANT: All state lives in memory. When the server restarts, everything
is wiped. This is intentional — it keeps the code simple and focused on
networking concepts rather than persistence.

DATA STRUCTURES:
  networks: {
    "NET_ID": {
      "host_ws": WebSocket,          # Host's WebSocket connection
      "clients": {
        "CLIENT_ID": ClientInfo,     # All connected clients
      }
    }
  }

  pending_requests: {
    "REQUEST_ID": PendingRequest     # Awaiting approve/reject
  }
"""

import uuid
from typing import Optional
from models import ClientInfo, PendingRequest


class NetworkManager:
    """
    Manages all active networks and their connected clients.
    
    One instance of this class is shared across the entire FastAPI app
    (created once in main.py and passed around).
    """

    def __init__(self):
        # Main state: network_id → { host_ws, clients }
        self.networks: dict[str, dict] = {}

        # Pending communication requests waiting for approval
        # request_id → PendingRequest
        self.pending_requests: dict[str, PendingRequest] = {}

    # Network lifecycle
    def create_network(self, host_ws) -> str:
        """
        Called when a user clicks "Create Network".
        
        Generates a short, human-readable Network ID (e.g. "A3F7").
        The host's WebSocket is stored so we can forward messages to them too.
        
        Returns: the new network_id
        """
        # Short 4-character uppercase ID — easy to read aloud across the room
        network_id = uuid.uuid4().hex[:4].upper()

        self.networks[network_id] = {
            "host_ws": host_ws,
            "clients": {}       # Will be populated as clients join
        }

        print(f"[NetworkManager] Created network: {network_id}")
        return network_id

    def network_exists(self, network_id: str) -> bool:
        return network_id in self.networks

    def get_network(self, network_id: str) -> Optional[dict]:
        return self.networks.get(network_id)

    def remove_network(self, network_id: str):
        """Called when the host disconnects — the network ceases to exist."""
        if network_id in self.networks:
            del self.networks[network_id]
            print(f"[NetworkManager] Removed network: {network_id}")

    # Client management
    def add_client(self, network_id: str, name: str, websocket) -> str:
        """
        Registers a new client in a network.
        
        Returns: the new client_id (UUID)
        """
        client_id = str(uuid.uuid4())[:8]   # Short ID for readability
        network = self.networks[network_id]
        network["clients"][client_id] = ClientInfo(
            client_id=client_id,
            name=name,
            websocket=websocket
        )
        print(f"[NetworkManager] Client '{name}' ({client_id}) joined network {network_id}")
        return client_id

    def remove_client(self, network_id: str, client_id: str):
        """Called when a client's WebSocket disconnects."""
        network = self.networks.get(network_id)
        if network and client_id in network["clients"]:
            name = network["clients"][client_id].name
            del network["clients"][client_id]
            print(f"[NetworkManager] Client '{name}' ({client_id}) left network {network_id}")

    def get_client(self, network_id: str, client_id: str) -> Optional[ClientInfo]:
        network = self.networks.get(network_id)
        if not network:
            return None
        return network["clients"].get(client_id)

    def get_all_clients(self, network_id: str) -> list[ClientInfo]:
        """Returns all connected clients in a network."""
        network = self.networks.get(network_id)
        if not network:
            return []
        return list(network["clients"].values())

    def get_client_list_payload(self, network_id: str) -> list[dict]:
        """
        Returns a serializable list of clients for broadcasting.
        Each dict has just the info the frontend needs: ID and name.
        """
        return [
            {"client_id": c.client_id, "name": c.name}
            for c in self.get_all_clients(network_id)
        ]

    def name_taken(self, network_id: str, name: str) -> bool:
        """Prevents two clients from having the same display name."""
        return any(
            c.name.lower() == name.lower()
            for c in self.get_all_clients(network_id)
        )

    # Communication request management
    def create_request(self, from_client_id: str, to_client_id: str, message: str) -> str:
        """
        Stores a pending communication request and returns its ID.
        
        The message is held here (not forwarded yet) until Client B approves.
        This is the core of the host-mediated communication model.
        """
        request_id = str(uuid.uuid4())[:8]
        self.pending_requests[request_id] = PendingRequest(
            request_id=request_id,
            from_client_id=from_client_id,
            to_client_id=to_client_id,
            message=message
        )
        print(f"[NetworkManager] Request {request_id}: {from_client_id} → {to_client_id}")
        return request_id

    def get_request(self, request_id: str) -> Optional[PendingRequest]:
        return self.pending_requests.get(request_id)

    def remove_request(self, request_id: str):
        """Clean up after a request is resolved (approved or rejected)."""
        if request_id in self.pending_requests:
            del self.pending_requests[request_id]
