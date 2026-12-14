PRAGMA foreign_keys = ON;
BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    course TEXT NOT NULL CHECK (course IN
        ('1-ый курс', '2-ой курс', '3-ий курс', '4-ый курс', '5-ый курс',
         'Магистратура', 'Аспирантура')),
    program TEXT NOT NULL,
    age INTEGER NOT NULL CHECK (typeof(age) = 'integer' AND age BETWEEN 16 AND 100),
    name TEXT NOT NULL,
    description TEXT NOT NULL CHECK (length(description) <= 500),
    photo_id TEXT,
    verification_status TEXT NOT NULL DEFAULT 'not_verified'
        CHECK (verification_status IN ('not_verified', 'pending', 'verified', 'denied')),
    student_id_photo TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- A moderation record survives deletion of the associated profile.
CREATE TABLE IF NOT EXISTS bans (
    user_id INTEGER PRIMARY KEY,
    banned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TRIGGER IF NOT EXISTS reject_banned_registration
BEFORE INSERT ON users
WHEN EXISTS (SELECT 1 FROM bans WHERE user_id = NEW.user_id)
BEGIN
    SELECT RAISE(ABORT, 'Banned Telegram account');
END;

CREATE TRIGGER IF NOT EXISTS reject_banned_identity_change
BEFORE UPDATE OF user_id ON users
WHEN NEW.user_id <> OLD.user_id
 AND EXISTS (SELECT 1 FROM bans WHERE user_id = NEW.user_id)
BEGIN
    SELECT RAISE(ABORT, 'Banned Telegram account');
END;

CREATE VIEW IF NOT EXISTS profiles AS
SELECT u.*, EXISTS (SELECT 1 FROM bans AS b WHERE b.user_id = u.user_id) AS is_banned
FROM users AS u;

CREATE TABLE IF NOT EXISTS interests (
    interest_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

INSERT INTO interests (name) VALUES
    ('Кино'), ('Музей'), ('Театр'), ('Концерт'), ('Выставка'),
    ('Кафе/Рестораны'), ('Активный отдых'), ('Спорт'), ('Коворкинг'),
    ('Создание проектов'), ('Компьютерные игры'), ('Настольные игры')
ON CONFLICT(name) DO NOTHING;

CREATE TABLE IF NOT EXISTS user_interests (
    user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    interest_id INTEGER NOT NULL REFERENCES interests(interest_id) ON DELETE RESTRICT,
    PRIMARY KEY (user_id, interest_id)
);

CREATE TABLE IF NOT EXISTS reactions (
    from_user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    to_user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('like', 'dislike')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (from_user_id, to_user_id),
    CHECK (from_user_id <> to_user_id)
);

CREATE INDEX IF NOT EXISTS user_interests_by_interest
    ON user_interests (interest_id, user_id);
CREATE INDEX IF NOT EXISTS reactions_incoming
    ON reactions (to_user_id, kind, created_at);

CREATE VIEW IF NOT EXISTS matches AS
SELECT a.from_user_id AS user1_id, a.to_user_id AS user2_id,
       max(a.created_at, b.created_at) AS created_at
FROM reactions AS a
JOIN reactions AS b ON b.from_user_id = a.to_user_id
                   AND b.to_user_id = a.from_user_id
WHERE a.kind = 'like' AND b.kind = 'like'
  AND a.from_user_id < a.to_user_id;

PRAGMA user_version = 1;
COMMIT;
