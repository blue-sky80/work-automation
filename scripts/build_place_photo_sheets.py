#!/usr/bin/env python3
"""장소 사진을 미니앱용 접촉판(sheet)으로 묶는다 — 2026-12-16.

왜 묶나
  앱 안의 미니앱은 폴더 파일을 80개까지만 올린다. 지도·기존 사진이 이미 68개라
  가고시마 장소 사진 78장을 낱개로는 넣을 수 없다. 그래서 9칸(3×3)씩 한 장으로 묶어
  9장으로 줄이고, 팝업은 그 한 칸만 잘라 쓴다(홈페이지는 낱개 사진을 그대로 쓴다).

    python3 scripts/build_place_photo_sheets.py

읽는 것   assets/hub/img/places/kg/<id>.jpg   (build_photos 로 받아 둔 720px 사진)
쓰는 것   assets/hub/img/places/kg/sheets/kg-01.jpg …
          assets/hub/src/place_photo_sheets.json   {id: {sheet, col, row, cols, rows}}
"""
import json, os

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC_DIR = os.path.join(ROOT, "assets", "hub", "img", "places", "kg")
OUT_DIR = os.path.join(SRC_DIR, "sheets")
MAP_PATH = os.path.join(ROOT, "assets", "hub", "src", "place_photo_sheets.json")

COLS, ROWS = 3, 3
CW, CH = 600, 400          # 한 칸 3:2
PER = COLS * ROWS


def main():
    # 2026-12-21: 권역·테마 대표(폴백) 사진을 뺐으므로 실제 그 장소의 1:1 사진만 묶는다.
    photos = {k: v for k, v in json.load(open(os.path.join(ROOT, "assets", "hub", "src", "place_photos_jp.json"),
                                             encoding="utf-8")).items() if v.get("source") == "1:1"}
    # 미니앱 폴더는 파일을 80개까지만 올린다 — 접촉판 10장(9칸×10=최대 90칸)을 넘기면
    # 지도·아이콘까지 포함해 한도를 넘으므로, 이미 접촉판이 있는 장소만 다시 묶는다.
    MAX_SPOTS = 83
    old_map = {}
    if os.path.exists(MAP_PATH):
        old_map = json.load(open(MAP_PATH, encoding="utf-8"))
    if old_map:
        ids = [k for k in sorted(old_map, key=lambda k: (old_map[k]["sheet"], old_map[k]["row"], old_map[k]["col"]))
               if k in photos][:MAX_SPOTS]
    else:
        ids = sorted(photos)[:MAX_SPOTS]
    os.makedirs(OUT_DIR, exist_ok=True)
    for old in os.listdir(OUT_DIR):
        if old.startswith("kg-") and old.endswith(".jpg"):
            os.remove(os.path.join(OUT_DIR, old))
    mapping = {}
    for si in range(0, len(ids), PER):
        group = ids[si:si + PER]
        sheet = Image.new("RGB", (CW * COLS, CH * ROWS), "white")
        for i, pid in enumerate(group):
            p = os.path.join(SRC_DIR, photos[pid]["file"])
            im = Image.open(p).convert("RGB")
            w, h = im.size
            # 3:2 로 가운데를 남기고 자른 뒤 칸 크기로
            if w / h > CW / CH:
                nw = int(h * CW / CH)
                im = im.crop(((w - nw) // 2, 0, (w + nw) // 2, h))
            else:
                nh = int(w * CH / CW)
                top = max(0, (h - nh) // 3)
                im = im.crop((0, top, w, top + nh))
            r, c = divmod(i, COLS)
            sheet.paste(im.resize((CW, CH), Image.LANCZOS), (c * CW, r * CH))
            mapping[pid] = {"sheet": f"kg-{si // PER + 1:02d}.jpg", "col": c, "row": r,
                            "cols": COLS, "rows": ROWS}
        out = os.path.join(OUT_DIR, f"kg-{si // PER + 1:02d}.jpg")
        sheet.save(out, "JPEG", quality=72, optimize=True, progressive=True)
        print(f"{out}  {os.path.getsize(out) // 1024}KB  {len(group)}곳  {sheet.size}")
    json.dump(mapping, open(MAP_PATH, "w", encoding="utf-8"), ensure_ascii=False,
              indent=1, sort_keys=True)
    total = sum(os.path.getsize(os.path.join(OUT_DIR, f)) for f in os.listdir(OUT_DIR))
    print(f"sheets: {len(os.listdir(OUT_DIR))}장 · 합계 {total // 1024}KB · 표 {len(mapping)}곳")


if __name__ == "__main__":
    main()
