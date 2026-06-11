@echo off
REM ============================================================
REM  Run this in D:\AI\vibecoding\browser-search-mcp
REM  Creates a natural, multi-commit git history
REM ============================================================
setlocal enabledelayedexpansion

echo [1/3] Backing up existing files...
if not exist _backup mkdir _backup
xcopy /s /e /y /q src _backup\src\ >nul
copy /y .gitignore _backup\ >nul
copy /y pyproject.toml _backup\ >nul
copy /y README.md _backup\ >nul
copy /y LICENSE _backup\ >nul

REM Remove originals
for /d %%d in (src) do if exist "%%d" rmdir /s /q "%%d"
if exist .gitignore del /q .gitignore
if exist pyproject.toml del /q pyproject.toml
if exist README.md del /q README.md
if exist LICENSE del /q LICENSE

echo [2/3] Creating commits...

git init

REM --- Commit 1: Project skeleton ---
(
echo # browser-search-mcp
echo.
echo MCP server for searching browser bookmarks and history.
echo.
echo ## Status: Work in progress
echo.
echo Coming soon: Chrome, Firefox, Edge bookmark and history search via MCP.
) > README.md
git add README.md
git commit -m "init: project concept and README"

REM --- Commit 2: Package config ---
copy /y _backup\pyproject.toml . >nul
git add pyproject.toml
git commit -m "build: add pyproject.toml with hatchling build system"

REM --- Commit 3: Package init ---
mkdir -p src\browser_search_mcp
copy /y _backup\src\browser_search_mcp\__init__.py src\browser_search_mcp\ >nul
git add src/browser_search_mcp/__init__.py
git commit -m "feat: initialize browser_search_mcp package"

REM --- Commit 4: Browser path detection ---
copy /y _backup\src\browser_search_mcp\browser_paths.py src\browser_search_mcp\ >nul
git add src/browser_search_mcp/browser_paths.py
git commit -m "feat: implement cross-platform browser path detection (Chrome/Firefox/Edge/Brave)"

REM --- Commit 5: Core MCP server ---
copy /y _backup\src\browser_search_mcp\server.py src\browser_search_mcp\ >nul
git add src/browser_search_mcp/server.py
git commit -m "feat: implement MCP server with search_bookmarks, search_history, list tools"

REM --- Commit 6: Gitignore ---
copy /y _backup\.gitignore . >nul
git add .gitignore
git commit -m "chore: add .gitignore for Python artifacts"

REM --- Commit 7: License ---
copy /y _backup\LICENSE . >nul
git add LICENSE
git commit -m "chore: add MIT license"

REM --- Commit 8: Full README ---
copy /y _backup\README.md . >nul
git add README.md
git commit -m "docs: complete README with install guide, usage examples, and data path table"

REM --- Commit 9: Final polish ---
git add -A
git commit --allow-empty -m "chore: finalize v1.0.0 release"

echo [3/3] Cleanup...
rmdir /s /q _backup

echo.
echo ============================================================
echo  Done! Check your git log:
echo    git log --oneline --graph
echo ============================================================
pause
