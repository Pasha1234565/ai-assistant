frappe.pages['ai-chat'].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: 'AI Chat Assistant',
		single_column: true,
	});

	new OllamaAIChat(page);
};

class OllamaAIChat {
	constructor(page) {
		this.page = page;
		this.make();
		this.load_config();
	}

	make() {
		this.$container = $(`
			<div class="ollama-ai-chat">
				<div class="ai-chat-messages"></div>
				<div class="ai-chat-hint text-muted small">
					Try: "Show me the last 5 sales invoices for this month" or
					"Which customer has the highest outstanding amount?"
				</div>
				<div class="ai-chat-input-area">
					<textarea class="form-control ai-chat-input" rows="2"
						placeholder="Ask about Sales Invoices, Customers, Payments..."></textarea>
					<button class="btn btn-primary ai-chat-send">Send</button>
				</div>
			</div>
		`).appendTo(this.page.body);

		this.$messages = this.$container.find('.ai-chat-messages');
		this.$input = this.$container.find('.ai-chat-input');
		this.$send = this.$container.find('.ai-chat-send');

		this.$send.on('click', () => this.send());
		this.$input.on('keydown', (e) => {
			if (e.key === 'Enter' && !e.shiftKey) {
				e.preventDefault();
				this.send();
			}
		});
	}

	load_config() {
		frappe.call({
			method: 'ollama_assistant.api.chat.get_chat_config',
			callback: (r) => {
				const cfg = r.message || {};
				if (!cfg.enabled) {
					this.append('bot', 'AI Chat is currently disabled. Ask your System Manager to enable it in "Ollama Settings".');
					this.$send.prop('disabled', true);
				} else {
					this.append(
						'bot',
						`Hi! I'm connected to the "${cfg.model}" model via Ollama. I can answer questions about: ${cfg.allowed_doctypes.join(', ')}.`
					);
				}
			},
		});
	}

	append(role, text) {
		const cls = role === 'user' ? 'ai-msg-user' : 'ai-msg-bot';
		const $msg = $(`<div class="ai-msg ${cls}"></div>`).appendTo(this.$messages);
		// frappe.markdown safely renders markdown/escapes html
		$msg.html(frappe.markdown ? frappe.markdown(text) : frappe.utils.escape_html(text));
		this.$messages.scrollTop(this.$messages[0].scrollHeight);
		return $msg;
	}

	send() {
		const query = (this.$input.val() || '').trim();
		if (!query) return;

		this.append('user', frappe.utils.escape_html(query));
		this.$input.val('');

		const $thinking = this.append('bot', '_Thinking..._');

		frappe.call({
			method: 'ollama_assistant.api.chat.ask',
			args: { query },
			freeze: false,
			callback: (r) => {
				$thinking.remove();
				if (r.message) {
					this.append('bot', r.message.answer);
				}
			},
			error: () => {
				$thinking.remove();
				this.append('bot', 'Sorry, something went wrong talking to the AI. Please check Ollama Settings and try again.');
			},
		});
	}
}
