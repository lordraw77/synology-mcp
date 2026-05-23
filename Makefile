IMAGE   := lordraw/synology-mcp
VERSION := $(shell git describe --tags --exact-match 2>/dev/null || \
           git describe --tags --always --dirty 2>/dev/null || \
           echo "dev")
PLATFORMS := linux/amd64,linux/arm64

.PHONY: help build push release buildx-release lint clean version

help:          ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
	  awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

version:       ## Print the current image version
	@echo $(VERSION)

# ── Local build ──────────────────────────────────────────────────────────────

build:         ## Build image for the local platform
	docker build \
	  --tag $(IMAGE):$(VERSION) \
	  --tag $(IMAGE):latest \
	  .

push:          ## Push versioned tag and :latest to Docker Hub
	docker push $(IMAGE):$(VERSION)
	docker push $(IMAGE):latest

release: build push  ## Build and push (local platform only)

# ── Multi-platform (buildx) ──────────────────────────────────────────────────

buildx-setup:  ## Create/use the multi-platform buildx builder
	docker buildx inspect mcp-builder > /dev/null 2>&1 || \
	  docker buildx create --name mcp-builder --use

buildx-release: buildx-setup  ## Build multi-platform image and push to Docker Hub
	docker buildx build \
	  --platform $(PLATFORMS) \
	  --tag $(IMAGE):$(VERSION) \
	  --tag $(IMAGE):latest \
	  --push \
	  .

# ── Dev helpers ──────────────────────────────────────────────────────────────

lint:          ## Run ruff linter
	ruff check src/

clean:         ## Remove local Docker images for this repo
	docker images $(IMAGE) -q | xargs -r docker rmi -f
