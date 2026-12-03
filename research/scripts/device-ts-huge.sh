#!/data/data/com.termux/files/usr/bin/bash
# Size that passes the parser's 32 MiB decoded ceiling (w*h*4) but exceeds the
# helper's 16 MiB transmitted ceiling (w*h*3+8): 2600*2200 = 5,720,000.
set -u
export PATH="$PREFIX/bin:$PATH"
p=$(printf '%s' "$TMPDIR/kitty-frame.huge.0" | base64 | tr -d '\n')
printf '\033_Ga=T,t=s,f=24,s=2600,v=2200,C=1,q=2,m=0;%s\033\\' "$p"
echo "sent huge 2600x2200"
