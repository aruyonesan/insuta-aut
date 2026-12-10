import os
import re
import json
import time
import random
import textwrap
import subprocess
import requests
from PIL import Image, ImageDraw, ImageFont

# ==========================================
# ★ カスタマイズ設定エリア
# ==========================================
THEME_BG = (18, 22, 33)       # 背景色（ダークネイビー）
THEME_ACCENT = (255, 195, 40) # 枠線・バッジの色（ゴールド）
THEME_BTN = (255, 85, 85)     # 下部ボタンの色（コーラルレッド）
TONE_STYLE = "親友に本音でおすすめするような親しみやすいタメ口と丁寧語のミックス"
VIDEO_SECONDS = 8             # リール動画の長さ（秒）
# ==========================================

OPENROUTER_API_KEY = os.environ["OPENROUTER_API_KEY"]
IG_ACCESS_TOKEN = os.environ["IG_ACCESS_TOKEN"]
IG_USER_ID = os.environ["IG_USER_ID"]
GITHUB_TOKEN = os.environ["GITHUB_TOKEN"]
GITHUB_REPOSITORY = os.environ["GITHUB_REPOSITORY"]

def load_products():
    if os.path.exists("products.json"):
        try:
            with open("products.json", "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list) and len(data) > 0:
                    return data
        except Exception:
            pass
    return [{
        "name": "今SNSで話題の最新時短ガジェット（AIにおまかせ選定）",
        "features": "毎日の家事やデスクワークのストレスが激減する便利アイテム",
        "cta": "気になった人はプロフィールのリンクからチェックしてね👇"
    }]

def generate_post_content(product):
    url = "https://" + "openrouter.ai" + "/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }
    prompt = f"""
    Instagramのリール動画でバズりやすい商品紹介投稿を作成してください。
    紹介する商品：{product['name']}
    商品の特徴：{product['features']}
    誘導文：{product['cta']}
    文章のトーン：{TONE_STYLE}

    必ず以下のJSON形式のみを出力してください。挨拶や説明は一切書かないでください。
    {{
      "badge": "上部に載せる短いラベル（10文字以内）",
      "headline": "画面中央に大きく載せるキャッチコピー（18文字以内）",
      "subtext": "画面に載せる具体的なメリット解説（55文字以内）",
      "caption": "Instagramの投稿キャプション（1行目に強いフック、箇条書きメリット3つ、最後に誘導文『{product['cta']}』、ハッシュタグ10個を含む）"
    }}
    """
    data = {
        "model": "openrouter/free",
        "messages": [{"role": "user", "content": prompt}]
    }

    for attempt in range(3):
        try:
            res = requests.post(url, headers=headers, json=data, timeout=60)
            res.raise_for_status()
            content = res.json()["choices"][0]["message"]["content"]
            match = re.search(r'\{.*\}', content, re.DOTALL)
            if match:
                return json.loads(match.group(0))
        except Exception as e:
            print(f"リトライ中 ({attempt + 1}/3):", e)
            time.sleep(3)

    return {
        "badge": "買って大正解！",
        "headline": "毎日が劇的に変わる神アイテム",
        "subtext": product["features"][:50],
        "caption": f"これ使ったらもう手放せない…！\n\n✅ {product['features']}\n\n{product['cta']}\n\n#便利グッズ #時短アイテム #ガジェット #買ってよかった #暮らしを整える"
    }

def create_vertical_reel_video(badge, headline, subtext, video_filename="reel.mp4"):
    width, height = 1080, 1920
    img = Image.new("RGB", (width, height), color=THEME_BG)
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle([50, 220, width - 50, height - 280], radius=35, outline=THEME_ACCENT, width=6)

    font_path = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
    if not os.path.exists(font_path):
        font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

    badge_font = ImageFont.truetype(font_path, 42)
    title_font = ImageFont.truetype(font_path, 82)
    sub_font = ImageFont.truetype(font_path, 46)
    cta_font = ImageFont.truetype(font_path, 38)

    draw.rounded_rectangle([260, 310, 820, 400], radius=45, fill=THEME_ACCENT)
    draw.text((540, 355), badge, fill=THEME_BG, font=badge_font, anchor="mm")

    wrapped_title = textwrap.fill(headline, width=9)
    draw.multiline_text((540, 720), wrapped_title, fill=(255, 255, 255), font=title_font, anchor="mm", align="center", spacing=28)

    draw.rounded_rectangle([100, 1020, 980, 1320], radius=25, fill=(32, 38, 54))
    wrapped_sub = textwrap.fill(subtext, width=18)
    draw.multiline_text((540, 1170), wrapped_sub, fill=(220, 230, 245), font=sub_font, anchor="mm", align="center", spacing=18)

    draw.rounded_rectangle([140, 1430, 940, 1530], radius=50, fill=THEME_BTN)
    draw.text((540, 1480), "詳細はプロフィールのリンクから👇", fill=(255, 255, 255), font=cta_font, anchor="mm")

    base_img = "base_frame.jpg"
    img.save(base_img, "JPEG", quality=95)

    total_frames = VIDEO_SECONDS * 30
    cmd = [
        "ffmpeg", "-y",
        "-loop", "1",
        "-i", base_img,
        "-vf", f"zoompan=z='min(zoom+0.0012,1.12)':d={total_frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920",
        "-c:v", "libx264",
        "-t", str(VIDEO_SECONDS),
        "-pix_fmt", "yuv420p",
        "-r", "30",
        video_filename
    ]
    subprocess.run(cmd, check=True)
    return video_filename

def upload_to_github_release(filename):
    api_base = "https://" + "a" + "pi." + "github.com" + f"/repos/{GITHUB_REPOSITORY}/releases"
    headers = {
        "Authorization": f"token {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }
    tag_name = f"vid-{int(time.time())}"
    rel = requests.post(api_base, headers=headers, json={"tag_name": tag_name, "name": tag_name}, timeout=30)
    rel.raise_for_status()
    upload_url = rel.json()["upload_url"].split("{")[0] + f"?name={filename}"

    with open(filename, "rb") as f:
        up = requests.post(upload_url, headers={
            "Authorization": f"token {GITHUB_TOKEN}",
            "Content-Type": "video/mp4"
        }, data=f, timeout=120)
    up.raise_for_status()
    return up.json()["browser_download_url"]

def post_reel_to_instagram(video_url, caption):
    root = "https://" + "g" + "raph." + "facebook.com" + "/v21.0"
    base = f"{root}/{IG_USER_ID}"

    # 1. リール動画コンテナ作成
    res1 = requests.post(base + "/media", data={
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "share_to_feed": "true",
        "access_token": IG_ACCESS_TOKEN
    }, timeout=30)
    res1.raise_for_status()
    creation_id = res1.json()["id"]

    # 2. Instagram側の動画処理が完了（FINISHED）するまで最大90秒待機
    for _ in range(18):
        time.sleep(5)
        st = requests.get(f"{root}/{creation_id}", params={
            "fields": "status_code",
            "access_token": IG_ACCESS_TOKEN
        }, timeout=30).json()
        code = st.get("status_code")
        print("動画処理ステータス:", code)
        if code == "FINISHED":
            break
        if code == "ERROR":
            raise RuntimeError(f"Instagram側で動画エラー: {st}")

    # 3. リール公開
    res2 = requests.post(base + "/media_publish", data={
        "creation_id": creation_id,
        "access_token": IG_ACCESS_TOKEN
    }, timeout=30)
    res2.raise_for_status()
    print("Instagramリール動画投稿成功:", res2.json())

if __name__ == "__main__":
    products = load_products()
    selected = random.choice(products)
    data = generate_post_content(selected)

    pr_header = "【PR】\n"
    affiliate_footer = "\n\n※本投稿はアフィリエイト広告を含みます。\n※Amazonのアソシエイトとして、適格販売により収入を得ています。"
    full_caption = pr_header + data["caption"] + affiliate_footer

    video_file = create_vertical_reel_video(data["badge"], data["headline"], data["subtext"], "reel.mp4")
    public_url = upload_to_github_release(video_file)
    print("動画URL:", public_url)
    post_reel_to_instagram(public_url, full_caption)
