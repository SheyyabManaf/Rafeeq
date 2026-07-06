@echo off
REM ============================================================
REM  Rafeeq - GitHub Push Script
REM  Author: Manaf Al-Sheyyab
REM
REM  BEFORE RUNNING THIS SCRIPT:
REM  1. Create the GitHub repo manually at https://github.com/new
REM     - Name: rafeeq
REM     - Visibility: Private
REM     - Do NOT initialize with README, .gitignore, or license
REM  2. Make sure Git is installed: https://git-scm.com/downloads
REM  3. You may be prompted to authenticate with GitHub.
REM     Use a Personal Access Token (PAT) as the password:
REM     https://github.com/settings/tokens
REM     (Needs: repo scope)
REM  4. This script lives in the root of the Rafeeq folder and
REM     uses its own location as the repository root.
REM ============================================================

SET REPO_DIR=%~dp0
SET REMOTE_URL=https://github.com/SheyyabManaf/rafeeq.git
SET GIT_USER_NAME=Manaf Al-Sheyyab
SET GIT_USER_EMAIL=maalsheyyab@gmail.com

echo.
echo ============================================================
echo   Rafeeq - GitHub Push
echo ============================================================
echo.
echo Target folder : %REPO_DIR%
echo Remote URL    : %REMOTE_URL%
echo.

cd /d "%REPO_DIR%"

REM Offer a clean start if git history already exists
IF NOT EXIST ".git" GOTO init

REM Clear a stale lock left by a crashed git process, if any
IF EXIST ".git\index.lock" del /f /q ".git\index.lock"

echo An existing .git folder was found.
echo For a clean first commit with no prior history, it should be removed.
SET /P WIPE="Delete existing git history and start fresh? [Y/N]: "
IF /I "%WIPE%"=="Y" GOTO wipe
echo Keeping existing history.
GOTO init

:wipe
rmdir /s /q .git
echo Old git history removed.

:init

echo [1/7] Initializing git repository...
git init
IF %ERRORLEVEL% NEQ 0 (
    echo ERROR: git init failed. Is Git installed?
    pause
    exit /b 1
)

echo [2/7] Setting git identity...
git config user.name "%GIT_USER_NAME%"
git config user.email "%GIT_USER_EMAIL%"

echo [3/7] Adding remote origin...
git remote remove origin 2>nul
git remote add origin %REMOTE_URL%

echo [4/7] Staging all files...
git add .

echo [5/7] Creating initial commit...
git commit -m "Initial commit: Rafeeq - enterprise AI agent platform"
IF %ERRORLEVEL% NEQ 0 (
    echo ERROR: git commit failed. Nothing to commit?
    pause
    exit /b 1
)

echo [6/7] Setting branch to main...
git branch -M main

echo [7/7] Pushing to GitHub...
echo.
echo You may be prompted to log in. Use your GitHub Personal Access Token as the password.
echo Get a token at: https://github.com/settings/tokens (needs 'repo' scope)
echo.
git push -u origin main
IF %ERRORLEVEL% NEQ 0 (
    echo.
    echo ERROR: Push failed. Common causes:
    echo   - GitHub repo does not exist yet. Create it at: https://github.com/new
    echo   - Wrong credentials. Use a Personal Access Token, not your password.
    echo   - Remote URL is wrong. Check: git remote -v
    pause
    exit /b 1
)

echo.
echo ============================================================
echo   SUCCESS! Rafeeq is now on GitHub at:
echo   %REMOTE_URL%
echo ============================================================
echo.
pause
