# Copyright (c) 2026, Your Company and contributors
# For license information, please see license.txt
"""
Example script report that demonstrates using the same Ollama connection
to turn tabular ERPNext data (Sales Invoices) into a short natural
language summary shown above the report table.
"""

import frappe
from ollama_assistant.api.ollama_client import chat_completion


def execute(filters=None):
	filters = frappe._dict(filters or {})

	columns = [
		{"label": "Invoice", "fieldname": "name", "fieldtype": "Link", "options": "Sales Invoice", "width": 150},
		{"label": "Customer", "fieldname": "customer", "fieldtype": "Link", "options": "Customer", "width": 200},
		{"label": "Posting Date", "fieldname": "posting_date", "fieldtype": "Date", "width": 110},
		{"label": "Grand Total", "fieldname": "grand_total", "fieldtype": "Currency", "width": 130},
		{"label": "Outstanding", "fieldname": "outstanding_amount", "fieldtype": "Currency", "width": 130},
		{"label": "Status", "fieldname": "status", "fieldtype": "Data", "width": 100},
	]

	conditions = {}
	if filters.from_date or filters.to_date:
		conditions["posting_date"] = [
			"between",
			[filters.from_date or "1900-01-01", filters.to_date or frappe.utils.nowdate()],
		]

	data = frappe.get_list(
		"Sales Invoice",
		filters=conditions,
		fields=["name", "customer", "posting_date", "grand_total", "outstanding_amount", "status"],
		limit_page_length=200,
		order_by="posting_date desc",
	)

	report_summary = []
	if data:
		report_summary.append(
			{"value": _get_ai_summary(data), "label": "AI Summary", "datatype": "Data", "indicator": "blue"}
		)

	return columns, data, None, None, report_summary


def _get_ai_summary(data):
	try:
		sample = data[:50]  # keep the prompt small
		prompt = (
			"Summarize the following sales invoice records in 2-3 sentences. "
			"Mention total invoice count, combined grand total, and flag any "
			"notably large outstanding amounts or Overdue status:\n\n"
			f"{frappe.as_json(sample)}"
		)
		return chat_completion(
			messages=[
				{"role": "system", "content": "You are a concise financial analyst. Reply in plain text, no markdown."},
				{"role": "user", "content": prompt},
			]
		)
	except Exception:
		frappe.log_error(title="AI Summary Failed", message=frappe.get_traceback())
		return "AI summary unavailable - check Ollama connection in Ollama Settings."
