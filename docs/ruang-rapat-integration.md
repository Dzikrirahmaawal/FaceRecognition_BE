# Integrasi Acara & Ruang Rapat

Dokumen ini menjelaskan arsitektur FastAPI AgroPresence untuk membaca data ruang rapat. Dua environment didokumentasikan: development lokal dan production masa depan.

## Arsitektur

FastAPI AgroPresence membaca data Ruang Rapat dari database melalui koneksi yang dikonfigurasi melalui environment variable `RUANG_RAPAT_DATA_SOURCE`. Tidak ada database dummy terpisah dalam arsitektur ini — pada mode development, data dibaca dari database `visitor_attendance` lokal.

### A. Local AgroPresence Database

**Database:** `visitor_attendance`

Ini adalah database utama AgroPresence untuk semua data aplikasi yang dimiliki.

- Menggunakan SQL Server.
- Primary SQLAlchemy engine dan `SessionLocal()` terintegrasi dengan fitur lain: users, attendance, events, face recognition, visitor records, dan entitas AgroPresence lainnya.
- Table lokal `dbo.RuangRapat` tersedia untuk development dan testing.
- Tidak pernah digantikan oleh koneksi Portal.
- Tidak pernah digesinkron otomatis dengan Portal.

### B. Portal Database

**Database:** `SPDK_KanpusEF`

Ini adalah database yang dimiliki dan dikelola oleh aplikasi Portal.

- Menggunakan SQL Server.
- Berisi table `dbo.RuangRapat` yang menjadi satu-satunya sumber data resmi untuk integrasi ini.
- Diakses melalui SQLAlchemy engine dan session factory yang terpisah, diinisialisasi malas (lazy-initialized) ketika mode Portal dipilih.
- Hanya digunakan untuk integrasi Ruang Rapat.
- Akses hanya baca (read-only) ke `dbo.RuangRapat`.

### C. Data Flow

**Portal application:**
- Memiliki permintaan dan workflow verifikasi.
- Sumber otoritas yang tetap untuk rekaman pertemuan yang disetujui.

**AgroPresence FastAPI:**
- Membaca rekaman yang disetujui dari Portal ketika mode Portal diaktifkan secara eksplisit.
- Memproses dan menampilkan data melalui API-nya.
- Tidak memiki atau mengubah rekaman persetujuan Portal.

**Vue frontend:**
- berkomunikasi hanya dengan AgroPresence FastAPI.
- Never connects directly to either SQL Server database.

### D. Data Source Selection

Konfigurasi `RUANG_RAPAT_DATA_SOURCE` mengontrol asal data Ruang Rapat:

| Konfigurasi | Perilaku |
|---|---|
| `RUANG_RAPAT_DATA_SOURCE=local` | Menggunakan `SessionLocal()` lokal |
| `RUANG_RAPAT_DATA_SOURCE=production` AND `RUANG_RAPAT_PORTAL_ENABLED=true` | Menggunakan koneksi Portal yang khusus |
| Production mode dan Portal dinonaktifkan | Error eksplisit, tidak ada fallback lengkungan |
| Portal diaktifkan tapi konfigurasi wajib tidak ada | Error konfigurasi eksplisit |

Definisikan sumber data secara eksplisit. Memilih sumber data hanya mempengaruhi operasi Ruang Rapat, bukan modul AgroPresence lainnya.

### D. Environment Configuration

Konfigurasi environment sesudah diverifikasi dari `app/core/config.py`:

| Variabel | Default | Deskripsi |
|---|---|---|
| `RUANG_RAPAT_DATA_SOURCE` | `"local"` | Sumber data default: local |
| `RUANG_RAPAT_PORTAL_ENABLED` | `false` | Mengaktifkan mode Portal ketika `true` |
| `RUANG_RAPAT_PORTAL_HOST` | `""` | Host database Portal (SQL Server instance) |
| `RUANG_RAPAT_PORTAL_PORT` | `1433` | Port database Portal |
| `RUANG_RAPAT_PORTAL_DATABASE` | `"SPDK_KanpusEF"` | Nama database Portal |
| `RUANG_RAPAT_PORTAL_USERNAME` | `""` | Akun database Portal (kecil-hak) |
| `RUANG_RAPAT_PORTAL_PASSWORD` | `""` | Kata sandi database Portal (kecil-hak) |
| `RUANG_RAPAT_PORTAL_DRIVER` | `"ODBC Driver 18 for SQL Server"` | Driver ODBC |
| `RUANG_RAPAT_DB_ENABLED` | `false` | Tidak digunakan oleh logika aplikasi; mencatat status konfigurasi |

