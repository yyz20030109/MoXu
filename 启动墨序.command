#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ -x ./bin/MoXu ]; then
    ./bin/MoXu "$@"
elif [ -f tools/start.sh ]; then
    /bin/sh tools/start.sh "$@"
else
    echo "请先完整解压墨序文件夹。Please extract the complete MoXu folder." >&2
    exit 1
fi
status=$?
if [ "$status" -ne 0 ] && [ "$status" -ne 130 ] && [ -t 0 ]; then
    printf '%s' '按回车键关闭 / Press Return to close '
    read -r reply
fi
exit "$status"
