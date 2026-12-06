import contextlib
import io
import unittest
from datetime import datetime

from scripts.jadwal_backend import main, min_replicas

# (waktu ISO, diharapkan minReplicas). 2026-12-04 = Jumat.
KASUS = [
    ("2026-12-04T06:49:00+07:00", 0),  # Jumat 06:49 WIB
    ("2026-12-04T06:50:00+07:00", 1),  # Jumat 06:50 WIB
    ("2026-12-04T18:59:00+07:00", 1),  # Jumat 18:59 WIB
    ("2026-12-04T19:00:00+07:00", 0),  # Jumat 19:00 WIB
    ("2026-12-03T23:50:00Z", 1),       # Jumat 06:50 WIB (diberi dalam UTC)
    ("2026-12-03T23:49:00Z", 0),       # Jumat 06:49 WIB
    ("2026-12-04T11:59:00Z", 1),       # Jumat 18:59 WIB
    ("2026-12-04T12:00:00Z", 0),       # Jumat 19:00 WIB
    ("2026-12-05T10:00:00+07:00", 0),  # Sabtu 10:00
    ("2026-12-06T10:00:00+07:00", 0),  # Minggu 10:00
    ("2026-12-07T06:49:00+07:00", 0),  # Senin 06:49
    ("2026-12-07T06:50:00+07:00", 1),  # Senin 06:50
    ("2026-12-06T23:49:00Z", 0),       # Minggu 23:49 UTC = Senin 06:49 WIB
    ("2026-12-06T23:50:00Z", 1),       # Minggu 23:50 UTC = Senin 06:50 WIB
    ("2026-12-04T23:30:00Z", 0),       # Jumat 23:30 UTC = Sabtu 06:30 WIB
    ("2026-12-03T17:30:00Z", 0),       # Kamis 17:30 UTC = Jumat 00:30 WIB
    ("2026-12-04T04:00:00", 1),        # tanpa zona dianggap UTC = 11:00 WIB
    ("2026-12-04T12:30:00", 0),        # tanpa zona dianggap UTC = 19:30 WIB
]


class JadwalBackendTest(unittest.TestCase):
    def test_batas(self):
        for iso, harapan in KASUS:
            with self.subTest(iso=iso):
                self.assertEqual(min_replicas(datetime.fromisoformat(iso)), harapan)

    def test_cli(self):
        for iso, harapan in KASUS:
            with self.subTest(iso=iso):
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                    main(["jadwal_backend.py", iso])
                self.assertEqual(out.getvalue().strip(), str(harapan))


if __name__ == "__main__":
    unittest.main()
