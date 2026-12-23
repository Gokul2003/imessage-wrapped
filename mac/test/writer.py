"""Behaves like the Messages app at its busiest: adds a message every few milliseconds, and folds chat.db-wal into chat.db
every second. The rows are reactions, which never count, so the right answers stay the same while every byte moves."""
import sqlite3, sys, time
c = sqlite3.connect(sys.argv[1]); c.execute('PRAGMA wal_autocheckpoint=0')
date = c.execute('SELECT MAX(date) FROM message').fetchone()[0]
n, tidy = 0, time.time()
while True:
    n += 1
    c.execute("INSERT INTO message (guid, date, text, item_type, associated_message_type, is_from_me, service) VALUES (?, ?, ?, 0, 2000, 1, 'iMessage')", (f'busy-{n}', date + n, 'x' * 3000))
    c.execute('INSERT INTO chat_message_join (chat_id, message_id) VALUES (1, last_insert_rowid())')
    c.commit()
    if time.time() - tidy > 1:
        c.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchall(); tidy = time.time()
    time.sleep(.03)
