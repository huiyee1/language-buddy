import json
import os
import re
import gradio as gr
from google import genai
from google.genai import types

# ============================================================
# Gemini client — reads API key from Cloud Run env var
# ============================================================
API_KEY = os.environ.get('GOOGLE_API_KEY')
if not API_KEY:
    raise RuntimeError(
        'GOOGLE_API_KEY env var is not set. When deploying to Cloud Run, pass it via:\n'
        '  gcloud run deploy ... --set-env-vars GOOGLE_API_KEY=<your-key>'
    )

client = genai.Client(api_key=API_KEY)
MODEL = 'gemini-2.5-flash-lite'
OCR_MODEL = 'gemini-2.5-flash-lite'

# ============================================================
# Prompts
# ============================================================
PROMPT = '''You are a kind language tutor for Malaysian primary school students (ages 7-12).
The student knows three languages: Chinese (Simplified), Bahasa Melayu, and English.

Your task: look at the input (a word, short phrase, OR an image containing a word) and help the child learn it in all three languages.

Steps:
1. If an image is given, read the clearest single word or short phrase in it.
2. Decide which of the three languages it is.
3. Translate it into the OTHER TWO languages.
4. Compose ONE short example sentence using the word, then translate that SAME sentence into all three languages. The three sentences MUST carry the same meaning — they are translations of each other, NOT three different sentences. Max ~8 words each.

Reply with ONLY this JSON — no markdown fences, no extra text:
{
  "detected_language": "Chinese" | "Malay" | "English",
  "original": "the word as written",
  "original_pinyin": "pinyin with tone marks, ONLY if Chinese, else empty string",
  "meaning": "simple 1-sentence kid-friendly explanation in English",
  "chinese":  {"word": "…", "pinyin": "… (with tone marks)"},
  "malay":    {"word": "…"},
  "english":  {"word": "…"},
  "example_zh": {
    "sentence": "the Chinese sentence",
    "pinyin_pairs": [{"char": "X", "pinyin": "yyy"}, ...]
  },
  "example_ms": {"sentence": "… (same meaning as example_zh and example_en)"},
  "example_en": {"sentence": "… (same meaning as example_zh and example_ms)"}
}

Rules:
- Always Simplified Chinese (Malaysian schools use Simplified).
- Pinyin must use tone marks (māo, not mao1).
- example_zh.pinyin_pairs MUST contain ONE entry per Chinese character in example_zh.sentence (in the same order). Skip punctuation and spaces. Each entry is one syllable. For 妈妈 you produce TWO entries: {"char":"妈","pinyin":"mā"} and {"char":"妈","pinyin":"ma"}. Never concatenate two characters' pinyin into one entry.
- Keep every sentence simple enough for a 7–12 year old.
- example_zh, example_ms, and example_en MUST describe the SAME sentence/idea in the three languages — they are translations of each other, NOT three unrelated sentences.
- If the input is unclear or not a real word, set original to "unknown" and gently say so in meaning.
'''

OCR_PROMPT = '''Look at the attached image and read the single clearest word or short phrase shown.
The word will be in Chinese, Bahasa Melayu, or English.
Reply with ONLY the word itself — no labels, no explanation, no quotes, no markdown.
If you cannot read any word clearly, reply with the single word: unknown'''

# ============================================================
# Two-pass setup — fast OCR pass, capped-thinking analysis pass
# ============================================================
GEN_CONFIG = types.GenerateContentConfig(
    response_mime_type='application/json',
    temperature=0.3,
    thinking_config=types.ThinkingConfig(thinking_budget=512),
)

OCR_CONFIG = types.GenerateContentConfig(temperature=0.1)


def downscale(img, max_side=768):
    img = img.copy()
    img.thumbnail((max_side, max_side))
    return img


def clean_ocr_word(text):
    """Strip OCR output to its core word so pass 2 sees the same input typed lookups produce."""
    text = text.strip()
    chinese = re.findall(r'[一-鿿]+', text)
    if chinese:
        return max(chinese, key=len)
    letters = re.findall(r"[A-Za-z']+", text)
    if letters:
        return max(letters, key=len)
    return text


