"""One fictional shopping day. Times are store-local minutes. Prices are all-in cents."""

import random
import sqlite3
from dataclasses import dataclass
from functools import cache

from .location import DEFAULT_MILES, DEFAULT_ZIP, nearby_stores

GRAPH = "evening-1"
RULE = "ready-1"


@dataclass(frozen=True)
class Look:
    code: str
    fit: str
    fabric: str
    skus: tuple[str, str, str]
    hem: bool = True


# Editorial order is the generic party ranking. Edges are retailer judgments.
LOOKS = (
    Look("A", "slim", "blend", ("T1-34x32", "S1-M", "BT1-16")),
    Look("B", "relaxed", "wool", ("T2-34x32", "S2-M", "BT2-16")),
    Look("C", "relaxed", "wool", ("T3-34x32", "S3-M", "BT3-16")),
    Look("D", "slim", "wool", ("T4-34x32", "S3-M", "BT3-16")),
    Look("E", "relaxed", "linen", ("T5-34x32", "S4-M", "BT3-16")),
)
PAIRS = {"burgundy": "ACDE", "tan": "BD", "black": "ABDE"}


@cache
def baseline_features():
    """Pin the original catalog-order experiment to the archived 80% release."""
    from .personalized import archive, validate

    return validate(archive(1, "online"), 1)


def fabric_matches(look, fabric, values, profile):
    if fabric == "natural":
        return bool(values[profile, look.code][0])
    return fabric in ("any", look.fabric)


def discover(jacket, fit, fabric, mode="personal"):
    for look in LOOKS:
        if mode != "generic":
            if look.fit != fit:
                continue
            if not fabric_matches(look, fabric, baseline_features(), "guest"):
                continue
        if mode == "personal" and look.code not in PAIRS.get(jacket, ""):
            continue
        return look
    return None


@dataclass(frozen=True)
class Session:
    subject: str
    jacket: str | None = None
    benefit: bool = False
    confirmed_sizes: str | None = None


GUEST = Session("public")
MEMBER = Session("example", "burgundy", True, "34x30/M/16")

EXACT = "trouser_qty > 0 AND shirt_qty > 0 AND bow_tie_qty > 0"
FIT = """fit_start >= arrival AND fit_free >= 30"""
TIME = f"""({FIT}) AND hem_start >= fit_start + 30 AND hem_free >= 60 AND hem_start + 60 <= deadline"""
READY = f"""({EXACT}) AND ({TIME}) AND apparel_cents + fee_cents <= cap_cents"""


