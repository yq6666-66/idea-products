@echo off
cd /d "%~dp0"
where node >nul 2>nul || (echo Node.js 24 LTS is required. & pause & exit /b 1)
node scripts\serve.mjs
pause
