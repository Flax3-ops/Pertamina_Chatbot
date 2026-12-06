"""Menentukan minReplicas backend: 1 pada Senin-Jumat 06:50-<19:00 WIB, selain itu 0.

Dipakai workflow cadangan .github/workflows/backend-jam-kerja.yml (penjadwal utama: Azure Logic Apps, lihat deploy/logicapp/README.md).
Pemakaian: python scripts/jadwal_backend.py [waktu-ISO]   (default: sekarang)
Waktu tanpa zona dianggap UTC. Mencetak "1" atau "0", dan "WIB: <waktu>" ke stderr.
"""
import sys
from datetime import datetime, timedelta, timezone

WIB = timezone(timedelta(hours=7))
MENIT_BUKA = 6 * 60 + 50  # 06:50
MENIT_TUTUP = 19 * 60  # 19:00


def to_wib(waktu: datetime) -> datetime:
    if waktu.tzinfo is None:
        waktu = waktu.replace(tzinfo=timezone.utc)
    return waktu.astimezone(WIB)


def min_replicas(waktu: datetime) -> int:
    w = to_wib(waktu)
    menit = w.hour * 60 + w.minute
    return 1 if w.weekday() < 5 and MENIT_BUKA <= menit < MENIT_TUTUP else 0


def main(argv):
    if len(argv) > 1:
        waktu = datetime.fromisoformat(argv[1].replace("Z", "+00:00"))
    else:
        waktu = datetime.now(timezone.utc)
    print(f"WIB: {to_wib(waktu):%Y-%m-%d %H:%M} ({to_wib(waktu):%A})", file=sys.stderr)
    print(min_replicas(waktu))


if __name__ == "__main__":
    main(sys.argv)
