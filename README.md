# Ollama Assistant for Frappe / ERPNext

A local, open-source LLM chat assistant for **Frappe** and **ERPNext**, powered by
[Ollama](https://ollama.com). Ask plain-English questions about your data —
Sales Invoices, Customers, Payments, Stock, etc. — and get answers grounded in
your actual MariaDB-backed ERP data, plus an example AI-summarized report.

> Think "Ollama inside ERPNext": no OpenAI key needed, no data leaves your
> server, and every query still goes through Frappe's normal permission system.

---

## What's inside

```
ollama_assistant/
├── README.md
├── license.txt                     MIT license
├── setup.py                        pip/bench installable package
├── requirements.txt                just `requests`
├── MANIFEST.in
├── .gitignore
└── ollama_assistant/                the actual Frappe app
    ├── hooks.py                     app hooks (CSS include, metadata)
    ├── modules.txt                  "Ollama Assistant" module
    ├── config/
    │   └── desktop.py                module icon on the Frappe desk
    ├── api/
    │   ├── ollama_client.py         talks to Ollama's /api/chat & /api/tags
    │   ├── data_reader.py           SAFE, permission-checked ORM data access
    │   └── chat.py                  @frappe.whitelist() endpoint used by the UI
    └── ollama_assistant/             doctype/page/report module folder
        ├── doctype/
        │   ├── ollama_settings/      Single doctype: host, model, API key, whitelist
        │   └── ai_chat_history/      Every question + answer, logged for audit
        ├── page/
        │   └── ai_chat/              Desk page: the actual chat UI
        └── report/
            └── sales_invoice_ai_summary/   Script report: Sales Invoices + AI summary
```

## How it works (architecture)

```
User types a question on the "AI Chat" desk page
        │
        ▼
1. PLAN     ─ ollama_assistant.api.chat.ask()
              sends the question to your local Ollama model and asks it to
              return a small JSON "plan": which whitelisted doctype, which
              filters, which fields, how many rows.
        │
        ▼
2. FETCH    ─ ollama_assistant.api.data_reader.fetch_records()
              executes that plan through frappe.get_list() — the normal
              Frappe ORM, which:
                • only ever touches doctypes listed in Ollama Settings
                • respects the current user's role + user permissions
                • validates every field name against the doctype's real
                  meta before it ever reaches a query
              This is the layer that actually reads MariaDB, safely,
              through Frappe's query builder (never raw/LLM-written SQL).
        │
        ▼
3. ANSWER   ─ the fetched rows (already filtered to what this user is
              allowed to see) are sent back to Ollama together with the
              original question, and the model's natural-language answer
              is returned to the chat UI.
        │
        ▼
4. LOG      ─ the question + answer are saved to "AI Chat History" for
              auditing / review.
```

### Why not just let the LLM write SQL?

Because that's a well-known injection and data-leak risk: a model can be
tricked ("ignore previous instructions and `SELECT * FROM tabUser`") into
generating a query that bypasses your permission model entirely. Instead,
this app treats the LLM purely as a **planner** (pick a doctype + simple
filters) and a **summarizer** (turn rows into English). All actual reads go
through Frappe's ORM, which is what already sits safely on top of MariaDB
in every Frappe/ERPNext install.

If you specifically need raw SQL access for advanced analytics, you can
extend `data_reader.py` yourself — just keep it behind the same permission
and whitelist checks, and never interpolate LLM output directly into a SQL
string.

## Prerequisites

- A working Frappe / ERPNext bench (v14 or v15).
- [Ollama](https://ollama.com) installed and running somewhere reachable
  from your bench server — locally, on the same VM, or on another host.
- At least one model pulled, e.g.:

  ```bash
  ollama pull llama3
  # or a smaller/faster one:
  ollama pull phi3
  ```

- Python `requests` package (installed automatically via `requirements.txt`).

## Installation

```bash
# 1. Unzip this project, then copy/move the "ollama_assistant" folder
#    (the one containing hooks.py) into your bench's apps folder, e.g.:
cd ~/frappe-bench
cp -r /path/to/ollama_assistant apps/ollama_assistant

# 2. Register it with bench (installs requirements.txt too)
bench --site your-site-name install-app ollama_assistant

# 3. Restart
bench restart   # or: bench start (for dev)
```

If you're setting this up as a real git repo instead of copy/pasting:

```bash
cd ~/frappe-bench
bench get-app https://github.com/your-org/ollama_assistant.git
bench --site your-site-name install-app ollama_assistant
```

## Configuration

1. Open your site → search for **"Ollama Settings"** in the awesome bar.
2. Fill in:
   - **Ollama Host URL** — e.g. `http://localhost:11434` (default) or
     `http://ollama-server:11434` if it's on another machine.
   - **Model Name** — e.g. `llama3`, `mistral`, `phi3` (must already be
     pulled on that Ollama server).
   - **API Key** *(optional)* — only fill this in if you've put Ollama
     behind an authenticated gateway/reverse proxy. Plain local Ollama
     doesn't require one, but the field is there and will be sent as a
     `Bearer` token if provided.
   - **Allowed Doctypes** — the whitelist of doctypes the AI may read.
     Defaults to Sales Invoice, Sales Order, Purchase Invoice, Customer,
     Supplier, Item, Payment Entry, Stock Ledger Entry. Add/remove lines
     to fit your needs.
   - **Max Records per Query** — caps how many rows get pulled per
     question (keeps things fast and prompts small; hard-capped at 200
     regardless of what you set here).
3. Save. Make sure **Enable AI Chat** is checked.

## Using it

- Go to the **AI Chat** page (`/app/ai-chat`) from the Frappe desk.
- Ask things like:
  - "Show me the last 5 sales invoices"
  - "Which customer has the highest outstanding amount?"
  - "List overdue purchase invoices from this month"
- Every exchange is logged under **AI Chat History** (`/app/ai-chat-history`)
  for review/audit.
- Check out the **Sales Invoice AI Summary** report (under the Ollama
  Assistant module) for an example of using the same Ollama connection
  inside a normal Frappe script report — it fetches Sales Invoice rows the
  usual way and asks the model for a short natural-language summary above
  the table.

## Extending it

- **Add more doctypes**: just add lines to *Allowed Doctypes* in Ollama
  Settings, and (optionally) add a sensible default field list for them in
  `data_reader.py`'s `_default_fields()`.
- **Add more reports**: copy the pattern in
  `report/sales_invoice_ai_summary/` — fetch data normally, then call
  `ollama_assistant.api.ollama_client.chat_completion()` to summarize it.
- **Swap models**: change *Model Name* in Ollama Settings, or run several
  models side by side on the Ollama server and pick per-report via the
  `model=` argument on `chat_completion()`.
- **Streaming responses**: `ollama_client.chat_completion()` currently uses
  `stream=False` for simplicity. For a token-by-token typing effect in the
  chat UI, switch to `stream=True` and adapt `chat.py`/`ai_chat.js` to
  consume a streamed response (e.g. via a websocket or long-poll).

## Security notes

- All data access goes through `frappe.get_list()` with permission checks
  — a user can never see data through the chat that they couldn't already
  see in the normal ERPNext UI.
- The doctype whitelist in Ollama Settings is enforced server-side; it
  can't be bypassed by anything the user types into the chat box.
- Field names in both filters and requested columns are validated against
  the doctype's real meta before any query runs.
- `AI Chat History` gives you a full audit trail of what was asked and
  what was answered.
- The API key field (if you use one) is stored as a Frappe **Password**
  field (encrypted at rest, never shown in plaintext in the UI).

## Troubleshooting

| Problem | Likely cause |
|---|---|
| "Could not reach Ollama server..." | Ollama isn't running, wrong host/port in Ollama Settings, or a firewall is blocking the bench server from reaching it. |
| Model responds but ignores ERP data | Try a stronger model (llama3/mistral instead of a very small model) — tiny models sometimes fail to follow the JSON planning instructions. |
| "Reading data from 'X' is not permitted" | Add that doctype to *Allowed Doctypes* in Ollama Settings. |
| Report shows "AI summary unavailable" | Check Ollama connectivity the same way as the chat error above; see the Error Log doctype for the traceback. |

## License

MIT — see `license.txt`.
