import os
import re
import sys
import json
import time
import random
import asyncio
import textwrap
import subprocess

try:
    import edge_tts
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "edge-tts"])
    import edge_tts

import requests
from PIL import Image, ImageDraw, ImageFont

# ==========================================
# ★ カスタマイズ設定エリア
# ==========================================
THEME_BG = (14, 17, 26)        # 背景色（深いダークネイビー）
THEME_CARD = (26, 31, 46)      # カード背景色
THEME_ACCENT = (255, 200, 45)  # アクセント（ゴールドイエロー）
THEME_BTN = (255, 75, 85)      # 誘導ボタン（鮮やかなレッド）
TONE_STYLE = "TikTokやリールでバズるショート動画のように、超テンポ良く、短くインパクトのある話し言葉"

# 解説ボイスの設定（+28%でバズるリール風のサクサクテンポに）
VOICE_NAME = "ja-JP-NanamiNeural"
VOICE_RATE = "+28%"
# ==========================================

OPENROUTER_API_KEY = os.environ["OPENROUTER_API_KEY"]
IG_ACCESS_TOKEN = os.environ["IG_ACCESS_TOKEN"]
IG_USER_ID = os.environ["IG_USER_ID"]
GITHUB_TOKEN = os.environ["GITHUB_TOKEN"]
GITHUB_REPOSITORY = os.environ["GITHUB_REPOSITORY"]
RAKUTEN_APP_ID = os.environ.get("RAKUTEN_APP_ID", "")

def strip_emoji(text):
    """NotoSansCJKで文字化け[×]になる絵文字を動画描画用テキストから除去する"""
    return re.sub(
        r'[^\w\s\u3000-\u303F\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF\uFF00-\uFFEF!！?？・。、,.\-ー（）()「」『』【】〜～/／:：>＞<＜+＋%％&＆]',
        '',
        str(text)
    ).strip()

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
        "name": "スマホ充電のストレスが消える神アイテム3選（軽量5000mAhバッテリー・大容量10000mAhバッテリー・磁石でまとまる充電ケーブル）",
        "search_keyword": "CIO スパイラルシリコンケーブル",
        "features": "①直挿しできる軽めの5000mAhモバイルバッテリー、②旅行も安心の大容量10000mAhバッテリー、③磁石で勝手にまとまる絡まない充電ケーブルの最強セット",
        "cta": "紹介した3つはプロフィールのリンク（lit.link）にまとめてるよ👇"
    }]

def fetch_rakuten_product_image(product, out_filename="fetched_product.jpg"):
    local_img = product.get("image", "")
    if local_img and os.path.exists(local_img):
        return local_img

    if not RAKUTEN_APP_ID:
        return ""

    raw_kw = product.get("search_keyword") or product.get("name", "")
    clean_kw = re.sub(r'[（(].*?[）)]', '', raw_kw).strip()
    keywords = " ".join(clean_kw.split()[:3])

    url = "https://" + "app." + "rakuten.co.jp" + "/services/api/IchibaItem/Search/20220601"
    params = {
        "applicationId": RAKUTEN_APP_ID,
        "keyword": keywords,
        "hits": 5,
        "imageFlag": 1,
        "sort": "-reviewCount"
    }

    try:
        res = requests.get(url, params=params, timeout=20)
        res.raise_for_status()
        items = res.json().get("Items", [])
        for entry in items:
            item = entry.get("Item", {})
            medium_urls = item.get("mediumImageUrls", [])
            if medium_urls:
                img_url = medium_urls[0].get("imageUrl", "")
                if img_url:
                    hd_url = re.sub(r'\?_ex=\d+x\d+', '?_ex=600x600', img_url)
                    img_res = requests.get(hd_url, timeout=20)
                    img_res.raise_for_status()
                    with open(out_filename, "wb") as f:
                        f.write(img_res.content)
                    print(f"楽天APIから商品画像を取得成功: {keywords}")
                    return out_filename
    except Exception as e:
        print("楽天画像取得エラー（フォールバック使用）:", e)

    return ""

