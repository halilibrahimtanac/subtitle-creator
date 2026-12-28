@echo off
setlocal
pushd "%~dp0"
where ffmpeg.exe >nul 2>&1 || goto :missing_ffmpeg
where ffprobe.exe >nul 2>&1 || goto :missing_ffmpeg
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv || python -m venv .venv || goto :failed
)
set "PYTHON=.venv\Scripts\python.exe"
set "DEPS=requirements.txt"
where nvidia-smi.exe >nul 2>&1 && set "DEPS=requirements-gpu.txt"
if /I "%~1"=="cpu" set "DEPS=requirements.txt"
if /I "%~1"=="gpu" set "DEPS=requirements-gpu.txt"
where uv.exe >nul 2>&1
if errorlevel 1 (
    "%PYTHON%" -m ensurepip --upgrade || goto :failed
    "%PYTHON%" -m pip install -r "%DEPS%" || goto :failed
) else (
    uv pip install --python "%PYTHON%" -r "%DEPS%" || goto :failed
)
"%PYTHON%" -m replik.recognize --download || goto :failed
echo Kurulum tamamlandi. Replik.bat ile uygulamayi acabilirsiniz.
popd
exit /b 0

:missing_ffmpeg
echo ffmpeg.exe ve ffprobe.exe bulunamadi. FFmpeg bin klasorunu PATH'e ekleyin.
:failed
echo Kurulum tamamlanamadi. README.md dosyasindaki kurulum adimlarini kontrol edin.
pause
popd
exit /b 1