def ocr_image(image):
    resp = client.models.generate_content(
        model=OCR_MODEL,
        contents=[OCR_PROMPT, downscale(image)],
        config=OCR_CONFIG,
    )
    return clean_ocr_word(resp.text)


def analyse(text=None, image=None):
    if image is not None:
        text = ocr_image(image)
    contents = [PROMPT, f'The word to analyse is: "{text}"']
    resp = client.models.generate_content(
        model=MODEL,
        contents=contents,
        config=GEN_CONFIG,
    )
    return json.loads(resp.text)


# ============================================================
# Result formatting
# ============================================================
PINYIN_FONT = 'Arial, Helvetica, sans-serif'  # sans-serif — no horizontal stroke through "z"


def chinese_with_aligned_pinyin(chinese_text, pinyin_pairs=None, pinyin_string=''):
    """Render Chinese text with each character vertically aligned to its pinyin syllable.
    Prefers explicit pinyin_pairs (one entry per CJK character); falls back to a
    space-split pinyin string if pairs aren't provided."""
    if not chinese_text:
        return ''
    if pinyin_pairs:
        syllables = [(p.get('pinyin') or '').lower() for p in pinyin_pairs]
    else:
        syllables = (pinyin_string or '').lower().split()
    char_cells, pinyin_cells = [], []
    syl_idx = 0
    for ch in chinese_text:
        is_cjk = '一' <= ch <= '鿿'
        char_cells.append(
            f'<td style="font-size:1.6em;padding:0 6px;text-align:center;">{ch}</td>'
        )
        if is_cjk and syl_idx < len(syllables):
            pinyin_cells.append(
                f'<td style="font-style:italic;font-size:0.95em;color:#555;'
                f'padding:0 6px;text-align:center;">{syllables[syl_idx]}</td>'
            )
            syl_idx += 1
        else:
            pinyin_cells.append('<td></td>')
    return (
        f'<table style="font-family:{PINYIN_FONT};display:inline-table;'
        'border-collapse:collapse;vertical-align:middle;margin:4px 0;">'
        f'<tr>{"".join(char_cells)}</tr>'
        f'<tr>{"".join(pinyin_cells)}</tr>'
        '</table>'
    )


def format_card(r):
    original_pinyin = (r.get('original_pinyin') or '').lower()
    pinyin_line = (
        f'<div style="font-family:{PINYIN_FONT};font-size:1.3em;font-style:italic;'
        f'color:#555;">{original_pinyin}</div>\n'
    ) if original_pinyin else ''
    zh, ms, en = r['chinese'], r['malay'], r['english']
    ezh, ems, een = r['example_zh'], r['example_ms'], r['example_en']
    zh_pinyin = (zh.get('pinyin') or '').lower()

    return f"""
<span style="font-size: 1.15em;">*Detected language:* **{r['detected_language']}**</span>

# {r['original']}
{pinyin_line}
<span style="font-size: 1.25em;">📖 **Meaning:** {r['meaning']}</span>

---

### 🌐 In all three languages

| | Word | Pinyin |
|---|---|---|
| 🌄 **Chinese** | **{zh['word']}** | <span style="font-family:{PINYIN_FONT};font-style:italic;">{zh_pinyin}</span> |
| 🇲🇾 **Malay** | **{ms['word']}** | — |
| 🇬🇧 **English** | **{en['word']}** | — |

---

## ✏️ Example sentences

🌄 {chinese_with_aligned_pinyin(ezh['sentence'], pinyin_pairs=ezh.get('pinyin_pairs'), pinyin_string=ezh.get('pinyin',''))}

<span style="font-size: 1.25em;">🇲🇾 {ems['sentence']}</span>

<span style="font-size: 1.25em;">🇬🇧 {een['sentence']}</span>
"""


