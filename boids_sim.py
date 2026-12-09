"""
Interactive Boids Simulation — localhost server.

Usage:
    python boids_sim.py              # default port 8000
    python boids_sim.py --port 9000  # custom port

Then open http://127.0.0.1:8000 in your browser.
"""

import argparse
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from functools import partial
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(
        description="Interactive Boids Simulation — localhost server"
    )
    parser.add_argument(
        "--port", type=int, default=8000,
        help="Port to serve on (default: 8000)"
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parent

    class Handler(SimpleHTTPRequestHandler):
        """Custom handler that serves boids_sim.html at / and blocks listings."""

        def translate_path(self, path: str) -> str:
            candidate = Path(super().translate_path(path)).resolve()
            if not candidate.is_relative_to(root):
                return str(root / ".nonexistent-denied")
            return str(candidate)

        def do_GET(self):
            # Serve boids_sim.html when the root is requested
            if self.path == "/" or self.path == "":
                self.path = "/boids_sim.html"
            return super().do_GET()

        def list_directory(self, path):
            self.send_error(403, "Directory listing disabled")
            return None

        def log_message(self, fmt, *args):
            sys.stderr.write(f"[boids_sim] {args[0]} {args[1]} {args[2]}\n")

    host = "127.0.0.1"
    server = ThreadingHTTPServer(
        (host, args.port),
        partial(Handler, directory=str(root))
    )

    print(f"🦅 Boids Simulation")
    print(f"   Open  http://{host}:{server.server_port}")
    print(f"   Press Ctrl+C to stop.\n")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
