@echo off
setlocal enabledelayedexpansion
title Seekr Jungle - Deploy to Cloudflare Pages

rem ==========================================================================
rem  Deploys the Seekr Jungle static site to Cloudflare Pages via Wrangler.
rem
rem  Usage:
rem    deploy-cloudflare.bat [project-name] [--no-build]
rem
rem    project-name  Cloudflare Pages project to deploy to
rem                  (default: seekr-jungle; created on first deploy if missing)
rem    --no-build    Deploy the existing release\ folder as-is instead of
rem                  rebuilding (requires release\ to be present).
rem
rem  Requirements:
rem    - Node.js 18+ on PATH (wrangler is fetched automatically via npx)
rem    - A Cloudflare account; the first run opens a browser to log in
rem    - For unattended/CI use, set CLOUDFLARE_API_TOKEN (and optionally
rem      CLOUDFLARE_ACCOUNT_ID) instead of logging in interactively
rem ==========================================================================

set "PROJECT_NAME=seekr-jungle"
set "SKIP_BUILD=0"

:parse_args
if "%~1"=="" goto args_done
if /i "%~1"=="--no-build" (
  set "SKIP_BUILD=1"
) else (
  set "PROJECT_NAME=%~1"
)
shift
goto parse_args
:args_done

cd /d "%~dp0"

echo.
echo === Seekr Jungle -^> Cloudflare Pages ===
echo Project: %PROJECT_NAME%
echo.

rem --- 1. Tooling check -----------------------------------------------------
where node >nul 2>&1
if errorlevel 1 (
  echo ERROR: Node.js is not on PATH. Install Node.js 18+ from https://nodejs.org/
  exit /b 1
)

rem --- 2. Build (unless --no-build) -----------------------------------------
if "%SKIP_BUILD%"=="1" (
  echo [1/4] Skipping build -- deploying existing release\ folder.
) else (
  echo [1/4] Building the WebAssembly app...
  call npm run build
  if errorlevel 1 (
    echo ERROR: build failed. Fix the build, or re-run with --no-build to
    echo deploy the existing release\ folder as-is.
    exit /b 1
  )
)
if not exist "release\index.html" (
  echo ERROR: release\index.html not found. Run without --no-build first.
  exit /b 1
)

rem --- 3. Cloudflare authentication -----------------------------------------
echo [2/4] Checking Cloudflare authentication...
call npx --yes wrangler whoami >nul 2>&1
if errorlevel 1 (
  echo Not logged in. Opening your browser for Cloudflare login...
  call npx --yes wrangler login
  if errorlevel 1 (
    echo ERROR: Cloudflare login failed or was cancelled.
    exit /b 1
  )
) else (
  echo Already authenticated with Cloudflare.
)

rem --- 4. Deploy -------------------------------------------------------------
echo [3/4] Deploying release\ to Pages project "%PROJECT_NAME%"...
echo       (first deploy of a new project may ask to create it - answer yes)
call npx --yes wrangler pages deploy release --project-name="%PROJECT_NAME%"
if errorlevel 1 (
  echo.
  echo ERROR: deploy failed.
  echo If the project does not exist yet, create it once with:
  echo   npx wrangler pages project create "%PROJECT_NAME%" --production-branch main
  exit /b 1
)

echo [4/4] Done.
echo.
echo Your site is live at: https://%PROJECT_NAME%.pages.dev
echo.
pause
endlocal
