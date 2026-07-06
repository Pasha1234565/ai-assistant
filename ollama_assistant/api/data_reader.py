# Copyright (c) 2026, Your Company and contributors
# For license information, please see license.txt
"""
Safe, permission-respecting data access layer.

IMPORTANT DESIGN DECISION:
We deliberately do NOT let the LLM generate or execute raw SQL against
MariaDB. Letting a language model write arbitrary SQL against your
production database is an injection / data-leak risk waiting to happen.

Instead:
  1. The LLM only ever picks a doctype + simple filters/fields from a
     JSON "plan" (see api/chat.py).
  2. That plan is executed through frappe.get_list(), which goes
     through the Frappe ORM -> parameterised queries -> MariaDB, and
     automatically respects the current user's role permissions and
     "user permissions" (territory/company restrictions etc.).
  3. Only doctypes explicitly whitelisted in Ollama Settings can ever
     be read, no matter what a user (or a jailbreak attempt) asks for.
"""

import frappe

DEFAULT_ALLOWED_DOCTYPES = [
	"Sales Invoice",
	"Sales Order",
	"Purchase Invoice",
	"Customer",
	"Supplier",
	"Item",
	"Payment Entry",
	"Stock Ledger Entry",
]


def get_allowed_doctypes():
	settings = frappe.get_single("Ollama Settings")
	raw = settings.allowed_doctypes or ""
	doctypes = [d.strip() for d in raw.splitlines() if d.strip()]
	return doctypes or DEFAULT_ALLOWED_DOCTYPES


def fetch_records(doctype, filters=None, fields=None, limit=None):
	"""
	Safely fetch records for a whitelisted doctype, respecting the
	current user's permissions (no ignore_permissions=True anywhere).
	"""
	allowed = get_allowed_doctypes()
	if doctype not in allowed:
		frappe.throw(f"Reading data from '{doctype}' is not permitted by AI Assistant settings.")

	if not frappe.has_permission(doctype, "read"):
		frappe.throw(f"You do not have permission to read {doctype}.")

	settings = frappe.get_single("Ollama Settings")
	max_records = int(limit or settings.max_records or 50)
	max_records = min(max_records, 200)  # hard ceiling regardless of settings

	# Validate requested fields against the doctype's actual meta so a
	# hallucinated / malicious fieldname can never reach the query builder.
	meta = frappe.get_meta(doctype)
	valid_fieldnames = {"name", "modified", "creation", "owner"} | {
		df.fieldname for df in meta.fields
	}
	fields = fields or []
	fields = [f for f in fields if f in valid_fieldnames] or _default_fields(doctype, meta)
	filters = filters if isinstance(filters, dict) else {}
	# Normalize and strip filter keys/values
	normalized_filters = {}
	for k, v in filters.items():
		# Map commonly hallucinated or generic fields to standard ERPNext fields
		if k == "posting_time" and "posting_date" in valid_fieldnames:
			k = "posting_date"
		elif k == "date" and "posting_date" in valid_fieldnames:
			k = "posting_date"
		elif k == "date" and "transaction_date" in valid_fieldnames:
			k = "transaction_date"

		if k in valid_fieldnames:
			# Normalize comparison operators if the value is a dictionary (e.g. {"gt": "..."})
			if isinstance(v, dict):
				operator_map = {
					"gt": ">", "gte": ">=", "$gt": ">", "$gte": ">=",
					"lt": "<", "lte": "<=", "$lt": "<", "$lte": "<=",
					"eq": "=", "ne": "!=", "$eq": "=", "$ne": "!=",
					"like": "like", "in": "in"
				}
				for op_key, val in v.items():
					op_clean = op_key.lower().replace("$", "")
					if op_clean in operator_map:
						normalized_filters[k] = [operator_map[op_clean], val]
						break
			else:
				normalized_filters[k] = v
	filters = normalized_filters
	records = frappe.get_list(
		doctype,
		filters=filters,
		fields=fields,
		limit_page_length=max_records,
		order_by="modified desc",
	)
	return records


def _default_fields(doctype, meta):
	"""A short, sensible default column set per common doctype."""
	defaults = {
		"Sales Invoice": ["name", "customer", "posting_date", "grand_total", "status", "outstanding_amount"],
		"Sales Order": ["name", "customer", "transaction_date", "grand_total", "status"],
		"Purchase Invoice": ["name", "supplier", "posting_date", "grand_total", "status"],
		"Customer": ["name", "customer_name", "customer_group", "territory"],
		"Supplier": ["name", "supplier_name", "supplier_group"],
		"Item": ["name", "item_name", "item_group", "stock_uom"],
		"Payment Entry": ["name", "party", "posting_date", "paid_amount", "status"],
		"Stock Ledger Entry": ["item_code", "warehouse", "posting_date", "actual_qty", "qty_after_transaction"],
	}
	return defaults.get(doctype, ["name", "modified"])


def get_doctype_schema_context(doctypes):
	"""
	Dynamically build a concise schema description for the whitelisted doctypes.
	"""
	schema_blocks = []
	for dt in doctypes:
		try:
			meta = frappe.get_meta(dt)
			field_hints = []
			# Always include 'name' (primary key)
			field_hints.append("- `name` (Link/Data): Primary identifier / Document Name")
			seen_fields = {"name"}

			# Collect fields that are important (mandatory, in list view, standard filter, or common indicators)
			important_fields = []
			for df in meta.fields:
				if df.fieldname in seen_fields:
					continue
				
				# Identify common keys
				is_common = df.fieldname in [
					"company", "status", "docstatus", "posting_date", 
					"transaction_date", "customer", "supplier", "grand_total"
				]
				
				if is_common or df.in_list_view or df.in_standard_filter or df.reqd:
					important_fields.append(df)
					seen_fields.add(df.fieldname)
				elif df.fieldtype in ["Currency", "Date", "Link", "Select"] and len(important_fields) < 15:
					important_fields.append(df)
					seen_fields.add(df.fieldname)

			for df in important_fields:
				hint = f"- `{df.fieldname}` ({df.fieldtype}): {df.label or df.fieldname}"
				if df.fieldtype == "Select" and df.options:
					opts = [o.strip() for o in (df.options or "").split("\n") if o.strip()]
					if opts and len(opts) <= 6:
						hint += f" (Options: {', '.join(opts)})"
				field_hints.append(hint)

			schema_blocks.append(f"DocType: {dt}\nAvailable Fields:\n" + "\n".join(field_hints))
		except Exception:
			pass
	return "\n\n".join(schema_blocks)
