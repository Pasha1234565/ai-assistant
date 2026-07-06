# Copyright (c) 2026, Your Company and contributors
# For license information, please see license.txt
"""
Thin wrapper around the Ollama HTTP API.

Ollama exposes a local (or remote) REST API - by default at
http://localhost:11434 - with no auth required. If you've put Ollama
behind a reverse proxy / gateway that requires a bearer token, put that
token in Ollama Settings > API Key and it will be sent as an
Authorization header automatically.
"""

import json
import requests
import frappe


def get_settings():
	return frappe.get_single("Ollama Settings")


def _headers(settings):
	headers = {"Content-Type": "application/json"}
	api_key = None
	if settings.get("api_key"):
		api_key = settings.get_password("api_key")
	if api_key:
		headers["Authorization"] = f"Bearer {api_key}"
	return headers


def chat_completion(messages, model=None, stream=False, timeout=120):
	"""
	Call Ollama's /api/chat endpoint.

	messages: list of {"role": "system"|"user"|"assistant", "content": "..."}
	Returns: assistant reply text (str)
	"""
	settings = get_settings()
	host = (settings.ollama_host or "http://localhost:11434").rstrip("/")
	model = model or settings.model_name or "llama3"

	url = f"{host}/api/chat"
	payload = {
		"model": model,
		"messages": messages,
		"stream": stream,
		"options": {"temperature": 0.2},
	}

	try:
		response = requests.post(
			url, headers=_headers(settings), data=json.dumps(payload), timeout=timeout
		)
		response.raise_for_status()
	except requests.exceptions.RequestException as e:
		frappe.log_error(title="Ollama Connection Error", message=frappe.get_traceback())
		frappe.throw(
			f"Could not reach Ollama server at {host}. Make sure Ollama is "
			f"running and the model '{model}' has been pulled "
			f"(run: ollama pull {model}). Error: {e}"
		)

	data = response.json()
	message = data.get("message", {}) or {}
	return message.get("content", "").strip()


def list_local_models():
	"""Utility to list models already pulled on the Ollama server (used by the settings UI)."""
	settings = get_settings()
	host = (settings.ollama_host or "http://localhost:11434").rstrip("/")
	try:
		response = requests.get(f"{host}/api/tags", headers=_headers(settings), timeout=15)
		response.raise_for_status()
		return [m.get("name") for m in response.json().get("models", [])]
	except requests.exceptions.RequestException:
		return []
