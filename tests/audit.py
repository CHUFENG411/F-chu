"""健壮性审查：拿真实边界条件去打引擎，看哪里会塌。"""

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from datetime import datetime
from zoneinfo import ZoneInfo
from engine.ephemeris import SIGNS, compute

def hr(t): print(f"\n{'='*58}\n{t}\n{'='*58}")

# ---------- 1. 中国夏令时（1986-1991）----------
hr("1. 夏令时：1986-1991 年中国实行过 DST，处理错就差一小时")
for y, m, d, note in [(1990, 6, 15, "DST 期内"), (1990, 12, 15, "DST 期外"),
                      (1992, 6, 15, "DST 已废止"), (1988, 7, 1, "DST 期内")]:
    off = datetime(y, m, d, 14, 30, tzinfo=ZoneInfo("Asia/Shanghai")).utcoffset()
    h = off.total_seconds() / 3600
    print(f"  {y}-{m:02d}-{d:02d} 14:30 上海 → UTC+{h:g}  ({note})  "
          f"{'✓ DST 生效' if h == 9 else '✓ 标准时' if h == 8 else '✗ 异常'}")

c_dst = compute(year=1990, month=6, day=15, hour=14, minute=30, lat=31.2304, lon=121.4737)
print(f"\n  正确（含 DST）  上升 = {SIGNS[int(c_dst.asc//30)]} {c_dst.asc%30:.2f}°")
# 模拟「天真地按 UTC+8 算」会得到什么
c_naive = compute(year=1990, month=6, day=15, hour=13, minute=30, lat=31.2304, lon=121.4737)
print(f"  错误（忽略 DST）上升 = {SIGNS[int(c_naive.asc//30)]} {c_naive.asc%30:.2f}°")
print(f"  → 上升点相差 {abs(c_dst.asc - c_naive.asc):.2f}°，"
      f"{'跨了星座！' if SIGNS[int(c_dst.asc//30)] != SIGNS[int(c_naive.asc//30)] else '同星座但宫位全移'}")

# ---------- 2. 高纬度 Placidus ----------
hr("2. 高纬度：Placidus 宫位制在极圈附近数学上无定义")
for city, lat, lon in [("三亚", 18.25, 109.51), ("哈尔滨", 45.80, 126.53),
                       ("漠河", 53.47, 122.34), ("雷克雅未克", 64.15, -21.94),
                       ("朗伊尔城", 78.22, 15.65)]:
    try:
        c = compute(year=1990, month=6, day=15, hour=14, minute=30, lat=lat, lon=lon, tz="UTC")
        w = [ (c.houses[(i+1)%12] - c.houses[i]) % 360 for i in range(12) ]
        print(f"  {city:8} {lat:5.1f}°N  宫位跨度 {min(w):5.1f}°~{max(w):5.1f}°  "
              f"{'⚠ 极度畸变' if max(w) > 90 else '正常'}")
    except Exception as e:
        print(f"  {city:8} {lat:5.1f}°N  ✗ 抛异常: {type(e).__name__}: {e}")

# ---------- 3. 出生时间未知 ----------
hr("3. 出生时间未知：大量用户不知道确切出生时间")
base = dict(year=1990, month=6, day=15, lat=31.2304, lon=121.4737)
print("  同一天不同时辰，上升星座怎么变：")
prev = None
for h in range(0, 24, 3):
    c = compute(**base, hour=h, minute=0)
    s = SIGNS[int(c.asc // 30)]
    print(f"    {h:02d}:00 → 上升 {s}{'  ← 变了' if prev and s != prev else ''}")
    prev = s
c0 = compute(**base, hour=0, minute=0); c23 = compute(**base, hour=23, minute=59)
print(f"\n  太阳星座全天不变: {c0.get('太阳').sign} / {c23.get('太阳').sign}  ✓")
print(f"  月亮全天移动 {abs(c23.get('月亮').lon - c0.get('月亮').lon):.2f}°  "
      f"（可能跨星座 → 月亮也不可靠）")

# ---------- 4. 极端日期 ----------
hr("4. 极端日期：Moshier 星历的有效范围")
for y in (1800, 1900, 1950, 2000, 2026, 2100):
    try:
        c = compute(year=y, month=1, day=1, hour=12, minute=0, lat=31.23, lon=121.47)
        print(f"  {y}  ✓  太阳 {c.get('太阳').sign} {c.get('太阳').degree_in_sign:.1f}°")
    except Exception as e:
        print(f"  {y}  ✗ {type(e).__name__}: {e}")

# ---------- 5. 经纬度精度对上升的影响 ----------
hr("5. 城市定位精度：地理编码差一点，上升差多少")
ref = compute(year=1990, month=6, day=15, hour=14, minute=30, lat=31.2304, lon=121.4737)
for dlat, dlon, note in [(0.1, 0.1, "同城不同区 ~11km"),
                         (0.5, 0.5, "邻市 ~55km"),
                         (0, 1.0, "经度差1° ~93km")]:
    c = compute(year=1990, month=6, day=15, hour=14, minute=30,
                lat=31.2304 + dlat, lon=121.4737 + dlon)
    print(f"  {note:20} 上升偏移 {abs(c.asc - ref.asc):5.2f}°")
print("\n  对比：出生时间差 4 分钟 ≈ 上升偏移 1°")
c4 = compute(year=1990, month=6, day=15, hour=14, minute=34, lat=31.2304, lon=121.4737)
print(f"  实测 4 分钟 → {abs(c4.asc - ref.asc):.2f}°")
