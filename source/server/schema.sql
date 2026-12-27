-- CSDL RoadGuard: sáu bảng như thiết kế ở Chương III của báo cáo.
CREATE TABLE IF NOT EXISTS devices (
  device_id   TEXT PRIMARY KEY,
  vehicle_type TEXT NOT NULL DEFAULT 'motorbike' CHECK (vehicle_type IN ('motorbike', 'car')),
  token_hash  TEXT,                       -- NULL: chưa được cấp quyền gửi ảnh
  online      BOOLEAN NOT NULL DEFAULT false,
  last_seen   TIMESTAMPTZ,
  lat         DOUBLE PRECISION,
  lon         DOUBLE PRECISION,
  speed_kmh   REAL,
  heading_deg REAL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- CSDL tạo trước khi hỗ trợ ô tô: các xe cũ đều là xe máy
ALTER TABLE devices ADD COLUMN IF NOT EXISTS
  vehicle_type TEXT NOT NULL DEFAULT 'motorbike' CHECK (vehicle_type IN ('motorbike', 'car'));

CREATE TABLE IF NOT EXISTS heartbeats (
  id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  device_id   TEXT NOT NULL REFERENCES devices(device_id),
  lat         DOUBLE PRECISION NOT NULL,
  lon         DOUBLE PRECISION NOT NULL,
  speed_kmh   REAL NOT NULL,
  heading_deg REAL NOT NULL,
  received_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS heartbeats_device_time ON heartbeats (device_id, received_at);

CREATE TABLE IF NOT EXISTS hazards (
  id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  type         TEXT NOT NULL,
  lat          DOUBLE PRECISION NOT NULL,
  lon          DOUBLE PRECISION NOT NULL,
  confidence   REAL NOT NULL,
  status       TEXT NOT NULL,             -- pending, suspect, confirmed, rejected, fixed, expired
  reviewed     BOOLEAN NOT NULL DEFAULT false,  -- quản trị viên đã xác nhận bằng tay
  report_count INTEGER NOT NULL DEFAULT 1,
  device_count INTEGER NOT NULL DEFAULT 1,
  pass_count   INTEGER NOT NULL DEFAULT 0,      -- số lượt đi qua mà không báo, tính từ báo cáo gần nhất
  car_pass_count INTEGER NOT NULL DEFAULT 0,    -- trong đó, số lượt ô tô đi qua ổ gà
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE hazards ADD COLUMN IF NOT EXISTS car_pass_count INTEGER NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS hazards_lat_lon ON hazards (lat, lon);

CREATE TABLE IF NOT EXISTS events (
  id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  device_id    TEXT NOT NULL REFERENCES devices(device_id),
  event_id     TEXT NOT NULL,
  hazard_id    BIGINT REFERENCES hazards(id),
  type         TEXT NOT NULL,
  confidence   REAL NOT NULL CHECK (confidence BETWEEN 0 AND 1),
  lat          DOUBLE PRECISION NOT NULL,
  lon          DOUBLE PRECISION NOT NULL,
  gps_ok       BOOLEAN NOT NULL DEFAULT true,
  speed_kmh    REAL,
  heading_deg  REAL,
  impact_time  TIMESTAMPTZ NOT NULL,
  image_confidence REAL,
  status       TEXT NOT NULL DEFAULT 'pending',
  received_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (device_id, event_id)
);
CREATE INDEX IF NOT EXISTS events_lat_lon ON events (lat, lon);
CREATE INDEX IF NOT EXISTS events_hazard ON events (hazard_id);

CREATE TABLE IF NOT EXISTS event_images (
  id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  event_pk    BIGINT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  path        TEXT NOT NULL,
  ai_result   TEXT NOT NULL DEFAULT 'waiting',  -- waiting, pothole, clear, error
  ai_confidence REAL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS event_images_event ON event_images (event_pk);

CREATE TABLE IF NOT EXISTS alerts (
  id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  device_id      TEXT NOT NULL REFERENCES devices(device_id),
  hazard_id      BIGINT NOT NULL REFERENCES hazards(id) ON DELETE CASCADE,
  distance_m     REAL NOT NULL,
  min_distance_m REAL NOT NULL,
  process_ms     REAL NOT NULL,           -- từ lúc máy chủ nhận nhịp tim đến lúc gửi cảnh báo
  sent_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  cleared_at     TIMESTAMPTZ              -- NULL: lượt tiếp cận còn đang diễn ra
);
CREATE UNIQUE INDEX IF NOT EXISTS alerts_open ON alerts (device_id, hazard_id) WHERE cleared_at IS NULL;
