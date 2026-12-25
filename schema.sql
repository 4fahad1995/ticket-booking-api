CREATE TABLE users (
  id            SERIAL PRIMARY KEY,
  email         TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL
);

CREATE TABLE events (
  id           SERIAL PRIMARY KEY,
  organiser_id INT NOT NULL REFERENCES users(id),
  name         TEXT NOT NULL,
  starts_at    TIMESTAMPTZ NOT NULL,
  price_paise  INT NOT NULL CHECK (price_paise > 0)
);

CREATE TABLE bookings (
  id           SERIAL PRIMARY KEY,
  user_id      INT NOT NULL REFERENCES users(id),
  event_id     INT NOT NULL REFERENCES events(id),
  status       TEXT NOT NULL CHECK (status IN ('pending','paid','cancelled','expired')),
  amount_paise INT NOT NULL,
  expires_at   TIMESTAMPTZ NOT NULL,
  payment_key  TEXT UNIQUE,
  refunded_at  TIMESTAMPTZ
);

CREATE TABLE seats (
  id         SERIAL PRIMARY KEY,
  event_id   INT NOT NULL REFERENCES events(id),
  label      TEXT NOT NULL,
  booking_id INT REFERENCES bookings(id),
  UNIQUE (event_id, label)
);