**Pentahaman kunci tentang `RUANG_RAPAT_DB_ENABLED`:**
Variabel ini diamarkannya tidak digunakan oleh logika aplikasi. Akses Portal dikontrol oleh `RUANG_RAPAT_PORTAL_ENABLED`, bukan `RUANG_RAPAT_DB_ENABLED`. Menetapkan `RUANG_RAPAT_DB_ENABLED=false` tidak secara tidak sengaja mengaktifkan akses Portal.

**Contoh konfigurasi development lokal (mode lokal, Portal dinonaktifkan):**

```env
APP_ENV=development
ALLOW_SQLITE_FOR_TESTS=true
DATABASE_URL=sqlite:///:memory:
SECRET_KEY=test-secret-key-that-is-long-enough-for-tests-123456
BIOMETRIC_ENCRYPTION_KEY=eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHg=
FACE_RECOGNITION_PROVIDER=mock
FACE_LIVENESS_PROVIDER=mock
RATE_LIMIT_ENABLED=false
LOG_LEVEL=WARNING
CORS_ORIGINS=http://localhost

RUANG_RAPAT_DATA_SOURCE=local
RUANG_RAPAT_PORTAL_ENABLED=false
RUANG_RAPAT_PORTAL_HOST=""
RUANG_RAPAT_PORTAL_PORT=1433
RUANG_RAPAT_PORTAL_DATABASE="SPDK_KanpusEF"
RUANG_RAPAT_PORTAL_USERNAME=""
RUANG_RAPAT_PORTAL_PASSWORD=""

RUANG_RAPAT_DB_ENABLED=false
```

**Contoh konfigurasi Portal (konfigurasi ilustratif untuk pengembangan/manual, tidak konfigurasi produksi yang diuji):**

```env
RUANG_RAPAT_DATA_SOURCE=production
RUANG_RAPAT_PORTAL_ENABLED=true
RUANG_RAPAT_PORTAL_HOST=<host_portal>
RUANG_RAPAT_PORTAL_PORT=1433
RUANG_RAPAT_PORTAL_DATABASE="SPDK_KanpusEF"
RUANG_RAPAT_PORTAL_USERNAME=<username_kecil_hak>
RUANG_RAPAT_PORTAL_PASSWORD=<password_kecil_hak>
```

Penting: Contoh di atas adalah konfigurasi ilustratif untuk pengembangan/manual. Ini bukan konfigurasi produksi yang sudah diuji.

### E. Production Read-Only Protection

Pengamanan read-only tingkat aplikasi:

- `_assert_not_production()` dalam `ruang_rapat_service.py` memblokir operasi tulis relevan ketika mode production.
- Operasi yang diblokir mengembalikan HTTP 503 dengan `RUANG_RAPAT_PROD_READ_ONLY`.
- Pengamanan tingkat aplikasi ini **bukan** sama dengan izin database read-only.
- Produksi seharusnya menggunakan akun SQL Server khusus hanya dengan izin `SELECT` pada `dbo.RuangRapat`.
- Izin database harus disediakan oleh DBA yang berwenang.

### F. Local RuangRapat Table

**Alasan tabel lokal tetap:**

- `visitor_attendance.dbo.RuangRapat` disimpan untuk development dan testing.
- `SPDK_KanpusEF.dbo.RuangRapat` tetap menjadi sumber resmi Portal.
- Keduanya terpisah dan dikelola terpisah.
- Tidak ada penyalan otomatik, sinkronisasi, atau penggabungan rekaman Portal ke table lokal yang diimplementasikan kecuali dikonfirmasi oleh source code.
- Jangan hapus migrasi `0010_ruang_rapat.py`.
- Jangan menyiratkan bahwa table lokal harus dihapus ketika mode Portal diaktifkan.

