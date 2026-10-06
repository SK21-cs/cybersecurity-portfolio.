# Software and Databases — Multi-User Business Calculator

**Tools used:** Python 3 (Thonny) · MySQL (HeidiSQL) · bcrypt · Excel for reviewing log output · Word for the report

## Overview

A command-line calculator built for a business scenario, with authenticated user accounts and a full audit trail of every calculation. The brief was a calculator; the interesting problem was doing it safely — letting users type free-form expressions without opening the program to code execution, and storing credentials so a database breach wouldn't expose passwords.

Around 820 lines of Python, split into a database wrapper, a calculator engine, a user manager, an expression evaluator and a command-line interface.

## What I built

- **Calculator engine** — arithmetic, percentages and percentage change, powers, square roots, natural and base-10 logs, and trigonometry with a toggle between degrees and radians
- **Expression input** — users can type `5+sin30` or `sqrt16*2` directly instead of stepping through menus
- **User accounts** — login required before any calculation; the first run prompts for an account, and further accounts can only be created from inside an authenticated session
- **MySQL database** — a `users` table and a `calculation_logs` table linked by a foreign key, with a local file store as a fallback if the database is unreachable
- **Audit logging** — every calculation, error and account creation is written to a daily CSV and to the database, timestamped and attributed to the user
- **Design report** — full write-up of how and why it was built, with testing and proposed improvements

## Security design

This is where most of the work went:

- **Safe expression evaluation.** User input is parsed into a syntax tree and walked against a whitelist of permitted operations. `eval()` is never used, so input like `__import__('os').system(...)` is rejected rather than run.
- **Password storage.** bcrypt with a per-password salt on the database path; SHA-256 with a 16-byte random salt from `secrets` on the file fallback. Plain text is never stored.
- **Constant-time comparison.** Password checks use `hmac.compare_digest` rather than `==`, so response time doesn't leak information about how much of a guess was correct.
- **SQL injection prevention.** Every query uses parameterised placeholders — no string concatenation anywhere in the data layer.
- **Input validation.** Usernames containing `:` or newlines are rejected, since those are the field and record separators in the fallback store.
- **Safe file writes.** Credential writes go to a temporary file and are then atomically replaced, so a crash mid-write can't corrupt the store.
- **Audit integrity.** The foreign key uses `ON DELETE SET NULL`, so removing a user keeps their calculation history rather than deleting the evidence.
- **Credentials out of source.** Database connection details are read from environment variables.

**Known limitations.** Login attempts are limited per session but there's no lockout across sessions. The CSV logs aren't access-controlled on disk. Password policy is minimal. The file-based fallback is weaker than the bcrypt path and exists only for offline use — in production I'd require the database.

## Database schema

| Table | Columns |
| --- | --- |
| `users` | id, username (unique), password_hash |
| `calculation_logs` | id, user_id → users.id, expression, result, notes, created_at |

## Problems I hit

The database wasn't storing or linking user history correctly at first — logs weren't reliably tying back to the account that produced them. I rewrote the SQL layer rather than patching it, rebuilding the schema so `calculation_logs` has a proper foreign key relationship to `users`. That fixed the linking and made the audit trail trustworthy, which is the whole point of having one.

## What I learned

The expression evaluator taught me the most. The easy version is `eval(user_input)` — it works perfectly and is a remote code execution vulnerability. Writing a parser that only permits specific operations showed me that input validation means defining what *is* allowed, not trying to block what isn't, because a blacklist can always be worked around.

Rebuilding the database layer rather than patching it was the other lesson. The original was partly working, and it would have been quicker to keep fixing symptoms, but the relationship was wrong at the schema level and nothing above it could be relied on until that was right.

## Files

- `calculator.py` — the application
- `schema.sql` — database structure
- `Sahibpreet_Kang_Calculator_Design_Report.pdf` — build process, testing and proposed improvements

## Running it

Requires Python 3, MySQL, and the `bcrypt` and `mysql-connector-python` packages. Set `DB_HOST`, `DB_USER`, `DB_PASS` and `DB_NAME` as environment variables, load `schema.sql`, then run the script. On first run it prompts you to create an account.
