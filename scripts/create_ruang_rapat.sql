SET NOCOUNT ON;

IF OBJECT_ID(N'dbo.RuangRapat', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.RuangRapat (
        RuangRapatPTPNVIIIId UNIQUEIDENTIFIER NOT NULL,
        BagianId UNIQUEIDENTIFIER NULL,
        TanggalMulai DATETIME NOT NULL,
        TanggalSelesai DATETIME NOT NULL,
        JenisRuangRapat NVARCHAR(MAX) NULL,
        JumlahPeserta INT NOT NULL CONSTRAINT DF_RuangRapat_JumlahPeserta DEFAULT (0),
        PermintaanSnack BIT NOT NULL CONSTRAINT DF_RuangRapat_PermintaanSnack DEFAULT (0),
        PermintaanMakan BIT NOT NULL CONSTRAINT DF_RuangRapat_PermintaanMakan DEFAULT (0),
        Verifikasi NVARCHAR(MAX) NULL,
        Catatan NVARCHAR(MAX) NULL,
        NamaKegiatan NVARCHAR(MAX) NULL,
        DihadiriOleh NVARCHAR(MAX) NULL,
        ReferensiNoSuratUndangan NVARCHAR(MAX) NULL,
        FasilitasRapat NVARCHAR(MAX) NULL,
        PermintaanSnackSore BIT NULL,
        PermintaanMakanSiang BIT NULL,
        PermintaanMakanMalam BIT NULL,
        NamaPengaju NVARCHAR(255) NULL,
        NamaBagian NVARCHAR(255) NULL,
        IsActive BIT NOT NULL CONSTRAINT DF_RuangRapat_IsActive DEFAULT (1),
        SyncedAt DATETIME2(0) NOT NULL CONSTRAINT DF_RuangRapat_SyncedAt DEFAULT (SYSUTCDATETIME()),
        UpdatedAt DATETIME2(0) NOT NULL CONSTRAINT DF_RuangRapat_UpdatedAt DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT PK_RuangRapat PRIMARY KEY CLUSTERED (RuangRapatPTPNVIIIId)
    );
END;

IF COL_LENGTH(N'dbo.RuangRapat', N'NamaBagian') IS NULL
    ALTER TABLE dbo.RuangRapat ADD NamaBagian NVARCHAR(255) NULL;

IF COL_LENGTH(N'dbo.RuangRapat', N'IsActive') IS NULL
    ALTER TABLE dbo.RuangRapat ADD IsActive BIT NOT NULL CONSTRAINT DF_RuangRapat_IsActive DEFAULT (1);

IF COL_LENGTH(N'dbo.RuangRapat', N'SyncedAt') IS NULL
    ALTER TABLE dbo.RuangRapat ADD SyncedAt DATETIME2(0) NOT NULL CONSTRAINT DF_RuangRapat_SyncedAt DEFAULT (SYSUTCDATETIME());

IF COL_LENGTH(N'dbo.RuangRapat', N'UpdatedAt') IS NULL
    ALTER TABLE dbo.RuangRapat ADD UpdatedAt DATETIME2(0) NOT NULL CONSTRAINT DF_RuangRapat_UpdatedAt DEFAULT (SYSUTCDATETIME());

IF NOT EXISTS (
    SELECT 1
    FROM sys.indexes
    WHERE name = N'IX_RuangRapat_TanggalMulai'
      AND object_id = OBJECT_ID(N'dbo.RuangRapat')
)
BEGIN
    CREATE INDEX IX_RuangRapat_TanggalMulai
        ON dbo.RuangRapat (TanggalMulai)
        INCLUDE (IsActive);
END;

IF NOT EXISTS (
    SELECT 1
    FROM sys.indexes
    WHERE name = N'IX_RuangRapat_Verifikasi_IsActive'
      AND object_id = OBJECT_ID(N'dbo.RuangRapat')
)
BEGIN
    CREATE INDEX IX_RuangRapat_Verifikasi_IsActive
        ON dbo.RuangRapat (Verifikasi, IsActive);
END;