def database():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
    CREATE TABLE holds(token TEXT PRIMARY KEY,store_id INTEGER UNIQUE NOT NULL,
      deadline REAL NOT NULL, trousers TEXT,shirt TEXT,accessory TEXT,fit_start INTEGER,hem_start INTEGER);
    CREATE TABLE stock(store_id INTEGER,sku TEXT,qty INTEGER,PRIMARY KEY(store_id,sku));
    CREATE TABLE price(store_id INTEGER,sku TEXT,cents INTEGER,PRIMARY KEY(store_id,sku));
    CREATE TABLE workshop(store_id INTEGER PRIMARY KEY,fit_start INTEGER,fit_free INTEGER,
    hem_start INTEGER,hem_free INTEGER,public_fee INTEGER);
    """)
    rng = random.Random(471)
    for i in range(1, 1201):
        # 0 = absent, 1 = other size only, 2 = requested size.
        levels = [rng.choices([0, 1, 2], [6, 16, 78])[0] for _ in range(3)]
        fit = rng.choice([945, 960, 990, 1020, 1050])
        free = rng.choice([0, 30, 30, 45, 60])
        hem = rng.choice([1020, 1050, 1080, 1095, 1110])
        capacity = rng.choice([0, 60, 60, 90, 90])
        fee = rng.choice([3500, 4500, 5500, 6500])
        if i <= 3:
            levels = [2, 1 if i == 1 else 2, 2]
            fit, free, hem, capacity, fee = [
                (960, 30, 1020, 60, 3500),
                (1050, 30, 1095, 60, 3500),
                (990, 30, 1050, 60, 5500),
            ][i - 1]
        for sku, other, level, price in zip(
            LOOKS[2].skus, ("T3-36x32", "S3-L", "BT3-17"), levels, (14500, 8900, 6500)
        ):
            db.executemany(
                "INSERT INTO stock VALUES (?,?,?)",
                [(i, sku, int(level == 2)), (i, other, int(level >= 1))],
            )
            db.execute("INSERT INTO price VALUES (?,?,?)", (i, sku, price))
        db.execute(
            "INSERT INTO workshop VALUES (?,?,?,?,?,?)",
            (i, fit, free, hem, capacity, fee),
        )
    db.commit()
    return db


def facts(db, tier, stores, cap=35000, arrival=960, deadline=1140, look=LOOKS[2]):
    if tier not in ("public", "member"):
        raise ValueError(tier)
    ids = tuple(stores)
    if not ids:
        return []
    query = f"""WITH rows_in AS (
       SELECT w.store_id, t.qty trouser_qty,s.qty shirt_qty,b.qty bow_tie_qty,
       (t.qty+ot.qty>0 AND s.qty+os.qty>0 AND b.qty+ob.qty>0) styles_present,
       w.fit_start,CASE WHEN h.token IS NULL THEN w.fit_free ELSE 0 END fit_free,
       w.hem_start,CASE WHEN h.token IS NULL THEN w.hem_free ELSE 0 END hem_free,
       pt.cents+ps.cents+pb.cents apparel_cents,
       CASE WHEN ?='member' THEN 0 ELSE w.public_fee END fee_cents,
       ? arrival, ? deadline, ? cap_cents
       FROM workshop w
       LEFT JOIN holds h ON h.store_id=w.store_id
       JOIN stock t ON t.store_id=w.store_id AND t.sku=?
       JOIN stock s ON s.store_id=w.store_id AND s.sku=?
       JOIN stock b ON b.store_id=w.store_id AND b.sku=?
       JOIN stock ot ON ot.store_id=w.store_id AND ot.sku=?
       JOIN stock os ON os.store_id=w.store_id AND os.sku=?
       JOIN stock ob ON ob.store_id=w.store_id AND ob.sku=?
       JOIN price pt ON pt.store_id=w.store_id AND pt.sku=t.sku
       JOIN price ps ON ps.store_id=w.store_id AND ps.sku=s.sku
       JOIN price pb ON pb.store_id=w.store_id AND pb.sku=b.sku
       WHERE w.store_id IN ({",".join("?" for _ in ids)})
    ) SELECT *, ({EXACT}) exact_set, ({TIME}) time_ok, ({READY}) ready
      FROM rows_in ORDER BY store_id"""
    return [
        dict(r)
        for r in db.execute(
            query,
            (
                tier,
                arrival,
                deadline,
                cap,
                *look.skus,
                look.skus[0].split("-")[0] + "-36x32",
                look.skus[1].split("-")[0] + "-L",
                look.skus[2].split("-")[0] + "-17",
                *ids,
            ),
        )
    ]


def quote(
    db,
    session,
    *,
    jacket=None,
    fit="relaxed",
    fabric="natural",
    sizes=None,
    cap=35000,
    arrival=960,
    deadline=1140,
    zip_code=DEFAULT_ZIP,
    radius_miles=DEFAULT_MILES,
    features=None,
    profile=None,
):
    jacket = session.jacket if jacket is None else jacket
    sizes = session.confirmed_sizes if sizes is None else sizes
    if not jacket or sizes is None:
        return {"status": "ask_jacket_and_sizes"}
    if sizes != "34x30/M/16":
        return {"status": "verify_sizes"}
    stores = nearby_stores(zip_code, radius_miles)
    if not stores:
        return {"status": "no_nearby_stores"}
    revision = None
    if features is None:
        looks = [discover(jacket, fit, fabric)]
        if looks[0] is None:
            return {"status": "no_style_match"}
        if looks[0] != LOOKS[2]:
            return {"status": "verify_store_range", "look": looks[0].code}
    else:
        from .personalized import ranked

        state = features.read(profile)
        if state is None:
            return {"status": "verify_policy"}
        revision, values = state
        looks = ranked(values, profile, jacket, fit, fabric)
        if not looks:
            return {"status": "no_style_match"}
    tier = "member" if session.benefit else "public"
    for look in looks:
        if look.code not in ("C", "E") or not look.hem:
            continue
        rows = facts(db, tier, stores, cap, arrival, deadline, look)
        if len(rows) != len(stores):
            return {"status": "verify_store_data"}
        candidates = [row for row in rows if row["ready"]]
        if candidates:
            break
    else:
        if all(item.code not in ("C", "E") for item in looks):
            return {"status": "verify_store_range", "look": looks[0].code}
        return {"status": "no_complete_offer"}
    r = min(
        candidates,
        key=lambda r: (
            r["hem_start"],
            r["apparel_cents"] + r["fee_cents"],
            r["store_id"],
        ),
    )
    return {
        "status": "quoted",
        "look": look.code,
        **({"feature_revision": revision} if revision is not None else {}),
        "store": r["store_id"],
        "items": list(look.skus),
        "target_inseam": 30,
        "fitting": r["fit_start"],
        "hem": r["hem_start"],
        "ready": r["hem_start"] + 60,
        "fee_cents": r["fee_cents"],
        "total_cents": r["apparel_cents"] + r["fee_cents"],
        "graph": GRAPH,
        "rule": RULE,
        "condition": "standard hem subject to fitting",
    }


def release_expired(db, now):
    """Restore the reserved units and minutes atomically before the next request."""
    expired = db.execute("SELECT * FROM holds WHERE deadline<=?", (now,)).fetchall()
    if not expired:
        return []
    with db:
        for row in expired:
            store = row["store_id"]
            for sku in (row["trousers"], row["shirt"], row["accessory"]):
                if (
                    db.execute(
                        "UPDATE stock SET qty=qty+1 WHERE store_id=? AND sku=?",
                        (store, sku),
                    ).rowcount
                    != 1
                ):
                    raise sqlite3.IntegrityError("missing stock row")
            # Do not give time back to a replacement appointment.
            db.execute(
                """UPDATE workshop SET
                fit_free=fit_free+CASE WHEN fit_start=? THEN 30 ELSE 0 END,
                hem_free=hem_free+CASE WHEN hem_start=? THEN 60 ELSE 0 END
                WHERE store_id=?""",
                (row["fit_start"], row["hem_start"], store),
            )
            db.execute("DELETE FROM holds WHERE token=?", (row["token"],))
    return [r["token"] for r in expired]


def claim_resources(db, current):
    """Debit all items and both slots in the caller's transaction."""
    if not db.in_transaction:
        raise RuntimeError("Resource changes require a transaction")
    store = current["store"]
    for sku in current["items"]:
        if (
            db.execute(
                "UPDATE stock SET qty=qty-1 WHERE store_id=? AND sku=? AND qty>0",
                (store, sku),
            ).rowcount
            != 1
        ):
            raise sqlite3.IntegrityError("stock changed")
    if (
        db.execute(
            "UPDATE workshop SET fit_free=fit_free-30,hem_free=hem_free-60 WHERE store_id=? AND fit_free>=30 AND hem_free>=60",
            (store,),
        ).rowcount
        != 1
    ):
        raise sqlite3.IntegrityError("slots changed")


def reserve(db, session, prior, *, token, hold_deadline, **params):
    db.execute("BEGIN IMMEDIATE")
    try:
        current = quote(db, session, **params)
        if current != prior or current["status"] != "quoted":
            db.rollback()
            return {"status": "recheck"}
        store = current["store"]
        claim_resources(db, current)
        db.execute(
            "INSERT INTO holds VALUES(?,?,?,?,?,?,?,?)",
            (
                token,
                store,
                hold_deadline,
                *current["items"],
                current["fitting"],
                current["hem"],
            ),
        )
        db.commit()
        return {
            "status": "held",
            "store": store,
            "items": current["items"],
            "condition": current["condition"],
        }
    except Exception:
        db.rollback()
        raise
