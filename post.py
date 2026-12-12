import os
import re
import sys
import json
import time
import random
import asyncio
import textwrap
import urllib.parse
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
THEME_BG = (12, 15, 24)        # 背景色（引き締まったダークネイビー）
THEME_CARD = (24, 30, 46)      # テキストカード背景
THEME_ACCENT = (255, 210, 40)  # メインアクセント（鮮やかなイエロー）
THEME_BTN = (255, 65, 80)      # CTAボタン（視認性の高いレッド）
TONE_STYLE = "TikTokやリールで100万再生される動画のように、無駄を削ぎ落とした超テンポの良い話し言葉"

# 解説ボイスの設定（+38%で一気に聞き切れるバズりテンポに）
VOICE_NAME = "ja-JP-NanamiNeural"
VOICE_RATE = "+38%"
BGM_VOLUME = 0.12              # BGM音量（ナレーションを邪魔しない12%）
# ==========================================

OPENROUTER_API_KEY = os.environ["OPENROUTER_API_KEY"]
IG_ACCESS_TOKEN = os.environ["IG_ACCESS_TOKEN"]
IG_USER_ID = os.environ["IG_USER_ID"]
GITHUB_TOKEN = os.environ["GITHUB_TOKEN"]
GITHUB_REPOSITORY = os.environ["GITHUB_REPOSITORY"]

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
        "name": "CIO スパイラルシリコンケーブル CtoC",
        "search_keyword": "CIO スパイラルシリコンケーブル",
        "features": "磁石の力で勝手にピタッとまとまる！カバンの中で絶対に絡まない急速充電ケーブル",
        "cta": "気になった人はプロフィールのリンクからチェックしてね👇"
    }]

