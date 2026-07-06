#!/usr/bin/env python3
"""
Run script for the Business Experimentation Multi-Agent System.

Starts the FastAPI server with chat endpoints for web deployment.

Usage:
    python run.py
    python run.py --port 8000
    PORT=8080 python run.py
"""

import argparse
import os
import sys

# Add src to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def run_api_server(host: str = "0.0.0.0", port: int = 8000, reload: bool = False):
    """Start the FastAPI server."""
    import uvicorn
    
    print(f"\n{'='*50}")
    print("Business Experimentation Multi-Agent System")
    print(f"{'='*50}")
    print(f"\n🚀 Server running at http://{host}:{port}")
    print(f"📖 API Docs: http://{host}:{port}/docs")
    print(f"\n{'='*50}\n")
    
    uvicorn.run(
        "src.api.app:app",
        host=host,
        port=port,
        reload=reload,
    )


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Business Experimentation Multi-Agent System",
    )
    
    parser.add_argument(
        "--host",
        default=os.getenv("HOST", "0.0.0.0"),
        help="Host to bind to"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("PORT", 8000)),
        help="Port to run on"
    )
    parser.add_argument(
        "--reload",
        action="store_true",
        help="Enable auto-reload"
    )
    
    args = parser.parse_args()
    run_api_server(host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
