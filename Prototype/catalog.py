"""С2. Справочники и поиск по инвентарному коду, названию, автору, году и УДК."""


def books(db, query):
    sql = """
        SELECT b.*, NOT EXISTS (
            SELECT 1 FROM loans l
            WHERE l.book_code = b.book_code AND l.return_date IS NULL
        ) AS available
        FROM books b
        WHERE :q = '' OR instr(fold(b.title), :q) OR instr(fold(b.book_code), :q)
          OR instr(fold(b.author), :q) OR instr(fold(b.year), :q) OR instr(fold(b.udk), :q)
        ORDER BY b.book_code
    """
    return [{**row, "available": bool(row["available"])} for row in db.execute(sql, {"q": query.casefold()})]


def readers(db, query):
    sql = """
        SELECT * FROM readers
        WHERE :q = '' OR instr(fold(reader_id), :q) OR instr(fold(fio), :q)
          OR instr(fold(group_name), :q)
        ORDER BY reader_id
    """
    return [dict(row) for row in db.execute(sql, {"q": query.casefold()})]
