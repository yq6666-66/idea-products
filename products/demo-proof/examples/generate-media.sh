#!/bin/sh
# Original shapes and text. Optional regeneration only; never needed to open examples.
set -eu
cd "$(dirname "$0")"
font="${FONT:-/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf}"
for label in game web-old web-new; do
 case "$label" in
 game) title='ORBITAL RESCUE'; state='SCORE UPDATED'; color='0x19805d';;
 web-old) title='DESK LAMP BOOKING'; state='CONFIRMATION MISSING'; color='0xa53c43';;
 web-new) title='DESK LAMP BOOKING'; state='CONFIRMATION VISIBLE'; color='0x19805d';;
 esac
 ffmpeg -hide_banner -loglevel error -y -f lavfi -i color=c=0x112840:s=640x360 \
  -vf "drawbox=x=44:y=70:w=552:h=220:color=0x223f64:t=fill,drawbox=x=65:y=181:w=510:h=70:color=$color:t=fill,drawtext=fontfile=$font:text=$title:fontcolor=white:fontsize=31:x=65:y=110,drawtext=fontfile=$font:text=$state:fontcolor=white:fontsize=20:x=82:y=207" \
  -frames:v 1 -threads 1 "$label.png"
done
ffmpeg -hide_banner -loglevel error -y -loop 1 -framerate 12 -i game.png -t 2 \
  -vf "drawbox=x=65:y=265:w=90:h=5:color=0x8ee3ac:t=fill:enable='gte(t,1)'" \
  -c:v libvpx-vp9 -pix_fmt yuv420p -an -crf 34 -b:v 0 game.webm