def fetch_product_image_no_api(product, out_filename="fetched_product.jpg"):
    """APIキー完全不要で実物の商品画像を自動取得する"""
    local_img = product.get("image", "")
    if local_img and os.path.exists(local_img):
        return local_img

    raw_kw = product.get("search_keyword") or product.get("name", "")
    clean_kw = re.sub(r'[（(].*?[）)]', '', raw_kw).strip()
    keywords = " ".join(clean_kw.split()[:3])
    encoded_kw = urllib.parse.quote(keywords)

    headers = {
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
    }

    # ルート1：Yahoo!ショッピング公開検索ページから実物商品サムネイルを取得
    try:
        y_url = "https://" + "shopping." + "yahoo.co.jp" + f"/search?p={encoded_kw}"
        res = requests.get(y_url, headers=headers, timeout=15)
        if res.ok:
            img_matches = re.findall(r'https://item-shopping\.c\.yimg\.jp/i/[a-zA-Z0-9_/\-]+', res.text)
            for img_url in img_matches:
                hd_url = re.sub(r'/i/[a-z]/', '/i/l/', img_url)
                img_res = requests.get(hd_url, headers=headers, timeout=15)
                if img_res.ok and len(img_res.content) > 5000:
                    with open(out_filename, "wb") as f:
                        f.write(img_res.content)
                    print(f"商品画像の自動取得に成功: {keywords}")
                    return out_filename
    except Exception as e:
        print("画像検索ルート1スキップ:", e)

    # ルート2：Wikimedia Commons 無料画像API（登録不要）でフォールバック
    try:
        wm_url = "https://" + "commons." + "wikimedia.org" + "/w/api.php"
        params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": f"filetype:bitmap {keywords}",
            "gsrnamespace": 6,
            "gsrlimit": 3,
            "prop": "imageinfo",
            "iiprop": "url",
            "iiurlwidth": 600,
            "format": "json"
        }
        wm_res = requests.get(wm_url, params=params, headers=headers, timeout=15).json()
        pages = wm_res.get("query", {}).get("pages", {})
        for page in pages.values():
            info = page.get("imageinfo", [{}])[0]
            thumb = info.get("thumburl") or info.get("url")
            if thumb:
                img_res = requests.get(thumb, headers=headers, timeout=15)
                if img_res.ok and len(img_res.content) > 5000:
                    with open(out_filename, "wb") as f:
                        f.write(img_res.content)
                    print(f"代替画像の自動取得に成功: {keywords}")
                    return out_filename
    except Exception as e:
        print("画像検索ルート2スキップ:", e)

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
    Instagramのリール動画でバズる「超テンポの良い音声解説付きショート動画」の構成を作成してください。
    紹介する商品・テーマ：{product['name']}
    商品の特徴：{features_text}
    誘導文：{cta_text}
    文章のトーン：{TONE_STYLE}

    ※重要1：hook_tag、hook_title、point1_title、point1_body、point2_title、point2_body、point3_title、point3_bodyは画像に描画するため、絵文字は絶対に使わないでください。
    ※重要2：narration_0〜3はAI音声が読み上げる台本です。一息で聞ける短い文で、記号や絵文字を入れずに書いてください。
    ※重要3：captionは350文字以内で簡潔に作成してください。
    必ず以下のJSON形式のみを出力してください。挨拶や説明は一切書かないでください。
    {{
      "hook_tag": "冒頭の強い煽りラベル（8文字以内・絵文字禁止。例：9割が損してる / まだ使ってないの？）",
      "hook_title": "1枚目の表紙タイトル（手が止まる強いフック15文字以内・絵文字禁止）",
      "narration_0": "1枚目の読み上げ音声（18文字以内。例：まだこれ使ってないの？神ガジェット紹介するよ！）",
      "point1_title": "2枚目の見出し（11文字以内・絵文字禁止）",
      "point1_body": "2枚目の解説文（28文字以内・絵文字禁止）",
      "narration_1": "2枚目の読み上げ音声（30文字以内。テンポ良く要点だけ解説）",
      "point2_title": "3枚目の見出し（11文字以内・絵文字禁止）",
      "point2_body": "3枚目の解説文（28文字以内・絵文字禁止）",
      "narration_2": "3枚目の読み上げ音声（30文字以内。テンポ良く要点だけ解説）",
      "point3_title": "4枚目の見出し（11文字以内・絵文字禁止）",
      "point3_body": "4枚目の解説文（28文字以内・絵文字禁止）",
      "narration_3": "4枚目の読み上げ音声（28文字以内。例：保存してプロフィールのリンクから見てね！）",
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
        "hook_tag": "9割が損してる",
        "hook_title": "毎日が変わる神ガジェット",
        "narration_0": "まだこれ使ってないの？神ガジェット紹介するよ！",
        "point1_title": "ストレスが一瞬で消える",
        "point1_body": features_text[:28],
        "narration_1": f"まずこれ。{features_text[:28]}",
        "point2_title": "一度使うと手放せない",
        "point2_body": "毎日のプチストレスがゼロになる定番品",
        "narration_2": "使いやすさも抜群で、一度使うともう戻れないよ。",
        "point3_title": "迷ったらこれ買えばOK",
        "point3_body": "保存してプロフィールのリンクから見てね！",
        "narration_3": "保存してプロフィールのリンクからチェックしてね！",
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

def generate_ambient_bgm(duration_sec, out_bgm="bgm.wav"):
    """FFmpegだけでお洒落なローファイ・アンビエント風コードBGMを自動生成"""
    # 心地よいメジャーセブンス和音（C4, E4, G4, B4）にトレモロ（ゆらぎ）をかけたBGM
    filter_expr = (
        f"aevalsrc='0.25*sin(2*PI*261.63*t)+0.25*sin(2*PI*329.63*t)+0.25*sin(2*PI*392.00*t)+0.25*sin(2*PI*493.88*t)':"
        f"s=44100:d={duration_sec},"
        f"tremolo=f=2.5:d=0.6,"
        f"lowpass=f=900,"
        f"volume={BGM_VOLUME}"
    )
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", filter_expr,
        out_bgm
    ]
    subprocess.run(cmd, check=True)
    return out_bgm

def get_fonts():
    font_path = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
    if not os.path.exists(font_path):
        font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    return {
        "tag": ImageFont.truetype(font_path, 40),
        "hero": ImageFont.truetype(font_path, 82),
        "num": ImageFont.truetype(font_path, 44),
        "heading": ImageFont.truetype(font_path, 66),
        "body": ImageFont.truetype(font_path, 44),
        "cta": ImageFont.truetype(font_path, 40),
        "small": ImageFont.truetype(font_path, 32),
    }

def draw_progress_bar(draw, active_idx, total=4):
    """上部にTikTok/リール風のセグメント進行バーを描画"""
    bar_total_w = 880
    gap = 16
    seg_w = (bar_total_w - gap * (total - 1)) // total
    start_x = (1080 - bar_total_w) // 2
    for i in range(total):
        x1 = start_x + i * (seg_w + gap)
        x2 = x1 + seg_w
        color = THEME_ACCENT if i <= active_idx else (55, 62, 82)
        draw.rounded_rectangle([x1, 225, x2, 237], radius=6, fill=color)

def paste_product_visual(base_img, draw, image_path, box_y1, box_y2):
    box_w, box_h = 580, box_y2 - box_y1
    box_x1 = (1080 - box_w) // 2
    box_x2 = box_x1 + box_w

    # 視線を集めるゴールド外枠＋くっきり白背景
    draw.rounded_rectangle([box_x1 - 8, box_y1 - 8, box_x2 + 8, box_y2 + 8], radius=36, fill=THEME_ACCENT)
    draw.rounded_rectangle([box_x1, box_y1, box_x2, box_y2], radius=30, fill=(255, 255, 255))

    if image_path and os.path.exists(image_path):
        try:
            prod = Image.open(image_path).convert("RGB")
            prod.thumbnail((box_w - 32, box_h - 32), Image.Resampling.LANCZOS)
            px = box_x1 + (box_w - prod.width) // 2
            py = box_y1 + (box_h - prod.height) // 2
            base_img.paste(prod, (px, py))
            return
        except Exception as e:
            print("画像読み込みスキップ:", e)

    draw.rounded_rectangle([box_x1, box_y1, box_x2, box_y2], radius=30, fill=THEME_CARD)
    fonts = get_fonts()
    draw.text((540, (box_y1 + box_y2) // 2 - 20), "BEST BUY GADGET", fill=THEME_ACCENT, font=fonts["num"], anchor="mm")
    draw.text((540, (box_y1 + box_y2) // 2 + 35), "MUST HAVE ITEM", fill=(190, 200, 225), font=fonts["small"], anchor="mm")

def render_slide(filename, slide_idx, tag_text, title_text, body_text="", image_path="", show_cta=False):
    width, height = 1080, 1920
    img = Image.new("RGB", (width, height), color=THEME_BG)
    draw = ImageDraw.Draw(img)
    fonts = get_fonts()

    # 外枠フレーム（UI被り防止の安全マージン）
    draw.rounded_rectangle([50, 190, width - 50, height - 260], radius=38, outline=THEME_ACCENT, width=6)
    draw_progress_bar(draw, slide_idx, total=4)

    clean_tag = strip_emoji(tag_text)
    clean_title = strip_emoji(title_text)
    clean_body = strip_emoji(body_text)

    if slide_idx == 0:
        # 表紙：赤いインパクトラベル＋巨大白タイトル＋商品写真
        draw.rounded_rectangle([250, 280, 830, 360], radius=40, fill=THEME_BTN)
        draw.text((540, 320), clean_tag or "9割が損してる", fill=(255, 255, 255), font=fonts["tag"], anchor="mm")

        wrapped_hero = textwrap.fill(clean_title, width=9)
        draw.multiline_text((540, 515), wrapped_hero, fill=(255, 255, 255), font=fonts["hero"], anchor="mm", align="center", spacing=20)

        paste_product_visual(img, draw, image_path, 700, 1210)

        draw.rounded_rectangle([240, 1280, 840, 1355], radius=38, fill=THEME_CARD, outline=THEME_ACCENT, width=3)
        draw.text((540, 1317), "3秒でわかる神ポイント >>", fill=THEME_ACCENT, font=fonts["body"], anchor="mm")
    else:
        # 2〜4枚目：POINTバッジ＋黄色見出し＋商品写真＋白文字解説
        num_label = f"POINT 0{slide_idx}"
        draw.rounded_rectangle([360, 275, 720, 345], radius=35, fill=THEME_ACCENT)
        draw.text((540, 310), num_label, fill=THEME_BG, font=fonts["num"], anchor="mm")

        wrapped_heading = textwrap.fill(clean_title, width=10)
        draw.multiline_text((540, 460), wrapped_heading, fill=THEME_ACCENT, font=fonts["heading"], anchor="mm", align="center", spacing=16)

        paste_product_visual(img, draw, image_path, 600, 1010)

        draw.rounded_rectangle([95, 1055, 985, 1305], radius=28, fill=THEME_CARD, outline=(60, 70, 95), width=2)
        wrapped_body = textwrap.fill(clean_body, width=17)
        draw.multiline_text((540, 1180), wrapped_body, fill=(255, 255, 255), font=fonts["body"], anchor="mm", align="center", spacing=16)

    if show_cta:
        draw.text((540, 1365), "忘れずに【保存】して見返してね！", fill=THEME_ACCENT, font=fonts["small"], anchor="mm")
        draw.rounded_rectangle([120, 1420, 960, 1535], radius=58, fill=THEME_BTN)
        draw.text((540, 1477), "詳細はプロフィールのリンクから >>", fill=(255, 255, 255), font=fonts["cta"], anchor="mm")
    else:
        draw.text((540, 1485), "NEXT >>", fill=THEME_ACCENT, font=fonts["small"], anchor="mm")

    img.save(filename, "JPEG", quality=95)

def create_buzz_reel_video(content_data, image_path="", video_filename="reel.mp4"):
    slides_spec = [
        ("slide_0.jpg", content_data.get("narration_0", ""), content_data["hook_tag"], content_data["hook_title"], "", False),
        ("slide_1.jpg", content_data.get("narration_1", ""), "", content_data["point1_title"], content_data["point1_body"], False),
        ("slide_2.jpg", content_data.get("narration_2", ""), "", content_data["point2_title"], content_data["point2_body"], False),
        ("slide_3.jpg", content_data.get("narration_3", ""), "", content_data["point3_title"], content_data["point3_body"], True),
    ]

    clip_files = []
    total_duration = 0.0

    for idx, (img_name, narration, tag, title, body, cta) in enumerate(slides_spec):
        render_slide(img_name, idx, tag, title, body, image_path=image_path, show_cta=cta)

        audio_name = f"voice_{idx}.mp3"
        audio_sec = generate_voice_audio(narration, audio_name)
        # 音声終了後の余白を0.02秒に詰めて超高速テンポに！
        clip_duration = round(max(1.4, audio_sec + 0.02), 2)
        total_duration += clip_duration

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

    raw_video = "raw_reel.mp4"
    cmd_concat = [
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", "concat_list.txt",
        "-c", "copy",
        raw_video
    ]
    subprocess.run(cmd_concat, check=True)

    # 全体尺に合わせたお洒落BGMを生成してナレーションとミックス
    bgm_file = generate_ambient_bgm(total_duration + 0.5, "bgm.wav")
    cmd_mix = [
        "ffmpeg", "-y",
        "-i", raw_video,
        "-i", bgm_file,
        "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first:dropout_transition=0[aout]",
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "128k",
        video_filename
    ]
    subprocess.run(cmd_mix, check=True)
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

    fetched_img = fetch_product_image_no_api(selected)

    video_file = create_buzz_reel_video(data, image_path=fetched_img, video_filename="reel.mp4")
    public_url = upload_to_github_release(video_file)
    print("動画URL:", public_url)
    post_reel_to_instagram(public_url, full_caption)
