"""Independent read-only PostgreSQL checks; no test-state writes."""
import psycopg
from psycopg.rows import dict_row


def connect():
    return psycopg.connect(host="127.0.0.1", port=55439, dbname="odoo_qa",
                           user="qa_reader", password="local_qa_readonly_only",
                           options="-c default_transaction_read_only=on", row_factory=dict_row)
