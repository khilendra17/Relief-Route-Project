"""
RELIEF-ROUTE Backend — Configuration
"""

import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL: str = os.getenv(
    "DATABASE_URL",
    "postgresql://relief:relief_pass@localhost:5432/relief_route",
)

# Async variant for SQLAlchemy async engine (swap driver)
ASYNC_DATABASE_URL: str = DATABASE_URL.replace(
    "postgresql://", "postgresql+asyncpg://", 1
)

APP_TITLE = "RELIEF-ROUTE API"
APP_VERSION = "0.1.0"
APP_DESCRIPTION = "Disaster-aware convoy routing system for relief supply chains"
