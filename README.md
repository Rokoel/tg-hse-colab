# Telegram Student Networking Bot

A Telegram bot for helping university students meet people with similar interests.

The bot was deployed for real users and at one point had **more than 100 registered users**. It supports profile creation, interest-based discovery, likes and matches, optional student verification, reports and moderation.

Built with **Python, aiogram 3 and SQLite**.

## Screenshots

| Profile editing and likes | Event and activity interests |
| --- | --- |
| <img src="docs/media/tg-hse-colab1.png" alt="Telegram bot profile editing and likes" width="320"> | <img src="docs/media/tg-hse-colab2.png" alt="Telegram bot event and activity interest selection" width="320"> |

## Features

- Multi-step registration using aiogram FSM
- User profiles with name, age, study program, course, description and optional photo
- Event and activity interests
- Profile editing
- Browse and rank potential matches
- Likes, dislikes and mutual matches
- Notifications when another user likes or matches with you
- A separate view for people who already liked you
- Optional student verification through an admin group
- User reports and admin bans
- Automatic cleanup of verification photos after review

### Matching

Profiles are ranked using a simple compatibility score based on:

1. verification status,
2. shared event interests,
3. similarity of study programs,
4. age difference.

Users who have already been liked or disliked are excluded from future search results.

## Project structure

```text
tg-hse-colab/
├── main.py
├── config.py
├── database.py
├── keyboards.py
├── states.py
├── strings.py
├── utils.py
├── handlers/
│   ├── user_handlers.py
│   ├── profile_handlers.py
│   ├── verification_handlers.py
│   ├── matching_handlers.py
│   └── admin_handlers.py
├── .env.example
├── requirements.txt
└── README.md
```

Runtime data is deliberately excluded from Git. The SQLite database, uploaded profile photos, student-ID photos, environment variables and privacy-policy PDF stay local.

## Setup

Requires Python 3.9+ and a Telegram bot token.

Clone the repository and install dependencies:

```bash
git clone https://github.com/Rokoel/tg-hse-colab.git
cd tg-hse-colab
pip install -r requirements.txt
```

Create a local `.env` file from the example:

```bash
cp .env.example .env
```

Set:

```env
BOT_TOKEN=your_bot_token_here
ADMIN_CHAT_ID=your_admin_group_chat_id
```

The admin chat is used for verification requests and moderation actions.

The bot also expects a local `privacy_policy.pdf` in the project root. It is intentionally ignored by Git.

Run the bot with:

```bash
python main.py
```

The SQLite database and upload directories are created locally as needed.

## Database

The database schema is defined in [schema.sql](schema.sql). It uses five tables and two views:

- `users` - profiles and verification status
- `bans` - moderation records kept independently of profile deletion
- `profiles` - profile data with derived ban state
- `interests` - the catalog of available interests
- `user_interests` - interest selections with a composite primary key
- `reactions` - one directed like or dislike per user pair
- `matches` - a view of reciprocal likes, with each pair shown once

The database adapter in `database.py` returns the same profile dictionaries to the Telegram handlers. It enables foreign-key enforcement for every connection, uses transactions for interest replacement and matching, and keeps the ranking algorithm in Python.

**Existing databases:** the normalized schema is intended for fresh installations. The app refuses to start against unversioned or unsupported database schemas rather than overwrite it. To keep an old database as an archive, rename it manually or set `DB_PATH` to a new database file in your local environment.

Run the database tests without connecting to Telegram:

```bash
python -m unittest discover -s tests -v
```

[Example SQL](docs/database_queries.sql) demonstrates CRUD and analytical queries on synthetic data in a disposable database.

## Administration and privacy

Verification is optional. A user can submit a student-ID photo, which is forwarded to the configured admin group for approval or rejection. The stored reference is removed after the review.

Admins can approve or deny verification requests and ban users. Reported profiles are also handled through the admin workflow.

Secrets and runtime user data are excluded through `.gitignore`, including:

- `.env`
- SQLite databases
- `photos/`
- `student_ids/`
- `privacy_policy.pdf`

## Tech stack

- Python
- aiogram 3
- SQLite
- python-dotenv

User-facing text is kept separately in `strings.py`, while Telegram handlers are split by responsibility under `handlers/`.
