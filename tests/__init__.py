"""Project regression tests."""
import os

# Test tidak boleh menyentuh database sungguhan (mis. Supabase dari .env lokal). Nilai kosong juga
# mencegah load_dotenv() mengisi ulang DATABASE_URL, karena load_dotenv tidak menimpa env yang sudah ada.
os.environ["DATABASE_URL"] = ""
