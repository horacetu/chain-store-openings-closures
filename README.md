# 连锁品牌每月开店、关店数据怎么算：从门店观察记录到月度台账

想监测一个连锁品牌每个月开了多少店、关了多少店，最直接的想法是：每月拉一份门店列表，这个月减上个月。

真做起来，数字经常离谱。下面这份模拟数据里，品牌实际每月新开十来家，直接统计却得到 11 个月开店 1123 家。问题不在 SQL 写错，而在于有些“第一次出现”根本不是开店。

这个仓库用 Python 标准库加 SQLite，把门店观察记录算成一份能对上账的月度开关店台账。不用装任何依赖：

```bash
python3 churn.py
```

| 直接统计 | 按本文的口径 |
| --- | --- |
| 1 月到 11 月开店 1123 家、关店 80 家，看上去在疯狂扩张 | 3 月到 11 月开店 101 家、关店 80 家，基本持平 |

如果只想要现成的品牌开关店数据，直接看[第八节](#八数据从哪里来)。

## 一、先定义清楚什么叫开店、关店

我们拿不到品牌的内部开关店记录，能拿到的只有观察：某天看到某家店还在营业。所以两个定义都要从观察出发：

- **开店**：第一次看到这家店的月份。
- **关店**：最后一次看到之后，满一个自然月都没有再看到，就记在那个月。

关店为什么要等满一个月？门店数据不是每天刷新的，一家店十来天没更新很正常。看不到就判关店，会把大量正常门店误判成关店，下个月又冒出来变成“新开”，两头都错。

这样算出来的是“首次观察到”和“确认消失”的日期，和品牌公告的开业日期会有几天到几周的差别。给别人用的时候，这一点要写明。

## 二、造一份观察记录

1000 家老店，采集开始后的 45 天里陆续被收录；之后每月新开 9 到 15 家；老店里有 80 家后来关了。

```python
import random, sqlite3
from datetime import date, timedelta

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
```

真实数据也可以整理成同样的两列：门店 ID 和观察日期。

## 三、每家店压成一行，再按月汇总

```python
db.execute("""
CREATE TABLE store AS
SELECT store_id,
       substr(MIN(seen_on), 1, 7) AS first_month,
       strftime('%Y-%m', MAX(seen_on), 'start of month', '+1 month') AS gone_month
FROM seen GROUP BY store_id
""")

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
```

`gone_month` 是最后一次看到的下一个月。11 月还看得到的门店，`gone_month` 是 12 月，超过了最后一个完整月，不算关店。

## 四、坑一：刚收录时的老店被当成新开店

从 1 月开始直接统计：

```text
月份      期初  开店  关店  期末
2026-01      0   470     0   470
2026-02    470   552     0  1022
2026-03   1022    11     2  1031
2026-04   1031    13     9  1035
……
合计开店 1123  合计关店 80
```

1 月和 2 月的 1022 家几乎都是老店，只是刚好在这两个月第一次被看到。按这个结果写结论，会说这个品牌今年疯狂扩张。

把头两个月只当存量，从 3 月开始算：

```text
月份      期初  开店  关店  期末
2026-03   1022    11     2  1031
2026-04   1031    13     9  1035
2026-05   1035    11    11  1035
2026-06   1035    10     7  1038
2026-07   1038    10    14  1034
2026-08   1034    10    13  1031
2026-09   1031    11    11  1031
2026-10   1031    13     8  1036
2026-11   1036    12     5  1043
合计开店 101  合计关店 80
```

结论完全变了：品牌基本持平，3 月到 11 月净增二十来家。

为什么是两个月而不是一个月？采集很少正好从 1 号开始，第一轮也往往要跨月才能跑完。具体去掉几个月，看开店数从哪个月起回到正常水平，每个新收录的品牌都要单独看。

如果使用者一定要查更早的月份，可以返回，但要带上提示，别让他把存量当成扩张。

## 五、坑二：最近一个月的关店数天然偏低

假设今天是 12 月 10 日，把 12 月也算进去，12 月的关店数一定很小，因为还没满一个自然月，没人能被确认关店。放到趋势图上，就像关店突然止住了。

所以只统计完整月份，也就是代码里的 `LAST`。当月的数据可以单独展示，不要和前面的月份连成一条线。

## 六、坑三：搬迁、改名和重复记录

同一家店换了 ID，会同时多出一次关店和一次开店，净增不变，开店数和关店数却都虚高。合并前先做一轮匹配：

1. 同品牌、直线距离 50 米以内，并且门牌号或楼层一致，视为同一家。
2. 距离近但地址对不上的，看时间：旧店消失和新店出现前后不超过一个月，标成“疑似搬迁”，人工抽查。
3. 商场里不能只看距离。同一个商场里可能真有两家同品牌的店，楼层不同就是两家。

阈值要用自己的数据校准。挑一两个熟悉的城市，人工核对几十对再定。

## 七、上线前加一道对账

台账是逐月累加的，错一处，后面全错。用另一种算法独立复算每个月末的在营数，两边必须相等：

```python
for m, _, _, _, end in ledger("2026-03"):
    again = one("SELECT COUNT(*) FROM store WHERE first_month <= ? AND gone_month > ?", m, m)
    assert again == end, (m, again, end)
print("逐月对账通过")
```

写这个检查时有一点容易漏：去掉头两个月之后，第一行的期初不再是 0。如果检查代码默认从 0 开始累加，正确的数据反而会被拦下来。应该让台账自己带上期初在营数和起算月份，检查时从期初开始对。

再加一条异常提醒：某个月的开店或关店超过月初门店数的 15%，先停下来核实。可能是真的在加速，也可能是集中补录或清理了一批数据。

## 八、数据从哪里来

算法不难，难的是持续、完整的观察记录。常见的来源有三种：

- **自己采集**：适合盯一两个品牌、几个城市。要坚持每月做，中断一个月，那个月的关店就判断不了。采集前先看清楚数据来源的使用条款。
- **品牌公开信息**：上市公司的财报和公告里有门店总数，很权威，但一般按季度或半年披露，也不细到城市和门店。
- **门店监测数据服务**：按月提供品牌的开关店和门店明细。选的时候先问三件事：开店、关店怎么判定，收录头几个月的存量有没有剔除，能不能给到具体门店。

[店店通](https://gotoshop-ai.com/data-pinpai.html)属于第三种，用的就是上面这套口径。店店通是线下门店与连锁品牌数据平台，累计收录 7,000 万+ 全行业 POI 数据、3 万+ 连锁品牌和 1.3 万+ 商场，可以查一个品牌有多少家店、每月开了多少家、关了多少家、分布在哪些城市。

其中 50 多个餐饮连锁品牌可以在命令行里直接查，不注册能先查 5 次：

```bash
npx diandiantong-brand compare 瑞幸咖啡,库迪咖啡
```

```text
2025-11 至 2026-10

品牌      期初在营   开店  关店  净增  净增率  期末在营
瑞幸咖啡     29504  10879  1446  9433  +32.0%     38937
库迪咖啡     16138   3451  2771   680   +4.2%     16818
```

这是 2026 年 12 月 23 日的查询结果。口径说明在 [npm 包 diandiantong-brand](https://www.npmjs.com/package/diandiantong-brand)；要按城市、区县查餐饮、零售、汽修、五金建材的门店名单，用 [diandiantong-poi](https://www.npmjs.com/package/diandiantong-poi)。

## 小结

1. 开店看第一次观察，关店等满一个自然月再确认。
2. 新收录品牌的头几个月只算存量。
3. 只用完整月份，当月单独看。
4. 先合并搬迁和重复，再数开关店。
5. 用另一种算法逐月对账，检查从期初开始，不要默认从 0 开始。

## 许可

代码以 MIT 许可发布。示例里的观察记录是程序生成的模拟数据，不是真实品牌。
