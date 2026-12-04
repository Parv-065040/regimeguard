.PHONY: setup test demo-offline demo eval dashboard clean

VENV_PY := $(if $(wildcard .venv/Scripts/python.exe),.venv/Scripts/python.exe,.venv/bin/python)

setup:
	uv venv --python 3.11 --python-preference only-managed .venv
	uv pip install --python $(VENV_PY) -r requirements.txt
	uv pip install --python $(VENV_PY) -e .

test:
	$(VENV_PY) -m pytest -v

demo-offline:
	$(VENV_PY) -m regimeguard.cli --demo --offline

demo:
	$(VENV_PY) -m regimeguard.cli --demo

eval:
	$(VENV_PY) scripts/evaluate.py

dashboard:
	$(VENV_PY) -m streamlit run dashboard/app.py

clean:
	rm -rf .pytest_cache runs/*.tmp
