"""
Fixtures pytest untuk database pengujian dan lingkungan terisolasi.
"""

import os
import tempfile
import pytest
import pandas as pd

from database import init_db, create_user, create_product
from generate_dummy_data import generate_all_data


@pytest.fixture
def temp_db():
    """Membuat database SQLite sementara untuk satu siklus tes."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        db_path = tf.name

    init_db(db_path)
    create_user("admin", "admin123", "admin", db_path=db_path)
    create_user("kasir1", "kasir123", "kasir", db_path=db_path)

    yield db_path

    if os.path.exists(db_path):
        os.remove(db_path)


@pytest.fixture
def populated_db():
    """Membuat database SQLite sementara yang berisi data dummy 90 hari."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        db_path = tf.name

    generate_all_data(days=90, seed=42, db_path=db_path, save_csv=False)

    yield db_path

    if os.path.exists(db_path):
        os.remove(db_path)
