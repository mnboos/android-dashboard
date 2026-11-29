# Desk Dashboard - common tasks. Run `just` to list all recipes.

set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]
# Put GITHUB_TOKEN / DESKDASH_TOKEN etc. into a .env file next to this justfile
set dotenv-load

# Everything Python runs through uv in agent/.venv (created on demand from agent/uv.lock)
run := "uv run --project agent"
py := "uv run --no-project python"
device := py + " scripts/android-device.py"
gradlew := if os_family() == "windows" { ".\\gradle\\build-windows.bat" } else { "./gradlew" }
config_home := if os_family() == "windows" { env("USERPROFILE") } else { home_directory() }
config := env("DESKDASH_CONFIG", config_home / ".config" / "deskdash" / "config.yaml")
port := env("DESKDASH_PORT", "8765")
package := "ch.deskdash.app"
apk_release := "app/build/outputs/apk/release/app-release.apk"
apk_debug := "app/build/outputs/apk/debug/app-debug.apk"

# List all recipes
default:
    @just --list --unsorted

# Set up everything: check tools, install the agent, create .env and the config
[group('Setup')]
setup: check-tools agent-sync env-init config-init
    @echo ""
    @echo "Setup done. Next steps:"
    @echo "  1. put your GitHub token into .env (GITHUB_TOKEN=...)"
    @echo "  2. adapt {{ config }}"
    @echo "  3. just agent              # start the agent"
    @echo "  4. just install            # or: just apk-download, then sideload the APK"
    @echo "  5. just connect            # send the settings to the app using ADB"
    @echo "     For manual setup:"
    @{{ py }} scripts/setup_address.py
    @echo "     Port: {{ port }}"
    @echo "     Token: use DESKDASH_TOKEN from .env"

# Check that the required tools are installed
[group('Setup')]
check-tools:
    @{{ py }} -c "import shutil; tools = {'uv': 'required - https://docs.astral.sh/uv/', 'adb': 'optional - install the APK from this computer', 'gh': 'optional - just apk-download', 'java': 'optional - build the APK yourself (JDK 17 + Android SDK)'}; [print(('ok      ' if shutil.which(t) else 'missing ') + t.ljust(5) + ('' if shutil.which(t) else '  ' + hint)) for t, hint in tools.items()]"

# Install/update the agent and its dev dependencies into agent/.venv
[group('Setup')]
agent-sync:
    uv sync --project agent

# Install the agent as a global `deskdash` command (uv tool)
[group('Setup')]
agent-install-tool:
    uv tool install --force ./agent

# Create .env with a random DESKDASH_TOKEN (never overwrites)
[group('Setup')]
env-init:
    @{{ py }} -c "import pathlib, secrets; p = pathlib.Path('.env'); print('.env already exists') if p.exists() else (p.write_text(f'# loaded by just\nDESKDASH_TOKEN={secrets.token_hex(16)}\nGITHUB_TOKEN=\n'), print('created .env with a new DESKDASH_TOKEN'))"

# Copy the example config to ~/.config/deskdash/config.yaml (never overwrites)
[group('Setup')]
config-init:
    @{{ py }} -c "import pathlib, shutil, sys; d = pathlib.Path(sys.argv[1]); d.parent.mkdir(parents=True, exist_ok=True); print(f'{d} already exists') if d.exists() else (shutil.copy('agent/config.example.yaml', d), print(f'created {d}'))" "{{ config }}"

# Open the agent config in $EDITOR
[group('Setup')]
config-edit:
    {{ env("EDITOR", "vi") }} "{{ config }}"

# Generate a random token for server.token / the app settings
[group('Setup')]
token:
    @{{ py }} -c "import secrets; print(secrets.token_hex(16))"

# Start the agent (hot-reloads the config on save)
[group('Agent')]
agent *args:
    {{ run }} deskdash --config "{{ config }}" {{ args }}

# Force-stop all Desk Dashboard agents and their child processes on Windows
[group('Agent')]
[windows]
agent-kill:
    @if (Get-Process -Name deskdash -ErrorAction SilentlyContinue) { taskkill.exe /F /T /IM deskdash.exe; exit $LASTEXITCODE }; Write-Output 'Desk Dashboard agent is not running.'

# Start the agent with debug logging
[group('Agent')]
agent-debug: (agent "--verbose")

# Start the agent with the example config from the repo
[group('Agent')]
agent-example:
    {{ run }} deskdash --config agent/config.example.yaml --verbose

