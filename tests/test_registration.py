import hashlib
import tempfile
import unittest
from pathlib import Path

from lifebalance.storage import Store


class RegistrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "profile.sqlite3"
        self.store = Store(self.path)
        self.addCleanup(lambda: self.store.db.close())

    def test_registration_persists_and_hashes_password(self):
        self.assertIsNone(self.store.user())
        self.store.register_user("  Анна   Иванова ", " Anna@Example.com ", "password123", "password123")
        salt, digest = self.store.db.execute(
            "SELECT password_salt, password_hash FROM user_profile").fetchone()
        self.assertNotEqual(digest, "password123")
        self.assertEqual(digest, hashlib.pbkdf2_hmac(
            "sha256", b"password123", bytes.fromhex(salt), 600_000).hex())
        self.store.db.close()
        self.store = Store(self.path)
        self.assertEqual(self.store.user(), {"name": "Анна Иванова", "email": "anna@example.com"})

    def test_invalid_data_does_not_create_profile(self):
        for values in ((" ", "a@example.com", "password123", "password123"),
                       ("Анна", "invalid", "password123", "password123"),
                       ("Анна", "a@example.com", "short", "short"),
                       ("Анна", "a@example.com", "password123", "different"),
                       ("Анна", "a@example.com", " " * 8, " " * 8)):
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.store.register_user(*values)
            self.assertIsNone(self.store.user())

    def test_existing_profile_cannot_be_overwritten(self):
        self.store.register_user("Анна", "a@example.com", "password123", "password123")
        with self.assertRaises(ValueError):
            self.store.register_user("Иван", "b@example.com", "password456", "password456")
        self.assertEqual(self.store.user()["name"], "Анна")
