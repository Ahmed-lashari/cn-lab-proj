"""
main.py — FastAPI Application Entry Point.

This is where the web server is configured and all routes are registered.

ROUTES:
  GET  /                  → Serves index.html (landing page)
  GET  /host              → Serves host.html (host dashboard)
  GET  /client            → Serves client.html (client dashboard)
  GET  /api/networks      → Lists active network IDs (for discovery)
  WS   /ws/host           → Host WebSocket connection
  WS   /ws/client         → Client WebSocket connection

HOW FastAPI SERVES STATIC FILES:
  We use StaticFiles to serve the entire /frontend directory.
  This means HTML, CSS, and JS are served directly — no template engine needed.

CORS:
  Enabled for all origins so that the frontend running in any browser tab
  on the LAN can reach the backend. For a lab project this is fine.
"""

import sys
import os
from pathlib import Path

from fastapi import FastAPI, WebSocket
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

# Add the backend directory to path so imports work correctly
sys.path.insert(0, os.path.dirname(__file__))

from network import NetworkManager
from ws_handler import handle_host, handle_client


app = FastAPI(
    title="Host-Based Client Communication System",
    description="A simple LAN communication system for Computer Networks Lab",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# one NetworkManager instance for the entire application lifetime
manager = NetworkManager()

BASE_DIR = Path(__file__).parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


# static file serving
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

# HTML page routes
@app.get("/")
async def serve_index():
    """Landing page — choose to Create or Join a network."""
    return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.get("/host")
async def serve_host():
    """Host dashboard — shown after creating a network."""
    return FileResponse(str(FRONTEND_DIR / "host.html"))


@app.get("/client")
async def serve_client():
    """Client dashboard — shown after joining a network."""
    return FileResponse(str(FRONTEND_DIR / "client.html"))


# REST API routes
@app.get("/api/networks")
async def list_networks():
    """
    Returns a list of active Network IDs.
    
    Clients can call this to discover what networks are available
    without needing to know the ID in advance.
    """
    return {
        "networks": list(manager.networks.keys()),
        "count": len(manager.networks)
    }


@app.get("/api/health")
async def health_check():
    """Simple health check endpoint."""
    return {
        "status": "ok",
        "active_networks": len(manager.networks),
        "pending_requests": len(manager.pending_requests)
    }


# WebSocket routes
@app.websocket("/ws/host")
async def websocket_host(websocket: WebSocket):
    """
    WebSocket endpoint for the host.
    
    The host connects here once and maintains a persistent connection
    for the entire lifetime of their network session.
    """
    await handle_host(websocket, manager)


@app.websocket("/ws/client")
async def websocket_client(websocket: WebSocket):
    """
    WebSocket endpoint for clients.
    
    Each client connects here and maintains a persistent connection.
    Messages flow:
      Client → Server → (other clients, host)
    """
    await handle_client(websocket, manager)
