import os
import json
import sqlite3
from typing import Dict, Any


DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "validation.db")


def _get_conn():
    return sqlite3.connect(DB_PATH)


def init_db():
    with _get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                document_type TEXT,
                data_json TEXT NOT NULL,
                confidence REAL NOT NULL,
                tampered INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def save_result(filename: str, document_type: str, data: Dict[str, Any], confidence: float, tampered: bool) -> None:
    with _get_conn() as conn:
        conn.execute(
            "INSERT INTO results (filename, document_type, data_json, confidence, tampered) VALUES (?, ?, ?, ?, ?)",
            (filename, document_type, json.dumps(data), float(confidence), 1 if tampered else 0),
        )


def save_financial_result(filename: str, document_type: str, data: Dict[str, Any], confidence: float, tampered: bool, forgery_details: Dict[str, Any] = None) -> None:
    """Save financial document validation result with forgery details."""
    # Combine extracted data with forgery details
    full_data = data.copy()
    if forgery_details:
        full_data["forgery_details"] = forgery_details
    
    save_result(filename, document_type, full_data, confidence, tampered)