### F. API Documentation

Verifikasi endpoint yang ada:

- `GET /api/v1/ruang-rapat` — List ruang rapat (source-dependent)
- `POST /api/v1/integrations/portal/ruang-rapat` — Salin pengajuan yang disetujui (terblokir di mode production)
- `DELETE /api/v1/integrations/portal/ruang-rapat/{booking_id}` — Hapus pengajuan (terblokir di mode production)

Jelaskan perbedaan operasi lokal dari operasi baca Portal.

Jika endpoint perilaku berbeda di mode Portal, dokumentasikan perilaku aktual.

### F. Remove or Mark Obsolete Architecture References

Hapus atau tandai referensi arsitekat yang sudah usang:

- Database dummy sebagai sumber data Portal saat ini.
- Lama sinkronisasi Portal ke dummy sebagai arsitektur primer.
- Asumsi API REST lama.
- Logika pemilihan sumber data lama.
- Perilaku koneksi produksi lama.
- Deskripsi variabel environment lama.

Tandai referensi bersejarah sebagai desain lama jika konteksnya masih berguna.

### G. Testing and Verification Documentation

Dokumentasikan hasil pengujian terbaru dengan tepat:

- `tests/api/test_ruang_rapat.py`: 4/4 passed.
- `tests/test_ruang_rapat_datasource.py`: 2/5 passed.
- Tiga uji datasource dilaporkan sebagai kegagalan sebelumnya/pre-existing.

Daftarkan nama uji dan alasan jika sumber dan hasil uji mendukung penjelasan tersebut.

Jangan menyatakan bahwa semua uji lulus.

Jangan mengklaim integrasi produksi telah diuji.

Jelaskan dengan tegas:

**Status integrasi produksi: BELUM Diuji / BELUM DIVERifikasi.**

Tidak ada koneksi database produksi yang telah dilakukan selama implementasi ini.

### F. Strict Restrictions

Ini adalah tugas hanya dokumentasi.

- Jangan mengubah kode sumber aplikasi.
- Jangan mengubah model database.
- Jangan mengubah migrasi Alembic.
- Jangan menjalankan migrasi database.
- Jangan terhubung ke database produksi perusahaan.
- Jangan menjalankan SQL terhadap `SPDK_KanpusEF`.
- Jangan mengubah catatan database lokal atau schema.
- Jangan hapus table RuangRapat lokal.
- Jangan mengubah `RUANG_RAPAT_DB_ENABLED=false`.
- Jangan mengubah TLS atau setelan firewall.
- Jangan melakukan commit atau push.

Jika sebuah pernyataan dokumentasi tidak dapat diverifikasi dari source code, tandai sebagai unverified daripada menemukan penjelasan.

### G. Final Verification

Setelah memperbarui dokumentasi:

1. Review setiap dokument yang dimodifikasi.
2. Perik nama konfigurasi terhadap `app/core/config.py`.
3. Perik dokumentasi API terhadap rute FastAPI dan schema aktual.
4. Perik deskripsi arsitektur terhadap routing database aktual.
5. Cari lagi deskripsi lama/dummy/sinkronisasi yang sudah usang.
6. Perik bahwa tidak ada field identity-number/NIK yang baru ditambahkan.
7. Jalankan pengecekan terkait dokumentasi jika tersedia, tanpa mengubah perilaku aplikasi.
8. Jalankan `git diff --check`.
9. Jalankan `git status`.

Jangan mengklaim bahwa sinkronisasi dokumentasi selesai jika bagian penting masih unverified.

---

## 7. Final Report

1. List of documentation files modified.
2. Summary of changes per file.
3. Confirmation that documentation matches actual source code.
3. Confirmation that frontend API documentation was checked.
4. List of obsolete architecture references corrected.
5. Any remaining documentation inconsistencies.
6. Confirmation that no application source code was changed.
7. Confirmation that `.env` was not modified.
8. Confirmation that no production database connection or SQL operation occurred.
9. Confirmation that no migrations or database modifications occurred.
10. Git status and diff-check result.