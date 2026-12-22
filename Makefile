.PHONY: test benchmark redteam demo gates

test:
	python -m pytest -q

benchmark:
	python scripts/benchmark_retrieval_and_embeddings.py
	python scripts/run_phase3_benchmark_and_deck.py
	python scripts/verify_release_gates_6_pillars.py

redteam:
	python -c "from app.evaluation.red_team import run_ci_red_team_gate; r = run_ci_red_team_gate(min_pass_rate=0.95); print(r); assert r['passed_ci_gate']"

demo:
	python scripts/run_4_fpt_demos.py

gates: benchmark redteam test
