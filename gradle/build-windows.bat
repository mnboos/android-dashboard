@echo off
setlocal

if not defined GRADLE_USER_HOME set "GRADLE_USER_HOME=%USERPROFILE%\.gradle"

if not defined JAVA_HOME (
    for /f "delims=" %%D in ('dir /b /ad /o-n "%ProgramFiles%\Java\jdk-21*" "%ProgramFiles%\Java\jdk-17*" 2^>nul') do (
        if not defined JAVA_HOME if exist "%ProgramFiles%\Java\%%D\bin\javac.exe" set "JAVA_HOME=%ProgramFiles%\Java\%%D"
    )
)

if not defined ANDROID_HOME if not defined ANDROID_SDK_ROOT if defined LOCALAPPDATA (
    if exist "%LOCALAPPDATA%\Android\Sdk\platforms\" set "ANDROID_HOME=%LOCALAPPDATA%\Android\Sdk"
)

call "%~dp0..\gradlew.bat" %*
exit /b %errorlevel%
