"""Unit tests for Ring 0/1/2 security enforcement and symlink escape prevention."""

import tempfile
import os
from pathlib import Path
import unittest

from orchestra.security.policy import SecurityPolicyEngine, SecurityViolationError, PermissionRing
from orchestra.security.sandbox import PathSandbox


class TestSecurityRings(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)

        (self.root / "src").mkdir(parents=True, exist_ok=True)
        (self.root / "src" / "app.py").write_text("# app", encoding="utf-8")
        self.engine = SecurityPolicyEngine(self.root)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_ring_0_autonomous_read(self):
        # Ring 0 allows reading within workspace
        ring = self.engine.classify_action(action="read", target_path="src/app.py")
        self.assertEqual(ring, PermissionRing.RING_0_AUTONOMOUS_READ)
        self.engine.validate_action(ring=ring, target_path="src/app.py", allowed_targets=["src/app.py"])

    def test_ring_1_bounded_write(self):
        # Ring 1 write permitted only to assigned target
        ring = self.engine.classify_action(action="write", target_path="src/app.py")
        self.assertEqual(ring, PermissionRing.RING_1_BOUNDED_WRITE)
        self.engine.validate_action(ring=ring, target_path="src/app.py", allowed_targets=["src/app.py"])

        # Writing to unauthorized file raises SecurityViolationError
        with self.assertRaises(SecurityViolationError):
            self.engine.validate_action(ring=ring, target_path="src/other.py", allowed_targets=["src/app.py"])

    def test_ring_2_destructive_commands_require_approval(self):
        # Destructive commands require approval (Ring 2)
        ring_rm = self.engine.classify_command("rm -rf /tmp/data")
        self.assertEqual(ring_rm, PermissionRing.RING_2_APPROVAL_REQUIRED)

        ring_install = self.engine.classify_command("pip install requests")
        self.assertEqual(ring_install, PermissionRing.RING_2_APPROVAL_REQUIRED)

        ring_safe = self.engine.classify_command("pytest tests/")
        self.assertEqual(ring_safe, PermissionRing.RING_0_AUTONOMOUS_READ)

    def test_symlink_escape_blocked(self):
        # Create external directory and symlink inside workspace
        external_dir = tempfile.TemporaryDirectory()
        external_path = Path(external_dir.name) / "secret.txt"
        external_path.write_text("SUPER_SECRET", encoding="utf-8")

        symlink_target = self.root / "src" / "escape_link"
        try:
            os.symlink(external_dir.name, str(symlink_target))
            sandbox = PathSandbox([self.root])
            # Attempt to access via symlink pointing outside root must be rejected
            with self.assertRaises((PermissionError, SecurityViolationError)):
                self.engine.validate_file_access("src/escape_link/secret.txt", action="read")
        finally:
            external_dir.cleanup()


if __name__ == "__main__":
    unittest.main()
