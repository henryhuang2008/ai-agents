#!/usr/bin/env bash
set -euo pipefail

PKG_NAME="${1:-app}"
PROJECT_NAME="${PKG_NAME//_/-}"

mkdir -p "src/${PKG_NAME}/"{routes,services,repositories,models}
mkdir -p "tests/"{test_routes,test_services,test_repositories}

touch "src/${PKG_NAME}/__init__.py"
touch "src/${PKG_NAME}/routes/__init__.py"
touch "src/${PKG_NAME}/services/__init__.py"
touch "src/${PKG_NAME}/repositories/__init__.py"
touch "src/${PKG_NAME}/models/__init__.py"
touch "tests/__init__.py"
touch README.md

sed -i.bak "s/your-project-name/${PROJECT_NAME}/g; s/your_package_name/${PKG_NAME}/g" pyproject.toml && rm -f pyproject.toml.bak
sed -i.bak "s/your_package_name/${PKG_NAME}/g" AGENTS.md && rm -f AGENTS.md.bak

uv sync
echo "Initialized src/${PKG_NAME}/ and tests/ with uv."
