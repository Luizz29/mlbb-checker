# MLBB Account Checker — Telegram Bot

Cek **tanggal pembuatan akun Mobile Legends** hanya dari **User ID + Server ID**,
tanpa login dan tanpa pelanggan menyerahkan akunnya. Cocok dijual sebagai jasa di Telegram.

## Cara kerja (singkat)
- Pelanggan kirim User ID + Server ID (data profil publik, aman).
- Bot mengambil data dari **Ryzumi API** (`/api/stalk/mobile-legends`): nickname,
  negara dibuat, `user_reg_time` (tanggal buat), usia akun, login terakhir.
- Jika Ryzumi belum aktif, bot fallback ke **GoPay** (nickname + negara saja) dan
  memberi tahu bahwa tanggal buat belum tersedia. Tidak ada data yang dikarang.

## Struktur
- `checker.py` — logika pengambilan data (Ryzumi utama, GoPay cadangan) + parsing tanggal/usia.
- `bot.py` — bot Telegram (aiogram 3): /start, /help, /check, /quota, /stats (admin), kuota harian.
- `research/` — riset protokol game self-host (`mlbb_protocol.py`, `probe.py`, `login_*.py`,
  `greeting_probe.py`). Saat ini login ditolak Moonton; TIDAK dipakai bot. Boleh diabaikan.

## Setup (urut)
1. **Buat bot Telegram**: chat @BotFather → `/newbot` → salin token.
2. **Aktifkan sumber data Ryzumi** (wajib untuk tanggal buat):
   - Daftar/login di https://api.ryzumi.net (bisa lewat Google).
   - Buka **Dashboard → Whitelist IP**, tambahkan IP publik VPS ini: `43.173.1.4`.
   - Cek di https://api.ryzumi.net/whitelist-ip-checker bahwa IP sudah terdaftar.
   - Tanpa whitelist, semua endpoint Ryzumi menjawab 403.
3. **Konfigurasi**:
   ```bash
   cd /home/ubuntu/projects/mlbb-checker
   cp .env.example .env
   nano .env        # isi BOT_TOKEN dan ADMIN_IDS (ID Telegram kamu)
   ```
   Cara tau ID Telegram kamu: chat @userinfobot.
4. **Jalankan**:
   ```bash
   ./venv/bin/python bot.py
   ```
   dependency sudah terpasang di `venv`. Jika pindah mesin:
   `python3 -m venv venv && ./venv/bin/pip install -r requirements.txt`.

## Jalankan sebagai service (auto-restart, hidup terus)
```bash
sudo cp mlbb-checker.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now mlbb-checker
journalctl -u mlbb-checker -f      # lihat log
```

## Uji cepat tanpa bot
```bash
./venv/bin/python checker.py 688700997 8742
```
- Sebelum whitelist: muncul pesan `[whitelist]` (normal).
- Sesudah whitelist: muncul nickname + tanggal buat + usia akun.

## Perintah bot
- `/check 12345678 2201` — cek akun (atau kirim langsung `12345678 2201` / `12345678 (2201)`).
- `/quota` — sisa kuota gratis hari ini.
- `/help` — panduan.
- `/stats` — (admin) jumlah user & cek.
- Admin: kuota unlimited + melihat instruksi setup saat sumber belum aktif.

## Monetisasi (saran)
- Gratis 3 cek/hari (ubah `FREE_DAILY_LIMIT`) untuk menarik pengguna.
- Unlimited berbayar: tambah paket langganan; untuk MVP bisa manual (admin menambah
  user ke daftar unlimited) sebelum pasang payment gateway QRIS.
- Diferensiasi: cepat, hasil rapi, support banyak format ID, dan (nanti) batch cek.

## Catatan penting / risiko
- **Ketergantungan pihak ketiga**: tanggal buat berasal dari Ryzumi. Jika mereka
  mengubah harga/limit atau tutup, layanan perlu sumber lain. Ini trade-off demi
  maintenance ringan. Self-host protokol game = maintenance berat (Moonton terus
  mengubah protokol; implementasi publik yang ada rusak/memalsukan hasil).
- **Akurasi**: verifikasi dulu ke akun ML kamu sendiri yang sudah kamu tahu tanggal
  buatnya (bandingkan dengan tool Frida `checkermlbb`) sebelum dijual.
- **ToS**: membaca profil publik via ID umumnya aman untuk pelanggan, tapi otomatisasi
  ini area abu-abu terhadap ToS Moonton. Jangan menjanjikan "100% resmi".
- Jangan pernah meminta password/OTP pelanggan. Cukup User ID + Server ID.
