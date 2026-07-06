# Copyright (c) 2026, Your Company and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class OllamaSettings(Document):
	def validate(self):
		self.ollama_host = (self.ollama_host or "").rstrip("/")
