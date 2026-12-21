#!/bin/sh
# Use the vendor's filename dependency map. ELF dependency names in this
# firmware include build variants that are not the shipped module filenames.
set -eu
load_one() {
    local file=$1 stack=${2-} name dependency
    name=${file##*/}
    name=${name%.ko}
    name=$(printf '%s' "$name" | tr '-' '_')
    case "$name" in ''|*[!a-zA-Z0-9_]*) echo "Invalid module name: $name" >&2; return 1;; esac
    [ ! -d "/sys/module/$name" ] || return 0
    case " $stack " in *" $name "*) echo "Module dependency cycle: $stack $name" >&2; return 1;; esac
    test -f "$file"
    for dependency in $(awk -v module="$file:" '$1 == module {for (i=2; i<=NF; i++) print $i}' /lib/modules/modules.dep); do
        load_one "$dependency" "$stack $name" || return 1
    done
    echo "Loading dependency-resolved $file"
    insmod "$file"
}
load_one "$1"
