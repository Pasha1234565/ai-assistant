# Copyright (c) 2026, Your Company and contributors
# For license information, please see license.txt
"""
Whitelisted endpoint that powers the AI Chat page.

Flow for every question:
  1. PLAN   - ask the LLM whether it needs ERP data, and if so, which
              whitelisted doctype / filters / fields to pull.
  2. FETCH  - pull that data through data_reader.fetch_records(), which
              goes through the Frappe ORM and respects permissions.
  3. ANSWER - hand the (small, already-permission-filtered) data back
              to the LLM along with the original question, and return
              its natural-language answer to the user.
  4. LOG    - store the Q&A in "AI Chat History" for audit / review.
"""

import json
import frappe
from frappe import _

from ollama_assistant.api.ollama_client import chat_completion, get_settings
from ollama_assistant.api.data_reader import fetch_records, get_allowed_doctypes


INTENT_SYSTEM_PROMPT = """You are a data-query planner for an ERPNext assistant.
Given the user's question, decide whether ERP data is required to answer it.

Today's date: {current_date}

Common Date Fields:
- Sales Invoice: use `posting_date` for date filters.
- Sales Order: use `posting_date` or `transaction_date` for date filters.
- Purchase Invoice: use `posting_date` for date filters.
- Payment Entry: use `posting_date` for date filters.
- Stock Ledger Entry: use `posting_date` for date filters.

If data is required, respond ONLY with a compact JSON object of this exact form:
{{"needs_data": true, "doctype": "<one of: {doctypes}>", "filters": {{}}, "fields": ["field1","field2"], "limit": 20}}

If no ERP data is required (e.g. a general question, or something you can already answer),
respond ONLY with:
{{"needs_data": false}}

Rules:
- doctype must be exactly one of the allowed list above, or omitted.
- filters must be a flat JSON object of fieldname: value (equality filters only).
- Respond with raw JSON only - no markdown, no code fences, no explanation.
"""

ANSWER_SYSTEM_PROMPT_DEFAULT = (
	"You are a helpful ERP data assistant embedded inside a Frappe/ERPNext application. "
	"Use the JSON data provided (if any) to answer the user's question accurately and concisely. "
	"If the data does not contain the answer, say so honestly rather than guessing. "
	"When listing multiple records, use a short markdown table or bullet list."
)


def _safe_json_parse(text):
	text = (text or "").strip()
	if text.startswith("```"):
		text = text.strip("`")
		text = text.split("json", 1)[-1] if text.lower().startswith("json") else text
	try:
		return json.loads(text)
	except Exception:
		return None


@frappe.whitelist()
def ask(query):
	if not query or not str(query).strip():
		frappe.throw(_("Please enter a question."))

	settings = get_settings()
	if not settings.enable_chat:
		frappe.throw(_("AI Chat is disabled. Ask your System Manager to enable it in Ollama Settings."))

	doctypes = get_allowed_doctypes()

	# ---- Step 1: plan ----
	current_date = frappe.utils.today()
	intent_prompt = INTENT_SYSTEM_PROMPT.format(doctypes=", ".join(doctypes), current_date=current_date)
	intent_raw = chat_completion(
		messages=[
			{"role": "system", "content": intent_prompt},
			{"role": "user", "content": query},
		]
	)
	intent = _safe_json_parse(intent_raw) or {"needs_data": False}

	records = []
	used_doctype = None
	if intent.get("needs_data") and intent.get("doctype") in doctypes:
		used_doctype = intent.get("doctype")
		records = fetch_records(
			doctype=used_doctype,
			filters=intent.get("filters") or {},
			fields=intent.get("fields") or [],
			limit=intent.get("limit"),
		)

	# ---- Step 2: answer ----
	context_msg = (
		f"Data from '{used_doctype}' ({len(records)} record(s) - already filtered "
		f"to what the current user is allowed to see):\n{json.dumps(records, default=str)}"
		if records
		else "No ERP data was fetched for this question."
	)

	answer = chat_completion(
		messages=[
			{"role": "system", "content": settings.system_prompt or ANSWER_SYSTEM_PROMPT_DEFAULT},
			{"role": "user", "content": f"Question: {query}\n\n{context_msg}"},
		]
	)

	_log_history(query, answer, used_doctype, intent.get("filters") if used_doctype else None, settings.model_name)

	return {
		"answer": answer,
		"doctype_used": used_doctype,
		"record_count": len(records),
	}


def _log_history(query, response, reference_doctype, reference_filters, model_used):
	try:
		doc = frappe.get_doc(
			{
				"doctype": "AI Chat History",
				"user": frappe.session.user,
				"query": query,
				"response": response,
				"reference_doctype": reference_doctype,
				"reference_filters": json.dumps(reference_filters) if reference_filters else None,
				"model_used": model_used,
			}
		)
		doc.insert(ignore_permissions=True)
		frappe.db.commit()
	except Exception:
		frappe.log_error(title="AI Chat History Log Failed", message=frappe.get_traceback())


@frappe.whitelist()
def get_chat_config():
	"""Small helper the front-end page calls on load to know if chat is enabled."""
	settings = get_settings()
	return {
		"enabled": bool(settings.enable_chat),
		"model": settings.model_name,
		"allowed_doctypes": get_allowed_doctypes(),
	}
