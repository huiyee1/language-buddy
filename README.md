# 🌏 Language Buddy

A 3-language learning helper for Malaysian primary school students — **Chinese · Bahasa Melayu · English**. Type a word, write it on a canvas with your finger or mouse, or snap a photo of one — the app returns the meaning, pinyin (for Chinese), translations into the other two languages, and an example sentence in each.

Powered by Google Gemini (`gemini-2.5-flash-lite`).

## Two versions in this repo

### 📓 `colab/Language_Buddy.ipynb`
Run interactively in Google Colab.

1. Open the notebook in [Google Colab](https://colab.research.google.com/).
2. Get a free Gemini API key at <https://aistudio.google.com/apikey>.
3. In Colab, click the 🔑 **key icon** in the left sidebar → **Add new secret**.
   - Name: `GOOGLE_API_KEY`
   - Value: your key
   - Toggle **Notebook access** ON.
4. **Runtime → Run all**.
5. Open the public `*.gradio.live` link printed at the bottom.

### ☁️ `cloudrun/`
Production deployment to Google Cloud Run.

From inside `cloudrun/`:

```bash
gcloud run deploy language-buddy --source . \
  --region asia-southeast1 \
  --allow-unauthenticated \
  --memory 512Mi \
  --timeout 120 \
  --set-env-vars GOOGLE_API_KEY=YOUR_KEY
```

For continuous deployment from this repo, set up Cloud Run's GitHub integration in the Google Cloud Console (Cloud Run → service → **Edit & Deploy New Revision** → **Set up with Cloud Build**).

## Features

- **Type / Write / Camera** input modes — kid-friendly, finger-drawing supported on tablets
- Two-pass camera flow: lightweight OCR pass + full analysis pass for accurate pinyin
- Pinyin rendered in lowercase, sans-serif, aligned per-character below the Chinese sentence
- Same-meaning example sentences across all three languages
- Result card shows detected language, meaning, translations table, and aligned example sentences

## Notes on cost

The Gemini API has a free tier from Google AI Studio. If your project is on the paid tier, set a **budget cap** in Google AI Studio → Billing as a safety net. Cloud Run hosting is free for the typical usage levels of this app (well within the monthly free tier).
