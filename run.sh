#!/usr/bin/env bash
cd /home/hebian/ZeroReview
# Stop any stray previous instance so two copies never fight over /dev/fb0
pkill -f "python3 /home/hebian/ZeroReview/main.py" 2>/dev/null || true
sleep 0.1
exec python3 /home/hebian/ZeroReview/main.py --fb >> /tmp/zeroreview.log 2>&1
