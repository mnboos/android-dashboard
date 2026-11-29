# Desk Dashboard - common tasks. Run `just` to list all recipes.

set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]
# Put GITHUB_TOKEN / DESKDASH_TOKEN etc. into a .env file next to this justfile
set dotenv-load

# Everything Python runs through uv in agent/.venv (created on demand from agent/uv.lock)
run := "uv run --project agent"
py := "uv run --no-project python"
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

# Set up everything: check tools, install the agent, create .env and the config
setup: check-tools agent-sync env-init config-init
    @echo ""
    @echo "Setup done. Next steps:"
    @echo "  1. put your GitHub token into .env (GITHUB_TOKEN=...)"
    @echo "  2. adapt {{ config }}"
    @echo "  3. just agent              # start the agent"
    @echo "  4. just install            # or: just apk-download, then sideload the APK"
    @echo "  5. enter this computer's IP, port {{ port }} and DESKDASH_TOKEN from .env in the app"

# Check that the required tools are installed
check-tools:
    @{{ py }} -c "import shutil; tools = {'uv': 'required - https://docs.astral.sh/uv/', 'adb': 'optional - install the APK from this computer', 'gh': 'optional - just apk-download', 'java': 'optional - build the APK yourself (JDK 17 + Android SDK)'}; [print(('ok      ' if shutil.which(t) else 'missing ') + t.ljust(5) + ('' if shutil.which(t) else '  ' + hint)) for t, hint in tools.items()]"

# Install/update the agent and its dev dependencies into agent/.venv
agent-sync:
    uv sync --project agent

# Install the agent as a global `deskdash` command (uv tool)
agent-install-tool:
    uv tool install --force ./agent

# Create .env with a random DESKDASH_TOKEN (never overwrites)
env-init:
    @{{ py }} -c "import pathlib, secrets; p = pathlib.Path('.env'); print('.env already exists') if p.exists() else (p.write_text(f'# loaded by just\nDESKDASH_TOKEN={secrets.token_hex(16)}\nGITHUB_TOKEN=\n'), print('created .env with a new DESKDASH_TOKEN'))"

# Copy the example config to ~/.config/deskdash/config.yaml (never overwrites)
config-init:
    @{{ py }} -c "import pathlib, shutil, sys; d = pathlib.Path(sys.argv[1]); d.parent.mkdir(parents=True, exist_ok=True); print(f'{d} already exists') if d.exists() else (shutil.copy('agent/config.example.yaml', d), print(f'created {d}'))" "{{ config }}"

# Open the agent config in $EDITOR
config-edit:
    {{ env("EDITOR", "vi") }} "{{ config }}"

# Generate a random token for server.token / the app settings
token:
    @{{ py }} -c "import secrets; print(secrets.token_hex(16))"

# ---------------------------------------------------------------- agent

# Start the agent (hot-reloads the config on save)
agent *args:
    {{ run }} deskdash --config "{{ config }}" {{ args }}

# Start the agent with debug logging
agent-debug: (agent "--verbose")

# Start the agent with the example config from the repo
agent-example:
    {{ run }} deskdash --config agent/config.example.yaml --verbose

# Show what the running agent currently detects
status:
    {{ py }} -c "import json, os, sys, urllib.request; t = os.environ.get('DESKDASH_TOKEN', ''); print(json.dumps(json.load(urllib.request.urlopen(f'http://127.0.0.1:{sys.argv[1]}/status?token={t}')), indent=2, ensure_ascii=False))" {{ port }}

# Pretend the browser shows <url> (handy for testing screens without the extension)
fake-url url:
    {{ py }} -c "import json, sys, urllib.request; r = urllib.request.Request(f'http://127.0.0.1:{sys.argv[1]}/context', json.dumps({'url': sys.argv[2], 'title': 'fake'}).encode(), {'Content-Type': 'application/json'}); print(urllib.request.urlopen(r).read().decode())" {{ port }} "{{ url }}"

# Validate a config file without starting the agent
check-config file=config:
    {{ run }} python -c "import sys; from deskdash.config import load_config; c = load_config(sys.argv[1]); print(f'OK: {len(c.screens)} screens:', ', '.join(s['id'] for s in c.screens))" "{{ file }}"

# Run the agent tests
agent-test *args:
    {{ run }} pytest agent -q {{ args }}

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
    {{ py }} -c "import shutil; z = shutil.make_archive('build/desk-dashboard-extension', 'zip', 'browser-extension'); shutil.copy(z, 'build/desk-dashboard-extension.xpi'); print('build/desk-dashboard-extension.zip + .xpi')"

# ---------------------------------------------------------------- all

# Run all tests
test: agent-test app-test

# What CI does: all tests plus the release APK
ci: agent-test
    {{ gradlew }} testDebugUnitTest assembleRelease

# Remove build outputs
clean:
    {{ py }} -c "import shutil; [shutil.rmtree(p, ignore_errors=True) for p in ('build', 'app/build', 'agent/.pytest_cache')]"

# Remove build outputs, Gradle cache and the agent virtualenv
clean-all: clean
    {{ py }} -c "import shutil; [shutil.rmtree(p, ignore_errors=True) for p in ('.gradle', 'agent/.venv')]"
