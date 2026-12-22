#!/bin/sh

# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

# Headbox Alsa source: start CamillaDSP at the rate the sender has chosen (headbox-source@<id>.service).
#
# The environment comes from /var/lib/headbox/source-<id>.env, written by the backend before the start:
#   HEADBOX_SOURCE_CONFIG        the config: moOde's headbox.yml with this source's capture swapped in
#                                (docs/USB_OTG_PLAN.md, phases 8 and 9)
#   HEADBOX_SOURCE_CARD          the ALSA card of the capture device
#   HEADBOX_SOURCE_RATE_CONTROL  the card's control with the sender's rate, e.g. "Capture Rate"; empty:
#                                the fixed rate
#   HEADBOX_SOURCE_SAMPLERATE    the fixed rate, and the rate until the sender has chosen one
#
# The gadget only accepts the rate the pc set ('Capture Rate'); opening it at another rate fails
# (snd_pcm_hw_params_set_rate: Invalid argument). When the pc changes the rate, CamillaDSP stops
# (CaptureFormatChange) and exits, and the unit starts this script again at the new rate.

set -eu

CONFIG=${HEADBOX_SOURCE_CONFIG:-/usr/share/camilladsp/configs/headbox.yml}
CARD=${HEADBOX_SOURCE_CARD:-}
RATE_CONTROL=${HEADBOX_SOURCE_RATE_CONTROL:-}
rate=${HEADBOX_SOURCE_SAMPLERATE:-44100}

if [ -n "$RATE_CONTROL" ] && [ -n "$CARD" ]; then
    # a PCM control (the gadget's), else a mixer control
    sender_rate=$(amixer -c "$CARD" cget iface=PCM,name="$RATE_CONTROL" 2>/dev/null | sed -n 's/.*: values=//p')
    if [ -z "$sender_rate" ]; then
        sender_rate=$(amixer -c "$CARD" cget iface=MIXER,name="$RATE_CONTROL" 2>/dev/null | sed -n 's/.*: values=//p')
    fi
    case "$sender_rate" in
        ''|0) ;;
        *) rate=$sender_rate ;;
    esac
fi
echo "headbox-source: capture rate $rate" >&2

# -m: start muted, the backend applies the Headbox volume and mute within 2 s
exec /usr/local/bin/camilladsp -m -r "$rate" -p 1234 -a 0.0.0.0 "$CONFIG"
