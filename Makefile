.PHONY: install install-dev test lint type-check clean help

help:
	@echo "EMR Self-Confession QA - 可用命令"
	@echo ""
	@echo "  install        安装项目依赖"
	@echo "  install-dev    安装开发依赖"
	@echo "  test           运行单元测试"
	@echo "  lint           运行代码质量检查 (ruff)"
	@echo "  type-check     运行类型检查 (mypy)"
	@echo "  clean          清理缓存和构建产物"
	@echo "  build          构建 Python 包"
	@echo ""

install:
	pip install -e .

install-dev:
	pip install -e ".[dev]"

test:
	pytest tests/ -v

lint:
	ruff check src/

type-check:
	mypy src/

clean:
	rm -rf build/ dist/ *.egg-info
	rm -rf src/__pycache__/ src/*.pyc
	rm -rf src/**/__pycache__/
	rm -rf tests/__pycache__/
	rm -rf .pytest_cache/ .ruff_cache/ .mypy_cache/
	rm -rf logs/ output_sample/
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true

build:
	python -m build

# CLI 相关命令
cli-install:
	cd cli && npm install

cli-test:
	cd cli && npm test

cli-build:
	cd cli && npm run build

# 完整开发环境安装
dev-install: install-dev cli-install
	@echo "开发环境已就绪"
