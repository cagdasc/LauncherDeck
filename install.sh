#!/bin/sh
set -eu

source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
app_dir="$HOME/.local/share/launchdeck"
bin_dir="$HOME/.local/bin"
command_path="$bin_dir/launchdeck"
marker="# LaunchDeck installer wrapper"

if [ -L "$app_dir" ] || { [ -e "$app_dir" ] && [ ! -f "$app_dir/.launchdeck-install" ]; }; then
    printf 'Refusing to overwrite an existing directory: %s\n' "$app_dir" >&2
    exit 1
fi
if [ -L "$command_path" ] || { [ -e "$command_path" ] && ! grep -Fxq "$marker" "$command_path"; }; then
    printf 'Refusing to overwrite an existing command: %s\n' "$command_path" >&2
    exit 1
fi

mkdir -p "$app_dir" "$bin_dir"
: > "$app_dir/.launchdeck-install"

if command -v uv >/dev/null 2>&1; then
    python3 -m venv --without-pip "$app_dir/.venv"
    uv pip install --python "$app_dir/.venv/bin/python" -r "$source_dir/requirements.txt"
else
    if ! python3 -m venv "$app_dir/.venv"; then
        printf 'Install python3-venv or uv, then run this installer again.\n' >&2
        exit 1
    fi
    "$app_dir/.venv/bin/python" -m pip install -r "$source_dir/requirements.txt"
fi

install -m 755 "$source_dir/launcher" "$app_dir/launcher"
install -m 644 "$source_dir/launcher.py" "$source_dir/requirements.txt" "$app_dir/"

temporary=$(mktemp "$bin_dir/.launchdeck.XXXXXX")
trap 'rm -f -- "$temporary"' EXIT HUP INT TERM
cat > "$temporary" <<'EOF'
#!/bin/sh
# LaunchDeck installer wrapper
exec "$HOME/.local/share/launchdeck/launcher" "$@"
EOF
chmod 755 "$temporary"
mv -f -- "$temporary" "$command_path"
trap - EXIT HUP INT TERM

printf 'Installed LaunchDeck. Run: %s\n' "$command_path"
case ":$PATH:" in
    *":$bin_dir:"*) ;;
    *) printf 'Add %s to PATH to run it as launchdeck.\n' "$bin_dir" ;;
esac
