"""Manual / cron recalculation from the command line:  python -m app.recalc"""
from .db import connect, init_db
from .service import recalculate_all

if __name__ == "__main__":
    conn = connect()
    init_db(conn)
    print(f"Recalculated {recalculate_all(conn)} members.")
