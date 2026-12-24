import random, sqlite3
from datetime import date, timedelta

# ---------- 1. 造一份观察记录：1000 家老店，每月新开 9～15 家，老店里有 80 家后来关了 ----------
random.seed(7)
db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE seen (store_id INTEGER, seen_on TEXT)")

START, END = date(2026, 1, 12), date(2026, 11, 30)      # 开始采集、最后一次采集
stores = []                                             # (第一次能看到的日期, 关店日期)
for _ in range(1000):                                   # 老店：采集头 45 天里陆续被收录
    stores.append((START + timedelta(random.randint(0, 45)), None))
for m in range(1, 12):                                  # 每月新开
    for _ in range(random.randint(9, 15)):
        stores.append((date(2026, m, random.randint(1, 28)), None))
for i in random.sample(range(1000), 80):                # 老店里有 80 家后来关了
    stores[i] = (stores[i][0], date(2026, random.randint(3, 10), random.randint(1, 28)))

for sid, (first, closed) in enumerate(stores):
    day = max(first, START)
    while day <= min(closed or END, END):               # 在营期间大约每 9～15 天看到一次
        db.execute("INSERT INTO seen VALUES (?, ?)", (sid, day.isoformat()))
        day += timedelta(random.randint(9, 15))

# ---------- 2. 每家店压成一行：第一次、最后一次看到的月份 ----------
db.execute("""
CREATE TABLE store AS
SELECT store_id,
       substr(MIN(seen_on), 1, 7) AS first_month,
       strftime('%Y-%m', MAX(seen_on), 'start of month', '+1 month') AS gone_month
FROM seen GROUP BY store_id
""")

# ---------- 3. 月度台账 ----------
LAST = "2026-11"                                        # 最后一个完整月
months = [f"2026-{m:02d}" for m in range(1, 12)]
one = lambda sql, *a: db.execute(sql, a).fetchone()[0]

def ledger(countable_from):
    """countable_from 之前的月份只算存量，不算开店、关店。"""
    active = one("SELECT COUNT(*) FROM store WHERE first_month < ? AND gone_month >= ?",
                 countable_from, countable_from)
    rows = []
    for m in (x for x in months if x >= countable_from):
        opened = one("SELECT COUNT(*) FROM store WHERE first_month = ?", m)
        closed = one("SELECT COUNT(*) FROM store WHERE gone_month = ? AND gone_month <= ?", m, LAST)
        rows.append((m, active, opened, closed, active + opened - closed))
        active += opened - closed
    return rows

def show(title, rows):
    print(title)
    print("月份      期初  开店  关店  期末")
    for m, begin, opened, closed, end in rows:
        print(f"{m} {begin:6} {opened:5} {closed:5} {end:5}")
    print("合计开店", sum(r[2] for r in rows), " 合计关店", sum(r[3] for r in rows), "\n")

show("直接统计", ledger("2026-01"))
show("去掉收录头两个月", ledger("2026-03"))

# ---------- 4. 独立复算期末在营，和台账对账 ----------
for m, _, _, _, end in ledger("2026-03"):
    again = one("SELECT COUNT(*) FROM store WHERE first_month <= ? AND gone_month > ?", m, m)
    assert again == end, (m, again, end)
print("逐月对账通过")
