# Integrasi Acara & Ruang Rapat

Dokumen ini menjelaskan alur data dari verifikasi ruang rapat di Portal sampai tampil di submenu **Acara & Ruang Rapat** pada AgroPresence.

## Alur

1. Pengajuan disimpan di `SPDK_KanpusEF.dbo.RuangRapat` dengan status verifikasi kosong.
2. Petugas membuka menu verifikasi, lalu menyetujui pengajuan. Status menjadi `Disetujui`.
3. Portal menyalin seluruh kolom pengajuan ke database `[Ruang Rapat]` di `118.97.184.195`, tabel `dbo.RuangRapat`.
4. Portal juga mengirim payload yang sama ke API AgroPresence sebagai jalur cadangan dan pencatatan audit.
5. Frontend AgroPresence memanggil `GET /api/v1/ruang-rapat` dan menampilkan data berstatus `Disetujui`.

Database AgroPresence (`visitor_attendance`) tidak menyimpan salinan operasional daftar ini. API membaca database `[Ruang Rapat]`.

## Konfigurasi database tujuan

File `FaceRecognition_BE/.env`:

```env
RUANG_RAPAT_DB_ENABLED=true
RUANG_RAPAT_DB_HOST=118.97.184.195
RUANG_RAPAT_DB_PORT=1433
RUANG_RAPAT_DB_DATABASE="Ruang Rapat"
RUANG_RAPAT_DB_USERNAME=sa
RUANG_RAPAT_DB_PASSWORD=
RUANG_RAPAT_DB_DRIVER=ODBC Driver 18 for SQL Server
```

File `portal/.env`:

```env
DB_HOST_RUANG_RAPAT=118.97.184.195
DB_PORT_RUANG_RAPAT=1433
DB_DATABASE_RUANG_RAPAT="Ruang Rapat"
DB_USERNAME_RUANG_RAPAT=sa
DB_PASSWORD_RUANG_RAPAT=
```

Siapkan tabel:

```bash
python scripts/create_ruang_rapat_table.py
```

## Konfigurasi API

Portal memanggil backend AgroPresence dengan akun yang memiliki izin `event:manage`.

File `portal/.env`:

```env
AGROPRESENCE_ENABLED=true
AGROPRESENCE_BASE_URL=http://127.0.0.1:8010/api/v1
AGROPRESENCE_USERNAME=admin
AGROPRESENCE_PASSWORD=
AGROPRESENCE_TIMEOUT=15
AGROPRESENCE_RETRY=1
AGROPRESENCE_TOKEN_CACHE_MINUTES=10
```

`AGROPRESENCE_BASE_URL` harus mengarah ke host backend `FaceRecognition_BE` yang sedang berjalan, termasuk prefix `/api/v1`. Pada lingkungan lokal saat ini nilainya `http://127.0.0.1:8010/api/v1`.

### Autentikasi

```http
POST /api/v1/auth/login
Content-Type: application/json

{
  "username": "admin",
  "password": "<password>"
}
```

Token akses ada di `data.tokens.access_token`. Kirim pada header:

```http
Authorization: Bearer <access_token>
```

### Salin pengajuan yang disetujui

```http
POST /api/v1/integrations/portal/ruang-rapat
Authorization: Bearer <access_token>
Content-Type: application/json
```

Body berisi kolom sumber:

- `RuangRapatPTPNVIIIId`
- `BagianId`
- `NamaBagian`
- `TanggalMulai`
- `TanggalSelesai`
- `JenisRuangRapat`
- `JumlahPeserta`
- `PermintaanSnack`
- `PermintaanMakan`
- `Verifikasi`
- `Catatan`
- `NamaKegiatan`
- `DihadiriOleh`
- `ReferensiNoSuratUndangan`
- `FasilitasRapat`
- `PermintaanSnackSore`
- `PermintaanMakanSiang`
- `PermintaanMakanMalam`
- `NamaPengaju`

Hanya status `Disetujui` yang diterima. Pengiriman ulang dengan ID yang sama memperbarui baris yang sudah ada.

### Hapus pengajuan yang dihapus dari Portal

Saat pengajuan dihapus dari menu Pengajuan, salinan di `[Ruang Rapat].[dbo].[RuangRapat]` ikut dihapus sehingga tidak lagi tampil di submenu Acara & Ruang Rapat.

```http
DELETE /api/v1/integrations/portal/ruang-rapat/{RuangRapatPTPNVIIIId}
Authorization: Bearer <access_token>
```

### Daftar untuk submenu Acara & Ruang Rapat

```http
GET /api/v1/ruang-rapat?bulan=12&tahun=2026&search=
Authorization: Bearer <access_token>
```

Izin yang dibutuhkan: `event:read`.

```http
GET /api/v1/ruang-rapat/{RuangRapatPTPNVIIIId}
Authorization: Bearer <access_token>
```

## Pengiriman ulang

Jika penyalinan gagal, status dicatat di `dbo.RuangRapatAgroSync` pada database portal.

```bash
php artisan ruangrapat:sync-agropresence
php artisan ruangrapat:sync-agropresence --id=<RuangRapatPTPNVIIIId>
php artisan ruangrapat:sync-agropresence --backfill --limit=500
php artisan ruangrapat:sync-agropresence --force --limit=5000
```

Scheduler menjalankan `--backfill` setiap lima menit jika `php artisan schedule:run` aktif.
