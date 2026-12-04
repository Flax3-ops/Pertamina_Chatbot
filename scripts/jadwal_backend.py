"""Menentukan minReplicas backend: 1 pada Senin-Jumat 08:00-<18:00 WIB, selain itu 0.

Dipakai workflow .github/workflows/backend-jam-kerja.yml.
Pemakaian: python scripts/jadwal_backend.py [waktu-ISO]   (default: sekarang)
Waktu tanpa zona dianggap UTC. Mencetak "1" atau "0", dan "WIB: <waktu>" ke stderr.
"""
import sys
from datetime import datetime, timedelta, timezone

WIB = timezone(timedelta(hours=7))
JAM_BUKA = 8
JAM_TUTUP = 18


def to_wib(waktu: datetime) -> datetime:
    if waktu.tzinfo is None:
        waktu = waktu.replace(tzinfo=timezone.utc)
    return waktu.astimezone(WIB)


def min_replicas(waktu: datetime) -> int:
    w = to_wib(waktu)
    return 1 if w.weekday() < 5 and JAM_BUKA <= w.hour < JAM_TUTUP else 0


def main(argv):
    if len(argv) > 1:
        waktu = datetime.fromisoformat(argv[1].replace("Z", "+00:00"))
    else:
        waktu = datetime.now(timezone.utc)
    print(f"WIB: {to_wib(waktu):%Y-%m-%d %H:%M} ({to_wib(waktu):%A})", file=sys.stderr)
    print(min_replicas(waktu))


if __name__ == "__main__":
    main(sys.argv)
