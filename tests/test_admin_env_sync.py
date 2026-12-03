"""Tests for .env admin credential synchronization and live password/ID updates."""

import os
import tempfile
import unittest
from unittest.mock import patch

import app as app_module
from database.models import Admin, get_session, init_db


class TestAdminEnvSync(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()

    def setUp(self):
        self._orig_user = os.environ.pop("ADMIN_USERNAME", None)
        self._orig_pass = os.environ.pop("ADMIN_PASSWORD", None)
        self._orig_mtime = app_module._last_env_mtime
        app_module._last_env_mtime = None

        self.tmp_dir = tempfile.TemporaryDirectory()
        self.env_file = os.path.join(self.tmp_dir.name, ".env")

        session = get_session()
        try:
            self._backup_admins = [
                (a.username, a.password_hash, a.is_active)
                for a in session.query(Admin).all()
            ]
            session.query(Admin).delete()
            session.commit()
        finally:
            session.close()

    def tearDown(self):
        session = get_session()
        try:
            session.query(Admin).delete()
            for username, pw_hash, active in self._backup_admins:
                session.add(Admin(username=username, password_hash=pw_hash, is_active=active))
            session.commit()
        finally:
            session.close()

        os.environ.pop("ADMIN_USERNAME", None)
        os.environ.pop("ADMIN_PASSWORD", None)
        if self._orig_user is not None:
            os.environ["ADMIN_USERNAME"] = self._orig_user
        if self._orig_pass is not None:
            os.environ["ADMIN_PASSWORD"] = self._orig_pass
        app_module._last_env_mtime = self._orig_mtime
        self.tmp_dir.cleanup()

    def _write_env(self, username, password):
        with open(self.env_file, "w", encoding="utf-8") as f:
            f.write(f"ADMIN_USERNAME={username}\nADMIN_PASSWORD={password}\n")

    def test_creates_updates_and_switches_admin_from_env(self):
        self._write_env("admin", "initial123")
        with patch.object(app_module, "_get_env_path", return_value=self.env_file), \
             patch.object(app_module, "_is_test_runtime", return_value=False):
            app_module._sync_admin_from_env(force=True)
            self.assertIsNotNone(app_module._verify_admin_credentials("admin", "initial123"))
            self.assertIsNone(app_module._verify_admin_credentials("admin", "wrong"))

            # Update password in .env and verify live reload updates DB hash
            self._write_env("admin", "rotated456")
            os.utime(self.env_file, (os.path.getatime(self.env_file) + 5, os.path.getmtime(self.env_file) + 5))
            self.assertIsNotNone(app_module._verify_admin_credentials("admin", "rotated456"))
            self.assertIsNone(app_module._verify_admin_credentials("admin", "initial123"))

            # Switch username in .env and verify old username is deactivated
            self._write_env("hod_admin", "office789")
            os.utime(self.env_file, (os.path.getatime(self.env_file) + 10, os.path.getmtime(self.env_file) + 10))
            self.assertIsNotNone(app_module._verify_admin_credentials("hod_admin", "office789"))
            self.assertIsNone(app_module._verify_admin_credentials("admin", "rotated456"))

    def test_blank_password_leaves_existing_admin_intact(self):
        self._write_env("admin", "keepme123")
        with patch.object(app_module, "_get_env_path", return_value=self.env_file), \
             patch.object(app_module, "_is_test_runtime", return_value=False):
            app_module._sync_admin_from_env(force=True)
            self.assertIsNotNone(app_module._verify_admin_credentials("admin", "keepme123"))

            self._write_env("admin", "")
            os.utime(self.env_file, (os.path.getatime(self.env_file) + 5, os.path.getmtime(self.env_file) + 5))
            self.assertIsNotNone(app_module._verify_admin_credentials("admin", "keepme123"))


if __name__ == "__main__":
    unittest.main()
