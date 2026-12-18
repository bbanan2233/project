-- LibApp 1.0. Даты хранятся в ISO 8601 без времени суток.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS readers (
    reader_id TEXT NOT NULL PRIMARY KEY CHECK (length(trim(reader_id)) > 0),
    fio TEXT NOT NULL,
    group_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS books (
    book_code TEXT NOT NULL PRIMARY KEY CHECK (length(trim(book_code)) > 0),
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    year INTEGER NOT NULL,
    udk TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS loans (
    loan_id INTEGER PRIMARY KEY,
    reader_id TEXT NOT NULL REFERENCES readers(reader_id),
    book_code TEXT NOT NULL REFERENCES books(book_code),
    issue_date TEXT NOT NULL CHECK (date(issue_date, '+0 days') IS issue_date),
    due_date TEXT NOT NULL CHECK (date(due_date, '+0 days') IS due_date),
    return_date TEXT,
    CHECK (julianday(due_date) - julianday(issue_date) BETWEEN 1 AND 90),
    CHECK (return_date IS NULL OR
           (date(return_date, '+0 days') IS return_date AND return_date >= issue_date))
);

CREATE UNIQUE INDEX IF NOT EXISTS one_open_loan
    ON loans(book_code) WHERE return_date IS NULL;

CREATE INDEX IF NOT EXISTS by_open_due_date
    ON loans(due_date) WHERE return_date IS NULL;

-- Даже прямое повторное изменение уже заполненной даты возврата запрещено.
CREATE TRIGGER IF NOT EXISTS keep_return_date
BEFORE UPDATE OF return_date ON loans
WHEN OLD.return_date IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'Дата возврата уже сохранена');
END;
