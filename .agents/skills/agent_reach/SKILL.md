---
name: agent_reach
description: >-
  Use for read-only external internet intelligence, social media scraping, community thread analysis,
  video transcript extraction, and web search across 13+ platforms without paid APIs.
---

# /agent-reach (External Intelligence & Reach Layer)

> Read-only internet, social media, and multimedia reach layer (`v1.6.2`) for Twitter/X, Reddit, YouTube, GitHub, Bilibili, and web search.

## Overview
- **Trigger**: External fact checking, community sentiment, bug investigation via GitHub/Reddit/Twitter, video transcript extraction, or real-time web search when built-in search/fetch cannot retrieve full body/comments/subtitles.
- **Pipeline Stage**: `Discovery / Research`
- **Primary Agent**: `@researcher`
- **Binary / CLI**: `agent-reach` (strictly **read-only**; never post, comment, like, DM, or ask for/read browser passwords)

## Routing & Channel Selection
1. **Check MCP First**: If `agent-reach` MCP tools (`search`, `read`, `creator_inspect`, `people_resolve`, `trend_scan`) are mounted and cover the target platform, call them directly.
2. **Try Built-In Tools for Public Content**: Prefer built-in web search/reader first; escalate to `agent-reach` only when built-in tools miss body text, comments, or transcripts.
3. **Supported Channels**:
   - **Public / Zero-Setup**: Web Reader (Jina / `--backend public-web`), YouTube (`yt-dlp` subtitles/transcripts), GitHub (`gh`), RSS, V2EX, Exa.
   - **Authenticated / Isolated Reach Storage**: Twitter/X, Reddit, LinkedIn, Bilibili (uses Agent-Reach's isolated login store only; short links restricted to real Bilibili URLs), Douyin, XiaoHongShu, Xiaoyuzhou.

## Operational Workflow

```
1. Pre-Flight Check (agent-reach doctor / agent-reach channels)
   Verify active backends and channel readiness.
       │
       ▼
2. Scoped Query Dispatch
   Run read-only channel query; handle NEED_SETUP / NEED_LOGIN cleanly without credential harvesting.
       │
       ▼
3. Token-Dense Extraction (Caveman Filtering)
   Strip boilerplate; keep verbatim URLs, code snippets, timestamps, and quotes.
       │
       ▼
4. Source Attribution
   Deliver findings with explicit channel, URL, and author attribution.
```

## CLI Reference
- `agent-reach doctor`: Inspect active backends, channel status, and browser environment health.
- `agent-reach channels`: List configured channels, actions, and parameters.
- `agent-reach setup` / `agent-reach configure`: Configure default channels or user-supplied keys; `agent-reach login <channel>` lets the user authenticate themselves.
