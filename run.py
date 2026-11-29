"""
run.py — One-command launcher for the NetRelay server.

Usage:
  python run.py              # Starts on 0.0.0.0:8000 (accessible on LAN)
  python run.py --port 8080  # Custom port

HOW IT WORKS:
  - Starts a uvicorn ASGI server (FastAPI's recommended server)
  - Binds to 0.0.0.0 so OTHER machines on the LAN can connect
  - Prints your LAN IP so you can share it with others

SHARE THIS WITH CLIENTS:
  After running, open the printed URL on any laptop on the same Wi-Fi.
  The person who creates a network becomes the host.
  Others join with the 4-character Network ID.
"""

import sys
import socket
import subprocess
import argparse
import os


def get_local_ip():
    """
    Gets the machine's LAN IP address.
    
    We do this by creating a temporary UDP socket aimed at a public IP
    (8.8.8.8 is Google's DNS). We don't actually send data — we just
    need the OS to pick which interface it would use, then read that IP.
    """
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def main():
    parser = argparse.ArgumentParser(description="NetRelay Server")
    parser.add_argument("--port", type=int, default=8000, help="Port to run on (default: 8000)")
    parser.add_argument("--reload", action="store_true", help="Enable hot-reload (dev mode)")
    args = parser.parse_args()

    local_ip = get_local_ip()
    port = args.port

    print("\n" + "═" * 54)
    print("  NetRelay — Host-Based Client Communication System")
    print("═" * 54)
    print(f"\n  Local:   http://localhost:{port}")
    print(f"  Network: http://{local_ip}:{port}  ← Share this!")
    print("\n  Open the Network URL on all participating laptops.")
    print("  One person clicks 'Create Network', the rest join.")
    print("\n" + "─" * 54)
    print("  Press Ctrl+C to stop the server")
    print("─" * 54 + "\n")

    # Build uvicorn command
    # We pass the PYTHONPATH so uvicorn can find our backend modules
    env = os.environ.copy()
    env["PYTHONPATH"] = os.path.join(os.path.dirname(__file__), "backend")

    cmd = [
        sys.executable, "-m", "uvicorn",
        "backend.main:app",
        "--host", "0.0.0.0",
        "--port", str(port),
    ]

    if args.reload:
        cmd.append("--reload")

    try:
        subprocess.run(cmd, env=env, cwd=os.path.dirname(__file__))
    except KeyboardInterrupt:
        print("\n\n  Server stopped. Goodbye!\n")


if __name__ == "__main__":
    main()
