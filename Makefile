.PHONY: demo test smoke web web-test e2e all

demo:            ## generate, build-data, train, evaluate both demo runs and export web artifacts
	uv run clv demo

smoke:           ## fast end-to-end check on the tiny 90-day config (separate target identity)
	uv run clv run --config configs/smoke.toml

test:            ## semantic correctness checks
	uv run pytest

web:             ## build the static site (refuses to build without valid artifacts)
	cd web && npm ci && npm run build

web-test:        ## schema gate + browser metrics equal pipeline metrics
	cd web && npm test

e2e:             ## browser smoke test against the production build
	cd web && npm run build && npm run e2e

all: demo test web web-test e2e