def generate_post_content(product):
    url = "https://" + "openrouter.ai" + "/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }
    features_text = product.get("features") or product.get("feature") or ""
    cta_text = product.get("cta") or "気になった人はプロフィールのリンクからチェックしてね👇"

    prompt = f"""
    Instagramのリール動画で10万再生を狙える「超テンポの良い音声解説付きショート動画」の構成を作成してください。
    紹介する商品・テーマ：{product['name']}
    商品の特徴：{features_text}
    誘導文：{cta_text}
    文章のトーン：{TONE_STYLE}

    ※重要1：hook_tag、hook_title、point1_title、point1_body、point2_title、point2_body、point3_title、point3_bodyは画像に描画するため、絵文字は絶対に使わないでください。
    ※重要2：narration_0〜3はAI音声が読み上げる台本です。テンポ良く短めに、記号や絵文字を入れずに書いてください。
    ※重要3：captionは400文字以内で簡潔に作成してください。
    必ず以下のJSON形式のみを出力してください。挨拶や説明は一切書かないでください。
    {{
      "hook_tag": "冒頭の煽りラベル（8文字以内・絵文字禁止）",
      "hook_title": "1枚目の表紙タイトル（手が止まる強いフック16文字以内・絵文字禁止）",
      "narration_0": "1枚目の読み上げ音声（20文字以内。例：まだこれ使ってないの？神ガジェット紹介するよ！）",
      "point1_title": "2枚目の見出し（12文字以内・絵文字禁止）",
      "point1_body": "2枚目の解説文（32文字以内・絵文字禁止）",
      "narration_1": "2枚目の読み上げ音声（35文字以内。テンポ良く要点だけ解説）",
      "point2_title": "3枚目の見出し（12文字以内・絵文字禁止）",
      "point2_body": "3枚目の解説文（32文字以内・絵文字禁止）",
      "narration_2": "3枚目の読み上げ音声（35文字以内。テンポ良く要点だけ解説）",
      "point3_title": "4枚目の見出し（12文字以内・絵文字禁止）",
      "point3_body": "4枚目の解説文（32文字以内・絵文字禁止）",
      "narration_3": "4枚目の読み上げ音声（32文字以内。例：保存してプロフィールのリンクから見てね！）",
      "caption": "Instagramの投稿キャプション（350文字以内。1行目に強いフック、メリット3つ、最後に誘導文『{cta_text}』、ハッシュタグ8個を含む）"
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
        "hook_tag": "保存必須まとめ",
        "hook_title": "毎日が変わる神ガジェット",
        "narration_0": "まだこれ使ってないの？毎日が変わる神ガジェットを紹介するよ！",
        "point1_title": "ストレスが一瞬で消える",
        "point1_body": features_text[:30],
        "narration_1": f"まずこれ。{features_text[:32]}",
        "point2_title": "コスパ最強で失敗なし",
        "point2_body": "一度使ったら手放せない定番アイテム",
        "narration_2": "使いやすさも抜群で、一度使ったらもう手放せないよ。",
        "point3_title": "迷ったらこれを買えばOK",
        "point3_body": "保存してプロフィールのリンクから見てね！",
        "narration_3": "忘れずに保存して、プロフィールのリンクからチェックしてね！",
        "caption": f"これ使ったらもう手放せない…！\n\n✅ {features_text}\n\n📌 あとで見返せるように【保存】がおすすめ！\n{cta_text}\n\n#便利グッズ #時短アイテム #ガジェット紹介 #買ってよかった #暮らしを整える"
    }

async def _generate_tts_async(text, out_mp3):
    communicate = edge_tts.Communicate(text, VOICE_NAME, rate=VOICE_RATE)
    await communicate.save(out_mp3)

def generate_voice_audio(text, out_mp3):
    clean_speech = strip_emoji(text) or "こちらをチェックしてみてください。"
    asyncio.run(_generate_tts_async(clean_speech, out_mp3))
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        out_mp3
    ]
    out = subprocess.check_output(cmd).decode().strip()
    return float(out)

def get_fonts():
    font_path = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
    if not os.path.exists(font_path):
        font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    return {
        "tag": ImageFont.truetype(font_path, 38),
        "hero": ImageFont.truetype(font_path, 76),
        "num": ImageFont.truetype(font_path, 42),
        "heading": ImageFont.truetype(font_path, 62),
        "body": ImageFont.truetype(font_path, 42),
        "cta": ImageFont.truetype(font_path, 38),
        "small": ImageFont.truetype(font_path, 30),
    }

def draw_progress_dots(draw, active_idx, total=4):
    start_x = 540 - ((total - 1) * 45) // 2
    for i in range(total):
        cx = start_x + i * 45
        color = THEME_ACCENT if i == active_idx else (70, 78, 100)
        r = 12 if i == active_idx else 8
        draw.ellipse([cx - r, 235 - r, cx + r, 235 + r], fill=color)

def paste_product_visual(base_img, draw, image_path, box_y1, box_y2):
    box_w, box_h = 560, box_y2 - box_y1
    box_x1 = (1080 - box_w) // 2
    box_x2 = box_x1 + box_w

    draw.rounded_rectangle([box_x1 - 6, box_y1 - 6, box_x2 + 6, box_y2 + 6], radius=34, fill=THEME_ACCENT)
    draw.rounded_rectangle([box_x1, box_y1, box_x2, box_y2], radius=30, fill=(255, 255, 255))

    if image_path and os.path.exists(image_path):
        try:
            prod = Image.open(image_path).convert("RGB")
            prod.thumbnail((box_w - 36, box_h - 36), Image.Resampling.LANCZOS)
            px = box_x1 + (box_w - prod.width) // 2
            py = box_y1 + (box_h - prod.height) // 2
            base_img.paste(prod, (px, py))
            return
        except Exception as e:
            print("画像読み込みスキップ:", e)

    draw.rounded_rectangle([box_x1, box_y1, box_x2, box_y2], radius=30, fill=THEME_CARD)
    fonts = get_fonts()
    draw.text((540, (box_y1 + box_y2) // 2 - 20), "BEST BUY GADGET", fill=THEME_ACCENT, font=fonts["num"], anchor="mm")
    draw.text((540, (box_y1 + box_y2) // 2 + 35), "RECOMMENDED ITEM", fill=(180, 190, 215), font=fonts["small"], anchor="mm")

def render_slide(filename, slide_idx, tag_text, title_text, body_text="", image_path="", show_cta=False):
    width, height = 1080, 1920
    img = Image.new("RGB", (width, height), color=THEME_BG)
    draw = ImageDraw.Draw(img)
    fonts = get_fonts()

    draw.rounded_rectangle([55, 195, width - 55, height - 265], radius=36, outline=THEME_ACCENT, width=5)
    draw_progress_dots(draw, slide_idx, total=4)

    clean_tag = strip_emoji(tag_text)
    clean_title = strip_emoji(title_text)
    clean_body = strip_emoji(body_text)

    if slide_idx == 0:
        draw.rounded_rectangle([260, 290, 820, 365], radius=38, fill=THEME_ACCENT)
        draw.text((540, 327), clean_tag or "9割が損してる", fill=THEME_BG, font=fonts["tag"], anchor="mm")

        wrapped_hero = textwrap.fill(clean_title, width=10)
        draw.multiline_text((540, 520), wrapped_hero, fill=(255, 255, 255), font=fonts["hero"], anchor="mm", align="center", spacing=22)

        paste_product_visual(img, draw, image_path, 710, 1190)

        draw.text((540, 1320), "3秒でわかる神ポイント >>", fill=THEME_ACCENT, font=fonts["body"], anchor="mm")
    else:
        num_label = f"POINT 0{slide_idx}"
        draw.rounded_rectangle([370, 280, 710, 345], radius=32, fill=THEME_CARD, outline=THEME_ACCENT, width=3)
        draw.text((540, 312), num_label, fill=THEME_ACCENT, font=fonts["num"], anchor="mm")

        wrapped_heading = textwrap.fill(clean_title, width=11)
        draw.multiline_text((540, 460), wrapped_heading, fill=(255, 255, 255), font=fonts["heading"], anchor="mm", align="center", spacing=18)

        paste_product_visual(img, draw, image_path, 600, 1000)

        draw.rounded_rectangle([105, 1050, 975, 1290], radius=26, fill=THEME_CARD)
        wrapped_body = textwrap.fill(clean_body, width=18)
        draw.multiline_text((540, 1170), wrapped_body, fill=(235, 242, 255), font=fonts["body"], anchor="mm", align="center", spacing=16)

    if show_cta:
        draw.text((540, 1355), "忘れずに【保存】して見返してね！", fill=THEME_ACCENT, font=fonts["small"], anchor="mm")
        draw.rounded_rectangle([130, 1415, 950, 1525], radius=55, fill=THEME_BTN)
        draw.text((540, 1470), "詳細はプロフィールのリンクから >>", fill=(255, 255, 255), font=fonts["cta"], anchor="mm")
    else:
        draw.text((540, 1480), "次のページへ >>", fill=(140, 150, 175), font=fonts["small"], anchor="mm")

    img.save(filename, "JPEG", quality=95)

def create_buzz_reel_video(content_data, image_path="", video_filename="reel.mp4"):
    slides_spec = [
        ("slide_0.jpg", content_data.get("narration_0", ""), content_data["hook_tag"], content_data["hook_title"], "", False),
        ("slide_1.jpg", content_data.get("narration_1", ""), "", content_data["point1_title"], content_data["point1_body"], False),
        ("slide_2.jpg", content_data.get("narration_2", ""), "", content_data["point2_title"], content_data["point2_body"], False),
        ("slide_3.jpg", content_data.get("narration_3", ""), "", content_data["point3_title"], content_data["point3_body"], True),
    ]

    clip_files = []
    for idx, (img_name, narration, tag, title, body, cta) in enumerate(slides_spec):
        render_slide(img_name, idx, tag, title, body, image_path=image_path, show_cta=cta)

        audio_name = f"voice_{idx}.mp3"
        audio_sec = generate_voice_audio(narration, audio_name)
        clip_duration = round(max(1.6, audio_sec + 0.08), 2)

        clip_name = f"clip_{idx}.mp4"
        cmd_clip = [
            "ffmpeg", "-y",
            "-loop", "1",
            "-framerate", "30",
            "-i", img_name,
            "-i", audio_name,
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-tune", "stillimage",
            "-c:a", "aac",
            "-b:a", "128k",
            "-ar", "44100",
            "-t", str(clip_duration),
            "-pix_fmt", "yuv420p",
            clip_name
        ]
        subprocess.run(cmd_clip, check=True)
        clip_files.append(clip_name)

    with open("concat_list.txt", "w", encoding="utf-8") as f:
        for c in clip_files:
            f.write(f"file '{c}'\n")

    cmd_concat = [
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", "concat_list.txt",
        "-c", "copy",
        video_filename
    ]
    subprocess.run(cmd_concat, check=True)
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

    # Instagram上限(2200文字)を超えないよう安全カット
    safe_caption = caption[:2100]

    res1 = requests.post(base + "/media", data={
        "media_type": "REELS",
        "video_url": video_url,
        "caption": safe_caption,
        "share_to_feed": "true",
        "access_token": IG_ACCESS_TOKEN
    }, timeout=30)
    if not res1.ok:
        print("Instagram API エラー詳細:", res1.text)
    res1.raise_for_status()
    creation_id = res1.json()["id"]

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

    res2 = requests.post(base + "/media_publish", data={
        "creation_id": creation_id,
        "access_token": IG_ACCESS_TOKEN
    }, timeout=30)
    if not res2.ok:
        print("Instagram Publish エラー詳細:", res2.text)
    res2.raise_for_status()
    print("Instagramリール動画投稿成功:", res2.json())

if __name__ == "__main__":
    products = load_products()
    selected = random.choice(products)
    data = generate_post_content(selected)

    pr_header = "【PR】\n"
    affiliate_footer = "\n\n※本投稿はアフィリエイト広告を含みます。\n※Amazonのアソシエイトとして、適格販売により収入を得ています。"
    raw_body = data.get("caption", "")[:1800]
    full_caption = pr_header + raw_body + affiliate_footer

    fetched_img = fetch_rakuten_product_image(selected)

    video_file = create_buzz_reel_video(data, image_path=fetched_img, video_filename="reel.mp4")
    public_url = upload_to_github_release(video_file)
    print("動画URL:", public_url)
    post_reel_to_instagram(public_url, full_caption)