# Show what the running agent currently detects
[group('Agent')]
status:
    {{ py }} -c "import json, os, sys, urllib.request; request = urllib.request.Request(f'http://127.0.0.1:{sys.argv[1]}/status', headers={'X-Deskdash-Token': os.environ.get('DESKDASH_TOKEN', '')}); print(json.dumps(json.load(urllib.request.urlopen(request)), indent=2))" {{ port }}

# Pretend the browser shows <url> (handy for testing screens without the extension)
[group('Agent')]
fake-url url:
    {{ py }} -c "import json, sys, urllib.request; r = urllib.request.Request(f'http://127.0.0.1:{sys.argv[1]}/context', json.dumps({'url': sys.argv[2], 'title': 'fake'}).encode(), {'Content-Type': 'application/json'}); print(urllib.request.urlopen(r).read().decode())" {{ port }} "{{ url }}"

# Validate a config file without starting the agent
[group('Agent')]
check-config file=config:
    {{ run }} python -c "import sys; from deskdash.config import load_config; c = load_config(sys.argv[1]); print(f'OK: {len(c.screens)} screens:', ', '.join(s['id'] for s in c.screens))" "{{ file }}"

# Run the agent tests
[group('Agent')]
agent-test *args:
    {{ run }} pytest agent -q {{ args }}

# Build the release APK (signed with the debug key, ready to sideload)
[group('Android app')]
build:
    {{ gradlew }} assembleRelease

# Build the debug APK
[group('Android app')]
build-debug:
    {{ gradlew }} assembleDebug

# Run the app's unit tests
[group('Android app')]
app-test:
    {{ gradlew }} testDebugUnitTest

# Download the APK built by CI for the current branch (needs the GitHub CLI)
[group('Android app')]
apk-download:
    gh run download --name desk-dashboard-apk --dir app/build/outputs/apk/release

# Install the release APK on the connected phone and start it
[group('Android app')]
install: build
    {{ device }} install-and-launch {{ apk_release }} {{ package }}

# Install the debug APK on the connected phone and start it
[group('Android app')]
install-debug: build-debug
    {{ device }} install-and-launch {{ apk_debug }} {{ package }}

# Send the agent settings to the installed app and open it
[group('Android app')]
connect:
    @{{ run }} python scripts/android-device.py connect {{ package }} "{{ config }}"

# Choose or change the saved Android device
[group('Android app')]
device-default:
    {{ device }} choose

# Start the app on the phone
[group('Android app')]
launch:
    {{ device }} shell am start -n {{ package }}/.MainActivity

# Tunnel the agent port over USB: then enter 127.0.0.1 as host in the app
[group('Android app')]
usb:
    {{ device }} reverse tcp:{{ port }} tcp:{{ port }}
    @echo "Phone can now reach the agent at 127.0.0.1:{{ port }}"

# Keep the phone awake while charging (desk display mode)
[group('Android app')]
phone-setup:
    {{ device }} shell settings put global stay_on_while_plugged_in 7
    @echo "Screen stays on while plugged in. Disable with: just phone-setup-off"

# Restore normal screen timeout while charging
[group('Android app')]
phone-setup-off:
    {{ device }} shell settings put global stay_on_while_plugged_in 0

# Show the app's log output
[group('Android app')]
[unix]
logcat:
    {{ device }} app-logcat {{ package }}

# Uninstall the app from the phone
[group('Android app')]
uninstall:
    {{ device }} uninstall {{ package }}

# Package the browser extension as zip (Chrome/Edge) and xpi (Firefox)
[group('Browser extension')]
extension:
    {{ py }} -c "import shutil; z = shutil.make_archive('build/desk-dashboard-extension', 'zip', 'browser-extension'); shutil.copy(z, 'build/desk-dashboard-extension.xpi'); print('build/desk-dashboard-extension.zip + .xpi')"

# Run all tests
[group('Project')]
test: agent-test app-test

# What CI does: all tests plus the release APK
[group('Project')]
ci: agent-test
    {{ gradlew }} testDebugUnitTest assembleRelease

# Remove build outputs
[group('Project')]
clean:
    {{ py }} -c "import shutil; [shutil.rmtree(p, ignore_errors=True) for p in ('build', 'app/build', 'agent/.pytest_cache')]"

# Remove build outputs, Gradle cache and the agent virtualenv
[group('Project')]
clean-all: clean
    {{ py }} -c "import shutil; [shutil.rmtree(p, ignore_errors=True) for p in ('.gradle', 'agent/.venv')]"
