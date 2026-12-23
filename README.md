# Outly

**Find the opening. Write the opener.**

Outly is an AI research agent that works in two directions:

- **For recruiters and founders:** give it a company name. It finds the official site, reads the pages, checks hiring signals and recent news, and drafts an outreach email based on what it found.
- **For job seekers:** give it a résumé. It searches four job boards, filters and scores each role from 0 to 100, and sends the best matches to Telegram with a cover letter.

**Live site:** https://outlyai.vercel.app

![Outly researching a company and drafting an email](docs/outly-run.png)

## How it works

### Company to email

1. **Find** the official website from a company name.
2. **Scrape** the site, with fallbacks for pages that need JavaScript.
3. **Collect signals** from careers pages, Greenhouse, Lever, Ashby and Workable boards, and recent news.
4. **Work out** the role to pitch and who to contact.
5. **Draft** the subject and body, then run a quality check before saving.

Progress streams to the browser as each step runs.

### Résumé to job matches

1. **Search** LinkedIn, Indeed, Glassdoor and Google Jobs for recent listings (last 24 hours by default).
2. **Filter** by location, seniority, years of experience, blocked companies, unwanted skills and duplicates.
3. **Drop ghost jobs:** listings that no longer appear on the employer's own job board.
4. **Pre-score** without AI, so only promising roles use an LLM call.
5. **Score** each remaining role from 0 to 100 against the résumé, and write cover letters for the top matches.
6. **Deliver** a PDF digest to Telegram with scores, cover letters and apply links.

## Features

- Web app with accounts, saved drafts, a job queue and an inline draft editor
- Batch mode: upload a CSV of companies
- REST API with personal API keys
- Telegram bot: run a search, view the queue, and change location, experience or minimum score from chat
- Scheduled searches at 9:30 AM and 2:30 PM IST, Monday to Saturday, through GitHub Actions
- Command-line tool for the full company pipeline

## Tech stack

| Part | Built with |
| --- | --- |
| Backend | Python 3.12, FastAPI, server-sent events |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| AI | Groq (`openai/gpt-oss-120b` by default) |
| Database | PostgreSQL, or SQLite when `DATABASE_URL` is not set |
| Job search | python-jobspy, plus public ATS job feeds |
| Automation | GitHub Actions, Telegram Bot API |

## Run it locally

You need Python 3.12, Node.js, pnpm and a free [Groq API key](https://console.groq.com).

### 1. Backend

```bash
git clone https://github.com/sahilcingh/Outly.git
cd Outly
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env
```

In `.env`:

- Set `GROQ_API_KEY` and `SECRET_KEY`.
- Delete the sample `DATABASE_URL` and `DATA_DIR` lines to use a local SQLite database.
- Telegram and Gmail settings are optional. Remove their sample values if you don't use them.

```bash
uvicorn web:app --reload        # http://127.0.0.1:8000
```

### 2. Frontend

In a second terminal:

```bash
cd outly-client
pnpm install
pnpm dev                        # http://localhost:3000
```

The frontend forwards `/backend/*` to `http://127.0.0.1:8000`. Set `BACKEND_URL` to use a different backend.

## Command line

```bash
python main.py "Acme Corp"                                  # research and draft
python main.py "Acme Corp" --industry "Healthcare SaaS"     # add context
python main.py "Acme Corp" --sequence                       # add follow-up emails
python main.py "Acme Corp" --no-draft                       # research only
python main.py --csv companies.csv                          # many companies
python main.py --list                                       # saved drafts
python main.py --approve 1                                  # approve a draft
```

## API

Create a key on the **API Keys** page, then:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/prospect \
  -H "Authorization: Bearer outly_sk_..." \
  -H "Content-Type: application/json" \
  -d '{"company": "Acme Corp", "industry": "Healthcare SaaS"}'
```

The response includes the subject, body, suggested contact, and the hiring and news signals used.

| Endpoint | What it does |
| --- | --- |
| `POST /api/v1/prospect` | Draft an email for one company |
| `POST /api/v1/resume` | Match a résumé to companies and draft emails |
| `GET /api/v1/drafts` | List saved drafts |
| `GET /api/v1/jobs/queue` | List matched jobs |

Full reference: `/api/docs` on the backend.

## Tests

```bash
pytest
```

## Project layout

```
main.py          Company research pipeline and command line
web.py           FastAPI app, REST API and Telegram webhook
llm/             Drafting, job scoring, cover letters, role analysis
tools/           Search, scraping, job boards, filters, email, Telegram
scheduler/       Scheduled job search and digest
storage/         Users, drafts, jobs, profiles and API keys
outly-client/    Next.js frontend
tests/           Test suite
```

## Current limits

- Scheduled job search runs for one configured account, not for every user.
- Telegram and Gmail settings apply to the whole installation.

Built by [Sahil Singh](https://github.com/sahilcingh).
