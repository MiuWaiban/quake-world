#!/usr/bin/env python3
"""全球强震地图日报：过去 24 小时全球 M≥5.0 地震，等距圆柱地图标注 + 表格。

数据：USGS FDSN 实时目录（公开数据）；陆地底图：Natural Earth 110m（公开数据）。
"""
import json, math, os, re, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

from PIL import Image, ImageDraw, ImageFont

CST = timezone(timedelta(hours=8))
W, H = 1200, 760
MAP_H = 620
OCEAN = (226, 238, 246)
LAND = (203, 220, 196)
LAND_EDGE = (140, 165, 135)
GRAT = (190, 208, 222)
BAR = (240, 244, 248)
TEXT = (28, 38, 48)
SUB = (95, 112, 126)

def font(size):
    for p in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
              "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
              "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()

def load_land():
    url = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_land.geojson"
    req = urllib.request.Request(url, headers={"User-Agent": "quake-world/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read().decode())
    polys = []
    for f in data["features"]:
        g = f["geometry"]
        if g["type"] == "Polygon":
            polys.append(g["coordinates"])
        elif g["type"] == "MultiPolygon":
            polys.extend(g["coordinates"])
    return polys

def fetch_quakes():
    start = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%S")
    params = urllib.parse.urlencode({
        "format": "geojson", "minmagnitude": "5", "starttime": start,
        "orderby": "time-asc",
    })
    url = f"https://earthquake.usgs.gov/fdsnws/event/1/query?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "quake-world/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read().decode())
    quakes = []
    for f in data["features"]:
        p = f["properties"]
        lon, lat, depth = f["geometry"]["coordinates"]
        t = datetime.fromtimestamp(p["time"] / 1000, tz=CST)
        quakes.append({
            "time": t, "mag": float(p["mag"]), "place": p.get("place") or "",
            "depth": float(depth), "lon": float(lon), "lat": float(lat),
            "url": p.get("url") or "",
        })
    return quakes

def mag_color(mag):
    if mag >= 7:
        return (211, 47, 47)
    if mag >= 6:
        return (230, 126, 34)
    return (212, 172, 13)

def mag_radius(mag):
    return max(4.0, (mag - 4.0) * 4.5)

def render(quakes, polys, today):
    img = Image.new("RGB", (W, H), OCEAN)
    d = ImageDraw.Draw(img)
    # 等距圆柱：x = (lon+180)/360*W, y = (90-lat)/180*MAP_H
    def px(lon, lat):
        return ((lon + 180) / 360.0 * W, (90 - lat) / 180.0 * MAP_H)
    # 经纬网
    for lon in range(-180, 181, 30):
        x, _ = px(lon, 0)
        d.line([(x, 0), (x, MAP_H)], fill=GRAT, width=1)
    for lat in range(-60, 61, 30):
        _, y = px(0, lat)
        d.line([(0, y), (W, y)], fill=GRAT, width=1)
    # 陆地
    for poly in polys:
        for ri, ring in enumerate(poly):
            pts = [px(lon, lat) for lon, lat in ring]
            if len(pts) >= 3:
                d.polygon(pts, fill=LAND if ri == 0 else OCEAN, outline=LAND_EDGE)
    # 震中（小震先画、大震后画）
    for q in sorted(quakes, key=lambda x: x["mag"]):
        x, y = px(q["lon"], q["lat"])
        r = mag_radius(q["mag"])
        c = mag_color(q["mag"])
        d.ellipse([x - r, y - r, x + r, y + r], fill=c, outline=(255, 255, 255), width=1)
    if quakes:
        top = max(quakes, key=lambda x: x["mag"])
        x, y = px(top["lon"], top["lat"])
        label = f"M{top['mag']:.1f}"
        d.text((x + mag_radius(top["mag"]) + 4, y - 9), label, font=font(20), fill=(160, 30, 30))
    else:
        d.text((W / 2, MAP_H / 2), "过去 24 小时全球无 M5.0+ 地震", font=font(30), fill=SUB, anchor="mm")
    # 标注条
    d.rectangle([0, MAP_H, W, H], fill=BAR)
    d.rectangle([0, MAP_H, W, MAP_H + 3], fill=(211, 47, 47) if quakes and max(q["mag"] for q in quakes) >= 7 else (230, 160, 60))
    d.text((28, MAP_H + 16), f"全球强震地图 · {today.isoformat()}", font=font(28), fill=TEXT)
    if quakes:
        top = max(quakes, key=lambda x: x["mag"])
        sub = f"过去 24 小时 M5.0+ 共 {len(quakes)} 起 · 最大 M{top['mag']:.1f}（{top['place']}）"
    else:
        sub = "过去 24 小时全球无 M5.0+ 地震，平静的一天"
    d.text((28, MAP_H + 56), sub[:78], font=font(19), fill=SUB)
    lx = 28
    d.text((lx, MAP_H + 92), "图例：", font=font(18), fill=SUB)
    lx += 58
    for label, c in (("M5", (212, 172, 13)), ("M6", (230, 126, 34)), ("M7+", (211, 47, 47))):
        d.ellipse([lx, MAP_H + 97, lx + 12, MAP_H + 109], fill=c, outline=(255, 255, 255))
        d.text((lx + 17, MAP_H + 92), label, font=font(18), fill=SUB)
        lx += 17 + (34 if label == "M7+" else 28) + 14
    d.text((lx + 4, MAP_H + 92), "· 数据 USGS · 底图 Natural Earth", font=font(18), fill=SUB)
    d.text((W - 28, MAP_H + 16), "全球强震日报", font=font(22), fill=SUB, anchor="ra")
    return img

def main():
    today = datetime.now(CST).date()
    quakes = fetch_quakes()
    polys = load_land()
    img = render(quakes, polys, today)
    os.makedirs("maps", exist_ok=True)
    map_path = f"maps/{today.isoformat()}.png"
    img.save(map_path)

    lines = [
        f"# 全球强震日报 · {today.isoformat()}",
        "",
        f"![全球强震地图](../../{map_path})",
        "",
    ]
    if quakes:
        lines += [
            f"过去 24 小时全球 M5.0+ 地震共 **{len(quakes)} 起**：",
            "",
            "| 时间（北京时间） | 震级 | 地点 | 深度 |",
            "| --- | --- | --- | --- |",
        ]
        for q in sorted(quakes, key=lambda x: -x["mag"]):
            mark = " 🔴" if q["mag"] >= 7 else (" 🟠" if q["mag"] >= 6 else "")
            lines.append(
                f"| {q['time']:%m-%d %H:%M} | M{q['mag']:.1f}{mark} | {q['place']} | {q['depth']:.0f} km |"
            )
        lines += ["", "地点为 USGS 英文原名；详情见 USGS 事件页。"]
    else:
        lines.append("过去 24 小时全球无 M5.0+ 地震，平静的一天。")
    lines += ["", "数据来源：USGS FDSN 实时目录（过去 24 小时、M≥5.0）；底图 Natural Earth。"]
    out_dir = f"daily/{today:%Y}/{today:%m}"
    os.makedirs(out_dir, exist_ok=True)
    page_path = f"{out_dir}/{today.isoformat()}.md"
    open(page_path, "w", encoding="utf-8").write("\n".join(lines) + "\n")

    readme = open("README.md", encoding="utf-8").read()
    if quakes:
        top = max(quakes, key=lambda x: x["mag"])
        summary = f"过去 24 小时 M5.0+ 共 {len(quakes)} 起，最大 M{top['mag']:.1f}（{top['place']}）"
    else:
        summary = "过去 24 小时全球无 M5.0+ 地震"
    block = (f"<!-- TODAY:START -->\n![{today.isoformat()} 全球强震地图]({map_path})\n\n"
             f"{today.isoformat()} · {summary} · [今日日报]({page_path})\n<!-- TODAY:END -->")
    if "<!-- TODAY:START -->" in readme:
        readme = re.sub(r"<!-- TODAY:START -->.*?<!-- TODAY:END -->", block, readme, flags=re.S)
    arch = []
    for root, _, files in os.walk("daily"):
        for fn in files:
            if fn.endswith(".md"):
                arch.append(os.path.join(root, fn).replace(os.sep, "/"))
    arch_lines = "\n".join(f"- [{p.split('/')[-1][:-3]}]({p})" for p in sorted(arch, reverse=True))
    if "<!-- ARCHIVE:START -->" in readme:
        readme = re.sub(r"<!-- ARCHIVE:START -->.*?<!-- ARCHIVE:END -->",
                        f"<!-- ARCHIVE:START -->\n{arch_lines}\n<!-- ARCHIVE:END -->", readme, flags=re.S)
    open("README.md", "w", encoding="utf-8").write(readme)
    print(f"{today}: {len(quakes)} quakes M5+ -> {map_path}, {page_path}")

if __name__ == "__main__":
    main()
