import os
import json
import time
import textwrap
import requests
from PIL import Image, ImageDraw, ImageFont

OPENROUTER_API_KEY = os.environ["OPENROUTER_API_KEY"]
IG_ACCESS_TOKEN = os.environ["IG_ACCESS_TOKEN"]
IG_USER_ID = os.environ["IG_USER_ID"]
GITHUB_TOKEN = os.environ["GITHUB_TOKEN"]
GITHUB_REPOSITORY = os.environ["GITHUB_REPOSITORY"]

def generate_post_content():
    url = "https://" + "openrouter.ai" + "/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }
    prompt = """
    Instagramでバズりやすい「便利ガジェット・時短アイテム」の投稿を1つ作成してください。
    以下のJSON形式のみで出力してください（余計な文章は不要です）。
    {
      "headline": "画像に大きく載せるキャッチコピー（25文字以内）",
      "subtext": "画像に載せる短い解説（60文字以内）",
      "caption": "Instagramの投稿キャプション（フックとなる1行目、メリット3つ、コメント誘導文、ハッシュタグ10個を含む）"
    }
    """
    data = {
        "model": "openrouter/free",
        "messages": [{"role": "user", "content": prompt}]
    }
    res = requests.post(url, headers=headers, json=data, timeout=60)
    res.raise_for_status()
    content = res.json()["choices"][0]["message"]["content"]
    content = content.replace("```json", "").replace("```", "").strip()
    return json.loads(content)

def create_image(headline, subtext, filename="post.jpg"):
    width, height = 1080, 1080
    img = Image.new("RGB", (width, height), color=(25, 28, 36))
    draw = ImageDraw.Draw(img)

    draw.rectangle([40, 40, width - 40, height - 40], outline=(255, 200, 60), width=8)

    font_path = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
    if not os.path.exists(font_path):
        font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

    title_font = ImageFont.truetype(font_path, 68)
    sub_font = ImageFont.truetype(font_path, 42)

    wrapped_title = textwrap.fill(headline, width=12)
    wrapped_sub = textwrap.fill(subtext, width=18)

    draw.multiline_text((100, 240), wrapped_title, fill=(255, 220, 80), font=title_font, spacing=20)
    draw.multiline_text((100, 620), wrapped_sub, fill=(240, 240, 240), font=sub_font, spacing=16)

    img.save(filename, "JPEG", quality=95)
    return filename

def upload_to_github_release(filename):
    api_base = "https://" + "a" + "pi." + "github.com" + f"/repos/{GITHUB_REPOSITORY}/releases"
    headers = {
        "Authorization": f"token {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }
    tag_name = f"img-{int(time.time())}"
    rel = requests.post(api_base, headers=headers, json={"tag_name": tag_name, "name": tag_name}, timeout=30)
    rel.raise_for_status()
    upload_url = rel.json()["upload_url"].split("{")[0] + f"?name={filename}"

    with open(filename, "rb") as f:
        up = requests.post(upload_url, headers={
            "Authorization": f"token {GITHUB_TOKEN}",
            "Content-Type": "image/jpeg"
        }, data=f, timeout=60)
    up.raise_for_status()
    return up.json()["browser_download_url"]

def post_to_instagram(image_url, caption):
    base = "https://" + "g" + "raph." + "facebook.com" + f"/v21.0/{IG_USER_ID}"
    res1 = requests.post(base + "/media", data={
        "image_url": image_url,
        "caption": caption,
        "access_token": IG_ACCESS_TOKEN
    }, timeout=30)
    res1.raise_for_status()
    creation_id = res1.json()["id"]

    time.sleep(10)

    res2 = requests.post(base + "/media_publish", data={
        "creation_id": creation_id,
        "access_token": IG_ACCESS_TOKEN
    }, timeout=30)
    res2.raise_for_status()
    print("Instagram本番投稿成功:", res2.json()
    
    if __name__ == "__main__":
    selected_product = random.choice(PRODUCTS)
    data = generate_post_content(selected_product)

    # ★ステマ規制・Amazon規約対策の必須表記を自動で先頭と末尾に追加
    pr_header = "【PR】\n"
    affiliate_footer = "\n\n※本投稿はアフィリエイト広告を含みます。\n※Amazonのアソシエイトとして、適格販売により収入を得ています。"
    full_caption = pr_header + data["caption"] + affiliate_footer

    img_file = create_image(data["badge"], data["headline"], data["subtext"], selected_product["keyword"], "post.jpg")
    public_url = upload_to_github_release(img_file)
    print("画像URL:", public_url)
    post_to_instagram(public_url, full_caption)