# ============================================================
# Gradio UI
# ============================================================
def on_text(word):
    if not word or not word.strip():
        return '✏️ Please type a word first!'
    try:
        return format_card(analyse(text=word.strip()))
    except Exception as e:
        return f'❌ Oops: {e}'


def on_camera(img):
    if img is None:
        return '📸 Please capture a photo first!'
    try:
        return format_card(analyse(image=img))
    except Exception as e:
        return f'❌ Oops: {e}'


def on_draw(editor_value):
    if editor_value is None:
        return '✍️ Please write a word first!'
    # gr.ImageEditor returns {'background', 'layers', 'composite'} — composite is the drawing
    if isinstance(editor_value, dict):
        img = editor_value.get('composite') or editor_value.get('background')
    else:
        img = editor_value
    if img is None:
        return '✍️ Please write a word first!'
    try:
        return format_card(analyse(image=img))
    except Exception as e:
        return f'❌ Oops: {e}'


CUSTOM_CSS = """
/* Un-mirror the live webcam preview so the kid sees the world as the camera does. */
video {
    transform: scaleX(1) !important;
}

/* Drawing tab: paint the editor surfaces white so dark theme edges around the
   canvas blend in (no more dark "letterbox" bars). */
[class*='image_editor'],
[class*='image_editor'] > div,
.image-container,
.image-frame {
    background: white !important;
}
[class*='image_editor'] canvas {
    background: white !important;
}
"""

with gr.Blocks(
    title='Language Buddy',
    theme=gr.themes.Soft(primary_hue='amber', secondary_hue='pink'),
    css=CUSTOM_CSS,
) as demo:
    gr.Markdown(
        """
        # 🌏 Language Buddy
        ### 🌄 中文 · 🇲🇾 Bahasa Melayu · 🇬🇧 English
        <span style="font-size: 1.2em;">Type a word or snap a photo — learn it in all three languages!</span>
        """
    )

    with gr.Tabs():
        with gr.Tab('✏️ Type a word'):
            text_in = gr.Textbox(label='Word', placeholder='e.g.  苹果   buku   happy', lines=1)
            text_btn = gr.Button('🔍 Look up', variant='primary', size='lg')

        with gr.Tab('✍️ Write with finger'):
            gr.Markdown(
                'Write the word on the canvas with your finger or mouse. Use the toolbar to pick **pen size & colour** or switch to the **eraser**. Then click **Look up**.'
            )
            draw_in = gr.ImageEditor(
                type='pil',
                sources=[],
                canvas_size=(800, 380),
                fixed_canvas=True,
                layers=False,
                transforms=(),
                brush=gr.Brush(
                    default_color='#000000',
                    default_size=6,
                    colors=['#000000', '#FF0000', '#0000FF', '#00AA00', '#FFAA00'],
                ),
                eraser=gr.Eraser(default_size=20),
                height=440,
                label='Drawing canvas',
            )
            draw_btn = gr.Button('🔍 Look up', variant='primary', size='lg')

        with gr.Tab('📷 Camera'):
            with gr.Row():
                with gr.Column(scale=1, min_width=320):
                    cam_in = gr.Image(
                        sources=['webcam'],
                        type='pil',
                        height=240,
                        width=320,
                        webcam_options=gr.WebcamOptions(mirror=False),
                        label='Show the word to your camera, then click Capture',
                    )
                    cam_btn = gr.Button('🔍 Look up', variant='primary', size='lg')
                gr.Column(scale=1)

    output = gr.Markdown(value='*Your result will appear here.*')

    text_in.submit(on_text, text_in, output)
    text_btn.click(on_text, text_in, output)
    draw_btn.click(on_draw, draw_in, output)
    cam_btn.click(on_camera, cam_in, output)


demo.queue()

if __name__ == '__main__':
    # Cloud Run sets PORT; Gradio default is 7860 for local dev.
    port = int(os.environ.get('PORT', 7860))
    demo.launch(server_name='0.0.0.0', server_port=port)
