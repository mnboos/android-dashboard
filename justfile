# Desk Dashboard - common tasks. Run `just` to list all recipes.

set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]
# Put GITHUB_TOKEN / DESKDASH_TOKEN etc. into a .env file next to this justfile
set dotenv-load

system_python := if os_family() == "windows" { "python" } else { "python3" }
venv := "agent/.venv"
bin := if os_family() == "windows" { venv / "Scripts" } else { venv / "bin" }
python := bin / "python"
gradlew := if os_family() == "windows" { ".\\gradlew.bat" } else { "./gradlew" }
config := env("DESKDASH_CONFIG", home_directory() / ".config" / "deskdash" / "config.yaml")
port := env("DESKDASH_PORT", "8765")
package := "ch.deskdash.app"
apk_release := "app/build/outputs/apk/release/app-release.apk"
apk_debug := "app/build/outputs/apk/debug/app-debug.apk"

# List all recipes
default:
    @just --list --unsorted

# ---------------------------------------------------------------- setup

# Set up everything for local development
setup: agent-install config-init

# Create the agent's virtualenv and install it (editable, with test deps)
agent-install:
    {{ system_python }} -m venv {{ venv }}
    {{ python }} -m pip install -q --upgrade pip
    {{ python }} -m pip install -q -e "agent[test]"

# Copy the example config to ~/.config/deskdash/config.yaml (never overwrites)
config-init:
    {{ python }} -c "import pathlib, shutil, sys; d = pathlib.Path(sys.argv[1]); d.parent.mkdir(parents=True, exist_ok=True); print(f'{d} already exists') if d.exists() else (shutil.copy('agent/config.example.yaml', d), print(f'created {d}'))" "{{ config }}"

# Open the agent config in $EDITOR
config-edit:
    {{ env("EDITOR", "vi") }} "{{ config }}"

# Generate a random token for server.token / the app settings
token:
    @{{ python }} -c "import secrets; print(secrets.token_hex(16))"

# ---------------------------------------------------------------- agent

# Start the agent (hot-reloads the config on save)
agent *args:
    {{ python }} -m deskdash --config "{{ config }}" {{ args }}

# Start the agent with debug logging
agent-debug: (agent "--verbose")

# Start the agent with the example config from the repo
agent-example:
    {{ python }} -m deskdash --config agent/config.example.yaml --verbose

# Show what the running agent currently detects
status:
    {{ python }} -c "import json, os, sys, urllib.request; t = os.environ.get('DESKDASH_TOKEN', ''); print(json.dumps(json.load(urllib.request.urlopen(f'http://127.0.0.1:{sys.argv[1]}/status?token={t}')), indent=2, ensure_ascii=False))" {{ port }}

# Pretend the browser shows <url> (handy for testing screens without the extension)
fake-url url:
    {{ python }} -c "import json, sys, urllib.request; r = urllib.request.Request(f'http://127.0.0.1:{sys.argv[1]}/context', json.dumps({'url': sys.argv[2], 'title': 'fake'}).encode(), {'Content-Type': 'application/json'}); print(urllib.request.urlopen(r).read().decode())" {{ port }} "{{ url }}"

# Validate a config file without starting the agent
check-config file=config:
    {{ python }} -c "import sys; from deskdash.config import load_config; c = load_config(sys.argv[1]); print(f'OK: {len(c.screens)} screens:', ', '.join(s['id'] for s in c.screens))" "{{ file }}"

# Run the agent tests
agent-test *args:
    {{ python }} -m pytest agent -q {{ args }}

# ---------------------------------------------------------------- android app

# Build the release APK (signed with the debug key, ready to sideload)
build:
    {{ gradlew }} assembleRelease

# Build the debug APK
build-debug:
    {{ gradlew }} assembleDebug

# Run the app's unit tests
app-test:
    {{ gradlew }} testDebugUnitTest

# Download the APK built by CI for the current branch (needs the GitHub CLI)
apk-download:
    gh run download --name desk-dashboard-apk --dir app/build/outputs/apk/release

# Install the release APK on the connected phone and start it
install: build
    adb install -r {{ apk_release }}
    @just launch

# Install the debug APK on the connected phone and start it
install-debug: build-debug
    adb install -r {{ apk_debug }}
    @just launch

# Start the app on the phone
launch:
    adb shell am start -n {{ package }}/.MainActivity

# Tunnel the agent port over USB: then enter 127.0.0.1 as host in the app
usb:
    adb reverse tcp:{{ port }} tcp:{{ port }}
    @echo "Phone can now reach the agent at 127.0.0.1:{{ port }}"

# Keep the phone awake while charging (desk display mode)
phone-setup:
    adb shell settings put global stay_on_while_plugged_in 7
    @echo "Screen stays on while plugged in. Disable with: adb shell settings put global stay_on_while_plugged_in 0"

# Show the app's log output
[unix]
logcat:
    adb logcat --pid="$(adb shell pidof -s {{ package }})"

# Uninstall the app from the phone
uninstall:
    adb uninstall {{ package }}

# ---------------------------------------------------------------- browser extension

# Package the browser extension as zip (Chrome/Edge) and xpi (Firefox)
extension:
    {{ python }} -c "import shutil; z = shutil.make_archive('build/desk-dashboard-extension', 'zip', 'browser-extension'); shutil.copy(z, 'build/desk-dashboard-extension.xpi'); print('build/desk-dashboard-extension.zip + .xpi')"

# ---------------------------------------------------------------- all

# Run all tests
test: agent-test app-test

# What CI does: all tests plus the release APK
ci: agent-test
    {{ gradlew }} testDebugUnitTest assembleRelease

# Remove build outputs
clean:
    {{ system_python }} -c "import shutil; [shutil.rmtree(p, ignore_errors=True) for p in ('build', 'app/build', 'agent/.pytest_cache')]"

# Remove build outputs, Gradle cache and the agent virtualenv
clean-all: clean
    {{ system_python }} -c "import shutil; [shutil.rmtree(p, ignore_errors=True) for p in ('.gradle', '{{ venv }}')]"
