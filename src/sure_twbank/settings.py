import os
from pathlib import Path
from dotenv import dotenv_values

from .parsers.registry import BANKS


class Settings:
    def __init__(self, env_file=None):
        env_file = env_file or os.environ.get("TWBANK_CONFIG_FILE", ".env")
        values = {**dotenv_values(env_file, interpolate=False), **os.environ}
        self.passwords = {bank: values.get(f"CC_{bank.upper()}") or "" for bank in BANKS}
        self.base_url = (values.get("SURE_BASE_URL") or "").rstrip("/")
        self.api_key = values.get("SURE_API_KEY") or ""
        self.database = Path(values.get("TWBANK_DB") or "data/twbank.sqlite3")
