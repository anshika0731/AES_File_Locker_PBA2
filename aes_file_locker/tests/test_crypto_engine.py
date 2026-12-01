"""Automated tests for the crypto engine.  Run with:  python -m unittest -v"""

import os
import shutil
import tempfile
import unittest


def read(path):
    with open(path, "rb") as f:
        return f.read()

from locker import crypto_engine as ce


class CryptoEngineTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.out = os.path.join(self.dir, "out")
        os.mkdir(self.out)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def _file(self, name, data):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def _roundtrip(self, data, name="report.pdf", level="Fast"):
        src = self._file(name, data)
        locked = ce.lock_file(src, "S3cure!Pass", level=level)
        result = ce.unlock_file(locked.output, "S3cure!Pass", out_dir=self.out)
        self.assertEqual(read(result.output), data)
        self.assertEqual(os.path.basename(result.output), name)
        return locked, result

    # --- correctness ------------------------------------------------------
    def test_sizes_around_block_and_chunk_boundaries(self):
        for size in (0, 1, 13, 15, 16, 17, 31, 32, 1000,
                     ce.CHUNK - 1, ce.CHUNK, ce.CHUNK + 5, 3 * ce.CHUNK + 7):
            with self.subTest(size=size):
                self._roundtrip(os.urandom(size), name=f"f{size}.bin")

    def test_unicode_and_long_filenames(self):
        self._roundtrip(b"hello", name="रोगी_रिपोर्ट_ñ.txt")
        # A very long name gets a short .aeslock name (Windows path limit),
        # but the original full name comes back on unlock.
        locked, result = self._roundtrip(b"hello", name="x" * 200 + ".dat")
        self.assertLessEqual(len(os.path.basename(locked.output)), ce.MAX_LOCKED_NAME + len(ce.EXTENSION))
        self.assertTrue(os.path.basename(locked.output).endswith(".dat" + ce.EXTENSION))
        self.assertEqual(os.path.basename(result.output), "x" * 200 + ".dat")

    def test_every_security_level(self):
        for level in ce.SECURITY_LEVELS:
            with self.subTest(level=level):
                locked, _ = self._roundtrip(b"data" * 100, name=f"{level}.txt", level=level)
                self.assertEqual(ce.read_header(locked.output).log2_n,
                                 ce.SECURITY_LEVELS[level]["log2_n"])

    # --- security properties ---------------------------------------------
    def test_ciphertext_hides_plaintext_and_name(self):
        src = self._file("Ravi_Kumar_MRI.txt", b"PATIENT DIAGNOSIS " * 50)
        locked = ce.lock_file(src, "pw", level="Fast")
        blob = read(locked.output)
        self.assertNotIn(b"PATIENT", blob)
        self.assertNotIn(b"Ravi_Kumar", blob)

    def test_same_file_same_password_gives_different_output(self):
        src = self._file("a.txt", b"same content")
        a = ce.lock_file(src, "pw", level="Fast")
        b = ce.lock_file(src, "pw", level="Fast")
        self.assertNotEqual(read(a.output), read(b.output))
        self.assertNotEqual(a.salt_hex, b.salt_hex)
        self.assertNotEqual(a.iv_hex, b.iv_hex)

    def test_wrong_password_is_detected(self):
        src = self._file("a.txt", b"secret")
        locked = ce.lock_file(src, "right", level="Fast")
        with self.assertRaises(ce.WrongPasswordError):
            ce.unlock_file(locked.output, "wrong", out_dir=self.out)
        self.assertEqual(os.listdir(self.out), [])          # nothing left behind

    def test_tampering_anywhere_is_detected(self):
        src = self._file("a.txt", os.urandom(5000))
        locked = ce.lock_file(src, "pw", level="Fast")
        data = read(locked.output)
        # flip a bit in the IV, the ciphertext, and the tag
        for pos in (30, ce.HEADER_SIZE + 10, len(data) - 1):
            with self.subTest(pos=pos):
                bad = bytearray(data)
                bad[pos] ^= 1
                path = self._file(f"bad{pos}.aeslock", bytes(bad))
                with self.assertRaises(ce.TamperedError):
                    ce.unlock_file(path, "pw", out_dir=self.out)
        self.assertEqual(os.listdir(self.out), [])

    def test_demo_tampered_copy(self):
        src = self._file("a.txt", b"x" * 100)
        locked = ce.lock_file(src, "pw", level="Fast")
        bad = ce.make_tampered_copy(locked.output)
        with self.assertRaises(ce.TamperedError):
            ce.unlock_file(bad, "pw", out_dir=self.out)

    def test_not_an_aeslock_file(self):
        path = self._file("fake.aeslock", b"hello world, not encrypted" * 10)
        with self.assertRaises(ce.InvalidFileError):
            ce.unlock_file(path, "pw")

    def test_truncated_file(self):
        src = self._file("a.txt", b"x" * 100)
        locked = ce.lock_file(src, "pw", level="Fast")
        data = read(locked.output)
        path = self._file("cut.aeslock", data[:-5])
        with self.assertRaises(ce.LockerError):
            ce.unlock_file(path, "pw", out_dir=self.out)

    def test_path_traversal_name_is_neutralised(self):
        self.assertEqual(ce.safe_filename("../../etc/passwd"), "passwd")
        self.assertEqual(ce.safe_filename("..\\..\\win.ini"), "win.ini")
        self.assertEqual(ce.safe_filename(".."), "unlocked_file")

    def test_existing_output_is_not_overwritten(self):
        src = self._file("a.txt", b"one")
        first = ce.lock_file(src, "pw", level="Fast")
        second = ce.lock_file(src, "pw", level="Fast")
        self.assertNotEqual(first.output, second.output)
        self.assertTrue(second.output.endswith("a.txt (1).aeslock"))


if __name__ == "__main__":
    unittest.main()
