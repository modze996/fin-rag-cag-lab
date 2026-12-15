PY ?= python3
export PYTHONPATH := src

.PHONY: test fetch eval-stub eval
test:           ## unit tests, offline
	$(PY) -m unittest discover -s tests -v
fetch:          ## download DORA and PSD2 from the Publications Office of the EU
	$(PY) -m finlab.fetch.eurlex DORA=32022R2554 PSD2=32015L2366
eval-stub:      ## wiring check with a stub model: numbers are NOT results
	$(PY) -m finlab.evaluate --stub
eval:           ## real run; needs ANTHROPIC_API_KEY and the llm extra
	$(PY) -m finlab.evaluate --pipelines rag,hybrid,cag --judge

embeddings:   ## real dense vectors for chunks and questions (container, needs network for the model download once)
	docker build -q -f Dockerfile.embed -t finlab-embed .
	docker run --rm -v $(PWD):/app -v finlab-fastembed:/tmp/fastembed_cache -e PYTHONPATH=/app/src finlab-embed python -m finlab.embed build
