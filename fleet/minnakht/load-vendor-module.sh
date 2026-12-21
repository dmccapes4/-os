#!/bin/sh
# Load only stock matching modules, using their original filename dependencies.
set -eu
release=$(uname -r)
early=/usr/lib/modules/$release
if [ ! -d "$early" ] && [ -f /usr/local/share/onn-hardware/stock-kernel-release ]; then
    # Compatible GKI builds still enforce every module CRC in insmod.
    stock=$(cat /usr/local/share/onn-hardware/stock-kernel-release)
    case "$stock" in *[!a-zA-Z0-9_.+-]*|'') echo 'Invalid preserved kernel release' >&2; exit 1;; esac
    early=/usr/lib/modules/$stock
fi
vendor=/usr/local/share/onn-hardware/vendor-dlkm/lib/modules
system=/usr/local/share/onn-hardware/system-dlkm/lib/modules
odm=/usr/local/share/onn-hardware/odm-dlkm/lib/modules
load_one() {
    local requested=$1 stack=${2-} file= dir name dependencies dependency
    requested=${requested##*/}
    case "$requested" in *[!a-zA-Z0-9_.-]*|'') echo 'Invalid module filename' >&2; return 1;; esac
    for dir in "$early" "$vendor" "$system" "$odm"; do
        if [ -f "$dir/$requested" ]; then file=$dir/$requested; break; fi
    done
    test -n "$file"
    name=$(modinfo -F name "$file")
    test ! -d "/sys/module/$name" || return 0
    case " $stack " in *" $name "*) echo 'Module dependency cycle' >&2; return 1;; esac
    for dir in "$early" "$vendor" "$system" "$odm"; do
        test -f "$dir/modules.dep" || continue
        dependencies=$(awk -v module="/$requested:" 'substr($1,length($1)-length(module)+1)==module {for(i=2;i<=NF;i++) print $i}' "$dir/modules.dep")
        if [ -n "$dependencies" ]; then
            for dependency in $dependencies; do load_one "$dependency" "$stack $name" || return 1; done
            break
        fi
    done
    echo "Loading $file"
    insmod "$file"
}
load_one "$1"
