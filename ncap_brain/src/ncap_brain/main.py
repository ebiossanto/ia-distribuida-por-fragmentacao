"""Main entry point for ncap_brain."""

from __future__ import annotations

import os
import sys
import logging
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

from ncap_brain.api.http_server import create_app
from ncap_brain.domain.models import BrainConfig


def setup_logging(config: BrainConfig):
    """Configure logging."""
    level = getattr(logging, config.log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
        ],
    )


def load_config() -> BrainConfig:
    """Load configuration from environment."""
    # Load .env file if exists
    env_path = Path(__file__).parent.parent.parent / ".env"
    if env_path.exists():
        load_dotenv(env_path)

    return BrainConfig()


def main():
    """Main entry point."""
    config = load_config()
    setup_logging(config)

    # Create FastAPI app
    app = create_app(config)

    # Run server
    uvicorn.run(
        app,
        host=config.host,
        port=config.port,
        log_level=config.log_level.lower(),
        access_log=True,
    )


if __name__ == "__main__":
    main()