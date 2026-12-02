import hashlib
import json
import plistlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import uu_remote_multi as tool


class SafetyTests(unittest.TestCase):
    def test_rejects_unknown_executable_before_patching(self):
        with self.assertRaisesRegex(ValueError, "checksum"):
            tool.patch_main(b"not a supported UU executable", ("4.48.4", "636"))

    def test_rejects_different_application(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory) / "Other.app"
            (app / "Contents").mkdir(parents=True)
            (app / "Contents/Info.plist").write_bytes(plistlib.dumps({
                "CFBundleIdentifier": "com.example.other",
                "CFBundleShortVersionString": "4.48.3", "CFBundleVersion": "635"}))
            with self.assertRaisesRegex(ValueError, "original"):
                tool.validate_source(app)

    def test_rejects_new_version_without_reading_or_mutating_executable(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory) / "UURemote.app"
            (app / "Contents/MacOS").mkdir(parents=True)
            binary = app / "Contents/MacOS/UURemote"
            sentinel = b"must remain unchanged"
            binary.write_bytes(sentinel)
            (app / "Contents/Info.plist").write_bytes(plistlib.dumps({
                "CFBundleIdentifier": tool.SOURCE_ID.decode(),
                "CFBundleShortVersionString": "99.0", "CFBundleVersion": "999"}))
            with self.assertRaisesRegex(ValueError, "Unsupported"):
                tool.validate_source(app)
            self.assertEqual(binary.read_bytes(), sentinel)

    def test_supported_binary_patch_is_limited_to_verified_instructions(self):
        app = Path("/Applications/UURemote.app")
        binary = app / "Contents/MacOS/UURemote"
        if not binary.exists():
            self.skipTest("Supported original client is not installed")
        original = binary.read_bytes()
        info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
        version = (info["CFBundleShortVersionString"], info["CFBundleVersion"])
        spec = tool.SUPPORTED_BUILDS.get(version)
        if not spec or hashlib.sha256(original).hexdigest() != spec[0]:
            self.skipTest("Installed original is not the supported build")
        result = tool.patch_main(original, version)
        allowed = {i for start in spec[1] for i in range(start, start + 16)}
        changed = {i for i, (a, b) in enumerate(zip(original, result)) if a != b}
        self.assertTrue(changed)
        self.assertLessEqual(changed, allowed)
        self.assertEqual(len(result), len(original))
        self.assertEqual(binary.read_bytes(), original)

    def test_replacement_failure_restores_old_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = root / "Copy.app"
            identifier = tool.PROFILE_ID.decode()
            resources = app / "Contents/Resources"
            resources.mkdir(parents=True)
            (resources / "uu-multi-build.json").write_text(json.dumps({
                "tool": "uu-remote-multi", "profile_id": identifier,
            }))
            (app / "Contents/Info.plist").write_bytes(plistlib.dumps({
                "CFBundleIdentifier": identifier,
            }))
            with patch.object(tool, "process_ids", return_value=[]):
                with self.assertRaises(FileNotFoundError):
                    tool.replace_copy(root / "Missing.app", app)
            tool.generated_copy(app)
            self.assertEqual(list(root.iterdir()), [app])


if __name__ == "__main__":
    unittest.main()
