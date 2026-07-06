from . import __version__ as app_version  # noqa

app_name = "ollama_assistant"
app_title = "Ollama Assistant"
app_publisher = "Your Company"
app_description = "Local LLM (Ollama) powered AI Chat and Insights for Frappe / ERPNext"
app_email = "you@example.com"
app_license = "MIT"

# Includes in <head>
# ------------------
app_include_css = "/assets/ollama_assistant/css/ai_chat.css"

# Fixtures
# --------
# fixtures = ["Ollama Settings"]

# Installation
# ------------
# before_install = "ollama_assistant.install.before_install"
# after_install = "ollama_assistant.install.after_install"

# Document Events
# ----------------
# Hook on document methods and events

# doc_events = {
# 	"Sales Invoice": {
# 		"on_submit": "ollama_assistant.api.chat.on_sales_invoice_submit"
# 	}
# }

# Scheduled Tasks
# ----------------
# scheduler_events = {
# 	"daily": [
# 		"ollama_assistant.tasks.daily"
# 	]
# }
