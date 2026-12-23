.PHONY: test api web seed demo

test:
	pytest -q
	cd apps/web && npm test

api:
	python -m uvicorn muraqib.main:app --reload

web:
	cd apps/web && npm run dev

seed:
	python scripts/seed_demo.py

demo:
	python scripts/demo_e2e.py
