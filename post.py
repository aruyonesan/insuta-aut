import os
import json
import textwrap
import requests
from PIL import Image, ImageDraw, ImageFont

OPENROUTER_API_KEY = os.environ["OPENROUTER_API_KEY"]

def generate_post_content():
    url = "https://openrouter.ai" + "/api/v1/chat/completions"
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

if __name__ == "__main__":
    data = generate_post_content()
    create_image(data["headline"], data["subtext"], "post.jpg")
    print("生成されたタイトル:", data["headline"])
    print("生成されたキャプション:\n", data["caption"])
