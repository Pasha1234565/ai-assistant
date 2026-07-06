from setuptools import setup, find_packages

with open("requirements.txt") as f:
	install_requires = f.read().strip().split("\n")

with open("README.md") as f:
	long_description = f.read()

setup(
	name="ollama_assistant",
	version="0.1.0",
	description="Local LLM (Ollama) powered AI Chat & Insights app for Frappe / ERPNext",
	long_description=long_description,
	long_description_content_type="text/markdown",
	author="Your Company",
	author_email="you@example.com",
	packages=find_packages(),
	zip_safe=False,
	include_package_data=True,
	install_requires=install_requires,
)
