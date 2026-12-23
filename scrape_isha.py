import json
import sys
import re
from datetime import datetime, timezone, timedelta
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

# 目標網址：中華民國工業安全衛生協會（ISHA）教育訓練課程總覽查詢
TARGET_URL = "https://isha.org.tw/Msite/tech/TTST.aspx"
OUTPUT_FILE = "latest_courses.json"

# 健康檢查門檻：預期至少要抓到幾筆課程，低於此數值視為網頁改版或異常
MIN_EXPECTED_COURSES = 5

# 台灣時區 (UTC+8)
TW_TZ = timezone(timedelta(hours=8))


def fetch_html(url: str) -> str:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
    }
    try:
        resp = requests.get(url, headers=headers, timeout=20)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text
    except requests.RequestException as e:
        print(f"[ERROR] 無法連線至目標網站 {url}：{e}", file=sys.stderr)
        sys.exit(1)


def parse_courses(html: str) -> list:
    soup = BeautifulSoup(html, "html.parser")
    courses = []
    seen_titles = set()

    # 示範解析策略：抓取頁面中帶有「報名此課程」或課程時數特徵的區塊與連結
    # 若 ISHA 日後調整 HTML 標籤結構，只需微調此段選擇器即可
    for link in soup.find_all("a", href=True):
        link_text = link.get_text(" ", strip=True)
        href = urljoin(TARGET_URL, link["href"])

        if "報名此課程" in link_text or "課程時數" in (link.parent.get_text(" ", strip=True) if link.parent else ""):
            container = link.find_parent(["li", "tr", "div"])
            if not container:
                continue

            raw_text = re.sub(r"\s+", " ", container.get_text(" ", strip=True))
            # 過濾掉過短或重複的區塊
            if len(raw_text) < 8 or "報名此課程" not in raw_text:
                continue

            # 嘗試擷取課程時數
            hours_match = re.search(r"課程時數[:：]?\s*([0-9.]+)\s*小時", raw_text)
            hours = hours_match.group(1) if hours_match else ""

            # 清理標題文字
            title = re.sub(r"課程時數.*$", "", raw_text)
            title = re.sub(r"報名此課程.*$", "", title).strip(" *•-")
            title = re.sub(r"#\S+", "", title).strip()

            if not title or title in seen_titles:
                continue

            seen_titles.add(title)
            courses.append({
                "source": "中華民國工業安全衛生協會 (ISHA)",
                "title": title,
                "hours": hours,
                "url": href,
            })

    return courses


def health_check(courses: list):
    """健康檢查：攔截 0 筆、筆數異常銳減、關鍵欄位空白"""
    if len(courses) == 0:
        print("[HEALTH CHECK FAILED] 抓到 0 筆課程！網站可能已改版、阻擋爬蟲或暫時維護中。", file=sys.stderr)
        sys.exit(1)

    if len(courses) < MIN_EXPECTED_COURSES:
        print(
            f"[HEALTH CHECK FAILED] 抓到筆數異常過少（{len(courses)} 筆，低於門檻 {MIN_EXPECTED_COURSES} 筆），"
            "請檢查網頁結構是否異動。",
            file=sys.stderr,
        )
        sys.exit(1)

    first = courses[0]
    if not first.get("title") or not first.get("url"):
        print(f"[HEALTH CHECK FAILED] 關鍵欄位缺漏：{first}", file=sys.stderr)
        sys.exit(1)

    print(f"[HEALTH CHECK PASSED] 成功通過檢查，共取得 {len(courses)} 筆課程。")


def main():
    print(f"開始抓取 ISHA 課程資料：{TARGET_URL}")
    html = fetch_html(TARGET_URL)
    courses = parse_courses(html)

    # 執行健康檢查（失敗會直接 exit(1)，不會覆蓋舊的 latest_courses.json）
    health_check(courses)

    now_tw = datetime.now(TW_TZ).strftime("%Y-%m-%d %H:%M:%S")
    payload = {
        "source_name": "中華民國工業安全衛生協會 (ISHA)",
        "source_url": TARGET_URL,
        "last_updated": now_tw,
        "total_count": len(courses),
        "courses": courses,
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"已成功寫入 {OUTPUT_FILE}（最後更新時間：{now_tw}）")


if __name__ == "__main__":
    main()
