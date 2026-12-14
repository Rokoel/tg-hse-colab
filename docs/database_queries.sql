-- Example queries for a disposable database initialized by schema.sql.
-- All profiles below are fictional. The final ROLLBACK removes them.
PRAGMA foreign_keys = ON;
BEGIN;

-- Q1. Create three profiles.
INSERT INTO users (user_id, username, course, program, age, name, description)
VALUES (101, 'demo_anna', '3-ий курс', 'Data Science', 21, 'Anna', 'Demo'),
       (102, 'demo_ivan', '3-ий курс', 'Data Science', 22, 'Ivan', 'Demo'),
       (103, 'demo_maria', '2-ой курс', 'Mathematics', 20, 'Maria', 'Demo');

-- Q2. Read a profile.
SELECT user_id, name, program, course, age FROM users WHERE user_id = 101;

-- Q3. Edit a profile.
UPDATE users SET program = 'Applied Data Analysis' WHERE user_id = 101;

-- Q4. Select interests for a profile (catalog IDs are looked up by name).
INSERT INTO user_interests (user_id, interest_id)
SELECT 101, interest_id FROM interests WHERE name IN ('Кино', 'Спорт');

-- Additional synthetic selections for the analytical queries.
INSERT INTO user_interests (user_id, interest_id)
SELECT 102, interest_id FROM interests WHERE name IN ('Кино', 'Спорт');
INSERT INTO user_interests (user_id, interest_id)
SELECT 103, interest_id FROM interests WHERE name IN ('Кино', 'Театр');

-- Q5. Record a like.
INSERT INTO reactions (from_user_id, to_user_id, kind) VALUES (101, 102, 'like');
INSERT INTO reactions (from_user_id, to_user_id, kind) VALUES (102, 101, 'like');

-- Q6. Read the resulting mutual matches.
SELECT user1_id, user2_id, created_at FROM matches WHERE user1_id = 101 OR user2_id = 101;

-- Q7. Update verification status (moderator).
UPDATE users SET verification_status = 'verified' WHERE user_id = 102;

-- Q8. Remove one interest selection.
DELETE FROM user_interests WHERE user_id = 101
AND interest_id = (SELECT interest_id FROM interests WHERE name = 'Спорт');

-- Q9. Complex: rank unreacted-to, non-banned profiles by shared interests.
SELECT u.user_id, u.name, count(mine.interest_id) AS shared_interests
FROM profiles AS u
LEFT JOIN user_interests AS theirs ON theirs.user_id = u.user_id
LEFT JOIN user_interests AS mine
       ON mine.user_id = 101 AND mine.interest_id = theirs.interest_id
WHERE u.user_id <> 101 AND u.is_banned = 0
  AND NOT EXISTS (
      SELECT 1 FROM reactions AS r
      WHERE r.from_user_id = 101 AND r.to_user_id = u.user_id
  )
GROUP BY u.user_id, u.name
ORDER BY shared_interests DESC, u.user_id;

-- Q10. Complex: count active users interested in each activity.
SELECT i.name, count(u.user_id) AS active_users
FROM interests AS i
LEFT JOIN user_interests AS ui USING (interest_id)
LEFT JOIN profiles AS u ON u.user_id = ui.user_id AND u.is_banned = 0
GROUP BY i.interest_id, i.name
ORDER BY active_users DESC, i.name;

-- Q11. Complex: count received likes and mutual matches (including banned profiles).
WITH incoming AS (
    SELECT to_user_id AS user_id, count(*) AS received_likes
    FROM reactions WHERE kind = 'like' GROUP BY to_user_id
), pairs AS (
    SELECT user1_id AS user_id FROM matches
    UNION ALL
    SELECT user2_id AS user_id FROM matches
), matched AS (
    SELECT user_id, count(*) AS mutual_matches FROM pairs GROUP BY user_id
)
SELECT u.user_id, u.name,
       coalesce(i.received_likes, 0) AS received_likes,
       coalesce(m.mutual_matches, 0) AS mutual_matches
FROM users AS u
LEFT JOIN incoming AS i USING (user_id)
LEFT JOIN matched AS m USING (user_id)
ORDER BY mutual_matches DESC, received_likes DESC, u.user_id;

-- Q12. Delete a profile and cascade to its interests/reactions.
DELETE FROM users WHERE user_id = 102;

-- Q13. Read incoming likes with no reaction in the reverse direction.
INSERT INTO reactions (from_user_id, to_user_id, kind) VALUES (103, 101, 'like');
SELECT u.user_id, u.name
FROM profiles AS u JOIN reactions AS r ON r.from_user_id = u.user_id
WHERE r.to_user_id = 101 AND r.kind = 'like' AND u.is_banned = 0
  AND NOT EXISTS (SELECT 1 FROM bans WHERE user_id = r.to_user_id)
  AND NOT EXISTS (
      SELECT 1 FROM reactions AS reply
      WHERE reply.from_user_id = 101 AND reply.to_user_id = u.user_id
  );

-- Q14. Record a dislike in response.
INSERT INTO reactions (from_user_id, to_user_id, kind) VALUES (101, 103, 'dislike');

-- Q15. Attempt a conflicting like; the first reaction wins.
INSERT INTO reactions (from_user_id, to_user_id, kind) VALUES (101, 103, 'like')
ON CONFLICT(from_user_id, to_user_id) DO NOTHING;
SELECT kind FROM reactions WHERE from_user_id = 101 AND to_user_id = 103;

-- Q16. Ban a profile; moderation survives profile deletion.
INSERT INTO bans (user_id) VALUES (103);
DELETE FROM users WHERE user_id = 103;
SELECT user_id FROM bans WHERE user_id = 103;

ROLLBACK;
