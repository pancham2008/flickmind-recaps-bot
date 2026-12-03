# FlickMind Recaps Bot






> **Autonomous ₹0 AI Movie-Recap & Plot-Twist YouTube Shorts Factory (Remotion + Face-Locked FLUX + Neural TTS)**

Part of the **Master Empire CEO v6.0** autonomous multi-channel YouTube ecosystem — engineered to run **100% on ₹0 free-tier infrastructure** with zero manual video editing.

## Architecture & Pipeline

```text
Cloudflare Exact-Time Trigger (0s delay)
        │
        ▼
  1. Read CEO v6.0 Directives & 8-Niche Competitor Radar (config/ceo_directives.json)
        │
        ▼
  2. AI Script & Retention Engine (Gemini Primary → Groq Auto-Fallback)
        │
        ▼
  3. Audio & Visual Synthesis (Microsoft Edge-TTS (`en-US-SteffanNeural`))
        │
        ▼
  4. Automated Video Assembly & Quality Check (1080p FFmpeg / Remotion)
        │
        ▼
  5. YouTube Data API v3 Upload + Telegram Preview + Auto-Memory Commit
```

## Key Features

- 5 Rotating Thriller/Mystery Recap Pillars with 80/20 analytics pillar selector
- Character Face-Lock reference pipeline across all 6 cinematic scenes
- Word-level thriller caption highlighter + dynamic tension BGM ducking
- Gemini-first → Groq auto-fallback LLM router with strict JSON validation
- Live integration with Master Empire CEO v6.0 (`config/ceo_directives.json` + 8-Niche Competitor Radar)
- Automated YouTube Data API v3 upload, Telegram alerts & comment auto-reply

## Technical Stack (₹0 Free Tier)

| Component | Implementation |
| --- | --- |
| **YouTube Channel** | `@FlickMindRecaps` |
| **Schedule** | Daily at 9:00 PM IST (Exact-Time Cloudflare Cron Trigger) |
| **Voice / Audio** | Microsoft Edge-TTS (`en-US-SteffanNeural`) |
| **Visual Pipeline** | Face-Locked FLUX.2-klein / FLUX.1-schnell (Cloudflare Workers AI Free Tier) + Remotion 1080×1920 30fps + 3s Visual Punch-In |
| **Compute** | GitHub Actions (`ubuntu-latest`) |
| **Orchestration** | Master Empire CEO v6.0 + Cloudflare Cron Watchdog |

## Required Repository Secrets

All credentials are stored strictly in **GitHub Actions Encrypted Secrets** (never committed to code):

| Secret Name | Purpose |
| --- | --- |
| `GEMINI_API_KEY` | Google Gemini free-tier API key (primary script writer) |
| `GROQ_API_KEY` | GroqCloud free-tier API key (automatic fallback LLM) |
| `CF_ACCOUNT_ID / CF_API_TOKEN` | Cloudflare Workers AI free Neurons for cinematic scene art |
| `YOUTUBE_CLIENT_ID / SECRET / REFRESH_TOKEN` | YouTube Data API v3 OAuth 2.0 credentials |
| `TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID` | Live upload previews & error notifications |

## Running Manually or Testing Locally

```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
python main.py --dry-run
```

To run on GitHub Actions without publishing, trigger **Actions → Run workflow** with `dry_run: true`.

## Security & Governance

- Zero hardcoded API keys, tokens, or credentials in repository history.
- Respects Master Empire CEO v6.0 **Emergency STOP** and **Zero-Cost ₹0 Guardrails**.
- Automated `git pull --rebase --autostash` prevents concurrent memory commit conflicts.

## License

MIT License — built for autonomous, zero-cost AI media engineering.
