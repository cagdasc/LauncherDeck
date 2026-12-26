#!/bin/sh
set -eu

case "${HOME:-}" in
    /*) ;;
    *) printf 'HOME must be an absolute path.\n' >&2; exit 1 ;;
esac

app_dir="$HOME/.local/share/launchdeck"
command_path="$HOME/.local/bin/launchdeck"
marker="# LaunchDeck installer wrapper"

if [ -L "$app_dir" ] || {
    [ -e "$app_dir" ] && {
        [ ! -f "$app_dir/.launchdeck-install" ] || [ -L "$app_dir/.launchdeck-install" ];
    }
}; then
    printf 'Refusing to remove an unrecognized directory: %s\n' "$app_dir" >&2
    exit 1
fi
if [ -L "$command_path" ] || {
    [ -e "$command_path" ] && ! grep -Fxq "$marker" "$command_path";
}; then
    printf 'Refusing to remove an unrecognized command: %s\n' "$command_path" >&2
    exit 1
fi

if [ -e "$app_dir" ]; then
    rm -r -- "$app_dir"
fi
if [ -e "$command_path" ]; then
    rm -- "$command_path"
fi
printf 'LaunchDeck uninstalled. Created desktop launchers were left untouched.\n'
