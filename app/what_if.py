"""Replace an unavailable hem slot with one 6 pm opening, holding fitting capacity fixed."""

from .gateway import database, facts


def compare():
    db = database()
    try:

        def counts():
            return {
                tier: sum(
                    r["ready"]
                    for i in range(1, 1201, 400)
                    for r in facts(db, tier, range(i, i + 400))
                )
                for tier in ("public", "member")
            }

        base = counts()
        # Retain any already feasible hem. A fitting starting after 5:30 pm
        # cannot end in time to take this slot.
        db.execute("""UPDATE workshop SET hem_start=1080,hem_free=60
            WHERE hem_start<fit_start+30 OR hem_free<60 OR hem_start+60>1140""")
        return {"baseline": base, "extra_6pm_slot": counts()}
    finally:
        db.close()
