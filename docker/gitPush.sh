#!/bin/sh
GITPATH="/etc/debmirror/"

# https://github.com/mujtaba1747/git-autocommit/tree/master 

inotifywait --recursive -qq -e modify,close_write $GITPATH
cd $GITPATH                                &> /dev/null
git pull                                &> /dev/null
git add --all                           &> /dev/null
now=$(date)                             &> /dev/null
git commit -m "Auto-Commit at: $now"    &> /dev/null	
git push -u origin main                 &> /dev/null
