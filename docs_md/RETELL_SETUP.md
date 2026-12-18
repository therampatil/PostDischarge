# Retell Setup Guide

## 1. Sign Up
- Go to `https://retellai.com`.
- Create an account (free tier, no credit card required to start).

## 2. Create An Agent
- Open Dashboard -> `Agents` -> `Create Agent`.
- Choose `Blank Agent`.
- Name: `Aarogya`.
- LLM Provider: `Custom LLM` -> select `Anthropic`.
- Model: `claude-sonnet-4-20250514`.
- System Prompt: paste from `prompts/system_prompt.py` (keep `{{variables}}` as-is).
- First Message: use:
  `Namaste {{patient_name}} ji! Main Aarogya bol raha hoon, {{doctor_name}} ke clinic ki taraf se. Aaj aapki recovery ka {{recovery_day}}va din hai. Kya aap abhi 2 minute baat kar sakte hain?`
- Voice Provider: Retell built-in -> choose `Neha` (Hindi female voice, free).
- Response Latency: `Normal`.
- Save and copy the `Agent ID`.

## 3. Get A Phone Number
- Dashboard -> `Phone Numbers` -> `Purchase Number`.
- Select `India (+91)` if available, otherwise `United States (+1)`.
- Copy the purchased phone number.

## 4. Set Webhook URL
- Dashboard -> `Agents` -> your `Aarogya` agent -> `Webhook`.
- Set URL:
  `https://your-ngrok-url.ngrok-free.app/calls/webhook`
- Enable events:
  - `call_started`
  - `call_ended`
  - `call_analyzed`
- Save.

## 5. Update Environment Variables
Set these values in `.env`:

```env
RETELL_API_KEY=key_xxxxxxxxxxxx
RETELL_PHONE_NUMBER=+1xxxxxxxxxx
RETELL_AGENT_ID=agent_xxxxxxxxxx
```
